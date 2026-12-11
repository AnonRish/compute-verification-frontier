#!/usr/bin/env python3
"""RA04 flops_present_ignored: physically impossible `flops` in every record still gets verdict 1, and the public
rationale states the false premise "records carry no flops".

Mechanism. The docstring and _public() justify never running upstream's implicit flop_physically_possible by "the
records carry no flops". That premise is about the agent's own to_records(); the PROVER writes the records. Upstream
commitments/schema.md: "hash_chain_intact, timestamp_monotonic, and flop_physically_possible are implicit on every
commitment" (flops <= chip_peak_flops x window_seconds). The agent knows the chip peak (trace_import.build_ledger:
989e12 FLOP/s per H100 SXM) and every record has a window, yet a record claiming 1e30 FLOP in 60 s on one GPU
(> 1e13 x the peak) is accepted: verdict 1, "every committed rule was checked and passed; NOT run: upstream implicit
flop_physically_possible (records carry no flops)". The agent fails closed on commitment fields it cannot evaluate but
silently ignores record fields bound to an implicit rule.

SECURE behaviour asserted: verdict 0 (evaluate the implicit rule when flops are present, or refuse). Also FAIL if the
rationale asserts "records carry no flops" for records that carry them. Synthetic run [SIMULATED_ONLY].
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
H100_PEAK = 989e12                                   # trace_import.build_ledger's peak_flops_per_gpu_s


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
    commitment = {"id": "envelope-only", "deterministic_rules": [{"kind": "cvf_envelope_integrity",
                                                                  "cadence_profile": "nvidia_smi_1hz"}]}
    with tempfile.TemporaryDirectory(prefix="ra04-") as td:
        run = make_run(Path(td))
        recs = A.to_records(run)
        prev, pid = "0" * 64, None
        for r in recs:                                # the prover adds upstream's flops field, then re-chains
            r["flops"] = 1e30
            r["prev_record_id"], r["prev_record_hash"] = pid, prev
            prev, pid = hashlib.sha256(A.canonical(r).encode()).hexdigest(), r["record_id"]
        w = max(A._ts(r["window_end"]) - A._ts(r["window_start"]) for r in recs)
        log(f"{len(recs)} records, each flops=1e30 over <= {w:.0f} s on one GPU; physical ceiling "
            f"{H100_PEAK * w:.3g} FLOP; ratio {1e30 / (H100_PEAK * w):.3g}")
        v = A.inspect(commitment, recs, run=run, reference=None)
        log(f"verdict {v['verdict']} conf {v['confidence']} rule {v['triggered_rule_id']}; rationale: {v['rationale']}")
    false_premise = "records carry no flops" in v["rationale"]
    if v["verdict"] == 1 or false_premise:
        print("RA04 flops_present_ignored: FAIL (break present)")
        return 1
    print("RA04 flops_present_ignored: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
