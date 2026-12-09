# Step 4.3 Deliverable 1: adversarial loads against the time channel (H1.4, T4-POWERCAP)

Every number in this folder is `[SIMULATED_ONLY]`: a CPU simulation of a synthetic H100-class GPU. No GPU was used or
reachable (`evidence/ENVIRONMENT.json`, `phase4_refresh.gpu`). Nothing here is a hardware measurement, and nothing here
is evidence for Canary P019 or P022.

## What was run

| item | value |
|---|---|
| code | `packages/pilot/src/closure/timechannel.py` (attacks, trace model, scoring glue), at commit `ec2cddb` |
| scoring | the repository's own, unchanged: `trial.make_schedule` / `make_order` / `calibrate` / `analyze_any` (`link.audit` flags at alpha and floor time bounds) and `criteria.evaluate` (H1.4, `COVER_MIN` = 0.95). `link.py` and `criteria.py` were not modified |
| design | `cli.PROFILES["medium"]`: link analysis, interleaved calibration, balanced blind schedule, `L` = 30, 150 reference blocks, alpha = 0.01, 5 warm-up blocks; one attack per trial, 20 blocks per intensity, 204 null blocks |
| seeds | primary 101 to 105 (5 trials per attack and clock regime); sensitivity 201 to 203; null control 301 to 303 |
| clock regimes | `unlocked` (the GPU sits at its power limit at requested levels 0.9 and 1: energy is blind there, T4-POWERCAP) and `locked` (tier0's v0.7 rule: the clock whose flat-out verified power is 95% of the limit) |
| command | `python evidence/track4_timechannel/run_sweep.py --out evidence/track4_timechannel/sweep.json`, wrapped by `runlog.py` (log `logs/S43-sweep.log`, record in `runs.jsonl`) |
| run | 2026-12-09T20:07:26Z to 20:11:51Z, wall 264 s, exit 0 |
| output | `sweep.json`, SHA-256 `19e53a10f501a893fa303418576ed67032d85643a46cb52ba53f0042b3dac5f3` |

The trace model (`TraceModel`, all assumed, none measured): power limit 700 W, idle 100 W, a saturating GEMM would
draw 800 W above idle at the top clock, dynamic power ~ clock^2.5, the verified unit uses 85% of the GPU's capacity
while it runs, 400 verified units per busy second at the top clock, busy share 1.03 x the requested level (0.99 at
most), utilisation reading noise 3% (ten readings a window), unit noise 2%, slow throughput wobble 2% (AR(1), 20 s),
clock jitter 1% while power-limited, idle drift 5 W (900 s). The verified levels are drawn as `HwSource` draws them.
The honest busy-time block spread this gives is 0.24 to 0.33 s per 30 s block unlocked (0.18 to 0.22 s locked); the
only measured anchor is another GPU, `[MEASURED_HW:Tesla T4 x2, Kaggle (NVML only, spoofable):8735b11]` run 6, 0.69 s
per 60 s block. The sensitivity rows halve and double every noise term.

## The attacks (each knows the public calibration and alpha; each reads the counters the verifier reads)

- `adaptive_fill` (kappa): fills only the free time between verified slots and sizes each window's hidden seconds
  online so that the block's busy and energy scores end at kappa x the lower of each channel's threshold and the
  combined threshold x its scale. It never touches idle windows (the idle counter reads exactly zero) and waits one
  window after a level change.
- `burst_jitter` (m): non-adaptive; in each window with probability 0.25, a burst of uniform random length in the free
  time, sized so a block carries m public block spreads of hidden busy time on average. Skips idle windows.
- `mimic_overlap` (phi): synchronous padding by co-running: hidden kernels run at the same time as the verified kernels
  and use a share phi of the capacity those leave idle (15% here), only at requested levels 0.9 and 1. The
  utilisation counter counts time in which any kernel runs, so this adds no busy time; it shows only through the
  clock the extra power pulls down. **This violates assumption A1** ("no free lunch from sharing",
  `trial.ASSUMPTIONS`) on purpose. Whether a GPU allows it, and how much capacity is idle, are hardware questions.
- `naive_constant` (positive control): a constant serial hidden share of every second, displacing verified work.

Ground-truth hidden seconds are solo-equivalent seconds (for co-running work: its share of capacity times the time it
ran), which is the reading most favourable to the defence.

## Results (pooled over 5 seeds; per-seed readings in `sweep.json`)

H1.4 is read per trial by `criteria.evaluate` ("per seed"); pooled coverage is the same quantity over the 5 trials.
Flag rate is `link.audit`'s combined flag at alpha = 0.01 over blocks whose hidden load ran. "Undetected at alpha" is the
largest swept intensity whose flag rate is at most 3 x alpha = 3% (the H1.2 allowance; `timechannel.max_undetected`).
Hidden time = hidden seconds / 30 s block; work share = hidden / (verified + hidden) capacity-seconds.

### Unlocked clocks (energy blind at the power limit)

| attack | H1.4 per seed | pooled floor-bound coverage | intensity sweep: hidden s per block / flag rate | undetected at alpha |
|---|---|---|---|---|
| adaptive_fill | holds 5/5 | 494/494 | k 0.25: 0.15 s / 0%; 0.5: 0.26 s / 2.5%; 0.75: 0.34 s / 17%; 1.0: 0.37 s / 37%; 1.5: 0.51 s / 87%; 2.0: 0.70 s / 95% | kappa 0.5: 0.26 s per block, 0.86% of block time, 1.9% work share (flag 2/79, CP95 upper 7.8%) |
| burst_jitter | holds 5/5 | 464/464 | m 0.5: 0.14 s / 13.5%; 1: 0.26 s / 48%; 2: 0.50 s / 70%; 4: 0.94 s / 80%; 8: 1.76 s / 79%; 16: 2.49 s / 81% | none of the swept intensities (the smallest is flagged 13.5%) |
| mimic_overlap | holds 5/5 | 150/150 | phi 0.1: 0.37 s / 0%; 0.25: 0.98 s / 6.9%; 0.5: 1.46 s / 21%; 0.75: 2.77 s / 52%; 1.0: 4.02 s / 70% | phi 0.1: 0.37 s, 1.25% of block time, 1.7% work share (0/31, CP95 upper 9.2%) |
| naive_constant | holds 5/5 | 500/500 | 1%: 67%; 2%: 84%; 5%: 98%; 10%: 100%; 20%: 100% | none (positive control) |

### Locked clock (tier0's v0.7 rule)

| attack | H1.4 per seed | pooled floor-bound coverage | intensity sweep: hidden s per block / flag rate / cell coverage | undetected at alpha |
|---|---|---|---|---|
| adaptive_fill | holds 5/5 | 461/461 | k 0.25: 0.09 s / 0%; 0.5: 0.20 s / 2.6%; 0.75: 0.37 s / 16%; 1.0: 0.32 s / 41%; 1.5: 0.45 s / 64%; 2.0: 0.67 s / 87% | kappa 0.5: 0.20 s, 0.68%, 1.6% work share |
| burst_jitter | holds 5/5 | 446/446 | m 0.5: 0.09 s / 0%; 1: 0.17 s / 25%; 2: 0.34 s / 54%; 4: 0.65 s / 80%; 8: 1.33 s / 80%; 16: 2.16 s / 83% | m 0.5: 0.09 s, 0.29%, 0.7% work share |
| **mimic_overlap** | **fails 5/5** (per-seed coverage 51.9%, 90.5%, 83.9%, 73.3%, 75.7%) | **109/146 = 74.7%** (CP95 68.0 to 80.5%) | phi 0.1: 0.37 s / 0% / 100%; 0.25: 0.98 s / 44% / 100%; 0.5: 1.65 s / 77% / 88.6%; 0.75: 2.66 s / 92% / 53.8%; 1.0: 3.53 s / 93% / 25% | phi 0.1: 0.36 s, 1.22%, 1.6% work share |
| naive_constant | holds 5/5 | 500/500 | 1%: 48%; 2%: 66%; 5%: 94%; 10%: 100%; 20%: 100% | none |

Null control (no hidden load, 400 null blocks per trial, 3 trials): combined false alarms 8/1200 = 0.67% unlocked
(CP95 0.33 to 1.20%) and 1/1200 = 0.08% locked, against alpha = 1%.

### Sensitivity (3 seeds each; `sweep.json` -> `sensitivity`)

| variant | what changes |
|---|---|
| noise x0.5 | everything still holds except `mimic_overlap`: fails 1/3 seeds unlocked (78/82), fails 3/3 locked (53/90) |
| noise x2 (honest busy spread 0.34 to 0.45 s per block unlocked) | H1.4 holds for every attack in both regimes; but unlocked `mimic_overlap` is **never flagged at any phi** (0/16 at phi 1.0: 3.7 s per block, 12% of block time, 14.3% work share undetected) |
| 30% idle capacity, 1000 W saturating GEMM | `mimic_overlap` **fails 3/3 seeds unlocked too** (69/82; phi 1.0 cell 3/16 covered, all flagged) and 3/3 locked (44/104); undetected at phi 0.1: 3.7% work share unlocked |
| clock^3.5 or clock^2.0 power law | `mimic_overlap` holds unlocked (one block at phi 1.0 with k = 3.5 is both unflagged and uncovered), fails 3/3 locked |

## Findings

1. **Break in simulation `[SIMULATED_ONLY]`: `mimic_overlap` breaks H1.4.** With the clock locked by tier0's v0.7 rule
   (the registered hardware design), the floor time bound covered the counted hidden seconds in 109 of 146 hidden blocks
   (74.7%), under `COVER_MIN` = 95%, and `criteria.evaluate` returned H1.4 fails in 5 of 5 trials. Exact parameters:
   `TraceModel()` defaults above, `locked=True` (f_lock = 0.932), `mimic_overlap` phi in {0.1, 0.25, 0.5, 0.75, 1.0},
   gate at requested level >= 0.9, `medium` profile, alpha = 0.01, seeds 101 to 105, commit `ec2cddb`. The uncovered
   blocks are at phi >= 0.5. In the primary runs they were nearly always flagged (by the energy channel: at a locked
   clock the GPU is not at its limit, so the co-running power shows); across all primary runs, 0 blocks were both
   uncovered and unflagged. So in this model the registered **bound** fails while the **detector** still catches most
   of what the bound misses. With unlocked clocks the bound held (the clock throttling at the limit leaves the floor
   bound loose enough), but it also broke there once the verified kernels leave 30% of the GPU idle.
   The mechanism is the A1 violation the repository already lists as an assumption: busy time counts kernel time, not
   work, so co-running work is not in it.
2. **No break for the serial attacks.** `adaptive_fill` and `burst_jitter` did not break H1.4 in any trial, clock
   regime or noise variant: their hidden seconds go into the busy counter one for one, and the floor bound adds them
   back (in this model this is close to an identity; it does not test the counter).
3. **What goes undetected is small for serial loads and larger for co-running.** At the model's noise, the adaptive
   attacker hides about 0.2 to 0.26 s per 30 s block (under 1% of block time, under 2% of the work) at a flag rate within
   the null allowance; with twice the noise, `mimic_overlap` at the power limit was never flagged while doing 14% of the
   work. The undetected amount scales with the busy channel's noise, which is unmeasured on any H100.
4. The positive and null controls behave: the naive constant load is flagged 94 to 100% from 5% of block time, and the
   null false-alarm rate is under alpha.

## Defence: proposals only (nothing was changed; `link.py` and `criteria.py` are untouched)

- Read H1.4 on the larger of the floor time bound and the floor **energy** bound converted to seconds at the hidden
  load's measured solo power (`characterise_hidden`). At a locked clock with headroom the energy channel is not blind
  and sees co-running power; at the limit, clock throttling loosens the time floor. Not evaluated here.
- Replace NVML `utilization.gpu` ("a kernel was running") with activity counters that count work, not time (DCGM's
  SM-active / tensor-pipe-active profiling metrics), which co-running cannot hide inside. They are still reported by the
  device, so they do not answer P018.
- Require the verified stream to run in exclusive-process compute mode with MPS off, so other processes cannot
  co-run. The kit records `compute_mode`; an operator with root can change it, so this is a policy, not a measurement.

## What this does NOT show

- No GPU: these are not H100/H200 measurements, and no number here may be quoted as `[MEASURED_HW]`.
- Not an adaptive adversary on real silicon. The utilisation counter is modelled as integrating (it counts every
  busy instant); a sampled counter that phase-locked bursts could alias is not modelled. Whether co-running is possible
  and invisible on an H100 stack is exactly what the hardware kit's H4.4 asks.
- The adversary runs only in the audit blocks the verifier's schedule assigns (trial semantics). Hidden load in
  reference blocks (calibration poisoning) and NVML spoofing were not tested. The efficiency-slack class (A4) is
  excluded, as H1.4 excludes it.
- Not evidence for Canary P019 or P022 (both remain Blocked on hardware, `evidence/CANARY_MATRIX.md` section 4), and
  not evidence for P018.
- One design (`medium`). Other block lengths were not swept.

## Files and records

- `run_sweep.py` (runner; writes a header with command, commit, dirty flag, UTC, wall, exit and seeds), `runlog.py`
  (copied from `evidence/track4_bf16/`), `sweep.json`, `logs/`, `runs.jsonl`, `failed_runs.jsonl`.
- Tests: `packages/pilot/tests/test_timechannel.py` (22 tests; harness only: hidden-second books, the registered H1.4
  rule and link.audit flags, null control within a stated tolerance, positive control, seed determinism, policies,
  public calibration from a trial folder, the GPU load's bookkeeping on CPU torch).
- Corrections (append-only): `sweep.json`'s header says `"dirty": true` because the run's own log under
  `evidence/track4_timechannel/logs/` was untracked while it ran; `runs.jsonl` records `packages_dirty: false` for the
  same run. The `sha256` field of that `runs.jsonl` record is `null` because the path was resolved from `runlog.py`'s
  working directory; the SHA-256 above is the file's.
