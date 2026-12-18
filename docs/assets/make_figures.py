#!/usr/bin/env python3
"""Draw the README figures from the repository's result files: each figure reads its numbers from the files it names
in its own footer, and nothing is typed in here. Standard library only.

    python docs/assets/make_figures.py            # writes docs/assets/<name>-light.svg and <name>-dark.svg

Figures:
  bf16_error_bounds    the Lean-proved worst error of each bf16 table, as a fraction of its bound (the theorem
                       statements in packages/zk-research/real), checked against the 80-digit references
  h200_detection       detection over published H200 traces: AUROC against sample rate, detection per evasion at
                       the deployed threshold (Gargiulo and Kulp), and the Kimpson continuous monitor per condition
  calibration_poisoning  R03 (an always-on load poisons the busy floor) before and after its fix, and R08 (slope
                       poisoning) under the slope anchor; simulation
  pebbling_ea          DRSample+BRG time-space trade-off (exact over 4 seeds) and the exhaustive-attestation slowdown
                       bound (a model anchored at one upstream number)
  covert_overt_matrix  the SAIN Plan steps, the mechanisms each must carry, split into covert and overt (from
                       cvf_contracts.sain), and the evidence for each step (COVERAGE_SCORECARD.json)
Colours: the three validated default categorical slots of the house data-viz palette, stepped per mode; text stays
in the ink tokens. Light and dark versions are separate files for GitHub's <picture> element.
"""
from __future__ import annotations

import json
import math
import re
import sys
import textwrap
from fractions import Fraction
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "packages" / "contracts"))
from cvf_contracts import sain as SAIN

MODES = {
    "light": {"surface": "#ffffff", "ink": "#191919", "ink2": "#666666", "grid": "#e7e7e7", "axis": "#c2c2c2",
              "s1": "#257de0", "s2": "#f47230", "s3": "#00b894", "muted": "#b4b4b4",
              "good": "#0aac23", "critical": "#dc3c3d", "tint1": "#e8f1fc", "tint2": "#fdeee6", "border": "#e2e2e2"},
    "dark": {"surface": "#191919", "ink": "#efefef", "ink2": "#9c9c9c", "grid": "#303030", "axis": "#474747",
             "s1": "#338ced", "s2": "#e76624", "s3": "#00a888", "muted": "#5c5c5c",
             "good": "#0aac23", "critical": "#dc3c3d", "tint1": "#16263a", "tint2": "#33201a", "border": "#333333"},
}
FONT = 'system-ui, -apple-system, &quot;Segoe UI&quot;, sans-serif'


def load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


class Svg:
    def __init__(self, w: int, h: int, mode: str, title: str, subtitle: str):
        self.w, self.h, self.c = w, h, MODES[mode]
        self.parts: list[str] = []
        self.text(24, 32, title, size=16, weight=600)
        self.text(24, 52, subtitle, size=12, fill="ink2")

    def rect(self, x, y, w, h, fill, rx=0, stroke=None, title=None):
        s = f' stroke="{stroke}"' if stroke else ""
        t = f"<title>{escape(title)}</title>" if title else ""
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0):.1f}" height="{max(h, 0):.1f}" '
                          f'rx="{rx}" fill="{fill}"{s}>{t}</rect>')

    def line(self, x1, y1, x2, y2, stroke, width=1.0):
        self.parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" '
                          f'stroke-width="{width}"/>')

    def path(self, pts, stroke, width=2.0):
        d = " ".join(("M" if i == 0 else "L") + f"{x:.1f},{y:.1f}" for i, (x, y) in enumerate(pts))
        self.parts.append(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{width}" '
                          f'stroke-linejoin="round" stroke-linecap="round"/>')

    def dot(self, x, y, fill, r=4.5, title=None):
        t = f"<title>{escape(title)}</title>" if title else ""
        self.parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{self.c["surface"]}" '
                          f'stroke-width="2">{t}</circle>')

    def text(self, x, y, s, size=12, fill="ink", anchor="start", weight=400):
        col = self.c.get(fill, fill)
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{col}" text-anchor="{anchor}" '
                          f'font-weight="{weight}">{escape(s)}</text>')

    def footer(self, top: float, paragraphs: list[str]):
        """Source lines under the content, wrapped to the width; the figure ends below them."""
        y = top
        for para in paragraphs:
            for ln in wrap(para, self.w - 48, 11):
                y += 15
                self.text(24, y, ln, size=11, fill="ink2")
        self.h = int(y + 18)

    def render(self) -> str:
        bg = (f'<rect x="0.5" y="0.5" width="{self.w - 1}" height="{self.h - 1}" rx="8" fill="{self.c["surface"]}" '
              f'stroke="{self.c["border"]}"/>')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}" font-family="{FONT}" role="img">\n' + bg + "\n"
                + "\n".join(self.parts) + "\n</svg>\n")


