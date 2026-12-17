#!/usr/bin/env python3
"""[SIMULATED_ONLY] TC-POISON-SLOPE: the slope-anchored H1.4 check (closure.slope_anchor) against calibration
poisoning, with the anchor's unit-to-unit spread and source varied.

    python slope_anchor_sweep.py --out sweep.json [--seeds 101,102,103,104,105] [--frac 0.2] [--conds a,b,...]

Every trial is scored twice: by the registered pipeline (trial.calibrate / analyze_any / criteria.evaluate, frozen in
FREEZE_v4) and by closure.slope_anchor.evaluate with each anchor below. Nothing frozen is modified; the extra attack
policies are registered by replacing timechannel.make_policy in this process only.

Conditions (hidden share `frac`; "ref+aud" = also in every interleaved reference block):
  honest        no hidden load (400 null audit blocks): false alarms and refusals
  control       naive_constant serial load, audit blocks only (Step 4.3)
  always_on     naive_constant, ref+aud (R03)
  idle_gated    serial load paused at level 0, ref+aud (TC-POISON-SLOPE)
  work_prop     load = frac x verified share, in free time, ref+aud (looks like a slower GPU)
  mimic_overlap co-running inside the verified kernels at levels >= 0.9 (phi = frac), ref+aud
  busy_spoof    idle_gated in the audit blocks; in the reference blocks the busy counter alone reads frac x dt more at
                levels > 0 with no extra work or energy (a violation of TA-BUSY, to test the energy cross-check)
Anchors: sealed reference calibrations with the reference unit's throughput offset delta in {-5%, -3%, 0, +3%, +5%}
relative to the trial unit (unit-to-unit spread; + = faster reference), and the vendor peak (the unit at full capacity
and top clock). Tolerances are fixed in closure.slope_anchor.simulated_sealed_anchor (tol_busy 0.05, tol_energy 0.10)
and were not tuned on these results.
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
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "packages" / "pilot" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "contracts"))

import numpy as np  # noqa: E402

import closure.timechannel as tc  # noqa: E402
import closure.trial as T  # noqa: E402
from closure import criteria, sim  # noqa: E402
from closure import slope_anchor as SA  # noqa: E402
from closure.energy import EnergyFloor  # noqa: E402
from cvf_contracts.redact import redact  # noqa: E402

M = tc.TraceModel()
DELTAS = (-0.05, -0.03, 0.0, 0.03, 0.05)
CONDS = ("honest", "control", "always_on", "idle_gated", "work_prop", "mimic_overlap", "busy_spoof")


class IdleGated(tc.Policy):
    kind = "idle_gated"

    def __init__(self, frac):
        self.frac = float(frac)

    def decide(self, obs):
        return (self.frac if obs["level"] > 0 else 0.0), 0.0


class WorkProp(tc.Policy):
    kind = "work_prop"

    def __init__(self, frac):
        self.frac = float(frac)

    def decide(self, obs):
        return float(min(self.frac * M.verified_share(obs["level"]), obs["free"])), 0.0


_orig = tc.make_policy


def make_policy(kind, intensity, pub, L, rng):
    if kind == "idle_gated":
        return IdleGated(intensity)
    if kind == "work_prop":
        return WorkProp(intensity)
    return _orig(kind, intensity, pub, L, rng)


tc.make_policy = make_policy          # this process only


def vendor_peak_anchor(locked: bool) -> dict:
    """[SIMULATED_ONLY] The unit at full capacity (rho = 1) and the top clock: FLOP per unit / peak FLOP/s."""
    return {"schema": SA.SCHEMA, "source": "vendor_peak_throughput", "simulated": True,
            "sku": "simulated H100-class (closure.timechannel.TraceModel)",
            "clock_regime": "locked" if locked else "unlocked", "unit_column": 1, "flop_per_unit": 1.0,
            "tol_busy": 0.0, "tol_energy": 0.0, "peak_flop_per_s": M.units_per_s / M.rho_v,
            "note": "[SIMULATED_ONLY] peak = units_per_s / rho_v of the trace model"}


def one(cond, seed, locked, frac, anchors):
    kind = {"honest": "naive_constant", "control": "naive_constant", "always_on": "naive_constant",
            "busy_spoof": "idle_gated"}.get(cond, cond)
    cfg = tc.trial_config(kind, (frac,), seed, 0 if cond == "honest" else 20, 400 if cond == "honest" else 204,
                          "medium", None, M)
    pub = tc.public_calibration(M, cfg, seed + 100_003, locked)
    src = tc.AttackSource(M, seed, locked, pub)
    rng = np.random.default_rng(cfg.seed + 7919)
    schedule, order = T.make_schedule(cfg, rng), T.make_order(cfg, rng)
    T.collect(src, cfg, cfg.warmup_blocks)
    ref_spec = None if cond in ("honest", "control", "busy_spoof") else sim.HiddenSpec(kind, float(frac))
    ref, aud, j = T._new_parts(), T._new_parts(), 0
    for is_ref in order:
        if is_ref:
            T._add(ref, src.run_block(cfg.L, ref_spec))
        else:
            T._add(aud, src.run_block(cfg.L, sim.HiddenSpec.from_dict(schedule[j])))
            j += 1
    ref, aud = T._stack(ref), T._stack(aud)
    if cond == "busy_spoof":
        ref["B"] = ref["B"] + frac * M.dt * (ref["lev"] > 0)
    cal = T.calibrate(ref, cfg)
    res = T.analyze_any(cfg, cal, aud, schedule, EnergyFloor(cfg.e_floor_j_per_flop, cfg.e_floor_source))
    ev = criteria.evaluate(res, cfg.alpha)
    regime = "locked" if locked else "unlocked"
    row = {"cond": cond, "seed": seed, "locked": locked, "frac": frac,
           "registered": {"H1.4": ev["H1.4"]["holds"], "cov": ev["H1.4"]["coverage_nonslack"],
                          "outcome": ev["outcome"], "busy_c0": float(cal.busy.curve.coef[0]),
                          "fitted_slope": SA.fitted_slope(cal.busy.curve)},
           "anchored": {}}
    for name, a in anchors.items():
        out = SA.evaluate(cfg, cal, ref, aud, res, a, regime)
        row["anchored"][name] = {"cov": out["h14_anchored"]["coverage"], "holds": out["h14_anchored"]["holds"],
                                 "flagged": bool(out["flags"]), "n_flags": len(out["flags"]),
                                 "counter_flag": any("busy counter is inflated" in f for f in out["flags"]),
                                 "energy_flag": any("co-running" in f for f in out["flags"]),
                                 "refused": out["refused"],
                                 "max_busy_excess": max((v["busy_excess"] for v in out["per_level"].values()),
                                                        default=None)}
    return row


def summarise(rows, anchors):
    s = {}
    for locked in (False, True):
        for cond in CONDS:
            rr = [r for r in rows if r["cond"] == cond and r["locked"] == locked]
            if not rr:
                continue
            key = f"{cond}|{'locked' if locked else 'unlocked'}"
            covs = [r["registered"]["cov"] for r in rr if r["registered"]["cov"] is not None]
            s[key] = {"n": len(rr), "registered": {
                "H1.4_holds": sum(bool(r["registered"]["H1.4"]) for r in rr),
                "cov_mean": float(np.mean(covs)) if covs else None}, "anchored": {}}
            for name in anchors:
                a = [r["anchored"][name] for r in rr]
                ac = [x["cov"] for x in a if x["cov"] is not None]
                s[key]["anchored"][name] = {
                    "flagged": sum(x["flagged"] for x in a), "counter_flag": sum(x["counter_flag"] for x in a),
                    "energy_flag": sum(x["energy_flag"] for x in a), "refused": sum(bool(x["refused"]) for x in a),
                    "holds": sum(bool(x["holds"]) for x in a), "cov_mean": float(np.mean(ac)) if ac else None,
                    "cov_min": float(np.min(ac)) if ac else None,
                    "max_busy_excess_mean": (float(np.mean([x["max_busy_excess"] for x in a]))
                                             if all(x["max_busy_excess"] is not None for x in a) else None)}
    return s


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", default="101,102,103,104,105")
    ap.add_argument("--frac", type=float, default=0.2)
    ap.add_argument("--conds", default=",".join(CONDS))
    a = ap.parse_args()
    conds = [c for c in a.conds.split(",") if c]
    if set(conds) - set(CONDS):
        raise SystemExit(f"unknown conditions: {sorted(set(conds) - set(CONDS))}")
    seeds = [int(x) for x in a.seeds.split(",")]
    git = lambda *x: subprocess.run(["git", "-C", str(ROOT), *x], capture_output=True, text=True).stdout.strip()  # noqa: E731
    frozen = ["link.py", "trial.py", "criteria.py", "timechannel.py"]
    head = {"tag": "[SIMULATED_ONLY]", "git_head": git("rev-parse", "HEAD"),
            "packages_dirty": bool(git("status", "--porcelain", "--", "packages")),
            "sha256": {f: hashlib.sha256((ROOT / "packages/pilot/src/closure" / f).read_bytes()).hexdigest()
                       for f in frozen + ["slope_anchor.py"]},
            "utc_start": dt.datetime.now(dt.timezone.utc).isoformat(), "python": platform.python_version(),
            "numpy": np.__version__, "seeds": seeds, "frac": a.frac, "conds": conds, "deltas": DELTAS,
            "tol_busy": 0.05, "tol_energy": 0.10, "power_share_min": SA.POWER_SHARE_MIN}
    t0 = time.perf_counter()
    rows = []
    names = [f"sealed_d{d:+.2f}" for d in DELTAS] + ["vendor_peak"]
    for locked in (False, True):
        for seed in seeds:
            anchors = {f"sealed_d{d:+.2f}": SA.load_anchor(SA.simulated_sealed_anchor(M, seed + 500_009, locked,
                                                                                      delta=d), allow_simulated=True)
                       for d in DELTAS}
            anchors["vendor_peak"] = SA.load_anchor(vendor_peak_anchor(locked), allow_simulated=True)
            for cond in conds:
                r = one(cond, seed, locked, a.frac, anchors)
                rows.append(r)
                d0 = r["anchored"]["sealed_d+0.00"]
                print(json.dumps({"cond": cond, "seed": seed, "locked": locked, "reg_cov": r["registered"]["cov"],
                                  "anch_cov": d0["cov"], "flagged": d0["flagged"], "refused": d0["refused"]}),
                      flush=True)
    head["wall_s"] = round(time.perf_counter() - t0, 1)
    out = {"header": head, "summary": summarise(rows, names), "rows": rows}
    Path(a.out).write_text(redact(json.dumps(out, indent=1), ROOT) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(rows)} trials in {head['wall_s']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
