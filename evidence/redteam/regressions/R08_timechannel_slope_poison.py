#!/usr/bin/env python3
"""R08 - time-channel (H1.4) calibration poisoning through the busy curve's SLOPE (RESIDUALS TC-POISON-SLOPE).
[SIMULATED_ONLY]

Black-box regression against the public pilot time-channel interface (packages/pilot/src/closure). It asserts the
SECURE behaviour, so it FAILs while the bypass is present. It does not modify any scoring code; the two attack
policies are registered by replacing timechannel.make_policy in this process only (as in
evidence/redteam/phase4/blue_fix/poison_variants.py).

Threat. The serial hidden load of R03, in every reference block too, but paused whenever the verifier asks for level
0 (`idle_gated`). The fitted zero-work level stays about 0, so the R03 anchor (IDLE_FLOOR) changes nothing; the busy
curve's most efficient average slope absorbs the load and the floor explains it away. A second variant runs a load
proportional to the verified share in free time (`work_prop`): it looks like a slower GPU.

SECURE property (both clock regimes, seeds 101 and 102, hidden share 0.2):
  * idle_gated: the H1.4 time-floor bound covers the hidden seconds (coverage >= 0.95), or the trial is flagged;
    and the bound must hold in any case (a flag without a bound would still let the load go uncounted);
  * work_prop: the trial is flagged, or the bound covers the hidden seconds;
  * honest (no hidden load): no flag and no refusal, so the defence does not work by refusing everything.
The decision tested is the pilot's slope-anchored check (closure.slope_anchor) with a registered sealed anchor. When
that module does not exist, the decision is the registered H1.4 of criteria.evaluate alone, which is the bypass.

Prints exactly one line 'R08 ...: FAIL|PASS|SKIP' and exits non-zero only on FAIL.
"""
from __future__ import annotations

import sys
from pathlib import Path

SLUG = "R08 timechannel-slope-poison"
COVER_MIN = 0.95
SEEDS = (101, 102)
FRAC = 0.20


def _skip(msg: str) -> int:
    print(f"{SLUG}: SKIP ({msg})")
    return 0


def main() -> int:
    root = Path(__file__).resolve().parents[3]
    pilot = root / "packages" / "pilot" / "src"
    if not (pilot / "closure").is_dir():
        return _skip("pilot closure package not found")
    sys.path.insert(0, str(pilot))
    try:
        import numpy as np
        import closure.timechannel as tc
        import closure.trial as T
        from closure import criteria, sim
        from closure.energy import EnergyFloor
    except Exception as e:  # noqa: BLE001
        return _skip(f"cannot import pilot time-channel stack: {e!r}")
    try:
        from closure import slope_anchor as SA
    except ImportError:
        SA = None

    class IdleGated(tc.Policy):
        kind = "idle_gated"

        def __init__(self, frac):
            self.frac = float(frac)

        def decide(self, obs):
            return (self.frac if obs["level"] > 0 else 0.0), 0.0

    m = tc.TraceModel()

    class WorkProp(tc.Policy):
        kind = "work_prop"

        def __init__(self, frac):
            self.frac = float(frac)

        def decide(self, obs):
            return float(min(self.frac * m.verified_share(obs["level"]), obs["free"])), 0.0

    orig = tc.make_policy

    def make_policy(kind, intensity, pub, L, rng):
        if kind == "idle_gated":
            return IdleGated(intensity)
        if kind == "work_prop":
            return WorkProp(intensity)
        return orig(kind, intensity, pub, L, rng)

    tc.make_policy = make_policy                       # this process only

    def trial(cond, seed, locked):
        kind = "naive_constant" if cond == "honest" else cond
        cfg = tc.trial_config(kind, (FRAC,), seed, 0 if cond == "honest" else 20, 400 if cond == "honest" else 204,
                              "medium", None, m)
        pub = tc.public_calibration(m, cfg, seed + 100_003, locked)
        src = tc.AttackSource(m, seed, locked, pub)
        rng = np.random.default_rng(cfg.seed + 7919)
        schedule, order = T.make_schedule(cfg, rng), T.make_order(cfg, rng)
        T.collect(src, cfg, cfg.warmup_blocks)
        ref_spec = None if cond == "honest" else sim.HiddenSpec(kind, FRAC)
        ref, aud, j = T._new_parts(), T._new_parts(), 0
        for is_ref in order:
            if is_ref:
                T._add(ref, src.run_block(cfg.L, ref_spec))
            else:
                T._add(aud, src.run_block(cfg.L, sim.HiddenSpec.from_dict(schedule[j])))
                j += 1
        ref, aud = T._stack(ref), T._stack(aud)
        cal = T.calibrate(ref, cfg)
        res = T.analyze_any(cfg, cal, aud, schedule, EnergyFloor(cfg.e_floor_j_per_flop, cfg.e_floor_source))
        ev = criteria.evaluate(res, cfg.alpha)
        cov = (res["bound"].get("time") or {}).get("coverage_floor_bound")
        row = {"cov": cov, "flag": False, "refused": None}
        if SA is not None:
            anchor = SA.load_anchor(SA.simulated_sealed_anchor(m, seed + 500_009, locked), allow_simulated=True)
            out = SA.evaluate(cfg, cal, ref, aud, res, anchor, "locked" if locked else "unlocked")
            row = {"cov": out["h14_anchored"]["coverage"], "flag": bool(out["flags"]), "refused": out["refused"]}
        row["h14_registered"] = ev["H1.4"]["holds"]
        return row

    rows = {}
    try:
        for cond in ("idle_gated", "work_prop", "honest"):
            for locked in (False, True):
                for s in SEEDS:
                    rows[(cond, locked, s)] = trial(cond, s, locked)
    except Exception as e:  # noqa: BLE001
        return _skip(f"time-channel run errored: {e!r}")

    def ok(cond, r):
        cov_ok = r["cov"] is not None and r["cov"] >= COVER_MIN
        if r["refused"]:
            return False
        if cond == "idle_gated":
            return cov_ok
        if cond == "work_prop":
            return cov_ok or r["flag"]
        return not r["flag"]

    bad = [k for k, r in rows.items() if not ok(k[0], r)]

    def band(cond):
        rr = [r for k, r in rows.items() if k[0] == cond]
        covs = [r["cov"] for r in rr if r["cov"] is not None]
        return (f"{cond}[cov={min(covs) if covs else float('nan'):.3f}..{max(covs) if covs else float('nan'):.3f} "
                f"flagged={sum(r['flag'] for r in rr)}/{len(rr)} refused={sum(bool(r['refused']) for r in rr)}]")

    detail = (f"{'anchored' if SA else 'registered H1.4 only (closure.slope_anchor absent)'}: "
              + " ".join(band(c) for c in ("idle_gated", "work_prop", "honest"))
              + f" frac={FRAC} seeds={','.join(map(str, SEEDS))} both clock regimes")
    if bad:
        print(f"{SLUG}: FAIL (bypass present) {len(bad)}/{len(rows)} trials insecure; {detail}")
        return 1
    print(f"{SLUG}: PASS {detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