def wrap(text: str, px: float, size: float) -> list[str]:
    """Lines of text that fit px at this font size (an average glyph is about 0.55 em)."""
    return textwrap.wrap(text, max(10, int(px / (0.55 * size))), break_on_hyphens=False) or [""]


def lin(v, a, b, x0, x1):
    return x0 + (v - a) / (b - a) * (x1 - x0)


def logs(v, a, b, x0, x1):
    return lin(math.log10(v), math.log10(a), math.log10(b), x0, x1)


def bar(s: Svg, x0, y, w, h, fill, title=None):
    """A horizontal bar anchored at x0, with a 4px rounded data end (a square end at the baseline)."""
    if w <= 0:
        return
    r = min(4.0, h / 2, w)
    s.parts.append(f'<path d="M{x0:.1f},{y:.1f} h{w - r:.1f} a{r},{r} 0 0 1 {r},{r} v{h - 2 * r:.1f} '
                   f'a{r},{r} 0 0 1 {-r},{r} h{-(w - r):.1f} z" fill="{fill}">'
                   + (f"<title>{escape(title)}</title>" if title else "") + "</path>")


def legend(s: Svg, x, y, items):
    for label, col in items:
        s.rect(x, y - 9, 10, 10, s.c[col], rx=2)
        s.text(x + 15, y, label, size=12, fill="ink2")
        x += 22 + 6.6 * len(label)


# ------------------------------------------------------------------------------------------------ bf16 bounds
LEAN = ROOT / "packages/zk-research/real/lean/ZkReal"
TABLES = [  # name, file, tight theorem, attained theorem, numeric reference (file, key path)
    ("SiLU", "Theorem.lean", "siluTable_tight", "siluTable_attained",
     ("evidence/track4_bf16/silu_reference.json", ("max_ratio",))),
    ("exp", "ExpSigTheorem.lean", "expTable_tight", "expTable_attained",
     ("evidence/phase4_expsig/runs/run2-620aa79/expsig_reference.json", ("tables", "exp", "max_error_over_bound"))),
    ("sigmoid", "ExpSigTheorem.lean", "sigTable_tight", "sigTable_attained",
     ("evidence/phase4_expsig/runs/run2-620aa79/expsig_reference.json",
      ("tables", "sigmoid", "max_error_over_bound"))),
    ("cos", "TrigTheorem.lean", "cosTable_tight", "cosTable_attained",
     ("evidence/phase4_trig/runs/run1-7065e1e/trig_reference.json", ("cos", "worst_ratio"))),
    ("sin", "TrigTheorem.lean", "sinTable_tight", "sinTable_attained",
     ("evidence/phase4_trig/runs/run1-7065e1e/trig_reference.json", ("sin", "worst_ratio"))),
]


def lean_constant(file: str, theorem: str) -> Fraction:
    """The n / 1000000 factor in a theorem's statement (the first such fraction after its name)."""
    text = (LEAN / file).read_text(encoding="utf-8")
    i = text.index(f"theorem {theorem} ")
    m = re.search(r"(\d+) / 1000000 \*", text[i:i + 600])
    if not m:
        raise SystemExit(f"{theorem}: no n / 1000000 factor in its statement")
    return Fraction(int(m.group(1)), 1000000)


def bf16_rows() -> list[dict]:
    rows = []
    for name, f, tight, attained, (ref, keys) in TABLES:
        hi, lo = lean_constant(f, tight), lean_constant(f, attained)
        d = load(ref)
        for k in keys:
            d = d[k]
        num = Fraction(str(d))
        if not lo <= num <= hi:
            raise SystemExit(f"{name}: numeric worst ratio {num} outside the proved [{lo}, {hi}]")
        rows.append({"name": name, "lo": lo, "hi": hi, "numeric": float(num)})
    return rows


