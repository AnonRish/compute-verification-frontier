#!/usr/bin/env python3
"""RA11 deep_claim_recursion_crash: a record whose x_cvf_claim holds a deeply nested JSON array (depth 1200, which
json.loads accepts) crashes inspect() with RecursionError whenever an envelope rule is committed (DEFAULT commitment
included).

Mechanism. record_format_problems only checks that x_cvf_claim is a dict. check_chain's canonical json.dumps (C
encoder, no indent) and check_claims' str() survive the depth, so the job is evaluable; trace_import.write_envelopes
copies the claim into the envelope's "x-labels" and serialises it with json.dumps(env, indent=1). With indent set,
CPython uses the recursive pure-Python encoder, which exceeds the default recursion limit (measured: depth 990 ok,
1000-2000 RecursionError raised from cvf_inspector_agent.py line 336). No verdict is produced; the label rule's
UNDECIDABLE refusal for the unknown claim is never reached. (Severity: crash.)

SECURE behaviour asserted: inspect() returns verdict 0 without raising. Synthetic run [SIMULATED_ONLY].
RA_VERBOSE=1 for details on stderr. stdlib only.
"""
from __future__ import annotations

import datetime as dt
import hashlib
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
DEPTH = 1200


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
    with tempfile.TemporaryDirectory(prefix="ra11-") as td:
        run = make_run(Path(td))
        recs = A.to_records(run)
        text = "[" * DEPTH + "]" * DEPTH
        prev, pid = "0" * 64, None
        for r in recs:                                  # as a JSONL record log would deliver it: json.loads output
            r["x_cvf_claim"] = {"op_type": "training", "model": json.loads(text), "phase": "pretrain"}
            r["model_hash_prefix"] = "sha256:" + hashlib.sha256(str(r["x_cvf_claim"]["model"]).encode()).hexdigest()[:16]
            r["prev_record_id"], r["prev_record_hash"] = pid, prev
            prev, pid = hashlib.sha256(A.canonical(r).encode()).hexdigest(), r["record_id"]
        assert not A.check_chain(recs) and not A.check_claims(recs)
        # builder edit after the fix (A27): a record_format refusal is the fix itself, so it is logged, not asserted
        # away; the SECURE assertion below (verdict 0, no exception) is unchanged.
        if A.record_format_problems(recs):
            log("refused by record_format")
        try:
            v = A.inspect(A.DEFAULT_COMMITMENT, recs, run=run, reference=None)
            log(f"depth {DEPTH} -> verdict {v['verdict']} ({v['triggered_rule_id']})")
            bad = v["verdict"] != 0
        except RecursionError as e:
            log(f"depth {DEPTH} -> RecursionError: {e}")
            bad = True
    if bad:
        print("RA11 deep_claim_recursion_crash: FAIL (break present)")
        return 1
    print("RA11 deep_claim_recursion_crash: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
