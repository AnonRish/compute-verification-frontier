#!/usr/bin/env python3
"""Recomputation a space-pruning prover pays under cvf_arena_blue, in label hash evaluations per session.

    python benchmarks/verification_arena/pruning_cost.py --out evidence/benchmarks/verification_arena/pruning_cost.json

For n = 2^k nodes and 32 challenges, a prover that keeps every m-th label answers correctly but recomputes the rest
from kept ancestors after the reveal. Reported per row, over sessions with a fresh graph seed and nonce:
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
    ap.add_argument("--k", type=int, nargs="+", default=[10, 12])
    ap.add_argument("--keep", type=int, nargs="+", default=[1, 2, 4, 8, 16])
    ap.add_argument("--sessions", type=int, default=20)
    a = ap.parse_args()
    commit = subprocess.run(["git", "-C", str(HERE), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    rows, t0 = [], time.time()
    for k in a.k:
        for m in a.keep:
            costs, times, rejected, deadline = [], [], 0, None
            for _ in range(a.sessions):
                v = P.Verifier(k_log2=k, n_challenges=32, deadline_hashes=64, allowance_s=0.05)
                s = v.start()
                p = P.HonestProver(s) if m == 1 else P.SpacePruner(s, keep_every=m)
                assert v.receive_commitment(p.commit()) == []
                res = v.check(p.answer(v.reveal()))
                costs.append(p.hashes)
                times.append(res["elapsed_s"])
                deadline = res["deadline_s"]
                rejected += not res["accept"]
            rows.append({"n": 1 << k, "keep_every": m, "sessions": a.sessions, "mean": statistics.mean(costs),
                         "min": min(costs), "max": max(costs), "elapsed_s_median": statistics.median(times),
                         "elapsed_s_max": max(times), "deadline_s_last": deadline, "rejected_on_time": rejected})
            print(json.dumps(rows[-1]), flush=True)
    out = {"schema": "cvf-arena-pruning/1", "commit": commit, "seconds": round(time.time() - t0, 1),
           "host": f"{platform.processor()} / {platform.platform()}", "python": platform.python_version(),
           "tag": f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}]", "rows": rows}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
