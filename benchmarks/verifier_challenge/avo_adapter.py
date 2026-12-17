"""Render this repository's detector results as detector cards for OpenLabAIVerification/workload-detectors.

    python -I avo_adapter.py --upstream <clone of workload-detectors> --results <repo root> --out <dir>

The upstream benchmark (Apache-2.0 code, CC BY 4.0 text) was a scaffold at the pinned commit: templates, adversary
levels A0-A2 and draft metrics, but no trace format, scenario, scoring code or leaderboard yet (its open questions 1-3).
"Compatible" therefore means exactly this: each card fills every field of the pinned `templates/detector.md`, states
its adversary level from `threat-models/adversary-levels.md`, and never gives a detection rate without the false alarm
rate and the honest runs it was measured against (its rule 3). The adapter checks the template's headings and field
names against the pinned copy and stops if they differ, so a change upstream is noticed rather than papered over.

Inputs are the committed result files: evidence/benchmarks/public_h200/*.json and
evidence/redteam/phase2_slope/sweep*.json. Nothing is re-measured here. The upstream repository is read as text and
never imported or run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

UPSTREAM = "OpenLabAIVerification/workload-detectors"
UPSTREAM_COMMIT = "1c1c0b0a104dbf7f3c1271b0ef83b2fc7a0d3334"
TEMPLATE_LINES = ["# <Detector name>", "- Channels:", "- Needs:", "- Status:", "## Method", "## Assumptions",
                  "## Results", "| Scenario | Level | False alarm rate | Detection rate | Smallest detectable fraction | "
                  "Notes |", "## Known evasions"]
LEVELS = ("A0", "A1", "A2")


def check_upstream(up: Path) -> str:
    head = subprocess.run(["git", "-C", str(up), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != UPSTREAM_COMMIT:
        raise SystemExit(f"upstream clone is at {head or '?'}, not the pinned {UPSTREAM_COMMIT}")
    t = (up / "templates" / "detector.md").read_text(encoding="utf-8")
    missing = [x for x in TEMPLATE_LINES if x not in t]
    if missing:
        raise SystemExit(f"upstream detector template changed: {missing}")
    lv = (up / "threat-models" / "adversary-levels.md").read_text(encoding="utf-8")
    if not all(f"## {x}" in lv for x in LEVELS):
        raise SystemExit("upstream adversary levels changed")
    return hashlib.sha256(t.encode()).hexdigest()


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def card(name, channels, needs, status, method, assumptions, rows, evasions) -> str:
    out = [f"# {name}", "", f"- Channels: {channels}", f"- Needs: {needs}", f"- Status: {status}", "", "## Method", "",
           method, "", "## Assumptions", "", assumptions, "", "## Results", "",
           "| Scenario | Level | False alarm rate | Detection rate | Smallest detectable fraction | Notes |",
           "|---|---|---|---|---|---|"]
    for r in rows:
        assert r[1] in LEVELS and r[2], r          # rule 3: no detection rate without its false alarm rate
        out.append("| " + " | ".join(r) + " |")
    out += ["", "## Known evasions", "", evasions, ""]
    return "\n".join(out)


def features_card(res: dict) -> tuple[str, list]:
    n = res["native_rate"]; d = n["deployed"]["0.01"]; tag = res["tag"]
    far = f"{d['false_positives']}/{d['n_neg']} = {pct(d['realised_fpr'])} (threshold set for 1% inside the training folds)"
    rows = [["declared inference or non-AI on one H200 NVL; training fills the 5 s window (17 families held out one at "
             "a time)", "A0", far, f"{pct(d['tpr'])} of {n['n_pos']} training windows",
             "not measured: the hidden work fills the window", f"AUROC {n['auroc']:.4f} {tag}"]]
    for v, e in d["evasion"].items():
        rows.append([f"training reshaped by `{v}` (10 captures x 17 families)", "A0", far,
                     f"{pct(e['detected_naive'])} naive; {pct(e['detected_adversary_aware'])} adversary-aware",
                     "not measured", f"adversary-aware model: {d['adversary_aware_false_positives']}/{d['n_neg']} "
                     f"false alarms at its own threshold; held-out family never seen {tag}"])
    worst = min(d["evasion"].items(), key=lambda kv: kv[1]["detected_naive"])
    text = card("cvf-probe-feature-logreg",
                "power: AC-coupled Rogowski current on the PCIe auxiliary conductors, 9.766 MS/s, as the 30 published "
                "scale-free features of each 5 s window (Gargiulo and Kulp)",
                "a current probe the verifier controls; labelled training traces from matching hardware; no operator "
                "cooperation; no re-execution",
                "scored on published traces (one H200 NVL)",
                "L2 logistic regression on standardised features, scoring training against inference and non-AI. "
                "Folds hold out one model family (all its genuine and adversarial labels) and every 17th non-AI kernel. "
                "The deployed threshold is the 99th percentile of inner out-of-fold negative scores, set inside the "
                "training folds only, then applied once.",
                "Honest sensors (the probe is the verifier's); one GPU model; the hidden work fills the window; the "
                "probe has no DC response, so nothing here is power or energy.",
                rows, f"`{worst[0]}` is the cheapest found: {pct(worst[1]['detected_naive'])} detected naive. Evader "
                "cost is not measured in this corpus.")
    return text, rows


def kimpson_card(res: dict) -> tuple[str, list]:
    r = res["replication"]; tag = res["tag"]; c = r["cross_signal"]
    rows = [["declared inference or non-AI on one H200 NVL; training fills the 5 s window (5 groups held out one at a "
             "time)", "A0", f"1% ({int(round(0.01 * r['tpr_at_fpr_0.01']['n_neg']))} of {r['tpr_at_fpr_0.01']['n_neg']},"
             " ROC point)", pct(r["tpr_at_fpr_0.01"]["tpr"]), "not measured",
             f"AUROC {r['auroc']:.4f}, 95% interval {r['auroc_ci95_group_bootstrap'][0]:.2f}-"
             f"{r['auroc_ci95_group_bootstrap'][1]:.2f}; training vs inference "
             f"{r['auroc_training_vs']['inference']:.3f}, vs non-AI {r['auroc_training_vs']['non-ai']:.3f} {tag}"],
            ["NVML board power under-reported (training declared as a lighter load)", "A2",
             "honest flags " + ", ".join(f"{k} {v}" for k, v in c["honest_false_flags"].items()), f"{c['spoofed_training_flagged']} spoofed training traces",
             "not measured", "the spoof is substituted into measured traces [SIMULATED_ONLY]; the check fails as a "
             "check (see Known evasions)"]]
    text = card("cvf-envelope-logreg",
                "power: AC-coupled Rogowski current on the PCIe auxiliary conductors at 199,808 S/s (Kimpson, Zenodo "
                "23521636), and NVML board power before and after each trace",
                "a current probe the verifier controls; labelled training traces from matching hardware",
                "scored on published traces (one H200 NVL)",
                "Band shares of the Welch spectrum, spectral centroid and entropy, and the shape of the 1 ms RMS envelope, "
                "into an L2 logistic regression. The cross-signal check bounds NVML power from below by a line in the "
                "log RMS current, fitted at 1% on the training folds.",
                "Honest probe; one GPU; AC coupling (no DC, so no energy); slot current unmeasured; probe orientation "
                "never recorded.",
                rows, "Some non-AI kernels score above every training trace, so TPR at 1% FPR is "
                f"{pct(r['tpr_at_fpr_0.01']['tpr'])}. The cross-signal bound is wrong-signed on this corpus: inference "
                "draws half the NVML power of training at the same AC swing, so a large swing does not bound power "
                "from below.")
    return text, rows


def slope_card(main: dict, low: dict) -> tuple[str, list]:
    def flag(d, cond, key="sealed_d+0.00"):
        a = d["summary"][cond]["anchored"][key]
        return a["flagged"], d["summary"][cond]["n"]
    rows = []
    for reg in ("unlocked", "locked"):
        fh, nh = flag(main, f"honest|{reg}")
        for cond, frac, d in (("idle_gated", "0.2", main), ("work_prop", "0.2", main), ("work_prop", "0.04", low)):
            f, n = flag(d, f"{cond}|{reg}")
            smallest = ("<= 0.04 (the lowest fraction tested)" if frac == "0.04" and f == n else
                        "not established at 0.04" if frac == "0.04" else "not measured at this fraction")
            rows.append([f"calibration slope poisoning `{cond}`, hidden work {frac} of capacity (time channel, {reg} "
                         "clocks)", "A1", f"{fh}/{nh} honest trials flagged", f"{f}/{n} trials flagged", smallest,
                         "sealed reference anchor, same SKU (delta 0) [SIMULATED_ONLY]"])
    text = card("cvf-slope-anchor",
                "GPU telemetry: NVML busy time and energy per 1 s window, with the declared work units of each window",
                "a sealed reference calibration of the same SKU at three or more known-FLOP load levels (trust "
                "assumption TA-SLOPE), or the vendor peak rate",
                "implemented; scored in simulation only",
                "Caps the busy seconds each verified work unit may account for at the anchor's slowest reference rate, "
                "per window, and compares busy and energy per unit level by level against the anchor.",
                "The anchor is honest and from the same SKU; a reference unit faster than the trial's by the busy "
                "tolerance raises false alarms (5% in the sweep).",
                rows, "`mimic_overlap` is not flagged at delta <= 0. At 4% hidden work, `work_prop` goes unflagged at "
                "delta -5% (evidence/redteam/phase2_slope/README.md).")
    return text, rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--upstream", required=True); ap.add_argument("--results", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    tsha = check_upstream(Path(a.upstream))
    R, out = Path(a.results), Path(a.out)
    (out / "detectors").mkdir(parents=True, exist_ok=True)
    cards, scores = [], {}
    pub = R / "evidence" / "benchmarks" / "public_h200"
    if (pub / "features_eval.json").exists():
        cards.append(("cvf-probe-feature-logreg", *features_card(json.loads((pub / "features_eval.json").read_text("utf-8")))))
    if (pub / "kimpson_replication.json").exists():
        cards.append(("cvf-envelope-logreg", *kimpson_card(json.loads((pub / "kimpson_replication.json").read_text("utf-8")))))
    sl = R / "evidence" / "redteam" / "phase2_slope"
    cards.append(("cvf-slope-anchor", *slope_card(json.loads((sl / "sweep.json").read_text("utf-8")),
                                                  json.loads((sl / "sweep_frac0.04.json").read_text("utf-8")))))
    for name, text, rows in cards:
        (out / "detectors" / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")
        scores[name] = [dict(zip(("scenario", "level", "false_alarm_rate", "detection_rate",
                                  "smallest_detectable_fraction", "notes"), r)) for r in rows]
    (out / "scores.json").write_text(json.dumps({"upstream": UPSTREAM, "upstream_commit": UPSTREAM_COMMIT,
                                                 "template_sha256": tsha, "detectors": scores}, indent=1) + "\n",
                                     encoding="utf-8", newline="\n")
    print(f"{len(cards)} detector cards for {UPSTREAM}@{UPSTREAM_COMMIT[:7]} in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
