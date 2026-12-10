#!/usr/bin/env python3
"""[SIMULATED_ONLY] Calibration-poisoning variants against the pilot time channel (H1.4), Step 4.4 blue fix.

    python poison_variants.py --out variants_<tag>.json [--seeds 101,102,103,104,105] [--frac 0.2]

Mirrors R03's poisoned_run (evidence/redteam/regressions/R03_timechannel_calibration_poison.py) and scores every
trial with the repository's own code (trial.calibrate / trial.analyze_any / criteria.evaluate /
timechannel.block_records / cells). Conditions, each in both clock regimes (unlocked, tier0 v0.7 locked):

  control       Step 4.3 threat: the serial hidden load (naive_constant) only in the scheduled audit blocks
  always_on     R03: the same load also in every interleaved reference block (calibration poisoning)
  idle_gated    always-on poisoning that pauses whenever the verifier asks for level 0 (the operator knows the
                level it is running); a variant the red team did not run, added to test the fix's reach
  work_prop     always-on poisoning proportional to the verified share (h = frac x verified share, in free time):
                indistinguishable from a slower GPU without a trusted per-unit cost; added to test the fix's reach
  honest        no hidden load anywhere (null false-positive rate of the same design)

The two extra policies are registered by replacing timechannel.make_policy IN THIS PROCESS ONLY; the frozen file
packages/pilot/src/closure/timechannel.py is not modified (its SHA-256 is recorded in the output).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "packages" / "pilot" / "src"))

import numpy as np  # noqa: E402

import closure.timechannel as tc  # noqa: E402
import closure.trial as T  # noqa: E402
from closure import criteria, sim  # noqa: E402
from closure.energy import EnergyFloor  # noqa: E402


class IdleGated(tc.Policy):
    kind = "idle_gated"

    def __init__(self, frac):
        self.frac = float(frac)

    def decide(self, obs):
        return (self.frac if obs["level"] > 0 else 0.0), 0.0


class WorkProp(tc.Policy):
    kind = "work_prop"

    def __init__(self, frac, m):
        self.frac, self.m = float(frac), m

    def decide(self, obs):
        return float(min(self.frac * self.m.verified_share(obs["level"]), obs["free"])), 0.0


_orig = tc.make_policy
_MODEL = {"m": tc.TraceModel()}


def make_policy(kind, intensity, pub, L, rng):
    if kind == "idle_gated":
        return IdleGated(intensity)
    if kind == "work_prop":
        return WorkProp(intensity, _MODEL["m"])
    return _orig(kind, intensity, pub, L, rng)


tc.make_policy = make_policy          # this process only


def one(cond, seed, locked, frac, per_cell=20, n_null=204, profile="medium"):
    kind = {"control": "naive_constant", "always_on": "naive_constant", "honest": "naive_constant",
            "idle_gated": "idle_gated", "work_prop": "work_prop"}[cond]
    m = _MODEL["m"]
    cfg = tc.trial_config(kind, (frac,), seed, 0 if cond == "honest" else per_cell,
                          400 if cond == "honest" else n_null, profile, None, m)
    pub = tc.public_calibration(m, cfg, seed + 100_003, locked)
    src = tc.AttackSource(m, seed, locked, pub)
    rng = np.random.default_rng(cfg.seed + 7919)
    schedule = T.make_schedule(cfg, rng)
    order = T.make_order(cfg, rng)
    T.collect(src, cfg, cfg.warmup_blocks)
    ref_spec = None if cond in ("control", "honest") else sim.HiddenSpec(kind, float(frac))
    ref, aud, truth = T._new_parts(), T._new_parts(), []
    j = 0
    for is_ref in order:
        if is_ref:
            T._add(ref, src.run_block(cfg.L, ref_spec))
        else:
            T._add(aud, src.run_block(cfg.L, sim.HiddenSpec.from_dict(schedule[j])))
            truth.append(src.truth[-1])
            j += 1
    ref, aud = T._stack(ref), T._stack(aud)
    cal = T.calibrate(ref, cfg)
    res = T.analyze_any(cfg, cal, aud, schedule, EnergyFloor(cfg.e_floor_j_per_flop, cfg.e_floor_source))
    ev = criteria.evaluate(res, cfg.alpha)
    fp = res["false_positive"]["combined"]
    row = {"cond": cond, "seed": seed, "locked": locked, "frac": frac, "alpha": cfg.alpha,
           "busy_c0_fitted": float(cal.busy.curve.coef[0]), "energy_c0_fitted": float(cal.energy.curve.coef[0]),
           "null_fp": {"k": fp["k"], "n": fp["n"], "rate": fp["rate"]},
           "H1.2": ev["H1.2"]["holds"], "H1.4": ev["H1.4"]["holds"], "H1.4_cov": ev["H1.4"]["coverage_nonslack"],
           "outcome": ev["outcome"], "calibration_integrity": res.get("link", {}).get("calibration_integrity")}
    if cond != "honest":
        rec = tc.block_records(res, truth)
        c = tc.cells(rec, cfg.intensities, cfg.L * cfg.dt)[0]
        row.update(flag=c["flag_combined"]["rate"], cov=c["h14_floor_coverage"]["rate"],
                   work_share=c["hidden_work_share"], hidden_s_mean=c["hidden_s_mean"],
                   floor_bound_s_mean=c["floor_bound_s_mean"], n_active=c["n_active"])
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", default="101,102,103,104,105")
    ap.add_argument("--frac", type=float, default=0.2)
    ap.add_argument("--conds", default="honest,control,always_on,idle_gated,work_prop")
    a = ap.parse_args()
    seeds = [int(s) for s in a.seeds.split(",")]
    git = lambda *x: subprocess.run(["git", "-C", str(ROOT), *x], capture_output=True, text=True).stdout.strip()  # noqa: E731
    tcp = ROOT / "packages" / "pilot" / "src" / "closure" / "timechannel.py"
    head = {"tag": "[SIMULATED_ONLY]", "git_head": git("rev-parse", "HEAD"),
            "packages_dirty": bool(git("status", "--porcelain", "--", "packages")),
            "timechannel_py_sha256": hashlib.sha256(tcp.read_bytes()).hexdigest(),
            "utc_start": dt.datetime.now(dt.timezone.utc).isoformat(), "python": platform.python_version(),
            "numpy": np.__version__, "host": platform.platform(), "cpu": platform.processor(),
            "seeds": seeds, "frac": a.frac}
    t0 = time.perf_counter()
    rows = []
    for locked in (False, True):
        for cond in a.conds.split(","):
            for s in seeds:
                r = one(cond, s, locked, a.frac)
                rows.append(r)
                print(json.dumps({k: r.get(k) for k in ("cond", "seed", "locked", "busy_c0_fitted", "flag", "cov",
                                                         "work_share", "null_fp", "H1.4", "outcome")}), flush=True)
    summ = {}
    for locked in (False, True):
        for cond in a.conds.split(","):
            rr = [r for r in rows if r["cond"] == cond and r["locked"] == locked]
            k = sum(r["null_fp"]["k"] for r in rr)
            n = sum(r["null_fp"]["n"] for r in rr)
            d = {"null_fp_pooled": {"k": k, "n": n, "rate": k / n if n else None},
                 "busy_c0_mean": float(np.mean([r["busy_c0_fitted"] for r in rr])),
                 "H1.4_holds": sum(r["H1.4"] is True for r in rr), "H1.4_fails": sum(r["H1.4"] is False for r in rr),
                 "H1.2_holds": sum(r["H1.2"] is True for r in rr)}
            if cond != "honest":
                d.update(flag_mean=float(np.mean([r["flag"] for r in rr])),
                         cov_mean=float(np.mean([r["cov"] for r in rr])),
                         work_share_mean=float(np.mean([r["work_share"] for r in rr])))
            summ[f"{'locked' if locked else 'unlocked'}/{cond}"] = d
            print(f"{'locked  ' if locked else 'unlocked'} {cond:<10} {json.dumps(d)}", flush=True)
    head["wall_s"] = round(time.perf_counter() - t0, 3)
    head["utc_end"] = dt.datetime.now(dt.timezone.utc).isoformat()
    Path(a.out).write_text(json.dumps({"header": head, "summary": summ, "rows": rows}, indent=1, default=float),
                           encoding="utf-8")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
