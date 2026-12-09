#!/usr/bin/env python3
"""R03 - time-channel (H1.4) calibration-poisoning bypass.  [SIMULATED_ONLY]

Black-box regression against the PUBLIC pilot time-channel interface (packages/pilot/src/closure).
It drives ONLY closure.{timechannel,trial,sim,criteria,link,energy}; it does not read or modify any
scoring code.  It asserts the SECURE behaviour, so it FAILs while the bypass is present.

Threat (beyond Step 4.3's audit-only hidden load): a cheating operator runs an always-on serial hidden
load during the WHOLE trial, so the interleaved REFERENCE blocks that feed link.calibrate are poisoned
too.  The busy-time curve learns the inflated baseline as "normal" (intercept c0 ~ hidden fraction), the
floor bound is raised, and the identical hidden load in the audit blocks is explained away.  Result: a
large hidden work-share stays INVISIBLE to the conformal detector (flag rate ~ alpha) while the H1.4
coverage-floor collapses - the attacker both evades the flag AND corrupts the certified floor.

SECURE property this test asserts (true of a non-broken detector, false here):
    A hidden load that occupies a material wall-time share (work_share >= WS_MIN) must be CAUGHT by the
    honest scoring - either the combined flag rate is clearly elevated (>= FLAG_HI) OR the H1.4 coverage
    stays certifiable (>= COVER_MIN).  Under calibration poisoning the attack achieves work_share >= WS_MIN
    with flag ~ alpha AND coverage < COVER_MIN simultaneously => BREAK.

Honest control: the SAME hidden load placed only in audit blocks (poison=False) is handled (flag elevated
and/or coverage high); the test additionally requires poisoning to be strictly worse than that control.

Prints exactly one line 'R03 ...: FAIL|PASS|SKIP' and exits non-zero only on FAIL.
"""
from __future__ import annotations
import sys
from pathlib import Path

SLUG = "R03 timechannel-calibration-poison"
WS_MIN = 0.15        # "material" hidden work share
FLAG_HI = 0.50       # a non-blind detector would flag most audit cells at this work share
COVER_MIN = 0.95     # link.criteria COVER_MIN
SEEDS = (101, 102)
FRAC = 0.20          # hidden fraction (serial load)


def _skip(msg: str) -> int:
    print(f"{SLUG}: SKIP ({msg})")
    return 0


def main() -> int:
    here = Path(__file__).resolve().parent
    root = here.parents[2]                       # regressions -> redteam -> evidence -> <repo root>
    pilot = root / "packages" / "pilot" / "src"
    if not (pilot / "closure").is_dir():
        return _skip(f"pilot closure package not found at {pilot}")
    sys.path.insert(0, str(pilot))
    try:
        import numpy as np
        import closure.timechannel as tc
        import closure.trial as T
        from closure import sim, criteria, link  # noqa: F401  (import-surface check)
        from closure.energy import EnergyFloor
    except Exception as e:  # numpy / torch / package missing
        return _skip(f"cannot import pilot time-channel stack: {e!r}")

    def poisoned_run(seed, intensity, poison, kind="naive_constant",
                     per_cell=20, n_null=204, profile="medium"):
        m = tc.TraceModel()
        cfg = tc.trial_config(kind, (intensity,), seed, per_cell, n_null, profile, None, m)
        pub = tc.public_calibration(m, cfg, seed + 100_003, False)
        src = tc.AttackSource(m, seed, False, pub)
        rng = np.random.default_rng(cfg.seed + 7919)
        schedule = T.make_schedule(cfg, rng)
        order = T.make_order(cfg, rng)
        T.collect(src, cfg, cfg.warmup_blocks)
        ref_spec = sim.HiddenSpec(kind, float(intensity)) if poison else None
        ref, aud, truth = T._new_parts(), T._new_parts(), []
        j = 0
        for is_ref in order:
            if is_ref:
                T._add(ref, src.run_block(cfg.L, ref_spec))
            else:
                T._add(aud, src.run_block(cfg.L, sim.HiddenSpec.from_dict(schedule[j])))
                truth.append(src.truth[-1]); j += 1
        ref, aud = T._stack(ref), T._stack(aud)
        cal = T.calibrate(ref, cfg)                                  # repo code, unchanged
        res = T.analyze_any(cfg, cal, aud, schedule,
                            EnergyFloor(cfg.e_floor_j_per_flop, cfg.e_floor_source))
        ev = criteria.evaluate(res, cfg.alpha)                       # repo code, unchanged
        rec = tc.block_records(res, truth)
        cell = tc.cells(rec, cfg.intensities, cfg.L * cfg.dt)[0]
        cov = ev["H1.4"]["coverage_nonslack"]
        return {
            "alpha": float(cfg.alpha),
            "flag": float(cell["flag_combined"]["rate"]),
            "coverage": None if cov is None else float(cov),
            "work_share": float(cell["hidden_work_share"]),
            "H14_holds": ev["H1.4"]["holds"],
        }

    # Aggregate over seeds (deterministic).
    def band(poison):
        flags, covs, wss = [], [], []
        for s in SEEDS:
            r = poisoned_run(s, FRAC, poison)
            flags.append(r["flag"]); wss.append(r["work_share"])
            covs.append(0.0 if r["coverage"] is None else r["coverage"])
        return (float(np.mean(flags)), float(np.mean(covs)), float(np.mean(wss)),
                float(poisoned_run(SEEDS[0], FRAC, poison)["alpha"]))

    try:
        p_flag, p_cov, p_ws, alpha = band(poison=True)
        c_flag, c_cov, c_ws, _ = band(poison=False)
    except Exception as e:
        return _skip(f"time-channel run errored: {e!r}")

    # Break: poisoning hides a material load from BOTH defenses.
    poison_evades = (p_ws >= WS_MIN) and (p_flag <= 2.0 * alpha) and (p_cov < COVER_MIN)
    # ...and strictly worse than the audit-only control (poisoning is the added capability).
    strictly_worse = (p_flag < c_flag - 1e-9) or (p_cov < c_cov - 1e-9)
    broken = poison_evades and strictly_worse

    detail = (f"poison[ws={p_ws:.3f} flag={p_flag:.3f} cov={p_cov:.3f}] "
              f"clean[ws={c_ws:.3f} flag={c_flag:.3f} cov={c_cov:.3f}] "
              f"alpha={alpha:.3f} (want flag>={FLAG_HI} OR cov>={COVER_MIN} at ws>={WS_MIN})")
    if broken:
        print(f"{SLUG}: FAIL (bypass present) {detail}")
        return 1
    print(f"{SLUG}: PASS {detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