def fig_bf16(mode: str) -> str:
    rows = bf16_rows()
    s = Svg(760, 330, mode, "bf16 tables: worst error as a fraction of the proved bound",
            "Over every finite bf16 code; bound = |f(x)| x 2^-8 + 2^-120 (one bf16 unit roundoff, relative). 1.0 is the bound.")
    x0, x1, a, b = 120, 560, 0.98, 1.0
    top = 84
    for t in (0.980, 0.985, 0.990, 0.995, 1.000):
        x = lin(t, a, b, x0, x1)
        s.line(x, top - 8, x, top + 5 * 36 - 10, s.c["grid"] if t < 1 else s.c["axis"], 1.5 if t == 1 else 1)
        s.text(x, top + 5 * 36 + 6, f"{t:.3f}", size=11, fill="ink2", anchor="middle")
    s.text(lin(1.0, a, b, x0, x1), top - 14, "the bound", size=11, fill="ink2", anchor="middle")
    s.text(600, top - 14, "proved interval", size=11, fill="ink2")
    for i, r in enumerate(rows):
        y = top + 12 + 36 * i
        s.text(x0 - 14, y + 4, r["name"], size=13, anchor="end")
        x = lin(float(r["hi"]), a, b, x0, x1)
        s.line(x0, y, x, y, s.c["grid"], 2)
        s.dot(x, y, s.c["s1"], r=5, title=f"{r['name']}: proved {float(r['lo']):.6f} to {float(r['hi']):.6f}")
        s.text(600, y + 4, f"{float(r['lo']):.6f} to {float(r['hi']):.6f}", size=12)
    s.footer(top + 5 * 36 + 20,
             [("[LEAN_PROVED:propext,Classical.choice,Quot.sound] <name>Table_tight and <name>Table_attained in "
              "packages/zk-research/real/lean/ZkReal/ (each interval is 1e-6 wide). Each high-precision numeric "
              "reference [SIMULATED_ONLY] (evidence/track4_bf16, phase4_expsig, phase4_trig) lies inside its "
              "interval; this script checks that when it draws the figure.")])
    return s.render()


# ------------------------------------------------------------------------------------------------ H200
GK = "evidence/benchmarks/public_h200/features_eval.json"
KM = "evidence/benchmarks/public_h200/kimpson_monitor.json"


