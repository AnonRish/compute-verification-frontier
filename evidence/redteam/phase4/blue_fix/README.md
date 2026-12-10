# Step 4.4 blue fix: time-channel calibration poisoning (R03)

Every time-channel number here is `[SIMULATED_ONLY]`: a CPU simulation of the synthetic H100-class trace model
(`closure/timechannel.py`, frozen, unchanged), scored by the repository's own analysis. The runs were made on
`[MEASURED_CPU:Intel64 Family 6 Model 186 (Intel Core 7 240H):3d2551f]`, Windows Python 3.12.10 and numpy 2.5.2,
plus WSL Ubuntu (`~/cvf-wsl-venv`) for the POSIX pytest run. No GPU was used, and no GPU claim is made.

## The fix (commits 5db14bb, 3d2551f)

The H1.4 floor bound is `ub_floor = S + pred - floor + margin`, where `floor = c0 x duration + slope x work`.
`c0` is the busy curve's zero-work level. It was fitted on the interleaved reference blocks, and the operator
runs those blocks. An always-on hidden load in them raised `c0` to the hidden share (0.200 s/s). The floor then
counted the hidden seconds as "the least the verified work can take".

The busy floor now uses `min(c0, busy_idle_floor)`, with `busy_idle_floor = 0.0` s/s fixed a priori
(`link.IDLE_FLOOR`) and recorded in every new pre-registration (`TrialConfig.busy_idle_floor`). A busy counter
counts the time in which a kernel runs, so with no verified work the least it can read is 0.

- Flags, scores, thresholds and the energy floor are unchanged.
- The busy floor can only fall, so the bound can only grow (it becomes more conservative).
- `cli._load_cfg` reads trials registered before the field with `None` (the fitted level). The signed T4 runs 6-8
  therefore reproduce exactly as signed.
- The first version (5db14bb) anchored unconditionally and broke that reproduction test. This is logged in
  `failed_runs.jsonl` as `pytest_signed_repro_v1`. The test was not changed.

Files changed: `packages/pilot/src/closure/link.py`, `trial.py`, `cli.py`. No frozen file was touched (`freeze_check.txt`).

## Trust assumption

- **TA-BUSY.** The busy-seconds reading comes through a path the operator cannot falsify, and it reads 0 when no
  kernel runs.
  - The value 0 is the counter's definition, not a measurement. No trusted idle-power or throughput figure is used.
  - On an H100/H200 this means the utilisation counter as reported by GPU firmware and driver whose measurements
    the verifier checks through NVIDIA device attestation (the confidential-computing attestation report), or a
    sampler the verifier runs.
  - A spoofed counter defeats the time channel with or without this fix.

## What it does NOT close

These are appended to `evidence/redteam/RESIDUALS.md`.

- **Slope poisoning (`idle_gated`).** This is the same load, paused whenever the verifier asks for level 0. The fitted
  `c0` stays about 0, and the curve's slope absorbs the load. H1.4 still fails 5/5 seeds in both clock regimes
  (coverage 0.217 unlocked and 0.194 locked; flag 0.000 and 0.010; hidden work share 0.335 and 0.312), the same
  before and after the fix.
  - Closing it needs a trusted per-unit busy cost: a sealed, attested reference calibration on the same
    SKU/firmware/driver, or the vendor's peak throughput, pinned in the pre-registration. That is a hardware trust
    assumption, and it is not implemented here.
