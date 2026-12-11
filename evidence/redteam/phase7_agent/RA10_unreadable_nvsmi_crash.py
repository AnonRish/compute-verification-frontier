#!/usr/bin/env python3
"""RA10 unreadable_nvsmi_crash: the docstring's "a declared job has no readable nvsmi.csv -> verdict 0
(declared_telemetry_present)" is false when the phase is also listed in workload_labels.jsonl: inspect() raises.

Mechanism. telemetry_gaps wraps TI.read_nvsmi in `except Exception` and records the refusal, but inspect() then
calls TI.build_ledger(run) UNCONDITIONALLY (for the cvf_verified_share triage, even when no such rule is committed),
and build_ledger re-reads every labelled phase's nvsmi.csv with no handler: a 0-byte file raises StopIteration from
next(csv.reader), a non-UTF-8 byte raises UnicodeDecodeError. The refusal is never returned. Under the stated threat
model the run folder is the verifier's, so this is a documented-claim failure rather than a prover-driven crash; if
the telemetry is written on the prover's host (trace_import's ledger itself calls nvidia-smi "the PROVER'S OWN host
telemetry"), it becomes a prover-driven abort.

SECURE behaviour asserted: verdict 0 without raising, for a 0-byte and for a non-UTF-8 nvsmi.csv of a declared job.
Synthetic run [SIMULATED_ONLY]. RA_VERBOSE=1 for details on stderr. stdlib only.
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
CLAIM = {"op_type": "training", "model": "m1", "phase": "pretrain"}


def log(*a):
    if VERBOSE:
        print(*a, file=sys.stderr)


def iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def make_run(root: Path, nvsmi: bytes) -> Path:
    run = root / "runs" / "RUNX"
    d = run / "phases" / "train_a"
    d.mkdir(parents=True)
    (d / "nvsmi.csv").write_bytes(nvsmi)
    (run / "workload_labels.jsonl").write_text(
        json.dumps({"ts": T0, "phase_id": "train_a", "event": "start", "claimed": CLAIM, "truth": CLAIM}) + "\n" +
        json.dumps({"ts": T0 + 600, "phase_id": "train_a", "event": "end", "status": "ok"}) + "\n", encoding="utf-8")
    return run


def records(run: Path) -> list[dict]:
    out = [{"record_id": f"rec_{g:06d}", "chip_id": f"{run.name}/gpu{g}", "job_id": "train_a", "operator": "unknown",
            "cluster_region": "x", "window_start": iso(T0), "window_end": iso(T0 + 600), "op_type": "training",
            "model_hash_prefix": "sha256:" + hashlib.sha256(b"m1").hexdigest()[:16], "x_cvf_claim": dict(CLAIM)}
           for g in (0, 1)]
    prev, pid = "0" * 64, None
    for r in out:
        r["prev_record_id"], r["prev_record_hash"] = pid, prev
        prev, pid = hashlib.sha256(A.canonical(r).encode()).hexdigest(), r["record_id"]
    return out


def main() -> int:
    ts = dt.datetime.fromtimestamp(T0 + 1, dt.timezone.utc).strftime("%Y/%m/%d %H:%M:%S.%f")[:-3]
    variants = {"0-byte nvsmi.csv": b"",
                "non-UTF-8 byte in nvsmi.csv": (HDR + "\n" + f"{ts}, 0, NVIDIA H100\xff, 95, 40, 30000, 81559, 650.00, "
                                                "1980, 2619, 60\n").encode("latin-1")}
    commitment = {"id": "envelope", "deterministic_rules": [{"kind": "cvf_envelope_integrity",
                                                             "cadence_profile": "nvidia_smi_1hz"}]}
    bad = 0
    for name, data in variants.items():
        with tempfile.TemporaryDirectory(prefix="ra10-") as td:
            run = make_run(Path(td), data)
            try:
                v = A.inspect(commitment, records(run), run=run)
                log(f"{name} -> verdict {v['verdict']} ({v['triggered_rule_id']})")
                bad += v["verdict"] != 0
            except Exception as e:  # noqa: BLE001
                log(f"{name} -> {type(e).__name__}: {str(e)[:120]}")
                bad += 1
    if bad:
        print("RA10 unreadable_nvsmi_crash: FAIL (break present)")
        return 1
    print("RA10 unreadable_nvsmi_crash: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