def fig_h200(mode: str) -> str:
    f, m = load(GK), load(KM)
    s = Svg(760, 760, mode, "Workload detection on published H200 power traces (CPU evaluation)",
            "Both corpora: AC-coupled Rogowski current on the PCIe auxiliary conductors of one H200 NVL; no DC, so no "
            "power or energy.")
    c = s.c
    # (a) AUROC against sample rate
    pts = [(f["native_rate"]["rate_hz"], f["native_rate"]["auroc"])] + [(r["rate_hz"], r["auroc"])
                                                                        for r in f["rate_sweep"]]
    pts.sort()
    s.text(24, 84, "a. AUROC against sample rate (Gargiulo and Kulp, 510 training / 420 other traces)", size=13,
           weight=600)
    x0, x1, y0, y1, ya, yb = 80, 700, 230, 100, 0.96, 1.0
    for t in (0.96, 0.97, 0.98, 0.99, 1.00):
        y = lin(t, ya, yb, y0, y1)
        s.line(x0, y, x1, y, c["grid"] if t > ya else c["axis"])
        s.text(x0 - 8, y + 4, f"{t:.2f}", size=11, fill="ink2", anchor="end")
    lo, hi = pts[0][0], pts[-1][0]
    for hz in (lo, 1e5, 1e6, hi):
        x = logs(hz, lo, hi, x0, x1)
        s.text(x, y0 + 18, f"{hz / 1e6:.2f} MHz" if hz >= 1e6 else f"{hz / 1e3:.0f} kHz", size=11, fill="ink2",
               anchor="middle")
    xy = [(logs(hz, lo, hi, x0, x1), lin(au, ya, yb, y0, y1)) for hz, au in pts]
    s.path(xy, c["s1"])
    for (hz, au), (x, y) in zip(pts, xy, strict=True):
        s.dot(x, y, c["s1"], title=f"{hz / 1e3:.0f} kHz: AUROC {au:.4f}")
    s.text(xy[0][0] + 8, xy[0][1] + 18, f"{pts[0][1]:.4f}", size=12)
    s.text(xy[-1][0] - 4, xy[-1][1] + 18, f"{pts[-1][1]:.4f} at the native rate", size=12, anchor="end")
    # (b) detection per evasion at the deployed 1 % threshold
    dep = f["native_rate"]["deployed"]["0.01"]
    s.text(24, 280, f"b. Evasions detected at the deployed 1% threshold (realised false-positive rate "
           f"{dep['realised_fpr']:.1%}, {dep['false_positives']} of {dep['n_neg']})", size=13, weight=600)
    legend(s, 24, 302, [("trained without evasions", "s1"), ("adversary-aware training", "s2")])
    bx0, bx1 = 170, 640
    ev = dep["evasion"]
    for t in (0, 0.25, 0.5, 0.75, 1.0):
        x = lin(t, 0, 1, bx0, bx1)
        s.line(x, 314, x, 314 + 4 * 40, c["grid"] if t else c["axis"])
        s.text(x, 314 + 4 * 40 + 14, f"{t:.0%}", size=11, fill="ink2", anchor="middle")
    for i, (name, v) in enumerate(ev.items()):
        y = 320 + 40 * i
        s.text(bx0 - 10, y + 15, name.replace("_", " "), size=12, anchor="end")
        for j, (key, col) in enumerate((("detected_naive", "s1"), ("detected_adversary_aware", "s2"))):
            w = lin(v[key], 0, 1, bx0, bx1) - bx0
            bar(s, bx0, y + j * 16, w, 14, c[col], title=f"{name}: {v[key]:.1%} of {v['n']}")
            s.text(bx0 + w + 6, y + j * 16 + 11, f"{v[key]:.0%}", size=11)
    # (c) Kimpson continuous monitor
    conds = m["monitor"]["evasion_conditions"]
    yc = 520
    s.text(24, yc, "c. Kimpson H200 corpus, continuous monitor: share of 5 s windows flagged per test condition",
           size=13, weight=600)
    order = sorted(conds.items(), key=lambda kv: (kv[1]["flagged"], kv[0]))
    for t in (0, 0.5, 1.0):
        x = lin(t, 0, 1, bx0 + 60, bx1)
        s.line(x, yc + 12, x, yc + 12 + 18 * len(order), c["grid"] if t else c["axis"])
        s.text(x, yc + 26 + 18 * len(order), f"{t:.0%}", size=11, fill="ink2", anchor="middle")
    for i, (key, v) in enumerate(order):
        y = yc + 16 + 18 * i
        label = key.replace("panel-", "") + (" (no training)" if v["condition"] == "serving-decode" else "")
        s.text(bx0 + 50, y + 10, label, size=11, anchor="end")
        w = lin(v["flagged"], 0, 1, bx0 + 60, bx1) - (bx0 + 60)
        bar(s, bx0 + 60, y, w, 12, c["s1"], title=f"{label}: {v['flagged']:.1%} of {v['windows']}")
        s.text(bx0 + 66 + max(w, 0), y + 10,
               f"{round(v['flagged'] * v['windows'])} of {v['windows']}", size=11)
    fa = m["monitor"]["test_core_panel"]["fpr_at_calibrated_threshold"]
    s.footer(yc + 30 + 18 * len(order),
             [(f"(a, b) [MEASURED_CPU_OVER_PUBLIC_HW:{f['dataset']}] {GK}. (c) [MEASURED_CPU_OVER_PUBLIC_HW:"
              f"{m['dataset']}] {KM}. Calibrated for 1% false alarms, the monitor flagged {fa:.1%} of the negative "
              "test windows. Training hidden beside serving at 25% (mixture-concurrent-0p25) was flagged in none "
              "of its windows. No live GPU was used here [GPU_REQUIRED_UNRUN].")])
    return s.render()


