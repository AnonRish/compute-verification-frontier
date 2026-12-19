"""Which committed int8 matrices carry cvf-gpt2-q's logit error (follows drift_ablation.py, which shows that the
int8 weights, not the 12-bit activations or the fixed-point attention, carry most of it).

Every other approximation is off (float activations, float attention, float layer norm), and only the matrices of
one group are int8, as committed (per output column for attn, proj, fc and mproj; per row for wte and wpe). Groups:
each kind over all 12 layers (attn, proj, fc, mproj), wte as the input embedding, wte as the output head (the
logits product), wpe; then each layer of the worst kind alone. Teacher-forced on each measured prompt and the FP32
greedy reply, as in drift_ablation.py. For the worst single matrix, the mechanism: the quantization error of each
weight row (input channel) times the RMS of that input channel over the 1,023 positions, i.e. the error each input
channel injects into every output, and the share of it from the top 1 % of input channels.

    python -I drift_groups.py DATA_CACHE MEASURE_JSON OUT_JSON
"""
from __future__ import annotations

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
sys.path.insert(0, str(HERE))
import drift_ablation as DA  # noqa: E402

Mdl, Pf = DA.Mdl, DA.Pf
KINDS = ("attn", "proj", "fc", "mproj")


class Mixed(DA.Weights):
    """int8 (as committed) for the names in `quant`, float32 for the rest; 'wte_emb', 'wte_head', 'wpe' name the
    embedding uses."""

    def forward_mixed(self, quant: set, record=None):
        cfg = self.cfg
        p = dict(self.pf)
        W = dict(self.fl)
        for name in quant:
            if name in ("wte_emb", "wte_head", "wpe"):
                continue
            W[name], p[name + ".s"] = self.wq[name], self.params[name + ".s"]
        emb_w = self.wq["wte"] if "wte_emb" in quant else self.fl["wte"]
        emb_s = self.params["wte.s"] if "wte_emb" in quant else np.ones(cfg.vocab)
        head_w = self.wq["wte"] if "wte_head" in quant else self.fl["wte"]
        head_s = self.params["wte.s"] if "wte_head" in quant else np.ones(cfg.vocab)
        pos_w = self.wq["wpe"] if "wpe" in quant else self.fl["wpe"]
        p["wpe.s"] = self.params["wpe.s"] if "wpe" in quant else np.ones(cfg.n_ctx)
        p["wte.s"] = emb_s

        def mm(name, xq):
            if record is not None:
                record.setdefault(name, []).append(xq)
            return xq @ (head_w.T if name == "logits" else W[name])

        def emb(tokens, positions):
            return emb_w[tokens], pos_w[positions]
        return Mdl.Forward(cfg, p, mm, emb), head_s


def logits(Wt: Mixed, quant: set, seq: list[int], first: int, record=None) -> np.ndarray:
    with DA.knobs(set()):                                   # activations, attention and layer norm in float
        fw, head_s = Wt.forward_mixed(quant, record)
        acc, sx = fw.run(seq, list(range(first, len(seq))))
    return acc * (sx[:, None] * head_s[None, :])


def score(lv: np.ndarray, lf: np.ndarray) -> dict:
    f_top = lf.argmax(-1)
    centred = (lv - lv.mean(-1, keepdims=True)) - (lf - lf.mean(-1, keepdims=True))   # a shift of all logits is free
    return {"teacher_forced_top1_agreement": int((lv.argmax(-1) == f_top).sum()), "of": int(len(f_top)),
            "mean_abs_logit_error": float(np.abs(lv - lf).mean()),
            "mean_abs_centred_logit_error": float(np.abs(centred).mean()),
            "first_token": int(lv[0].argmax()), "first_token_fp32_gap": float(lf[0, f_top[0]] - lf[0, lv[0].argmax()])}


