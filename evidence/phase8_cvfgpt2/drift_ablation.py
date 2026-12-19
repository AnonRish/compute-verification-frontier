"""Why cvf-gpt2-q's greedy reply leaves the FP32 GPT-2's after 6 and 0 tokens (Phase 4 fidelity, f88f08e).

Runs cvfgpt2.model.Forward (the prover's and verifier's arithmetic) on the two measured prompts with its
approximations switched on and off one at a time, and compares each variant with measure_cpu.py's FP32 torch GPT-2:

  wq    int8 weights per output column (wte and wpe per row), as committed; off: the float32 weights
  aq    12-bit per-row quantization of every weight-product input (s_x = max|x| / 2047); off: the float input
  attn  fixed-point attention (q, k at 2^-12, probabilities at 2^-16, v at 2^-12); off: float softmax attention
  ln    fixed-point layer-norm sums (mean at 2^-32, variance at 2^-16); off: float sums

Variant "all-off" must agree with the FP32 reference to float rounding: that checks the adapter (prompts, tokens,
weights, wiring) rather than the quantization. Metrics per prompt, teacher-forced on the prompt and the FP32 greedy
reply (positions 511..1022): top-1 agreement with FP32, the largest and mean absolute logit error, and the first
reply token's choice with the FP32 logit gap to it. Greedy matched prefix (the level's metric) for the variants
named in GREEDY. For the "all-on" variant, the crest factor max|x| / rms(x) of every quantized input row, by product,
which sets how many of the 2047 levels the typical entry keeps.

    python -I drift_ablation.py DATA_CACHE MEASURE_JSON OUT_JSON
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SYSTEM = REPO / "benchmarks" / "inference_proofs" / "systems" / "cvf-gpt2"
sys.path.insert(0, str(SYSTEM))
from cvfgpt2 import model as Mdl  # noqa: E402
from cvfgpt2 import proof as Pf  # noqa: E402

KNOBS = ("wq", "aq", "attn", "ln")
GREEDY = ("all-on", "all-off", "aq-off", "only-aq")


def _measure_module():
    spec = importlib.util.spec_from_file_location("measure_cpu", REPO / "evidence" / "phase4_cvfgpt2" / "measure_cpu.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# The float stand-ins for the four approximations. Each has the signature of the function it replaces.
def _quant_act_off(x):
    if not np.isfinite(x).all():
        raise Mdl.Inexact("a weight-product input is not finite")
    return np.asarray(x, dtype=np.float64), np.ones(x.shape[0])


def _layer_norm_off(x, g, b, eps):
    mean = x.mean(axis=-1)
    dx = x - mean[:, None]
    var = (dx * dx).mean(axis=-1)
    return (dx / np.sqrt(var + eps)[:, None]) * g[None, :] + b[None, :]


def _attention_off(q, K, V, pos0, n_head):
    tq, d = q.shape
    tk, hd = K.shape[0], d // n_head
    allowed = np.arange(tk)[None, :] <= (pos0 + np.arange(tq))[:, None]
    out = np.empty((tq, d))
    for h in range(n_head):
        sl = slice(h * hd, (h + 1) * hd)
        s = np.where(allowed, (q[:, sl] @ K[:, sl].T) / np.sqrt(hd), -np.inf)
        e = np.exp(s - s.max(axis=-1)[:, None])
        out[:, sl] = (e / e.sum(axis=-1)[:, None]) @ V[:, sl]
    return out


@contextlib.contextmanager
def knobs(on: set):
    saved = (Mdl.quant_act, Mdl.layer_norm, Mdl.attention)
    try:
        if "aq" not in on:
            Mdl.quant_act = _quant_act_off
        if "ln" not in on:
            Mdl.layer_norm = _layer_norm_off
        if "attn" not in on:
            Mdl.attention = _attention_off
        yield
    finally:
        Mdl.quant_act, Mdl.layer_norm, Mdl.attention = saved


class Weights:
    """Either the committed int8 matrices with their scales, or the float32 weights with unit scales."""

    def __init__(self, cfg, qm, params, w_float):
        self.cfg, self.qm, self.params = cfg, qm, params
        self.wq = {k: v.astype(np.float64) for k, v in qm.items()}
        self.fl = {}
        self.pf = dict(params)
        for layer in range(cfg.n_layer):
            h = f"h.{layer}."
            for short, name in (("attn", "attn.c_attn"), ("proj", "attn.c_proj"), ("fc", "mlp.c_fc"),
                                ("mproj", "mlp.c_proj")):
                self.fl[h + short] = np.asarray(w_float[h + name + ".weight"], dtype=np.float64)
                self.pf[h + short + ".s"] = np.ones(self.fl[h + short].shape[1])
        self.fl["wte"] = np.asarray(w_float["wte.weight"], dtype=np.float64)
        self.fl["wpe"] = np.asarray(w_float["wpe.weight"], dtype=np.float64)
        self.pf["wte.s"] = np.ones(cfg.vocab)
        self.pf["wpe.s"] = np.ones(cfg.n_ctx)

    def forward(self, quant_w: bool, record=None):
        W = self.wq if quant_w else self.fl
        p = self.params if quant_w else self.pf

        def mm(name, xq):
            if record is not None:
                record.setdefault(name, []).append(xq)
            return xq @ (W["wte"].T if name == "logits" else W[name])

        def emb(tokens, positions):
            return W["wte"][tokens], W["wpe"][positions]
        return Mdl.Forward(self.cfg, p, mm, emb), p["wte.s"]


def logits_tf(Wt: Weights, on: set, seq: list[int], first: int, record=None) -> np.ndarray:
    """Teacher-forced logits at the rows first..len(seq)-1 (float64)."""
    with knobs(on):
        fw, wte_s = Wt.forward("wq" in on, record)
        acc, sx = fw.run(seq, list(range(first, len(seq))))
    return acc * (sx[:, None] * wte_s[None, :])


def greedy(Wt: Weights, on: set, prompt: list[int], n: int) -> list[int]:
    with knobs(on):
        fw, wte_s = Wt.forward("wq" in on)
        acc, sx = fw.run(list(prompt), [len(prompt) - 1])
        out = Mdl.argmax_tokens(acc, sx, wte_s)
        while len(out) < n:
            acc, sx = fw.run([out[-1]], [0])
            out += Mdl.argmax_tokens(acc, sx, wte_s)
    return out


def prefix(a: list[int], b: list[int]) -> int:
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n


def variants() -> dict:
    v = {"all-on": set(KNOBS), "all-off": set()}
    for k in KNOBS:
        v[f"{k}-off"] = set(KNOBS) - {k}
        v[f"only-{k}"] = {k}
    return v


def main(argv: list[str]) -> int:
    data, meas_path, out = map(Path, argv)
    t0 = time.time()
    m = _measure_module()
    import torch  # noqa: PLC0415
    torch.set_num_threads(4)
    md = data / "models" / f"gpt2-{m.REV}"
    meas = json.loads(meas_path.read_text())
    prompts, info = m.prompts_from_corpus(data, md, len(meas["requests"]))
    assert info["offsets"] == meas["prompts"]["offsets"], "not the measured prompts"
    cfg, qm, params = Pf.load_model(md)
    w_float = {}
    for f in sorted(md.glob("*.safetensors")):
        w_float.update(Mdl.read_safetensors(f))
    Wt = Weights(cfg, qm, params, w_float)
    ref = m.TorchGPT2(md)
    res = {"schema": "cvf-gpt2-drift-ablation/1", "measure_commitment_id": meas["commitment_id"],
           "model": meas["model"], "prompts": info, "knobs": list(KNOBS), "prompt_rows": []}
    crest = {}
    for i, prompt in enumerate(prompts):
        fp_reply = ref.greedy(prompt, m.N_REPLY)
        seq = list(prompt) + fp_reply[:-1]
        with torch.no_grad():
            lf, _ = ref.forward(torch.tensor(seq), None)
        lf = lf[len(prompt) - 1:].double().numpy()
        f_top = lf.argmax(-1)
        row = {"prompt": i, "fp32_vs_measured_cvf_reply_prefix": prefix(fp_reply, meas["requests"][i]["reply"]),
               "measured_cvf_reply_first16":
               meas["requests"][i]["reply"][:16], "fp32_reply_first16": fp_reply[:16], "variants": {}}
        for name, on in variants().items():
            rec = {} if name == "all-on" else None
            lv = logits_tf(Wt, on, seq, len(prompt) - 1, rec)
            err = np.abs(lv - lf)
            q0 = int(lv[0].argmax())
            row["variants"][name] = {
                "on": sorted(on), "teacher_forced_top1_agreement": int((lv.argmax(-1) == f_top).sum()),
                "of": int(len(f_top)), "max_abs_logit_error": float(err.max()),
                "mean_abs_logit_error": float(err.mean()),
                "first_token": q0, "first_token_fp32_gap": float(lf[0, f_top[0]] - lf[0, q0])}
            if rec is not None:
                for nm, xs in rec.items():
                    x = xs[0]
                    rms = np.sqrt((x * x).mean(axis=-1))
                    c = np.abs(x).max(axis=-1) / np.where(rms > 0, rms, 1.0)
                    kind = nm.split(".")[-1]
                    crest.setdefault(kind, []).append(c)
            print(f"prompt {i} {name:10s} agree {row['variants'][name]['teacher_forced_top1_agreement']}/512 "
                  f"max|dlogit| {err.max():.3f} mean {err.mean():.4f} first {q0} gap "
                  f"{row['variants'][name]['first_token_fp32_gap']:.4f}", flush=True)
        for name in GREEDY:
            g = greedy(Wt, variants()[name], prompt, m.N_REPLY)
            row["variants"][name]["greedy_matched_prefix"] = prefix(g, fp_reply)
            if name == "all-on":
                row["all_on_greedy_equals_measured_cvf_reply"] = g == meas["requests"][i]["reply"]
            print(f"prompt {i} {name:10s} greedy matched prefix {row['variants'][name]['greedy_matched_prefix']}",
                  flush=True)
        res["prompt_rows"].append(row)
    res["crest_factor_all_on"] = {k: {"rows": int(sum(len(c) for c in v)),
                                      **{f"p{q}": float(np.percentile(np.concatenate(v), q)) for q in (50, 90, 99)},
                                      "max": float(np.concatenate(v).max())} for k, v in sorted(crest.items())}
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], capture_output=True,
                                text=True).stdout.strip())
    res.update({"commit": commit, "working_tree_dirty": dirty, "platform": platform.processor(),
                "python": platform.python_version(), "numpy": np.__version__, "torch": torch.__version__,
                "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "tag": f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}]", "wall_s": round(time.time() - t0, 1)})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
