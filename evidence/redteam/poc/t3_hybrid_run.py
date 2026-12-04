"""Target 3, review item 9: build the red-team crate, run its unit tests (incl. the hybrid test), and
compare a hub+spacing hybrid keep-set against spaced and greedy at the same 1/denom budget, on both
graphs at n = 2^16 with the bench's own public seeds. Writes runs/t3-hybrid.jsonl (one JSON line per
strategy) and prints a compact table. Metric: labels recomputed per challenge (clock-independent).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CRATE = HERE / "t3_pebbling"
OUT = HERE.parent / "runs" / "t3-hybrid.jsonl"
LOG2N, COUNT = 16, 100


def main() -> int:
    t = subprocess.run(["cargo", "test", "--release", "-q"], cwd=CRATE, capture_output=True, text=True)
    print(t.stdout[-1500:])
    if t.returncode != 0:
        print(t.stderr[-1500:])
        print("cargo test FAILED")
        return 1
    # `cargo test` builds a separate test artifact; refresh the real release binary too, or the
    # subcommands added since the last `cargo build` are missing (first attempt failed this way).
    b = subprocess.run(["cargo", "build", "--release", "-q"], cwd=CRATE, capture_output=True, text=True)
    if b.returncode != 0:
        print(b.stderr[-1500:])
        print("cargo build FAILED")
        return 1
    exe = CRATE / "target" / "release" / ("t3adv.exe" if os.name == "nt" else "t3adv")
    rows = []
    for g in ("drsample", "drsample+brg"):
        for d in (4, 8, 16):
            r = subprocess.run([str(exe), "hybrid", g, str(LOG2N), str(COUNT), str(d)],
                               capture_output=True, text=True, check=True)
            for ln in r.stdout.splitlines():
                if ln.strip().startswith("{"):
                    rows.append(json.loads(ln))
    OUT.write_text("".join(json.dumps(x) + "\n" for x in rows))
    print(f"{'graph':<14}{'strategy':<14}{'kept':>8}{'kept_frac':>11}{'recomp/chal':>13}{'correct':>9}")
    for x in rows:
        print(f"{x['graph']:<14}{x['strategy']:<14}{x['kept_labels']:>8}{x['kept_fraction']:>11.4f}"
              f"{x['recomputed_mean']:>13.1f}{x['correct']:>6}/{x['count']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