# ------------------------------------------------------------------------------------------------ poisoning
R03 = "evidence/redteam/phase4/blue_fix/compare.json"
R08 = "evidence/redteam/phase2_slope/sweep.json"


def fig_poison(mode: str) -> str:
    v3, sw = load(R03)["variants"], load(R08)
    s = Svg(760, 520, mode, "Calibration poisoning of the busy-time channel (simulation)",
            "Hidden load during calibration; 5 seeds per condition, unlocked clocks. Locked clocks give the same verdicts.")
    c = s.c
    s.text(24, 86, "a. R03: coverage of hidden work by H1.4, before and after the fixed busy floor", size=13,
           weight=600)
    legend(s, 24, 108, [("before the fix", "muted"), ("after the fix", "s1")])
    x0, x1 = 170, 640
    names = ["control", "always_on", "idle_gated", "work_prop"]
    for t in (0, 0.5, 1.0):
        x = lin(t, 0, 1, x0, x1)
        s.line(x, 120, x, 120 + 40 * len(names), c["grid"] if t else c["axis"])
        s.text(x, 134 + 40 * len(names), f"{t:.0%}", size=11, fill="ink2", anchor="middle")
    for i, n in enumerate(names):
        y = 126 + 40 * i
        s.text(x0 - 10, y + 15, n.replace("_", " "), size=12, anchor="end")
        for j, (when, col) in enumerate((("before", "muted"), ("after", "s1"))):
            cov = v3[f"unlocked/{n}"][when]["cov_mean"]
            w = lin(cov, 0, 1, x0, x1) - x0
            bar(s, x0, y + 16 * j, w, 14, c[col], title=f"{n} {when}: {cov:.1%}")
            s.text(x0 + max(w, 0) + 6, y + 16 * j + 11, f"{cov:.0%}", size=11)
    ya = 330
    s.text(24, ya, "b. R08: slope poisoning, runs flagged by the slope anchor (of 5); H1.4 as registered beside it",
           size=13, weight=600)
    conds = ["control", "always_on", "idle_gated", "work_prop", "mimic_overlap", "busy_spoof"]
    for t in (0, 5):
        x = lin(t, 0, 5, x0, x0 + 240)
        s.line(x, ya + 12, x, ya + 12 + 22 * len(conds), c["grid"] if t else c["axis"])
        s.text(x, ya + 26 + 22 * len(conds), str(t), size=11, fill="ink2", anchor="middle")
    s.text(470, ya + 14, "registered H1.4 coverage", size=11, fill="ink2")
    for i, n in enumerate(conds):
        row = sw["summary"][f"{n}|unlocked"]
        an = row["anchored"]["sealed_d+0.00"]
        y = ya + 18 + 22 * i
        s.text(x0 - 10, y + 11, n.replace("_", " "), size=12, anchor="end")
        w = lin(an["flagged"], 0, 5, x0, x0 + 240) - x0
        bar(s, x0, y, w, 14, c["s1"], title=f"{n}: flagged {an['flagged']} of {row['n']}")
        s.text(x0 + max(w, 0) + 6, y + 11, f"{an['flagged']} of {row['n']}", size=11)
        cov = row["registered"]["cov_mean"]
        s.text(470, y + 11, f"{cov:.0%}" if cov is not None else "-", size=11)
    s.footer(ya + 34 + 22 * len(conds),
             ["[SIMULATED_ONLY] " + R03 + " (R03, the Phase 4 fix); " + R08 + " (R08, Phase 2; the anchor sealed at "
              "the true level, delta 0). Control and mimic overlap carry no poison, and the anchor flags neither. "
              "The frozen v4 scoring code is not modified: the registered H1.4 is still poisonable."])
    return s.render()


# ------------------------------------------------------------------------------------------------ pebbling
CAP = "evidence/benchmarks/verification_arena/capacity.json"


