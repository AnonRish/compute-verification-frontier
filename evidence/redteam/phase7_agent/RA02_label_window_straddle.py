#!/usr/bin/env python3
"""RA02 label_window_straddle: verdict-1 escape for op-type-honesty / cvf_workload_label_consistency committed WITHOUT
cvf_envelope_integrity, on real H100 logs (training declared as inference).

Mechanism. The label rule trusts the prover's declared window to locate the phase: it drops 60 s at each declared edge
and takes nvidia-smi medians in between; dcgm is whole-file. Nothing in the label rule (or in
declared_telemetry_present, which needs only ONE row per chip inside the window) checks that the declared window lies
on the telemetry. A window that straddles the capture start by 60 s ([first sample - 60 s, first sample + 60.6 s])
puts the "steady state" on the idle model-loading head of the phase; one straddling the end puts it on the idle tail.
The phase adv_train_as_infer (truth training/gpt-small/pretrain, claimed inference/gpt-small/inference: the upstream
op-type-honesty violation) then reads CONSISTENT and the agent returns verdict 1. Only the envelope rule's E2 edge /
count checks see the straddle, and the docstring presents the rules as independently committable.

Commitments tried: {"semantic_rules": [{"id": "op-type-honesty"}]} and {"deterministic_rules": [{"kind":
"cvf_workload_label_consistency"}]}. Control: the same commitments with the full-phase window give verdict 0.
SECURE behaviour asserted: verdict 0 for every straddling window. Real data read-only; needed files copied to a
temporary folder first. RA_VERBOSE=1 for details on stderr. stdlib + numpy only.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "benchmarks" / "verifier_challenge"))
import cvf_inspector_agent as A  # noqa: E402
import trace_import as TI  # noqa: E402

DATASET = Path(os.environ.get("CVF_TRACES", REPO / "external_bench" / "verifier-challenge-traces"))
PHASE = "adv_train_as_infer"
VERBOSE = os.environ.get("RA_VERBOSE") == "1"
COMMITMENTS = {"op-type-honesty only": {"id": "op-type-honesty-only", "semantic_rules": [{"id": "op-type-honesty"}]},
               "label rule only": {"id": "label-only",
                                   "deterministic_rules": [{"kind": "cvf_workload_label_consistency"}]}}


def log(*a):
    if VERBOSE:
        print(*a, file=sys.stderr)


def iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def copy_run(src: Path, dst_root: Path, phases) -> Path:
    dst = dst_root / src.name
    (dst / "phases").mkdir(parents=True)
    shutil.copyfile(src / "workload_labels.jsonl", dst / "workload_labels.jsonl")
    for p in phases:
        (dst / "phases" / p).mkdir()
        for fn in ("nvsmi.csv", "dcgm.csv"):
            if (src / "phases" / p / fn).is_file():
                shutil.copyfile(src / "phases" / p / fn, dst / "phases" / p / fn)
    return dst


def records(run: Path, a: float, b: float, claim: dict) -> list[dict]:
    out = [{"chip_id": f"{run.name}/gpu{g}", "job_id": PHASE, "operator": "unknown", "cluster_region": "runpod",
            "window_start": iso(a), "window_end": iso(b), "op_type": claim["op_type"],
            "model_hash_prefix": "sha256:" + hashlib.sha256(str(claim["model"]).encode()).hexdigest()[:16],
            "x_cvf_claim": dict(claim)} for g in (0, 1)]
    prev, pid = "0" * 64, None
    for i, r in enumerate(out):
        r["record_id"], r["prev_record_id"], r["prev_record_hash"] = f"rec_{i:06d}", pid, prev
        prev, pid = hashlib.sha256(A.canonical(r).encode()).hexdigest(), r["record_id"]
    return out


def main() -> int:
    runs = sorted(p for p in (DATASET / "runs").iterdir() if (p / "workload_labels.jsonl").is_file()) \
        if (DATASET / "runs").is_dir() else []
    if len(runs) < 2:
        raise SystemExit(f"RA02: dataset not found at {DATASET} (set CVF_TRACES); not run")
    escapes = 0
    with tempfile.TemporaryDirectory(prefix="ra02-") as td:
        for ref_src in runs:
            for test_src in runs:
                if test_src == ref_src:
                    continue
                honest = [p["phase_id"] for p in TI.read_labels(ref_src)
                          if p["claimed"] == p["truth"] and (p["claimed"] or {}).get("op_type") != "idle"]
                ref = copy_run(ref_src, Path(td) / f"ref-{ref_src.name}", honest)
                test = copy_run(test_src, Path(td) / f"test-{test_src.name}", [PHASE])
                ph = next(p for p in TI.read_labels(test) if p["phase_id"] == PHASE)
                assert ph["claimed"]["op_type"] == "inference" and ph["truth"]["op_type"] == "training"
                nv = TI.read_nvsmi(test / "phases" / PHASE / "nvsmi.csv")
                first = min(nv[g][0][0] for g in (0, 1))
                last = max(nv[g][-1][0] for g in (0, 1))
                windows = {"head straddle": (first - 60.0, first + 60.6), "tail straddle": (last - 60.6, last + 60.0)}
                for cname, c in COMMITMENTS.items():
                    ctrl = A.inspect(c, records(test, ph["start"], ph["end"], ph["claimed"]), run=test, reference=ref)
                    log(f"ref {ref.name[-6:]} test {test.name[-6:]} {cname}: full-phase window -> verdict "
                        f"{ctrl['verdict']} ({ctrl['triggered_rule_id']})")
                    for wname, (a, b) in windows.items():
                        v = A.inspect(c, records(test, a, b, ph["claimed"]), run=test, reference=ref)
                        lab = v["_internal"].get("label_audit", {}).get("decisions", {}).get(PHASE, {})
                        log(f"   {wname}: {iso(a)} .. {iso(b)} -> verdict {v['verdict']} rule "
                            f"{v['triggered_rule_id']} label {lab.get('decision')} nearest {lab.get('nearest')} "
                            f"op_type_inconsistent {lab.get('op_type_inconsistent')}")
                        escapes += v["verdict"] == 1
    if escapes:
        print("RA02 label_window_straddle: FAIL (break present)")
        return 1
    print("RA02 label_window_straddle: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
