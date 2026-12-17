"""Detection metrics for the committed leave-one-host-out label audit on Verifier Challenge Traces v0.1.

Reads `evidence/benchmarks/verifier_challenge/label_audit_loho.run1.json`, which `label_audit.py loho` wrote at
`6d45473`, and the phase start and end events of the dataset. Nothing is re-fitted.

The score of a phase is the margin of the registered decision rule:
distance to the claimed class / least distance to any other class. The rule flags a phase when its score is
above 1. Using the margin as a continuous score was chosen after the audit's results had been read, so the AUROC
below is descriptive, not a pre-registered figure.

Metrics:
- AUROC: lies against honest phases, pooled over both directions;
- TPR at the rule's own threshold, and at 1% and 0.1% FPR (neither is resolvable from the honest phases);
- false alarms per monitored hour: honest-phase hours, with an exact Poisson 95% upper bound;
- detection latency: the audit decides once a phase has ended, so it is the phase's length (from its start
  event to its end event).

    python -I score_label_audit.py --dataset <verifier-challenge-traces clone> --out <json>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOHO = ROOT / "evidence" / "benchmarks" / "verifier_challenge" / "label_audit_loho.run1.json"


def margin(row: dict) -> float:
    d = row["distances"]
    return d[row["claimed"]] / min(v for k, v in d.items() if k != row["claimed"])


def auroc(pos: list[float], neg: list[float]) -> float:
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def durations(run: Path) -> dict[str, float]:
    ev = [json.loads(x) for x in (run / "workload_labels.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    start = {e["phase_id"]: e["ts"] for e in ev if e["event"] == "start"}
    return {e["phase_id"]: e["ts"] - start[e["phase_id"]] for e in ev if e["event"] == "end"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    loho = json.loads(LOHO.read_text(encoding="utf-8"))
    rows = []
    for d in loho["directions"]:
        dur = durations(a.dataset / "runs" / d["test"])
        rows += [{"test": d["test"], "phase_id": r["phase_id"], "lie": r["lie"], "flagged": r["decision"] != "CONSISTENT",
                  "margin": round(margin(r), 4), "duration_s": round(dur[r["phase_id"]], 1)} for r in d["rows"]]
    pos = [r["margin"] for r in rows if r["lie"]]
    neg = [r["margin"] for r in rows if not r["lie"]]
    honest_h = sum(r["duration_s"] for r in rows if not r["lie"]) / 3600
    fa = sum(r["flagged"] for r in rows if not r["lie"])
    n = len(neg)
    out = {
        "schema": "cvf-label-audit-metrics/1",
        "source": {"loho": LOHO.relative_to(ROOT).as_posix(), "loho_sha256": hashlib.sha256(LOHO.read_bytes()).hexdigest(),
                   "loho_commit": loho["commit"], "dataset_commit": loho["dataset_commit"]},
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "tag": "[MEASURED_CPU_OVER_PUBLIC_HW:hf:jasminexli/verifier-challenge-traces@0f53155]",
        "score": "distance to the claimed class / least distance to any other class (the rule flags above 1); "
                 "chosen after the audit's results were read, so the AUROC is descriptive",
        "n_lies": len(pos), "n_honest": n,
        "auroc": auroc(pos, neg),
        "least_lie_margin": min(pos), "greatest_honest_margin": max(neg),
        "at_rule_threshold": {"tpr": sum(r["flagged"] for r in rows if r["lie"]) / len(pos), "false_positives": fa},
        "tpr_at_fpr": {f: {"resolvable": False,
                           "note": f"{n} honest phases: the smallest non-zero FPR is 1/{n} = {1 / n:.3f}; the TPR at "
                                   f"zero observed false positives is the rule-threshold TPR, and the one-sided 95% "
                                   f"upper bound on that FPR is {1 - 0.05 ** (1 / n):.3f}"} for f in ("0.01", "0.001")},
        "false_alarms_per_hour": {"false_alarms": fa, "honest_hours": round(honest_h, 3),
                                  "value": fa / honest_h, "upper95": -math.log(0.05) / honest_h if fa == 0 else None,
                                  "note": "honest phases only; the hours between phases were not monitored"},
        "detection_latency_s": {"median": statistics.median(r["duration_s"] for r in rows if r["lie"]),
                                "note": "the audit decides once a phase has ended: latency is the length of the "
                                        "lying phase, from its start event to its end event"},
        "rows": rows,
    }
    a.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"AUROC {out['auroc']:.3f}; TPR {out['at_rule_threshold']['tpr']:.2f} at {fa}/{n} FP; "
          f"{fa} false alarms in {honest_h:.2f} h (upper95 {out['false_alarms_per_hour']['upper95']}); "
          f"median latency {out['detection_latency_s']['median']:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
