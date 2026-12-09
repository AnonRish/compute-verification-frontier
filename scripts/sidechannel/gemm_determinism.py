"""Bit-exactness of cuBLAS GEMMs, run to run and GPU to GPU: output hashes for later comparison.

STATUS: OPEN_UNTESTED_ON_GPU. Run on CPU only (`--device cpu`), which checks the bookkeeping and says nothing about
cuBLAS. Part of scripts/run_sidechannel_cloud.sh (evidence/track4_hw/PREREGISTRATION.md, H-D1 to H-D4).

What it does. For each case (shape x dtype x TF32 setting) the inputs are drawn on the CPU from a fixed seed, so every
GPU and every host multiplies the same bytes (the input hashes are recorded to prove it). Each case runs --runs times
on each selected GPU; the SHA-256 of the output's raw bytes is recorded per run. Once per case and GPU the kernels that
ran are listed with torch.profiler (on Hopper, cuBLAS's own GEMM kernels are named "nvjet..."; arXiv:2606.00279 as
cited in .claude/agents/pilot-physicist.md, not read here). Nothing is judged here: the script prints counts of
identical and distinct hashes and writes them; the preregistration says what decides what.

    python scripts/sidechannel/gemm_determinism.py --out DIR [--gpus all|0,1] [--runs 5] [--device cuda|cpu]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import sys
import time
from pathlib import Path

CASES = [  # (M, N, K)
    (4096, 4096, 4096),
    (8192, 8192, 8192),
    (4097, 3001, 5003),          # odd sizes: other tiles, other kernels
    (1, 8192, 8192),             # a decode-step GEMV
    (128, 28672, 8192),          # an MLP up-projection at batch 128
    (16384, 1024, 1024),
]
SMALL = [(64, 64, 64), (33, 17, 65), (1, 128, 128)]
DTYPES = [("bf16", False), ("fp16", False), ("fp32", False), ("fp32", True)]   # (dtype, allow_tf32)
SEED = 20261209


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def tensor_bytes(t) -> bytes:
    import torch
    c = t.detach().to("cpu").contiguous()
    return c.view(torch.uint8).numpy().tobytes() if c.dtype != torch.uint8 else c.numpy().tobytes()


def kernels(torch, fn, cuda: bool) -> list:
    """Names of the device kernels one call launched (CPU: the operators)."""
    from torch.profiler import ProfilerActivity, profile
    acts = [ProfilerActivity.CPU] + ([ProfilerActivity.CUDA] if cuda else [])
    with profile(activities=acts) as prof:
        fn()
        if cuda:
            torch.cuda.synchronize()
    names = set()
    for e in prof.events():
        dev = str(getattr(e, "device_type", ""))
        if cuda:
            if "CUDA" in dev:
                names.add(e.name)
        elif "mm" in e.name or "matmul" in e.name:
            names.add(e.name)
    return sorted(names)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--gpus", default="all")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    ap.add_argument("--small", action="store_true", help="small shapes (CPU plumbing check)")
    ap.add_argument("--tag", default="", help="a label for this process (e.g. proc1), kept in the file name")
    a = ap.parse_args()
    import torch
    cuda = a.device == "cuda"
    if cuda and not torch.cuda.is_available():
        print("refusing: --device cuda but torch sees no CUDA device (no NVIDIA GPU)", file=sys.stderr)
        return 3
    if cuda:
        ids = list(range(torch.cuda.device_count())) if a.gpus == "all" else [int(x) for x in a.gpus.split(",")]
        devs = [f"cuda:{i}" for i in ids]
    else:
        devs = ["cpu"]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rec = {"status": "OPEN_UNTESTED_ON_GPU code" if cuda else "CPU plumbing run: says nothing about cuBLAS",
           "utc_start": dt.datetime.now(dt.timezone.utc).isoformat(), "host": platform.node(),
           "platform": platform.platform(), "python": platform.python_version(), "torch": torch.__version__,
           "torch_cuda": torch.version.cuda, "cudnn": (torch.backends.cudnn.version() if cuda else None),
           "env": {k: os.environ.get(k) for k in ("CUBLAS_WORKSPACE_CONFIG", "CUDA_VISIBLE_DEVICES",
                                                   "NVIDIA_TF32_OVERRIDE", "CUBLASLT_LOG_LEVEL")},
           "seed": SEED, "runs": a.runs, "tag": a.tag, "devices": [], "cases": []}
    for d in devs:
        info = {"device": d}
        if cuda:
            p = torch.cuda.get_device_properties(d)
            info.update(name=p.name, capability=f"{p.major}.{p.minor}", total_memory=p.total_memory,
                        uuid=str(getattr(p, "uuid", "")), multi_processor_count=p.multi_processor_count)
        rec["devices"].append(info)
    cases = SMALL if (a.small or not cuda) else CASES
    t0 = time.perf_counter()
    for (M, N, K) in cases:
        for dname, tf32 in DTYPES:
            dtype = {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}[dname]
            g = torch.Generator(device="cpu").manual_seed(SEED + M * 7 + N * 13 + K * 17)
            A = torch.randn(M, K, generator=g, dtype=torch.float32).to(dtype)
            B = torch.randn(K, N, generator=g, dtype=torch.float32).to(dtype)
            case = {"M": M, "N": N, "K": K, "dtype": dname, "allow_tf32": tf32,
                    "input_sha256": sha(tensor_bytes(A) + tensor_bytes(B)), "per_device": []}
            for d in devs:
                if cuda:
                    torch.backends.cuda.matmul.allow_tf32 = tf32
                Ad, Bd = A.to(d), B.to(d)
                hashes, err = [], None
                try:
                    for _ in range(a.runs):
                        C = torch.matmul(Ad, Bd)
                        if cuda:
                            torch.cuda.synchronize(d)
                        hashes.append(sha(tensor_bytes(C)))
                    ks = kernels(torch, lambda: torch.matmul(Ad, Bd), cuda)
                except Exception as e:  # noqa: BLE001  (an OOM or a failed kernel is recorded, not hidden)
                    err, ks = f"{type(e).__name__}: {e}", []
                case["per_device"].append({"device": d, "output_sha256": hashes, "distinct": len(set(hashes)),
                                           "kernels": ks, "error": err})
                del Ad, Bd
                if cuda:
                    torch.cuda.empty_cache()
            first = {pd["output_sha256"][0] for pd in case["per_device"] if pd["output_sha256"]}
            case["distinct_across_devices_run0"] = len(first)
            rec["cases"].append(case)
    rec["wall_s"] = round(time.perf_counter() - t0, 3)
    rec["utc_end"] = dt.datetime.now(dt.timezone.utc).isoformat()
    n = len(rec["cases"])
    same_run = sum(all(pd["distinct"] == 1 for pd in c["per_device"]) for c in rec["cases"])
    same_dev = sum(c["distinct_across_devices_run0"] == 1 for c in rec["cases"])
    errs = sum(any(pd["error"] for pd in c["per_device"]) for c in rec["cases"])
    rec["counts"] = {"cases": n, "identical_run_to_run_on_every_device": same_run,
                     "identical_across_devices_run0": same_dev, "devices": len(devs), "cases_with_errors": errs}
    name = f"determinism{('-' + a.tag) if a.tag else ''}.json"
    (out / name).write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print(json.dumps({"file": str(out / name), **rec["counts"]}))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
