#!/usr/bin/env python3
"""Recomputation a space-pruning prover pays under cvf_arena_blue, in label hash evaluations per session.

    python benchmarks/verification_arena/pruning_cost.py --out evidence/benchmarks/verification_arena/pruning_cost.json

For n = 2^k nodes and 32 challenges, a prover that keeps every m-th label answers correctly but recomputes the rest
from kept ancestors. Reported: the mean, min and max recomputation over sessions (each with a fresh graph seed and
nonce), and the share of sessions a deadline of 64 hash evaluations rejects. A CPU count, not a GPU time:
[MEASURED_CPU] for the counts; what a hash evaluation costs on an H200 is not measured.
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
            costs, rejected = [], 0
            for _ in range(a.sessions):
                v = P.Verifier(k_log2=k, n_challenges=32, deadline_hashes=64)
                s = v.start()
                p = P.HonestProver(s) if m == 1 else P.SpacePruner(s, keep_every=m)
                assert v.receive_commitment(p.commit()) == []
                res = v.check(p.answer(v.reveal()))
                costs.append(res["recompute_hashes"])
                rejected += not res["accept"]
            rows.append({"n": 1 << k, "keep_every": m, "sessions": a.sessions, "mean": statistics.mean(costs),
                         "min": min(costs), "max": max(costs), "rejected_at_deadline_64": rejected})
            print(json.dumps(rows[-1]), flush=True)
    out = {"schema": "cvf-arena-pruning/1", "commit": commit, "seconds": round(time.time() - t0, 1),
           "host": f"{platform.processor()} / {platform.platform()}", "python": platform.python_version(),
           "tag": f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}]", "rows": rows}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
