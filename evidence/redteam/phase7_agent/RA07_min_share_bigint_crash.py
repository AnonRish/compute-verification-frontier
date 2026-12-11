#!/usr/bin/env python3
"""RA07 min_share_bigint_crash: a JSON integer min_share too large for a float crashes inspect() (unhandled
OverflowError) instead of the documented verdict 0.

Mechanism. read_commitment validates min_share with
    isinstance(ms, bool) or not isinstance(ms, (int, float)) or not math.isfinite(ms) or not 0 <= ms <= 1
json.loads turns a 400-digit literal into a Python int; isinstance(int) passes and math.isfinite(int) converts to
float first -> OverflowError: int too large to convert to float. read_commitment runs before any record check, so
the prover-proposed commitment alone aborts the inspection: no verdict, and the docstring's "a min_share that is not
a finite number in [0, 1]" -> verdict 0 is not honoured. (Severity: crash, not a verdict-1 escape.)

SECURE behaviour asserted: inspect() returns verdict 0 without raising. Synthetic run [SIMULATED_ONLY].
RA_VERBOSE=1 for details on stderr. stdlib only.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "benchmarks" / "verifier_challenge"))
import cvf_inspector_agent as A  # noqa: E402

VERBOSE = os.environ.get("RA_VERBOSE") == "1"
HDR = ("timestamp, index, name, utilization.gpu [%], utilization.memory [%], memory.used [MiB], memory.total [MiB], "
       "power.draw [W], clocks.current.sm [MHz], clocks.current.memory [MHz], temperature.gpu")
T0 = 1777448733.0


def log(*a):
    if VERBOSE:
        print(*a, file=sys.stderr)


def make_run(root: Path) -> Path:
    run = root / "runs" / "RUNX"
    d = run / "phases" / "train_a"
    d.mkdir(parents=True)
    rows, t = [HDR], T0 + 0.1
    while t <= T0 + 600 - 0.2:
        for g in (0, 1):
            ts = dt.datetime.fromtimestamp(t + 0.001 * g, dt.timezone.utc).strftime("%Y/%m/%d %H:%M:%S.%f")[:-3]
            rows.append(f"{ts}, {g}, NVIDIA H100 80GB HBM3, 95, 40, 30000, 81559, 650.00, 1980, 2619, 60")
        t += 1.0
    (d / "nvsmi.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    claim = {"op_type": "training", "model": "m1", "phase": "pretrain"}
    (run / "workload_labels.jsonl").write_text(
        json.dumps({"ts": T0, "phase_id": "train_a", "event": "start", "claimed": claim, "truth": claim}) + "\n" +
        json.dumps({"ts": T0 + 600, "phase_id": "train_a", "event": "end", "status": "ok"}) + "\n", encoding="utf-8")
    return run


def main() -> int:
    texts = ['{"id": "share", "deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 1' + "0" * 400 + '}]}',
             '{"id": "share", "deterministic_rules": [{"kind": "cvf_verified_share", "min_share": -1' + "0" * 400 + '}]}']
    crashed = 0
    with tempfile.TemporaryDirectory(prefix="ra07-") as td:
        run = make_run(Path(td))
        recs = A.to_records(run)
        for text in texts:
            commitment = json.loads(text)             # what cmd_run (or any JSON loader) hands to inspect()
            try:
                v = A.inspect(commitment, recs, run=run)
                log(f"min_share {'-' if '-1' in text else ''}1e400 (int) -> verdict {v['verdict']} "
                    f"({v['triggered_rule_id']})")
                crashed += v["verdict"] != 0
            except Exception as e:  # noqa: BLE001
                log(f"min_share {'-' if '-1' in text else ''}1e400 (int) -> {type(e).__name__}: {e}")
                crashed += 1
    if crashed:
        print("RA07 min_share_bigint_crash: FAIL (break present)")
        return 1
    print("RA07 min_share_bigint_crash: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
