#!/usr/bin/env python3
"""Measure, on a CUDA device, the timings the red-team model needs, with the kernels of ../kernels/.

    python benchmarks/verification_arena/redteam/measure_device.py --ext-dir <built kernels dir> --out device.json

  tau_seq   seconds per label on the critical path: one instance, one thread, parents computed (fastest of --reps)
  theta     labels per second over the whole device: the best over growing numbers of instances
  lookup    seconds for one dependent read of a label in device memory (median)
  step      seconds to hash that label into the next challenge: an honest prover pays it every chained round
  rtt_host  seconds for one dependent read of a label in pinned host memory, by the device over the link (fastest)
  bulk      bytes per second when the whole device reads its own memory
  link      host -> device noise copies at the link's own rate (cvf_cuda_link_saturate)

lookup and step are measured over regions of 128 MiB, 8 GiB and as much as fits: small regions sit in the cache. The
largest region is the one that counts. Timings that favour a cheater are the fastest seen, the honest ones the median.

First every kernel's output is compared with the CPU path of the same extension; a mismatch stops the run (exit 5).
The result is saved after every stage, so a later failure loses nothing; a failed stage is recorded under "errors" (exit
6). Refuses without CUDA (exit 3) or without a CUDA build of the extension (exit 4). --cpu runs the same stages on the
CPU path, small: a test of this script, not a measurement of any device. [GPU_REQUIRED_UNRUN]: nothing in the
repository has measured these on a GPU.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

GIB = 1 << 30


def smi() -> dict:
    """What nvidia-smi says about the first GPU's state. No serial number and no UUID."""
    fields = "driver_version,power.limit,power.draw,clocks.sm,clocks.max.sm,clocks.mem,temperature.gpu,ecc.mode.current"
    try:
        r = subprocess.run(["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader", "--id=0"],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return {}
    return dict(zip(fields.split(","), (x.strip() for x in r.stdout.split(",")))) if r.returncode == 0 else {}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ext-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=14, help="tau_seq: labels per instance, as a power of two")
    ap.add_argument("--reps", type=int, default=7)
    ap.add_argument("--rounds", type=int, default=20000, help="chained rounds per timing")
    ap.add_argument("--max-gib", type=float, default=64.0, help="largest region read")
    ap.add_argument("--link-seconds", type=float, default=10.0)
    ap.add_argument("--cpu", action="store_true", help="test this script on the CPU path")
    a = ap.parse_args(argv)
    import torch
    if not a.cpu and not torch.cuda.is_available():
        print("REFUSE: no CUDA device"); return 3
    sys.path.insert(0, str(Path(a.ext_dir).resolve()))
    import cvf_arena_ext as X
    if not a.cpu and not X.with_cuda():
        print("REFUSE: cvf_arena_ext was built without CUDA (set CVF_WITH_CUDA=1 and rebuild)"); return 4
    dev = torch.device("cpu" if a.cpu else "cuda")
    name = "CPU path, not a device" if a.cpu else torch.cuda.get_device_name(0)
    res = {"schema": "cvf-arena-device/2", "gpu": name, "torch": torch.__version__, "cuda": torch.version.cuda,
           "tag": f"[MEASURED_HW:{name}:<commit>] once the run's logs are committed", "reps": a.reps, "rounds": a.rounds}
    master, nonce, root = (torch.arange(s, s + 32, dtype=torch.uint8) for s in (0, 40, 80))

    def sync() -> None:
        if not a.cpu:
            torch.cuda.synchronize()

    def timed(fn) -> float:
        sync(); t0 = time.perf_counter(); fn(); sync()
        return time.perf_counter() - t0

    def free_bytes() -> int:
        if a.cpu:
            return int(a.max_gib * GIB)
        torch.cuda.empty_cache()
        return torch.cuda.mem_get_info()[0]

    def stage(label: str, fn) -> None:
        try:
            res.update(fn())
        except Exception as e:  # noqa: BLE001 - one failed stage must not lose the others
            res.setdefault("errors", {})[label] = f"{type(e).__name__}: {e}"[:400]
            print(f"stage {label} FAILED: {type(e).__name__}: {str(e)[:200]}")
        Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")

    # 1. every kernel against the CPU path, before any timing
    seeds = X.instance_seeds(master, 257)
    cpu, on = X.label_instances(seeds, 8), X.label_instances(seeds.to(dev), 8)
    words = torch.randint(-(1 << 62), 1 << 62, (100003,), dtype=torch.int64, generator=torch.Generator().manual_seed(1))
    same = {
        "labels": torch.equal(on.cpu(), cpu),
        "Merkle trees": torch.equal(X.merkle_trees(on).cpu(), X.merkle_trees(cpu)),
        "chained answer": all(torch.equal(X.answer_chain(on, nonce, root, 500, 256, 9, h)["nodes"],
                                          X.answer_chain(cpu, nonce, root, 500, 256, 9, h)["nodes"]) for h in (True, False)),
        "bulk read": torch.equal(X.bulk_read(words.to(dev), 1000)["lanes"], X.bulk_read(words, 1000)["lanes"])}
    wrong = [k for k, ok in same.items() if not ok]
    if wrong:
        print("MISMATCH: the device differs from the CPU path in: " + ", ".join(wrong)); return 5

    def tau() -> dict:
        s1 = X.instance_seeds(master, 1).to(dev)
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < (0.05 if a.cpu else 2.0):        # load the kernels, bring the clocks up
            timed(lambda: X.label_instances(s1, a.k))
        t = [timed(lambda: X.label_instances(s1, a.k)) / (1 << a.k) for _ in range(a.reps)]
        return {"tau_seq_s": min(t), "tau_seq_s_all": t, "nvidia_smi_after_tau": {} if a.cpu else smi()}

    def theta() -> dict:
        k, rows = min(a.k, 12), {}
        for m in ((4, 16) if a.cpu else (16384, 65536, 262144)):
            if m * (32 << k) > 0.45 * free_bytes():
                continue
            sm = X.instance_seeds(master, m).to(dev)
            timed(lambda: X.label_instances(sm, k))
            rows[str(m)] = max(m * (1 << k) / timed(lambda: X.label_instances(sm, k)) for _ in range(3))
        return {"theta_labels_per_s": max(rows.values()), "theta_by_instances": rows}

    def region(size: int):
        return torch.empty((size // 32, 1, 32), dtype=torch.uint8, device=dev).random_(0, 256)

    def rounds(buf, hashed: bool, **kw) -> list:
        n = buf.size(0)
        X.answer_chain(buf, nonce, root, 1000, 0, 1, hashed, **kw)
        return [X.answer_chain(buf, nonce, root, a.rounds, 0, (7919 * r + 3) % n, hashed, **kw)["seconds"] / a.rounds
                for r in range(a.reps)]

    def reads() -> dict:
        out, buf, top = {}, None, int(min(a.max_gib * GIB, 0.8 * free_bytes()))
        for size in sorted({1 << min(s, top).bit_length() - 1 for s in (GIB // 8, 8 * GIB, top)}):
            buf = None                                              # give the last region back before the next one
            free_bytes()
            buf = region(size)
            look, full = rounds(buf, False), rounds(buf, True)
            out[str(buf.numel())] = {"lookup_s": statistics.median(look), "round_s": statistics.median(full),
                                     "lookup_s_all": look, "round_s_all": full}
        last = out[max(out, key=int)]
        w = buf.view(-1).view(torch.int64)
        lanes = min(w.numel(), 1 << 20)
        X.bulk_read(w, lanes)
        bulk = [buf.numel() / X.bulk_read(w, lanes)["seconds"] for _ in range(a.reps)]
        return {"lookup_s": last["lookup_s"], "step_s": max(0.0, last["round_s"] - last["lookup_s"]),
                "round_s": last["round_s"], "reads_by_region_bytes": out,
                "bulk_bytes_per_s": statistics.median(bulk), "bulk_bytes_per_s_all": bulk}

    def host_over_link() -> dict:
        buf = torch.empty((1 << 25, 1, 32), dtype=torch.uint8, pin_memory=True).random_(0, 256)
        t = rounds(buf, False, on_device=True)
        return {"rtt_host_s": min(t), "rtt_host_s_all": t}

    def link() -> dict:
        win = 32 << 20                                   # 64 windows on the device, a 1 GiB pinned pool of the reference noise
        pool = X.noise_windows(master, 0, 32, win).pin_memory()
        ring = torch.empty((64, win), dtype=torch.uint8, device=dev)
        st = X.link_saturate(ring, pool, a.link_seconds, 4)
        if not torch.equal(ring[(st["windows"] - 1) % 64].cpu(), pool[(st["windows"] - 1) % 32]):
            raise RuntimeError("the last ring window is not the pool window copied into it")
        return {"link": {k: st[k] for k in ("windows", "bytes", "seconds", "gbps")}}

    stage("tau_seq", tau)
    stage("theta", theta)
    stage("reads", reads)
    if a.cpu:
        res["not_run"] = "rtt_host and link need a CUDA device"
    else:
        stage("rtt_host", host_over_link)
        stage("link", link)
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 6 if "errors" in res else 0


if __name__ == "__main__":
    sys.exit(main())
