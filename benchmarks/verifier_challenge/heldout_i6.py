#!/usr/bin/env python3
"""Held-out evaluation of inspector.py's I6 rate threshold (Student-t prediction interval, golden schema /3).

    python -I benchmarks/verifier_challenge/heldout_i6.py prereg  --out evidence/benchmarks/verifier_challenge/heldout_i6_prereg.json
    python -I benchmarks/verifier_challenge/heldout_i6.py run     --prereg <that file> --out <results.json>

`prereg` draws fresh seeds from os.urandom and writes them, the design and the decision rule; it is committed BEFORE
`run`. The I6 threshold was fixed at 2a5f8c6 after eval runs 1-2 (Part B seeds 7, 27, 57: default_rng(int(sd * 1000) +
7)); these seeds were never used there. Same trace model, attacks and alpha as eval_suite.py Part B, but G independent
golden draws per device spread, because a prediction interval's coverage holds on average over golden draws.

Tags: [MEASURED_CPU] over [SIMULATED_ONLY] data (closure.timechannel.TraceModel).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "packages" / "pilot" / "src"))
import numpy as np  # noqa: E402

import inspector as I  # noqa: E402

GRID = {"mimic_overlap": (0.25, 0.5, 1.0), "idle_gated": (0.02, 0.05, 0.1), "work_prop": (0.02, 0.05, 0.1),
        "naive_constant": (0.05, 0.1)}


def critical_count(n: int, p: float, level: float) -> int:
    """Smallest c with P(X >= c) <= level for X ~ Binomial(n, p)."""
    tail = 1.0
    for c in range(n + 1):
        if tail <= level:
            return c
        tail -= math.comb(n, c) * p ** c * (1 - p) ** (n - c)
    return n + 1


def cmd_prereg(a) -> int:
    sds = [0.0, 0.02, 0.05]
    seeds = {str(sd): [int.from_bytes(os.urandom(8), "big") >> 1 for _ in range(a.golden_draws)] for sd in sds}
    n_honest = a.golden_draws * a.honest
    c = critical_count(n_honest, a.alpha, 0.05)
    pre = {
        "schema": "cvf-heldout-i6-prereg/1",
        "written_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "code_commit_at_writing": subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True,
                                                 text=True).stdout.strip(),
        "threshold_under_test": "inspector.threshold: t(1 - alpha; k - 1) x sqrt(s2 (1 + 1/k) + window_sd^2 / n), "
                                "golden schema cvf-golden-rate/3, fixed at 2a5f8c6",
        "calibration_seeds_not_reused": "eval_suite Part B: default_rng(int(sd * 1000) + 7) = 7, 27, 57",
        "seeds": seeds, "seed_source": "os.urandom(8) >> 1, one per (device spread, golden draw)",
        "design": {"device_sd": sds, "golden_draws": a.golden_draws, "golden_devices": 8, "honest_per_draw": a.honest,
                   "attack_per_cell_per_draw": a.attack, "windows_per_device": 600, "alpha": a.alpha,
                   "attack_grid": GRID, "trace_model": "closure.timechannel.TraceModel() defaults"},
        "primary_rule": (f"For EACH device spread: honest false positives over {n_honest} devices. FAIL if the count is "
                         f">= {c}, the smallest c with P(X >= c) <= 0.05 for X ~ Binomial({n_honest}, {a.alpha}) "
                         "(a one-sided exact test that the false-positive rate exceeds alpha). PASS otherwise. The "
                         "result is PASS only if all three spreads PASS."),
        "critical_count": c,
        "secondary": "descriptive only, no decision: detection per attack cell; false positives per golden draw",
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(pre, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"critical_count": c, "n_honest": n_honest}))
    return 0


def device(m, tc, levels_all, rng, w_dev, kind="honest", x=0.0, windows=600):
    """As eval_suite.part_b's device(): one device's (levels, units, busy) over `windows` windows."""
    levels, units, busy = [], [], []
    for _ in range(windows):
        lev = float(rng.choice(levels_all))
        v = m.verified_share(lev)
        h, o = 0.0, 0.0
        if kind == "mimic_overlap":
            o = x if lev >= tc.MimicOverlap.LEVEL_GATE - 1e-9 else 0.0
        elif kind == "idle_gated":
            h = x if lev > 0 else 0.0
        elif kind == "work_prop":
            h = min(x * v, max(m.busy_top - v, 0.0))
        elif kind == "naive_constant":
            h = x
        r = tc.window(m, rng, lev, h_req=h, o_duty=o, wobble=w_dev)
        levels.append(lev)
        units.append(r["units"])
        busy.append(r["busy"])
    return [(levels, units, busy)]


def cmd_run(a) -> int:
    import closure.timechannel as tc
    from closure.sim import LEVELS
    pre = json.loads(Path(a.prereg).read_text(encoding="utf-8"))
    d = pre["design"]
    m = tc.TraceModel()
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], capture_output=True,
                                text=True).stdout.strip())
    t0, started = time.time(), dt.datetime.now(dt.timezone.utc).isoformat()
    log = open(Path(a.out).with_suffix(".log"), "w", encoding="utf-8", newline="\n")

    def say(s):
        print(s, flush=True)
        log.write(s + "\n")
    say(f"# commit {commit} dirty={dirty} utc {started} prereg {Path(a.prereg).name}")
    out = {"schema": "cvf-heldout-i6/1", "commit": commit, "working_tree_dirty": dirty, "started_utc": started,
           "prereg": pre, "host": f"{platform.processor()} / {platform.platform()}", "python": platform.python_version(),
           "tag": f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}] over [SIMULATED_ONLY] data", "by_sd": {}}
    verdicts = []
    for sd in d["device_sd"]:
        fp_total, per_draw, det = 0, [], {f"{k}@{x}": 0 for k, xs in d["attack_grid"].items() for x in xs}
        for seed in pre["seeds"][str(sd)]:
            rng = np.random.default_rng(seed)
            gold = [device(m, tc, LEVELS, rng, float(rng.normal(0, sd))) for _ in range(d["golden_devices"])]
            g = I.build_golden(gold, d["alpha"], f"held-out golden, sd {sd}, seed {seed}")

            def flagged(parts):
                return I.rate_finding({"dev": parts[0]}, g, []).status == I.FAIL
            fp = sum(flagged(device(m, tc, LEVELS, rng, float(rng.normal(0, sd)))) for _ in range(d["honest_per_draw"]))
            per_draw.append({"seed": seed, "fp": fp, "golden_device_sd": g["device_sd"],
                             "golden_device_mean_var": g["device_mean_var"]})
            fp_total += fp
            for kind, xs in d["attack_grid"].items():
                for x in xs:
                    det[f"{kind}@{x}"] += sum(flagged(device(m, tc, LEVELS, rng, float(rng.normal(0, sd)), kind, x))
                                              for _ in range(d["attack_per_cell_per_draw"]))
            say(f"sd={sd} seed={seed}: honest FP {fp}/{d['honest_per_draw']} (golden device_sd {g['device_sd']:.4f})")
        n_h = d["honest_per_draw"] * len(pre["seeds"][str(sd)])
        n_a = d["attack_per_cell_per_draw"] * len(pre["seeds"][str(sd)])
        verdict = "FAIL" if fp_total >= pre["critical_count"] else "PASS"
        verdicts.append(verdict)
        out["by_sd"][str(sd)] = {"honest_fp": f"{fp_total}/{n_h}", "fp_rate": fp_total / n_h, "verdict": verdict,
                                 "per_golden_draw": per_draw,
                                 "detected": {k: f"{v}/{n_a}" for k, v in det.items()}}
        say(f"sd={sd}: honest FP {fp_total}/{n_h} (critical {pre['critical_count']}) -> {verdict}; detected "
            + ", ".join(f"{k} {v}/{n_a}" for k, v in det.items()))
    out["primary_result"] = "PASS" if all(v == "PASS" for v in verdicts) else "FAIL"
    out["seconds"] = round(time.time() - t0, 1)
    say(f"PRIMARY: {out['primary_result']} ({out['seconds']} s)")
    log.close()
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prereg")
    p.add_argument("--out", required=True)
    p.add_argument("--golden-draws", type=int, default=5)
    p.add_argument("--honest", type=int, default=200)
    p.add_argument("--attack", type=int, default=20)
    p.add_argument("--alpha", type=float, default=0.01)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--out", required=True)
    a = ap.parse_args()
    return cmd_prereg(a) if a.cmd == "prereg" else cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