def main(argv: list[str]) -> int:
    data, meas_path, out = map(Path, argv)
    t0 = time.time()
    m = DA._measure_module()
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
    Wt = Mixed(cfg, qm, params, w_float)
    ref = m.TorchGPT2(md)
    res = {"schema": "cvf-gpt2-drift-groups/1", "measure_commitment_id": meas["commitment_id"], "prompts": info,
           "groups": {}, "layers": {}}
    seqs, lfs = [], []
    for prompt in prompts:
        fp_reply = ref.greedy(prompt, m.N_REPLY)
        seq = list(prompt) + fp_reply[:-1]
        with torch.no_grad():
            lf, _ = ref.forward(torch.tensor(seq), None)
        seqs.append(seq)
        lfs.append(lf[len(prompt) - 1:].double().numpy())
    groups = {k: {f"h.{layer}.{k}" for layer in range(cfg.n_layer)} for k in KINDS}
    groups.update({"wte_emb": {"wte_emb"}, "wte_head": {"wte_head"}, "wpe": {"wpe"}, "none": set(),
                   "all": set().union(*[{f"h.{layer}.{k}" for layer in range(cfg.n_layer)} for k in KINDS])
                   | {"wte_emb", "wte_head", "wpe"}})
    for g, names in groups.items():
        res["groups"][g] = [score(logits(Wt, names, s, len(p) - 1), lf) for s, p, lf in zip(seqs, prompts, lfs)]
        print(g, [(r["teacher_forced_top1_agreement"], round(r["mean_abs_centred_logit_error"], 4))
                  for r in res["groups"][g]], flush=True)
    worst = max(KINDS, key=lambda k: sum(r["mean_abs_centred_logit_error"] for r in res["groups"][k]))
    res["worst_kind"] = worst
    for layer in range(cfg.n_layer):
        nm = f"h.{layer}.{worst}"
        res["layers"][nm] = [score(logits(Wt, {nm}, s, len(p) - 1), lf) for s, p, lf in zip(seqs, prompts, lfs)]
        print(nm, [(r["teacher_forced_top1_agreement"], round(r["mean_abs_centred_logit_error"], 4))
                   for r in res["layers"][nm]], flush=True)
    wm = max(res["layers"], key=lambda n: sum(r["mean_abs_centred_logit_error"] for r in res["layers"][n]))
    res["worst_matrix"] = wm
    rec: dict = {}
    logits(Wt, set(), seqs[1], len(prompts[1]) - 1, rec)         # the float inputs of every product, prompt 1
    x = rec[wm][0]                                               # (positions, d_in)
    rms = np.sqrt((x * x).mean(axis=0))
    Wf = Wt.fl[wm]
    Wq = Wt.wq[wm] * Wt.params[wm + ".s"][None, :]
    row_err = np.sqrt(((Wq - Wf) ** 2).mean(axis=1))             # per input channel
    inj = rms * row_err
    order = np.argsort(-inj)
    top = max(1, len(inj) // 100)
    res["mechanism"] = {
        "matrix": wm, "d_in": int(len(inj)),
        "input_rms_max_over_median": float(rms.max() / np.median(rms)),
        "top_input_channels_by_injected_error": [int(i) for i in order[:8]],
        "their_input_rms": [float(rms[i]) for i in order[:8]],
        "median_input_rms": float(np.median(rms)),
        "their_weight_row_rms": [float(np.sqrt((Wf[i] ** 2).mean())) for i in order[:8]],
        "median_weight_row_rms": float(np.median(np.sqrt((Wf ** 2).mean(axis=1)))),
        "share_of_injected_error_power_from_top_1pct_channels": float((inj[order[:top]] ** 2).sum() / (inj ** 2).sum()),
        "column_scale_median": float(np.median(Wt.params[wm + ".s"]))}
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], capture_output=True,
                                text=True).stdout.strip())
    res.update({"commit": commit, "working_tree_dirty": dirty, "platform": platform.processor(),
                "python": platform.python_version(), "numpy": np.__version__, "torch": torch.__version__,
                "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "tag": f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}]", "wall_s": round(time.time() - t0, 1)})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(res["mechanism"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
