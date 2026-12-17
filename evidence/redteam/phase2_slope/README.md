# Phase 2: slope-anchored busy floor (TC-POISON-SLOPE)  `[SIMULATED_ONLY]`

Everything here ran on the simulated H100-class GPU of `packages/pilot/src/closure/timechannel.py` (`TraceModel`).
No GPU was used, and the anchors are simulated. The registered H1.4 of the v4 pre-registration is unchanged: the files
it rests on are frozen (FREEZE_v4) and still poisonable through the slope. What is new is a secondary analysis that a
future pre-registration could make primary.

## The gap

The H1.4 time bound subtracts a floor: the least busy time the verified work needs. Since Step 4.4 the floor's
zero-work level is fixed at 0 (R03). Its slope is still fitted on the reference blocks. A hidden load that runs in
the reference blocks whenever the verifier asks for work, and pauses at level 0 (`idle_gated`), inflates that slope.
The floor then explains the same load away in the audit blocks. With hidden share 0.2 the bound covered only 19-23%
of hidden blocks, and nothing was flagged.

## The check (`packages/pilot/src/closure/slope_anchor.py`)

1. **An anchor the operator does not control**, schema `cvf.slope-anchor/1`
   ([`packages/contracts/schemas/slope_anchor/slope_anchor.schema.json`](../../../packages/contracts/schemas/slope_anchor/slope_anchor.schema.json)),
   from one of two sources:
   - a sealed reference calibration: the verifier's own runs of a unit of the same SKU at 3 or more known-FLOP load
     levels, attested;
   - the vendor's peak throughput.
2. **Fail-closed validation.** The anchor is refused if it is missing or null, has unknown fields, has a digest other
   than the pinned one, is simulated in a real run, has fewer than 3 points, has levels that do not increase, has
   `busy_s` above the duration, or has tolerances outside their ranges. There are 24 malformed cases in the tests. The
   evaluation also refuses on a clock-regime mismatch, on reference windows without a requested level, without level-0
   windows, or without an anchored level. Nothing falls back to the fitted slope.
3. **Anchored floor.** Per window, the floor is min(fitted floor, cap × verified units), where cap is the anchor's
   least busy seconds per unit × (1 − tol_busy). With no anchor, the code reproduces the frozen `ub_floor` exactly
   (unit test).
4. **Per-level checks** against the anchor, on the trial's own reference windows:
   - busy seconds per unit above tol_busy → flagged;
   - that excess bringing under 50% of the least power an anchored verified busy second draws → flagged as an inflated
     counter, or a load that also runs at level 0;
   - energy per unit above tol_energy without a busy excess → flagged as a co-running load.

The tolerances (tol_busy 0.05, tol_energy 0.10) and the 50% power share were fixed before the sweep. They were not
tuned on it.

## Results

[`slope_anchor_sweep.py`](slope_anchor_sweep.py) ran with seeds 101-105, both clock regimes and hidden share 0.2: 70
trials, each scored against 6 anchors. The output is [`sweep.json`](sweep.json) and [`sweep.log`](sweep.log). The
hidden-share 0.04 run is [`sweep_frac0.04.json`](sweep_frac0.04.json). δ is the reference unit's throughput relative to
the trial unit's (+ means the reference is faster).

| Condition | Registered H1.4 coverage (unlocked / locked) | Anchored coverage, δ = 0 | Flagged, δ = −5% … +5% | Vendor peak: coverage, flagged |
|---|---|---|---|---|
| honest (no hidden load) | n/a | n/a | 0/5 for δ ≤ +3%; **4/5 and 5/5 false alarms at δ = +5%** | n/a, 0/5 |
| control (audit blocks only) | 1.000 / 1.000 | 1.000 | 0/5 for δ ≤ +3% | 1.000, 0/5 |
| always_on (R03) | 1.000 / 1.000 | 1.000 | 5/5 (attributed as counter or level-0 load) | 1.000, 0/5 |
| **idle_gated** | **0.217 / 0.194** | **1.000** | **5/5 at every δ** | 1.000, 0/5 |
| work_prop | 1.000 / 1.000 | 1.000 | 5/5 at every δ | 1.000, 0/5 |
| mimic_overlap | 1.000 / 1.000 | 1.000 | 0/5 for δ ≤ 0 | 1.000, 0/5 |
| busy_spoof (counter inflated in reference blocks) | 0.232 / 0.228 | 1.000 | 5/5, attributed to the counter | 1.000, 0/5 |
| work_prop at share 0.04 | 1.000 / 1.000 | 1.000 | 0/5 at δ = −5%; 4/5 (unlocked) and 0/5 (locked) at δ = 0; 5/5 at δ ≥ +3% | 1.000, 0/5 |

Coverage figures are means over the 5 seeds. The lowest single-trial anchored coverage was 0.95, exactly the H1.4
threshold. It came from one seed of `idle_gated` and one of `busy_spoof`, both locked at δ = −5% (reference 5% slower
than the trial unit); their means were 0.99.

[R08](../regressions/R08_timechannel_slope_poison.py) failed before the module existed and passes with it:
[`R08_before.log`](R08_before.log), [`R08_after.log`](R08_after.log).

## What this does not show

- **No hardware.** The anchor and the trial run on the same trace model. Real unit-to-unit spread at locked clocks is
  unmeasured. The false alarms at δ = tol_busy show that tol_busy has to be set from such a measurement.
- **Trust assumption TA-SLOPE**, in [`../RESIDUALS.md`](../RESIDUALS.md): a representative and attested reference
  unit, a trusted busy counter (TA-BUSY), and the anchor's digest pinned before any data exist. PREREGISTRATION_v4 pins
  no anchor.
- **A work-proportional load below tol_busy goes unflagged.** The bound still covers it.
- **Co-running inside the verified kernels is not flagged** at δ ≤ 0 (`mimic_overlap`).
- **The vendor-peak anchor restores the bound but cannot detect anything.**
