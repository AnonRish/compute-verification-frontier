#!/usr/bin/env python3
"""Deterministic vLLM serving (the arena's own baseline settings) with and without the attestation kernels running
beside it on the same GPU. The tokens must be identical; the ratio of serving times is reported as measured.

    python benchmarks/verification_arena/redteam/attest_serving.py --arena <pinned arena clone> \
        --ext-dir <CUDA build of ../kernels> --out serving.json -- <the arena's baseline arguments: --model DIR ...>

The serving side is the arena's baselines/inference/common.py, imported from the pinned clone, unchanged: its
environment (VLLM_BATCH_INVARIANT=1 and the rest), its LLM arguments, prompts and greedy sampling. The attestation
side runs in this process on its own CUDA stream: it fills `--fill-gib` with labels and Merkle trees, then saturates
the inbound link with noise windows until serving ends. vLLM's engine may run in a separate process; the two then
share the GPU by time-slicing, and the slowdown measured is that of this arrangement only.

Exit 3: no CUDA; 4: the extension has no CUDA path; 6: tokens differ. [GPU_REQUIRED_UNRUN]: never run.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    rest = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--arena", required=True)
    ap.add_argument("--ext-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fill-gib", type=float, default=8.0)
    ap.add_argument("--k", type=int, default=14)
    a = ap.parse_args(argv[: argv.index("--")] if "--" in argv else argv)
    import torch
    if not torch.cuda.is_available():
        print("REFUSE: no CUDA device"); return 3
    sys.path.insert(0, str(Path(a.ext_dir).resolve()))
    import cvf_arena_ext as X
    if not X.with_cuda():
        print("REFUSE: cvf_arena_ext was built without CUDA"); return 4
    sys.path.insert(0, str(Path(a.arena).resolve()))
    from baselines.inference import common
    bap = argparse.ArgumentParser(); common.add_args(bap); b = bap.parse_args(rest)
    common.apply_env({"VARENA": "0"})
    from vllm import LLM
    from vllm.inputs import TokensPrompt
    llm = LLM(**common.llm_kwargs(b))
    ps = [TokensPrompt(prompt_token_ids=p) for p in common.prompts(b)]
    sp = common.sampling(b)
    llm.generate(ps[:8], sp[:8], use_tqdm=False)                      # warm-up, as the arena's bench does

    def serve():
        t0 = time.time(); outs = llm.generate(ps, sp, use_tqdm=False); dt = time.time() - t0
        return [list(o.outputs[0].token_ids) for o in outs], dt

    base_tok, base_s = serve()
    stop, stats = threading.Event(), {}

    def attest():
        stream = torch.cuda.Stream()
        with torch.cuda.stream(stream):
            n = 1 << a.k
            m = max(1, int(a.fill_gib * (1 << 30) // ((3 * n - 1) * 32)))
            seeds = X.instance_seeds(torch.arange(32, dtype=torch.uint8), m).cuda()
            t0 = time.time(); lab = X.label_instances(seeds, a.k); tree = X.merkle_trees(lab)
            stream.synchronize(); stats["fill_s"], stats["instances"] = time.time() - t0, m
            W = 32 << 20
            pool = X.noise_windows(torch.arange(32, dtype=torch.uint8), 0, 16, W).pin_memory()
            ring = torch.empty((64, W), dtype=torch.uint8, device="cuda")
            links = []
            while not stop.is_set():
                links.append(X.link_saturate(ring, pool, 1.0, 4)["gbps"])
            stats["link_gbps_per_second"] = links
            del lab, tree

    th = threading.Thread(target=attest); th.start()
    att_tok, att_s = serve()
    stop.set(); th.join()
    same = att_tok == base_tok
    res = {"tokens_identical": same, "prompts": len(ps), "serve_s_alone": base_s, "serve_s_with_attestation": att_s,
           "serve_time_ratio": att_s / base_s,      # with / without; not the arena's "overhead" figure, whose
           "attestation": stats, "gpu": torch.cuda.get_device_name(0),   # definition is not read here
           "tag": f"[MEASURED_HW:{torch.cuda.get_device_name(0)}:<commit>] once the logs are committed"}
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "attestation"}, indent=1))
    return 0 if same else 6


if __name__ == "__main__":
    sys.exit(main())
