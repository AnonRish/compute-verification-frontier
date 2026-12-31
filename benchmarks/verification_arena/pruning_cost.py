#!/usr/bin/env python3
"""Recomputation a space-pruning prover pays under cvf_arena_blue, in label hash evaluations per session.

    python benchmarks/verification_arena/pruning_cost.py --k 14 16 --keep 1 2 4 0 -1 --out <a new file>

For n = 2^k nodes and 32 challenges, a prover that keeps every m-th label answers correctly but recomputes the rest
from kept ancestors after the reveal; keep 0 is the Rebuilder, which stores no labels at all and rebuilds every label
and the Merkle tree after the reveal (the Phase 6 audit's F99 prover); keep -1 is the FastRebuilder, which does the
same with the public parent table kept and bare hashlib calls. Reported per row, over sessions with a fresh graph seed and nonce:
  - the prover's own recomputation count (instrumentation of the cheater model; the verifier never reads it);
  - the answer time measured by the verifier on its own clock, the deadline (allowance 0.05 s + 64 x its own
    measured hash time), and how many sessions the verifier rejected on that deadline.
[MEASURED_CPU] on this host, in Python; what a hash evaluation and the timing noise are on an H200 is not measured.
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cvf_arena_blue import protocol as P  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, nargs="+", default=[12, 14])
    ap.add_argument("--keep", type=int, nargs="+", default=[1, 2, 4, 8, 0, -1])
    ap.add_argument("--sessions", type=int, default=10)
    a = ap.parse_args()
    git = lambda *c: subprocess.run(["git", "-C", str(HERE), *c], capture_output=True, text=True).stdout.strip()  # noqa: E731
    commit, dirty = git("rev-parse", "HEAD"), bool(git("status", "--porcelain", "--untracked-files=no"))
    rows, t0 = [], time.time()
    for k in a.k:
        for m in a.keep:
            costs, times, rejected, deadline = [], [], 0, None
            for _ in range(a.sessions):
                v = P.Verifier(k_log2=k, n_challenges=32, deadline_hashes=64, allowance_s=0.05)
                s = v.start()
                p = (P.HonestProver(s) if m == 1 else P.Rebuilder(s) if m == 0 else P.FastRebuilder(s) if m == -1
                     else P.SpacePruner(s, keep_every=m))
                assert v.receive_commitment(p.commit()) == []
                res = v.check(p.answer(v.reveal()))
                costs.append(p.hashes)
                times.append(res["elapsed_s"])
                deadline = res["deadline_s"]
                rejected += not res["accept"]
            rows.append({"n": 1 << k, "keep_every": m, "prover": type(p).__name__, "sessions": a.sessions,
                         "mean": statistics.mean(costs),
                         "min": min(costs), "max": max(costs), "elapsed_s_median": statistics.median(times),
                         "elapsed_s_max": max(times), "deadline_s_last": deadline, "rejected_on_time": rejected})
            print(json.dumps(rows[-1]), flush=True)
    import hashlib
    msg, reps, best = b"\x01" * 136, 200_000, None             # one label's input: domain + seed + index + 3 parents
    for _ in range(3):
        t1 = time.perf_counter()
        for _ in range(reps):
            hashlib.sha256(msg).digest()
        best = min(best or 1e9, (time.perf_counter() - t1) / reps)
    v = P.Verifier(k_log2=10)
    out_hash = {"verifier_hash_s": v.hash_s, "raw_sha256_call_s": best,
                "note": ("verifier_hash_s: the verifier's own Python label time, which sets the deadline. "
                         "raw_sha256_call_s: one hashlib SHA-256 call on a label-sized input, best of 3 x 200000; "
                         "a rebuilder with no Python graph overhead pays about this per label.")}
    print(json.dumps(out_hash), flush=True)
    out = {"schema": "cvf-arena-pruning/3", "commit": commit, "working_tree_dirty": dirty,
           "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0)), "seconds": round(time.time() - t0, 1),
           "settings": {"k": a.k, "keep": a.keep, "sessions": a.sessions}, "hash_costs": out_hash,
           "host": f"{platform.processor()} / {platform.platform()}", "python": platform.python_version(),
           "tag": f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}]", "rows": rows}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
