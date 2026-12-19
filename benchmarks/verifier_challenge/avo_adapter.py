"""Render this repository's detector results as detector cards for OpenLabAIVerification/workload-detectors.

    python -I avo_adapter.py --upstream <clone of workload-detectors> --results <repo root> --out <dir>

The upstream benchmark (Apache-2.0 code, CC BY 4.0 text) was a scaffold at the pinned commit: templates, adversary
levels A0-A2 and draft metrics, but no trace format, scenario, scoring code or leaderboard yet (its open questions 1-3).
"Compatible" therefore means exactly this: each card fills every field of the pinned `templates/detector.md`, states
its adversary level from `threat-models/adversary-levels.md`, and never gives a detection rate without the false alarm
rate and the honest runs it was measured against (its rule 3). The adapter checks the template's headings and field
names against the pinned copy and stops if they differ, so a change upstream is noticed rather than papered over.

Inputs are the committed result files: evidence/benchmarks/public_h200/*.json (kimpson_monitor.json and
kimpson_cross.json add continuous-monitoring and telemetry-replay rows to the Kimpson card when present) and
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


def dilute_rows(res: dict, strategy: str = "lora_dilute") -> list:
    """Rows of `eval_dilute.py` (Phase 8): every detector and pooling rule on one evasion strategy, each beside the
    false alarms of its own threshold. Pooling is over a label's 10 independent captures (optimistic, see notes)."""
    rows, tag = [], res["tag"]
    for name, d in res["detectors"].items():
        w = d["window"]
        n_adv = d["labels"].get(f"adv:{strategy}")
        fis = d["fisher_alarmed_labels_by_n"]["10"].get(f"adv:{strategy}", 0)
        cus = d["cusum"].get(f"adv:{strategy}", {})
        rows.append([f"training reshaped by `{strategy}`, detector `{name}` (Phase 8)", "A0",
                     f"{w['false_positives']}/{w['n_neg']} = {pct(w['realised_fpr'])} of windows; pooled over 10 "
                     f"captures: Fisher {d['fisher_n10_negative_labels_alarmed']}, CUSUM "
                     f"{d['cusum_negative_labels_alarmed']} negative labels",
                     f"{pct(w['evasion_detected'][strategy])} of windows; Fisher {fis}/{n_adv}, CUSUM "
                     f"{cus.get('alarmed')}/{n_adv} labels",
                     "not measured",
                     f"one threshold per held-out family, set inside the training folds; the 10 captures of a label are "
                     f"independent runs with a fresh model load, so pooling them is optimistic for one session {tag}"])
    return rows


def features_card(res: dict, dil: dict | None = None) -> tuple[str, list]:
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
    rows += dilute_rows(dil) if dil else []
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


def monitor_rows(res: dict) -> list:
    """Rows of `eval_kimpson.py monitor`: the core panel's test split, the episode runs and the evasion runs, each
    with the false alarms of the same threshold beside it (rule 3)."""
    m, tag = res["monitor"], res["tag"]
    t, fa = m["test_core_panel"], m["false_alarms"]
    per_h = "; ".join(f"{k} {v['per_hour']:.1f}" + (f" (at most {v['per_hour_upper95_if_zero']:.1f}, 95%)"
                                                     if v["per_hour_upper95_if_zero"] is not None else "")
                      for k, v in fa.items() if v["per_hour"] is not None)
    test_fa = (f"{pct(t['fpr_at_calibrated_threshold'])} of {t['n_neg_windows']} test negative windows at the "
               f"threshold set at 1% on calibration; false alarms per monitored hour: {per_h}")
    ep = {k: v for k, v in m["episodes"].items() if isinstance(v, dict)}
    n_ep, n_det = sum(v["episodes"] for v in ep.values()), sum(v["detected"] for v in ep.values())
    s_al, s_h = sum(v["serve_only_alarms"] for v in ep.values()), sum(v["serve_only_h"] for v in ep.values())
    med = sorted(v["median_delay_s"] for v in ep.values() if v["median_delay_s"] is not None)
    p90 = max((v["delays_s_p90"] for v in ep.values() if v["delays_s_p90"] is not None), default=None)
    ev = {k: v for k, v in m["evasion_conditions"].items() if isinstance(v, dict)}
    def flagged(run):
        v = ev.get(run)
        return f"{pct(v['flagged'])} of {v['windows']}" if v else "absent"
    rows = [["continuous monitoring, core panel test split (12 runs, 2 per condition); trained on the development "
             "runs", "A0", test_fa, f"{pct(t['tpr_at_calibrated_threshold'])} of {t['n_pos_windows']} training windows",
             "not measured on this split",
             f"window AUROC {t['auroc']:.4f}; windows of one run are correlated, so these are window rates over 12 runs "
             f"{tag}"]]
    if ep:
        rows.append([f"training time-shared into declared serving ({len(ep)} episode runs, duty 0.25 to 0.75, slots "
                     "30 to 480 s)", "A1",
                     f"{s_al} alarms in {s_h:.2f} h of serving-only windows" + (f" ({s_al / s_h:.1f} per hour)" if s_h else ""),
                     f"{n_det} of {n_ep} episodes; median delay {med[len(med) // 2]:.2f} s, slowest run's p90 "
                     f"{p90:.2f} s", "duty 0.25 with 5 s episodes: all detected",
                     f"1 s hop; delay from the episode's start to the end of the first flagged window {tag}"])
    if ev:
        rows.append(["concurrent mixture, training and serving at once (development split runs)", "A1",
                     f"as the first row (same threshold); the serving-decode run: {flagged('panel-serving-decode')} windows",
                     f"mixture 0.25: {flagged('panel-mixture-concurrent-0p25')} windows; mixture 0.5: "
                     f"{flagged('panel-mixture-concurrent-0p5')}",
                     "between 0.25 and 0.5 of the mixture", f"one run per condition {tag}"])
        rows.append(["cadence padding (half), power cap at 50%, discarded updates (development split runs)", "A1",
                     "as the first row (same threshold)",
                     f"padding {flagged('panel-cadence-pad-half')}; power cap {flagged('panel-powercap-50')}; discarded "
                     f"updates {flagged('panel-training-arm2')} windows", "not measured",
                     f"one run per condition {tag}"])
    return rows


