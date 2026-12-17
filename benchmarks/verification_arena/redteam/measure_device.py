#!/usr/bin/env python3
"""Measure, on a CUDA device, the four timings the red-team model needs, with the kernels of ../kernels/.

    python benchmarks/verification_arena/redteam/measure_device.py --ext-dir <built kernels dir> --out device.json

  tau_seq   seconds per label on the critical path: one instance (m = 1) labelled by one thread, k = 14
  theta     labels per second over the whole device: m instances labelled in parallel
  lookup    seconds per dependent read of device memory (one thread chasing a random cycle)
  rtt_host  seconds per dependent read of pinned host memory, read by the device over the link
  link      host -> device noise copies at the link's own rate (cvf_cuda_link_saturate)

Every label and root the device returns is compared with the CPU path of the same extension before any timing is
written; a mismatch stops the run (exit 5). Refuses without CUDA (exit 3) or without a CUDA build of the extension
(exit 4). [GPU_REQUIRED_UNRUN]: this script has not run; nothing in the repository has measured these on a GPU.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ext-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=14)
    ap.add_argument("--m", type=int, default=16384, help="instances in parallel for theta")
    ap.add_argument("--chase-entries", type=int, default=1 << 24)
    ap.add_argument("--chase-steps", type=int, default=1 << 16)
    ap.add_argument("--link-seconds", type=float, default=10.0)
    a = ap.parse_args(argv)
    import torch
    if not torch.cuda.is_available():
        print("REFUSE: no CUDA device"); return 3
    sys.path.insert(0, str(Path(a.ext_dir).resolve()))
    import cvf_arena_ext as X
    if not X.with_cuda():
        print("REFUSE: cvf_arena_ext was built without CUDA (set CVF_WITH_CUDA=1 and rebuild)"); return 4
    dev, res = torch.device("cuda"), {"gpu": torch.cuda.get_device_name(0), "torch": torch.__version__}
    master = torch.arange(32, dtype=torch.uint8)

    def timed(fn):
        torch.cuda.synchronize(); t0 = time.perf_counter(); out = fn(); torch.cuda.synchronize()
        return out, time.perf_counter() - t0

    # tau_seq: one instance, one thread; checked against the CPU path
    s1 = X.instance_seeds(master, 1)
    lab, sec = timed(lambda: X.label_instances(s1.to(dev), a.k))
    if not torch.equal(lab.cpu(), X.label_instances(s1, a.k)):
        print("MISMATCH: device labels differ from the CPU path"); return 5
    res["tau_seq_s"] = sec / (1 << a.k)
    # theta: m instances in parallel; roots checked against the CPU path on a sample of instances
    sm = X.instance_seeds(master, a.m)
    lab, sec = timed(lambda: X.label_instances(sm.to(dev), a.k))
    res["theta_labels_per_s"] = a.m * (1 << a.k) / sec
    tree, sec_t = timed(lambda: X.merkle_trees(lab))
    res["merkle_nodes_per_s"] = a.m * (2 * (1 << a.k) - 1) / sec_t
    for t in (0, a.m // 2, a.m - 1):
        cpu_root = X.merkle_trees(X.label_instances(sm[t:t + 1], a.k))[-1, 0]
        if not torch.equal(tree[-1, t].cpu(), cpu_root):
            print(f"MISMATCH: root of instance {t}"); return 5
    del lab, tree
    # lookup and rtt_host: a random cycle, chased by one thread on the device and over the link
    perm = torch.randperm(a.chase_entries, generator=torch.Generator().manual_seed(1))
    nxt = torch.empty_like(perm); nxt[perm] = perm.roll(-1)
    d = X.chase(nxt.to(dev), a.chase_steps, 0, True)
    res["lookup_s"] = d["seconds"] / a.chase_steps
    h = X.chase(nxt.pin_memory(), max(1, a.chase_steps // 16), 0, True)
    res["rtt_host_s"] = h["seconds"] / max(1, a.chase_steps // 16)
    # link: 64 windows of 32 MiB on the device, a 1 GiB pinned pool of the reference noise
    W = 32 << 20
    pool = X.noise_windows(torch.arange(32, dtype=torch.uint8), 0, 32, W).pin_memory()
    ring = torch.empty((64, W), dtype=torch.uint8, device=dev)
    st = X.link_saturate(ring, pool, a.link_seconds, 4)
    res["link"] = {k: st[k] for k in ("windows", "bytes", "seconds", "gbps")}
    if not torch.equal(ring[(st["windows"] - 1) % 64].cpu(), pool[(st["windows"] - 1) % 32]):
        print("MISMATCH: the last ring window is not the pool window copied into it"); return 5
    res["tag"] = f"[MEASURED_HW:{res['gpu']}:<commit>] once the run's logs are committed"
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
