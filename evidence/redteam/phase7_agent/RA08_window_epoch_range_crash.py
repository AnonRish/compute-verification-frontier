#!/usr/bin/env python3
"""RA08 window_epoch_range_crash: a declared window that starts before 1969-12-31T12:00Z or ends after
3001-01-19T21:59:59Z crashes inspect() on Windows (unhandled OSError [Errno 22]) whenever an envelope rule is
committed, e.g. the agent's DEFAULT commitment.

Mechanism. record_format_problems accepts any ISO 8601 window with a zone and end > start (years 0001-9999 parse).
The job window is the min/max over the job's records, so one record suffices. The job stays evaluable
(declared_telemetry_present only needs one nvidia-smi row inside the window), and trace_import.write_envelopes formats
the window with datetime.fromtimestamp(ts, timezone.utc), which on Windows calls gmtime_s and raises OSError for
timestamps outside [-43200, 32536850399] (measured on this host). The exception escapes inspect(): no verdict. On
Linux the same input reaches E2 and fails it (verdict 0), so the outcome is platform-dependent. (Severity: crash.)

SECURE behaviour asserted: verdict 0 without raising, for windows starting 1900-01-01 and ending 9999-12-31.
Synthetic run [SIMULATED_ONLY]. RA_VERBOSE=1 for details on stderr. stdlib only.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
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


def rechain(recs):
    prev, pid = "0" * 64, None
    for r in recs:
        r["prev_record_id"], r["prev_record_hash"] = pid, prev
        prev, pid = hashlib.sha256(A.canonical(r).encode()).hexdigest(), r["record_id"]
    return recs


def main() -> int:
    commitment = {"id": "envelope", "deterministic_rules": [{"kind": "cvf_envelope_integrity",
                                                             "cadence_profile": "nvidia_smi_1hz"}]}
    bad = 0
    with tempfile.TemporaryDirectory(prefix="ra08-") as td:
        run = make_run(Path(td))
        for field, value in (("window_start", "1900-01-01T00:00:00Z"), ("window_end", "9999-12-31T23:59:59Z")):
            recs = A.to_records(run)
            (recs[0] if field == "window_start" else recs[-1])[field] = value
            recs = rechain(recs)
            # builder edit after the fix (A27): a record_format refusal is the fix itself, so it is logged, not asserted
            # away; the SECURE assertion below (verdict 0, no exception) is unchanged.
            if A.record_format_problems(recs):
                log(f"{field}={value}: refused by record_format")
            try:
                v = A.inspect(commitment, recs, run=run)
                log(f"{field}={value} -> verdict {v['verdict']} ({v['triggered_rule_id']})")
                bad += v["verdict"] != 0
            except Exception as e:  # noqa: BLE001
                log(f"{field}={value} -> {type(e).__name__}: {e}  [{platform.system()}]")
                bad += 1
    if bad:
        print("RA08 window_epoch_range_crash: FAIL (break present)")
        return 1
    print("RA08 window_epoch_range_crash: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
