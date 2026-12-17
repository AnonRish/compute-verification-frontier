"""At the first reply position of each prompt measured by measure_cpu.py: the FP32 torch reference's logits, its top
token, and the rank and logit margin of the token cvf-gpt2-q chose. Shows whether a divergence of the two greedy
replies at position 0 is a near-tie of the FP32 model (quantization moved the choice) or a large disagreement.

Run after measure_cpu.py, with its DATA_CACHE, its WORK folder (the commitment state under WORK/io/state) and its
OUT_JSON:  python -I first_token_margin.py DATA_CACHE WORK MEASURE_JSON OUT_JSON
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def main(argv: list[str]) -> int:
    data, work, meas, out = map(Path, argv)
    spec = importlib.util.spec_from_file_location("measure_cpu", HERE / "measure_cpu.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    import torch  # noqa: PLC0415
    md = data / "models" / f"gpt2-{m.REV}"
    res = json.loads(meas.read_text())
    prompts, info = m.prompts_from_corpus(data, md, len(res["requests"]))
    assert info["offsets"] == res["prompts"]["offsets"], "not the measured prompts"
    ref = m.TorchGPT2(md)
    prover = m.Pf.Prover(md, work / "io" / "state")
    rows = []
    for i, prompt in enumerate(prompts):
        with torch.no_grad():
            logits, _ = ref.forward(torch.tensor(prompt), None)
        lf = logits[-1].double().numpy()
        q = prover.generate(prompt, 1)[0]
        assert q == res["requests"][i]["reply"][0], "cvf-gpt2-q's first token differs from the measured reply"
        f = int(lf.argmax())
        rows.append({"prompt": i, "fp32_top1": f, "cvf_q_top1": q, "fp32_margin_logits": round(float(lf[f] - lf[q]), 4),
                     "fp32_rank_of_cvf_q_token": int((lf > lf[q]).sum()),
                     "fp32_top5": [int(t) for t in np.argsort(-lf)[:5]],
                     "fp32_top5_logits": [round(float(lf[t]), 4) for t in np.argsort(-lf)[:5]]})
    out.write_text(json.dumps({"schema": "cvf-gpt2-first-token/1", "measure_commitment_id": res["commitment_id"],
                               "rows": rows}, indent=1) + "\n")
    print(json.dumps(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
