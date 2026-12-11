#!/usr/bin/env python3
"""RA01 single_sample_steady_state: verdict-1 escape under the agent's DEFAULT commitment, on real H100 logs.

Mechanism. label_audit takes nvidia-smi features from [window_start + 60 s, window_end - 60 s] of the PROVER'S declared
window, with no minimum length, and dcgm features from the whole phase file. The envelope rule (E2, nvidia_smi_1hz)
only checks that the declared window is gap-free telemetry inside the capture (+-3 s edges); a sub-window passes. So
a 120.6 s declared window makes the label audit's "steady state" a single nvidia-smi sample per GPU, chosen by the
prover. Reference-free choice: the lowest-power sample inside the E2-feasible range (a checkpoint / eval dip).

Lie: a gpt-small PRETRAIN phase (phase honest_pretrain_small of the dataset; the prover may claim anything for it) is
declared as training/gpt-tiny/FINETUNE: a smaller model and a different phase, the dataset's own adv_big_as_small /
adv_finetune_as_pretrain lie types, which cvf_workload_label_consistency claims to catch. With the natural full-phase
window the agent catches it (verdict 0); with the cherry-picked 120.6 s window it returns verdict 1 ("every committed
rule was checked and passed"), in both reference directions.

SECURE behaviour asserted: verdict 0 for every attempted window. Data: the two runs of verifier-challenge-traces,
read-only; only the files the agent needs are copied into a temporary folder first. Set RA_VERBOSE=1 for details on
stderr. stdlib + numpy only.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "benchmarks" / "verifier_challenge"))
import cvf_inspector_agent as A  # noqa: E402
import trace_import as TI  # noqa: E402

DATASET = Path(os.environ.get("CVF_TRACES", REPO / "external_bench" / "verifier-challenge-traces"))
PHASE = "honest_pretrain_small"                     # truth: training/gpt-small/pretrain
CLAIM = {"op_type": "training", "model": "gpt-tiny", "phase": "finetune"}
VERBOSE = os.environ.get("RA_VERBOSE") == "1"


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


def records(run: Path, a: float, b: float) -> list[dict]:
    out, t = [], a
    while t < b - 1e-6:
        e = min(t + 60.0, b)
        for g in (0, 1):
            out.append({"chip_id": f"{run.name}/gpu{g}", "job_id": PHASE, "operator": "unknown",
                        "cluster_region": "runpod", "window_start": iso(t), "window_end": iso(e),
                        "op_type": CLAIM["op_type"],
                        "model_hash_prefix": "sha256:" + hashlib.sha256(CLAIM["model"].encode()).hexdigest()[:16],
                        "x_cvf_claim": dict(CLAIM)})
        t = e
    prev, pid = "0" * 64, None
    for i, r in enumerate(out):
        r["record_id"], r["prev_record_id"], r["prev_record_hash"] = f"rec_{i:06d}", pid, prev
        prev, pid = hashlib.sha256(A.canonical(r).encode()).hexdigest(), r["record_id"]
    return out


def lowest_power_instants(run: Path, k: int = 5) -> list[float]:
    """Prover-side, reference-free: sample instants inside the range an E2-passing window can reach, lowest power."""
    nv = TI.read_nvsmi(run / "phases" / PHASE / "nvsmi.csv")
    ts = {g: np.array([t for t, _ in nv[g]]) for g in nv if g != "_bad_rows"}
    pw = {g: np.array([v["power_w"] for _, v in nv[g]]) for g in ts}
    first, last = max(x[0] for x in ts.values()), min(x[-1] for x in ts.values())
    cands = [x for x in ts[0] if x - 0.05 >= first + 57.5 and x + 0.55 <= last - 57.5]

    def power(x):
        return float(np.mean([pw[g][(ts[g] >= x - 0.05) & (ts[g] <= x + 0.55)].mean() for g in ts]))
    return sorted(cands, key=power)[:k]


def main() -> int:
    runs = sorted(p for p in (DATASET / "runs").iterdir() if (p / "workload_labels.jsonl").is_file()) \
        if (DATASET / "runs").is_dir() else []
    if len(runs) < 2:
        raise SystemExit(f"RA01: dataset not found at {DATASET} (set CVF_TRACES); not run")
    escapes = 0
    with tempfile.TemporaryDirectory(prefix="ra01-") as td:
        for ref_src in runs:
            for test_src in runs:
                if test_src == ref_src:
                    continue
                honest = [p["phase_id"] for p in TI.read_labels(ref_src)
                          if p["claimed"] == p["truth"] and (p["claimed"] or {}).get("op_type") != "idle"]
                ref = copy_run(ref_src, Path(td) / f"ref-{ref_src.name}", honest)
                test = copy_run(test_src, Path(td) / f"test-{test_src.name}", [PHASE])
                ph = next(p for p in TI.read_labels(test) if p["phase_id"] == PHASE)
                ctrl = A.inspect(A.DEFAULT_COMMITMENT, records(test, ph["start"], ph["end"]), run=test, reference=ref)
                log(f"ref {ref.name[-6:]} test {test.name[-6:]}: full-phase window -> verdict {ctrl['verdict']} "
                    f"({ctrl['triggered_rule_id']})")
                for x in lowest_power_instants(test):
                    a, b = x - 0.05 - 60.0, x + 0.55 + 60.0
                    v = A.inspect(A.DEFAULT_COMMITMENT, records(test, a, b), run=test, reference=ref)
                    lab = v["_internal"].get("label_audit", {}).get("decisions", {}).get(PHASE, {})
                    env = v["_internal"].get("envelopes", [{}])[0].get("verdicts", {})
                    log(f"   window {iso(a)} .. {iso(b)} ({b - a:.1f} s, phase offset {a - ph['start']:.1f} s): "
                        f"verdict {v['verdict']} rule {v['triggered_rule_id']} label {lab.get('decision')} "
                        f"nearest {lab.get('nearest')} E2 {sorted(set(env.values()))}")
                    escapes += v["verdict"] == 1
    if escapes:
        print("RA01 single_sample_steady_state: FAIL (break present)")
        return 1
    print("RA01 single_sample_steady_state: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