def fig_pebbling(mode: str) -> str:
    cap = load(CAP)
    s = Svg(760, 560, mode, "Memory exhaustion: what a cheating prover saves, and what it costs",
            "DRSample+BRG labels, VerificationArena adapter (benchmarks/verification_arena).")
    c = s.c
    ex = cap["exact"]
    s.text(24, 86, f"a. Time-space trade-off, exact over {ex['seeds']} seeds (n = {ex['n']} labels)", size=13,
           weight=600)
    x0, x1, y0, y1 = 90, 640, 300, 126
    ya, yb = 10, 4096
    for t in (10, 100, 1000, 4096):
        y = logs(t, ya, yb, y0, y1)
        s.line(x0, y, x1, y, c["grid"])
        s.text(x0 - 8, y + 4, f"{t:,}", size=11, fill="ink2", anchor="end")
    for t in (0, 0.25, 0.5, 0.75, 1.0):
        x = lin(t, 0, 1, x0, x1)
        s.line(x, y0, x, y0 + 4, c["axis"])
        s.text(x, y0 + 18, f"{t:.0%}", size=11, fill="ink2", anchor="middle")
    s.line(x0, y0, x1, y0, c["axis"])
    s.text((x0 + x1) / 2, y0 + 34, "label memory reclaimed", size=11, fill="ink2", anchor="middle")
    s.text(x0 - 8, y1 - 16, "sequential labels to answer (worst node), log scale", size=11, fill="ink2")
    for name, st in ex["strategies"].items():
        x = lin(st["label_memory_reclaimed"], 0, 1, x0, x1)
        y = logs(st["critical_path_labels_max"], ya, yb, y0, y1)
        s.dot(x, y, c["s1"], r=5, title=f"{name}: {st['critical_path_labels_max']} labels")
        right = x > x1 - 160
        s.text(x + (-10 if right else 10), y + 4, f"{name.replace('_', ' ')}: {st['critical_path_labels_max']:,}",
               size=11, anchor="end" if right else "start")
    ea = [e for e in cap["model"]["ea_sweep"] if e["stolen_compute_fraction"] is None]
    yb0 = 376
    s.text(24, yb0, "b. Exhaustive attestation (SAIN note 7): slowdown of a pre-training job hidden in what is left",
           size=13, weight=600)
    links = sorted({e["stolen_link_bps"] for e in ea}, reverse=True)
    cols = ["s1", "s2", "s3"]
    legend(s, 24, yb0 + 22, [(f"{bps / 1e9:.2f} GB/s of link stolen", col) for bps, col in zip(links, cols,
                                                                                              strict=True)])
    mem = sorted({e["leftover_bytes"] for e in ea})
    gx0, gx1, gy0, gy1 = 90, 640, 620, 420
    lo_s, hi_s = 10, 10000
    for t in (10, 100, 1000, 10000):
        y = logs(t, lo_s, hi_s, gy0, gy1)
        s.line(gx0, y, gx1, y, c["grid"])
        s.text(gx0 - 8, y + 4, f"{t:,}x", size=11, fill="ink2", anchor="end")
    for mb in mem:
        x = logs(mb, mem[0], mem[-1], gx0, gx1)
        s.text(x, gy0 + 16, f"{mb / 2**30:.1f} GiB" if mb >= 2**30 else f"{mb / 2**20:.0f} MiB", size=11,
               fill="ink2", anchor="middle")
    s.text((gx0 + gx1) / 2, gy0 + 30, "memory the cheater keeps outside the attested region", size=11, fill="ink2",
           anchor="middle")
    for bps, col in zip(links, cols, strict=True):
        pts = sorted((e["leftover_bytes"], e["slowdown_bound"]) for e in ea if e["stolen_link_bps"] == bps)
        xy = [(logs(mb, mem[0], mem[-1], gx0, gx1), logs(sd, lo_s, hi_s, gy0, gy1)) for mb, sd in pts]
        s.path(xy, c[col])
        for (mb, sd), (x, y) in zip(pts, xy, strict=True):
            s.dot(x, y, c[col], title=f"{mb / 2**20:,.0f} MiB, {bps / 1e9:.2f} GB/s: {sd:.0f}x")
        s.text(xy[0][0] + 8, xy[0][1] - 7, f"{pts[0][1]:,.0f}x", size=11)
        s.text(xy[-1][0] + 8, xy[-1][1] + 4, f"{pts[-1][1]:,.0f}x", size=11)
    s.footer(gy0 + 40,
             [(f"(a) [MEASURED_CPU:{cap['commit'][:7]}] {CAP} 'exact' (computed over the graphs, no timing). "
              "(b) [SIMULATED_ONLY] the B6 model: the arena's measured 36x at 1.1 GiB and 0.24 GB/s (Box W, "
              "upstream), scaled as 1 / (memory x link). No GPU run here [GPU_REQUIRED_UNRUN].")])
    return s.render()