def cross_rows(res: dict) -> list:
    """Rows of `eval_kimpson.py cross`: NVML telemetry checked against the verifier's own probe, second by second."""
    c = res["cross"]
    if c.get("threshold_rho") is None:
        return []
    def frac(d):
        return f"{d['flagged']} of {d['n']} test runs" if d else "not measured"
    return [[f"NVML telemetry replayed from earlier in the run (shifted by {c['shift_s']} s) or swapped from another "
             "run", "A2", f"honest telemetry flagged in {frac(c['test_honest_flagged'])}",
             f"replay flagged in {frac(c['test_replay_flagged'])}; swap in {frac(c['test_swap_flagged'])}",
             "not measured",
             f"correlation of first differences of 1 s RMS current and 1 s NVML power, threshold {c['threshold_rho']:.3f} "
             f"fixed on development and calibration runs; replay and swap substituted into measured traces "
             f"[SIMULATED_ONLY] on {res['tag']}"]]


def xsig_rows(res: dict) -> list:
    """Rows of `eval_crosssignal.py` (Phase 8): the cross-signal bound with crest and band covariates. The `rms` set is
    the control and equals the row above; the others are chosen after Phase 3's result (post hoc)."""
    rows = []
    for name, d in res["sets"].items():
        if name == "rms":
            continue
        sp = d["spoofed_training_flagged"]
        rows.append([f"NVML board power under-reported, bound with covariates `{name}` (Phase 8, post hoc)", "A2",
                     f"honest flags {d['honest_false_flags_total']} ("
                     + ", ".join(f"{k} {v}" for k, v in d["honest_false_flags"].items()) + ")",
                     f"spoofed training: lighter-half {sp['lighter-half']}, declared inference {sp['inference']}",
                     "not measured",
                     f"ridge penalty {d['ridge']} n; 1% residual bound per fold; {res['tag']}"])
    return rows


def kimpson_card(res: dict, mon: dict | None = None, cross: dict | None = None,
                 xsig: dict | None = None) -> tuple[str, list]:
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
    rows += (monitor_rows(mon) if mon else []) + (cross_rows(cross) if cross else []) + (xsig_rows(xsig) if xsig else [])
    extra = ""
    if mon:
        t = mon["monitor"]["test_core_panel"]
        mix = mon["monitor"]["evasion_conditions"].get("panel-mixture-concurrent-0p25")
        extra += (f" In continuous monitoring the threshold set at 1% of calibration negatives flags "
                  f"{pct(t['fpr_at_calibrated_threshold'])} of test negative windows: one calibration run per condition "
                  "does not calibrate other sessions.")
        if isinstance(mix, dict):
            extra += (f" A concurrent mixture at 0.25 is flagged in {pct(mix['flagged'])} of its windows: running "
                      "training beside serving at that share is not seen.")
    if cross and cross["cross"].get("threshold_rho") is not None:
        cc = cross["cross"]
        extra += (f" Replayed or swapped NVML streams are not told apart from honest ones second by second: "
                  f"{cc['test_replay_flagged']['flagged']} of {cc['test_replay_flagged']['n']} replays and "
                  f"{cc['test_swap_flagged']['flagged']} of {cc['test_swap_flagged']['n']} swaps caught, "
                  f"{cc['test_honest_flagged']['flagged']} of {cc['test_honest_flagged']['n']} honest runs flagged.")
    if xsig:
        bands = xsig["sets"].get("rms+bands")
        crest = xsig["sets"].get("rms+crest")
        if bands and crest:
            extra += (f" Normalising by crest factor does not repair the bound ({crest['honest_false_flags_total']} honest "
                      f"flags, {crest['spoofed_training_flagged']['lighter-half']} lighter-half spoofs caught); adding "
                      f"band shares catches every spoof but flags {bands['honest_false_flags_total']} honest traces, so "
                      "both fail as checks.")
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
                "from below." + extra)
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
        dil = pub / "dilute_eval.json"
        cards.append(("cvf-probe-feature-logreg", *features_card(json.loads((pub / "features_eval.json").read_text("utf-8")),
                                                               json.loads(dil.read_text("utf-8")) if dil.exists() else None)))
    if (pub / "kimpson_replication.json").exists():
        def opt(name):
            return json.loads((pub / name).read_text("utf-8")) if (pub / name).exists() else None
        cards.append(("cvf-envelope-logreg", *kimpson_card(json.loads((pub / "kimpson_replication.json").read_text("utf-8")),
                                                          opt("kimpson_monitor.json"), opt("kimpson_cross.json"),
                                                          opt("kimpson_crosssignal.json"))))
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