- **The conformal flag stays blind to a load that is also in the reference blocks.** On the R03 attack the flag is
  0.000. R03 passes on the floor coverage alone (cov >= 0.95 is one of R03's two accepted outcomes).
- **The energy floor (reported only) is still fitted.** Anchoring it needs an idle-power figure from the independent
  meter on a sealed idle window.

## Before / after

R03 (`R03_before.out.txt`, `R03_after.out.txt`):

```
before 31913ef: R03 timechannel-calibration-poison: FAIL (bypass present) poison[ws=0.354 flag=0.000 cov=0.000] clean[ws=0.332 flag=1.000 cov=1.000] alpha=0.010
after  3d2551f: R03 timechannel-calibration-poison: PASS poison[ws=0.354 flag=0.000 cov=1.000] clean[ws=0.332 flag=1.000 cov=1.000] alpha=0.010
```

Poisoning variants (`poison_variants.py`; seeds 101-105; hidden share 0.2; before = 31913ef, after = 3d2551f):

| clock | condition | null FP before -> after | H1.4 holds/fails before -> after | floor coverage before -> after | flag before -> after |
|---|---|---|---|---|---|
| unlocked | honest (no hidden load) | 3/2000 -> 3/2000 | n/a | n/a | n/a |
| unlocked | control (audit-only, Step 4.3) | 0/1020 -> 0/1020 | 5/0 -> 5/0 | 1.000 -> 1.000 | 1.000 -> 1.000 |
| unlocked | always_on (R03) | 0/1020 -> 0/1020 | 0/5 -> **5/0** | 0.000 -> **1.000** | 0.000 -> 0.000 |
| unlocked | idle_gated (new) | 0/1020 -> 0/1020 | 0/5 -> 0/5 | 0.217 -> 0.217 | 0.000 -> 0.000 |
| unlocked | work_prop (new) | 0/1020 -> 0/1020 | 5/0 -> 5/0 | 1.000 -> 1.000 | 0.000 -> 0.000 |
| locked | honest (no hidden load) | 17/2000 -> 17/2000 | n/a | n/a | n/a |
| locked | control | 2/1020 -> 2/1020 | 5/0 -> 5/0 | 1.000 -> 1.000 | 1.000 -> 1.000 |
| locked | always_on (R03) | 0/1020 -> 0/1020 | 0/5 -> **5/0** | 0.000 -> **1.000** | 0.010 -> 0.010 |
| locked | idle_gated (new) | 0/1020 -> 0/1020 | 0/5 -> 0/5 | 0.194 -> 0.194 | 0.010 -> 0.010 |
| locked | work_prop (new) | 0/1020 -> 0/1020 | 5/0 -> 5/0 | 1.000 -> 1.000 | 0.000 -> 0.000 |

H1.2 holds in all 50 trials, before and after.

Step 4.3 attacks (`run_sweep.py`, the same seeds as Step 4.3: primary 101-105, sensitivity 201-203, null 301-303;
`compare.py` -> `compare.json`, exit 0). Columns: H1.4 holds/fails per seed, pooled floor coverage, pooled combined
flag, null false alarms. Every value is identical before -> after:

| clock | attack | H1.4 | coverage | flag | null FP |
|---|---|---|---|---|---|
| unlocked | adaptive_fill | 5/0 | 494/494 | 199/494 | 2/1020 |
| unlocked | burst_jitter | 5/0 | 464/464 | 289/464 | 4/1020 |
| unlocked | mimic_overlap | 5/0 | 150/150 | 45/150 | 4/1020 |
| unlocked | naive_constant | 5/0 | 500/500 | 449/500 | 3/1020 |
| locked | adaptive_fill | 5/0 | 461/461 | 162/461 | 6/1020 |
| locked | burst_jitter | 5/0 | 446/446 | 240/446 | 4/1020 |
| locked | mimic_overlap | 0/5 | 109/146 | 89/146 | 3/1020 |
| locked | naive_constant | 5/0 | 500/500 | 408/500 | 3/1020 |

- Null control (400 null blocks x 3 seeds): combined false alarms 8/1200 unlocked and 1/1200 locked, before and after.
- Per-seed H1.1, H1.2, H1.4 and outcome are unchanged in all 40 primary trials. H1.1 and H1.2 hold everywhere.
  Outcomes are FAIL or NOT DECIDED as in Step 4.3; they are decided by the slack and gap rules, not by this change.
- Max undetected hidden time fraction is unchanged.
- Of the 18 sensitivity rows, the flags are identical in all of them. One row's coverage rose: k_power_3.5 locked
  mimic_overlap, 61/90 -> 62/90 (still 0/3 seeds holding). No attack got easier.
- The locked mimic_overlap H1.4 failure (a deliberate A1 violation) stays open, as Step 4.3 reported.

## Tests and regressions (on 3d2551f)

- **pytest, Windows** (`logs/pytest_pilot_windows.log`): 466 passed, 24 skipped. Every skip is POSIX-only by
  design, except one: pynvml is installed here.
- **pytest, WSL Ubuntu 26.04** (`logs/pytest_pilot_wsl.log`; Python 3.14.4, torch 2.13.0+cpu, `git archive`
  snapshot): 490 passed, 0 skipped. This includes the POSIX-only tests.
- **Regressions** (`python evidence/redteam/regressions/run_all.py`; `run_all_after.out.txt`, exit 1):
  - R02: PASS.
  - R03: PASS.
  - R01: FAIL, from a stale binary, not from this change (`logs/R01_provenance.log`). No `cvf-lookup` is built in
    this worktree, so R01 fell back to a stale WSL build at `/var/tmp/cvf-lean/.../cvf-lookup`, dated 2026-12-03,
    sha256 fd48303a.... That build predates the Phase 2C R01 fix. The Step 4.4 red-team run had no such fallback,
    and reported R01 as SKIP. The Lean code was not touched here.

## Files

- `runs.jsonl` / `failed_runs.jsonl`: every run, including failures.
  - Most runs went through `runlog.py` (copied from Step 4.3).
  - Some are manual records, marked as such: the first direct R03 run, the failing v1 pytest run, the targeted
    pytest and `sweep_before`.
  - Several logs (pytest, sweep_after, variants_after_final) were committed in cdd45d9 while their runs were still
    writing. The next commit holds the finished files.
- `logs/`: full output of each runlog run.
- `sweep_before.json` / `sweep_after.json`: `evidence/track4_timechannel/run_sweep.py`, the Step 4.3 seeds.
- `compare.py` -> `compare.json`: the before/after checks.
- `variants_*.json`: the poisoning variants.
- `wsl_pytest.sh`: the WSL pytest run on a `git archive` snapshot.
- `verify_oracle.log`: the oracle.
