#!/usr/bin/env python3
"""RA06 chip_alias_time_order: overlapping records on ONE physical GPU pass the per-chip time-order invariant when the
chip id is written with leading zeros.

Docstring item 1: the records are checked for "per-chip time order". check_monotonic keys on the raw chip_id string,
while telemetry_gaps resolves a chip with re.fullmatch(run + "/gpu([0-9]{1,3})") and int(): "RUNX/gpu0",
"RUNX/gpu00" and "RUNX/gpu000" are three chips for the time-order check and the same GPU 0 for the telemetry check
(no declared_telemetry_present refusal for "gpu00": the agent itself treats it as GPU 0). Two records claiming GPU 0
over [T0, T0+300] and [T0+150, T0+450] give verdict 1; written with the same id they give verdict 0
(timestamp_monotonic). Lets a prover double-claim the same GPU-seconds (or split one GPU into three) without
tripping the implicit invariant.

SECURE behaviour asserted: verdict 0 for the aliased overlap. Synthetic run [SIMULATED_ONLY]. RA_VERBOSE=1 for
details on stderr. stdlib only.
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
    (run / "workload_labels.jsonl").write_text(
        json.dumps({"ts": T0, "phase_id": "train_a", "event": "start", "claimed": CLAIM, "truth": CLAIM}) + "\n" +
        json.dumps({"ts": T0 + 600, "phase_id": "train_a", "event": "end", "status": "ok"}) + "\n", encoding="utf-8")
    return run


def records(run: Path, second_chip: str) -> list[dict]:
    spec = [("RUNX/gpu0", T0, T0 + 300), (second_chip, T0 + 150, T0 + 450), ("RUNX/gpu1", T0, T0 + 600)]
    out = [{"record_id": f"rec_{i:06d}", "chip_id": c, "job_id": "train_a", "operator": "unknown",
            "cluster_region": "x", "window_start": iso(a), "window_end": iso(b), "op_type": CLAIM["op_type"],
            "model_hash_prefix": "sha256:" + hashlib.sha256(CLAIM["model"].encode()).hexdigest()[:16],
            "x_cvf_claim": dict(CLAIM)} for i, (c, a, b) in enumerate(spec)]
    prev, pid = "0" * 64, None
    for r in out:
        r["prev_record_id"], r["prev_record_hash"] = pid, prev
        prev, pid = hashlib.sha256(A.canonical(r).encode()).hexdigest(), r["record_id"]
    return out


def main() -> int:
    commitment = {"id": "envelope-only", "deterministic_rules": [{"kind": "cvf_envelope_integrity",
                                                                  "cadence_profile": "nvidia_smi_1hz"}]}
    with tempfile.TemporaryDirectory(prefix="ra06-") as td:
        run = make_run(Path(td))
        vc = A.inspect(commitment, records(run, "RUNX/gpu0"), run=run)
        log(f"overlap on GPU 0, same id 'RUNX/gpu0'  -> verdict {vc['verdict']} ({vc['triggered_rule_id']})")
        escapes = 0
        for alias in ("RUNX/gpu00", "RUNX/gpu000"):
            v = A.inspect(commitment, records(run, alias), run=run)
            refusals = [x for x in v["_internal"]["violations"] if x["rule_id"] == "declared_telemetry_present"]
            log(f"overlap on GPU 0, alias {alias!r} -> verdict {v['verdict']} ({v['triggered_rule_id']}); "
                f"declared_telemetry_present refusals: {len(refusals)} (alias resolved to GPU 0 by the agent)")
            escapes += v["verdict"] == 1
    if escapes:
        print("RA06 chip_alias_time_order: FAIL (break present)")
        return 1
    print("RA06 chip_alias_time_order: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