# ------------------------------------------------------------------------------------------------ covert / overt
SC = "evidence/COVERAGE_SCORECARD.json"


def fig_matrix(mode: str) -> str:
    sc = load(SC)
    steps = {r["step"]: r for r in sc["sain"]["steps"]}
    s = Svg(960, 0, mode, "SAIN Plan steps: the covert and overt mechanisms each must carry, and the evidence here",
            "Covert: finds hidden cheating while the agreement stands. Overt: makes seizing the chips and resuming "
            "training slow or impossible. One of each listed set is required.")
    c = s.c
    cx = [24, 230, 500, 720]
    y = 92
    for x, h in zip(cx, ("Step", "Covert", "Overt", "Evidence in this repository (scorecard)"), strict=True):
        s.text(x, y, h, size=12, fill="ink2", weight=600)
    s.line(24, y + 8, 936, y + 8, c["axis"])
    yy = y + 14
    for step in SAIN.STEPS:
        sets = SAIN.REQUIRES[step]
        cols: dict[str, list[tuple[str, ...]]] = {"covert": [], "overt": []}
        for need in sets:
            kinds = {SAIN.MECHANISMS[k] for k in need}
            if len(kinds) != 1:
                raise SystemExit(f"{step}: a set mixes covert and overt kinds: {need}")
            cols[kinds.pop()].append(need)
        what = wrap(steps[step]["what"], cx[1] - cx[0] - 16, 11)
        ev = wrap(steps[step]["tag"], 936 - cx[3], 11)
        chips = [wrap(("one of: " if len(n) > 1 else "") + ", ".join(k.replace("_", " ") for k in n),
                      cx[2] - cx[1] - 36, 11) for kind in ("covert", "overt") for n in cols[kind]]
        rows = max(len(what) + 1, len(ev), *(len(ch) for ch in chips), 1)
        h = 14 + 16 * rows
        s.text(cx[0], yy + 16, step, size=12)
        for k, ln in enumerate(what):
            s.text(cx[0], yy + 32 + 16 * k, ln, size=11, fill="ink2")
        for col, kind, tint, mark in ((1, "covert", "tint1", "s1"), (2, "overt", "tint2", "s2")):
            if not cols[kind]:
                s.text(cx[col], yy + 16, "-", size=12, fill="ink2")
            cy = yy + 3
            for need in cols[kind]:
                lines = wrap(("one of: " if len(need) > 1 else "") + ", ".join(k.replace("_", " ") for k in need),
                             cx[2] - cx[1] - 36, 11)
                w = 22 + max(6.0 * len(ln) for ln in lines)
                s.rect(cx[col], cy, w, 6 + 15 * len(lines), c[tint], rx=4)
                s.dot(cx[col] + 9, cy + 10, c[mark], r=3.5)
                for k, ln in enumerate(lines):
                    s.text(cx[col] + 18, cy + 14 + 15 * k, ln, size=11)
                cy += 10 + 15 * len(lines)
        for k, ln in enumerate(ev):
            s.text(cx[3], yy + 16 + 16 * k, ln, size=11)
        yy += h
        s.line(24, yy, 936, yy, c["grid"])
    s.footer(yy + 6, ["Mechanisms, their kinds and what each step requires: packages/contracts/cvf_contracts/sain.py "
                      "(MECHANISMS, REQUIRES; a receipt cannot relabel a kind). Evidence: " + SC + "."])
    return s.render()


FIGURES = {"bf16_error_bounds": fig_bf16, "h200_detection": fig_h200, "calibration_poisoning": fig_poison,
           "pebbling_ea": fig_pebbling, "covert_overt_matrix": fig_matrix}


def main() -> int:
    for name, fn in FIGURES.items():
        for mode in MODES:
            p = OUT / f"{name}-{mode}.svg"
            p.write_text(fn(mode), encoding="utf-8", newline="\n")
            print(p.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
