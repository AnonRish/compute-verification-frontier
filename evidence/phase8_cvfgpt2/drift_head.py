"""How much of cvf-gpt2-q's greedy drift a wider output head would remove (follows drift_groups.py, which shows the
tied output head, wte read as the logits matrix in int8 per row, carries most of the logit error).

Everything is as committed (int8 matrices, 12-bit activations, fixed-point attention and layer norm), except the
output head's weights: the committed int8 (W_B = 127), 10-bit (W_B = 511) or float32. 10 bits is the widest head the
BabyBear bound allows at d = 768 and 12-bit activations: 768 * 2047 * 511 = 803,345,664 < (p - 1) / 2 = 1,006,632,960,
while 768 * 2047 * 1023 = 1,608,264,192 is not. The embedding lookup keeps the committed int8 wte. This changes
nothing in the system; it measures a candidate for a later format version.

    python -I drift_head.py DATA_CACHE MEASURE_JSON OUT_JSON
"""
from __future__ import annotations

import hashlib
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
P = 2013265921
ALL_ON = {"wq", "aq", "attn", "ln"}


def head(wte: np.ndarray, wb: int | None):
    if wb is None:
        return wte, np.ones(wte.shape[0])
    s = np.abs(wte).max(axis=1) / wb
    s = np.where(s > 0, s, 1.0)
    return np.clip(np.rint(wte / s[:, None]), -wb, wb), s


def forward(Wt: DA.Weights, head_w: np.ndarray):
    W, p = Wt.wq, Wt.params

    def mm(name, xq):
        return xq @ (head_w.T if name == "logits" else W[name])

    def emb(tokens, positions):
        return W["wte"][tokens], W["wpe"][positions]
    return Mdl.Forward(Wt.cfg, p, mm, emb)


def tf_logits(Wt, hw, hs, seq, first):
    with DA.knobs(ALL_ON):
        acc, sx = forward(Wt, hw).run(seq, list(range(first, len(seq))))
    return acc * (sx[:, None] * hs[None, :])


def greedy(Wt, hw, hs, prompt, n):
    with DA.knobs(ALL_ON):
        fw = forward(Wt, hw)
        acc, sx = fw.run(list(prompt), [len(prompt) - 1])
        out = Mdl.argmax_tokens(acc, sx, hs)
        while len(out) < n:
            acc, sx = fw.run([out[-1]], [0])
            out += Mdl.argmax_tokens(acc, sx, hs)
    return out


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
    Wt = DA.Weights(cfg, qm, params, w_float)
    ref = m.TorchGPT2(md)
    assert cfg.n_embd * Mdl.ACT_B * 511 < (P - 1) // 2 < cfg.n_embd * Mdl.ACT_B * 1023
    res = {"schema": "cvf-gpt2-drift-head/1", "measure_commitment_id": meas["commitment_id"], "prompts": info,
           "field_bound": {"d": cfg.n_embd, "act_b": Mdl.ACT_B, "half_p": (P - 1) // 2,
                           "w_b_511": cfg.n_embd * Mdl.ACT_B * 511, "w_b_1023": cfg.n_embd * Mdl.ACT_B * 1023},
           "variants": {}}
    committed_head = Wt.wq["wte"]
    for name, wb in (("int8_committed", 127), ("int10", 511), ("float32", None)):
        hw, hs = head(Wt.fl["wte"], wb)
        if wb == 127:
            assert np.array_equal(hw, committed_head) and np.allclose(hs, params["wte.s"]), "not the committed head"
        rows = []
        for prompt in prompts:
            fp = ref.greedy(prompt, m.N_REPLY)
            seq = list(prompt) + fp[:-1]
            with torch.no_grad():
                lf, _ = ref.forward(torch.tensor(seq), None)
            lf = lf[len(prompt) - 1:].double().numpy()
            lv = tf_logits(Wt, hw, hs, seq, len(prompt) - 1)
            g = greedy(Wt, hw, hs, prompt, m.N_REPLY)
            rows.append({"teacher_forced_top1_agreement": int((lv.argmax(-1) == lf.argmax(-1)).sum()), "of": len(lf),
                         "mean_abs_centred_logit_error": float(np.abs((lv - lv.mean(-1, keepdims=True))
                                                                     - (lf - lf.mean(-1, keepdims=True))).mean()),
                         "greedy_matched_prefix_vs_fp32": DA.prefix(g, fp), "greedy_first16": g[:16],
                         "fp32_first16": fp[:16]})
            print(name, rows[-1]["teacher_forced_top1_agreement"], rows[-1]["greedy_matched_prefix_vs_fp32"], flush=True)
        res["variants"][name] = rows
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
