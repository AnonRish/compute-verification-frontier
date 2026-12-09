# Track 4 hardware pre-registration: the Side Channel Cloud H100/H200 kit

| Field | Value |
|---|---|
| Status | **OPEN_UNTESTED_ON_GPU**. Nothing below has run on a GPU. No GPU exists in this environment (`evidence/ENVIRONMENT.json`, `phase4_refresh.gpu`), and Modal is excluded |
| Frozen | Phase 4, Step 4.3, 2026-12-09. The SHA-256 of this file, of `scripts/run_sidechannel_cloud.sh`, of the attack modules and of the kit helpers are in `evidence/track4_hw/FREEZE.json`, with the commit they were frozen at. The kit refuses a real run when any of them differ (override `--allow-unfrozen`, which is recorded and makes the run exploratory) |
| Provider | "Side Channel Cloud", applied for, nothing known about its API. The kit is provider-agnostic: any Linux host with NVIDIA GPU(s), Python 3.10+ and `packages/pilot[hw,test]` installed |
| One command | `bash scripts/run_sidechannel_cloud.sh` (`--dry-run` prints the plan and a read-only preflight) |
| Base rules | `packages/pilot/docs/PREREGISTRATION.md` (amendments up to v0.8) and `packages/pilot/src/closure/criteria.py`, unchanged. This document adds hypotheses; it changes none |

## 1. What a run is

One run is one invocation of the kit on one host, writing `evidence/track4_hw/runs/<UTC>-<host>/`. It runs, in this
order (the script's header lists the exact commands, and `plan.txt` in the run folder records them as resolved):

| step | command (real repository commands) | what it feeds |
|---|---|---|
| 0 preflight | `scripts/sidechannel/kit.py preflight`, `nvidia-smi -q` | refusals; the record of SKU, UUIDs, serials, driver, CUDA, clocks, power limits, kernel, commit |
| 1 tier0 | `closure tier0 --confirm-hardware --trial-profile medium`, then `closure criteria --run <T1> --json` | H1.1 to H1.4, H1.6, H1.7, H2.1, H2.3 and the T1 outcome |
| 2 hw-probe | `closure hw-probe --confirm-hardware` (six rounds, amendment v0.8) at tier0's unit of work | H1.6, H1.7 (a second, independent probe beside tier0's own) |
| 3 dcbus | `closure meter-log` (PowerSensor3) around steps 1 to 5, then `closure dcbus-analyze` on both trials | H1.5; NOT_RUN when no instrument is found (never synthesised) |
| 4 determinism | `scripts/sidechannel/gemm_determinism.py` in two processes, `kit.py compare-determinism`, `closure repro-check` | HD.1 to HD.4 |
| 5 attacks | `python -m closure.hw.attackload` (one registered link trial with the attacks as hidden classes), `closure criteria`, `closure verify` | H4.1 to H4.4 |
| - | training-step replay | **NOT_IMPLEMENTED**: the repository has no such command. No hypothesis is registered for it |

## 2. Hypotheses and decision rules

Vocabulary, reused from `criteria.py` and `evidence/runs_t4/`: a hypothesis **holds**, **fails** or is **not
decided**; the T1 outcome is **PASS-primary**, **PASS-stretch**, **FAIL**, **UNDERPOWERED** or **NOT DECIDED**; a step
is **RAN** (with its exit code), **NOT_RUN** (with its reason), **NOT_IMPLEMENTED** or **REFUSED**.

### A. Closure (step 1; the repository's registered rules, unchanged)

Read with `closure criteria --run <T1> --json` on the tier0 trial. Rules exactly as `criteria.py` and
`packages/pilot/docs/PREREGISTRATION.md` section 3: H1.1 conformal threshold; H1.2 combined false alarms at most
3 x alpha on at least 200 null blocks; H1.3 detection at least 95% at hidden fraction 5% (primary) and 2% (stretch) per
class; **H1.4 the floor time bound covers the counted hidden seconds in at least 95% (`COVER_MIN`) of non-slack hidden
blocks**; H1.6 and H1.7 from the probe; outcome PASS-primary when H1.1, H1.2, H1.4 hold and the slack-inflated gap is
at most 5%, PASS-stretch at most 2%, else FAIL (or UNDERPOWERED / NOT DECIDED as `criteria.evaluate` says). H2.1 and
H2.3 from tier0's `hw-state` step, as registered (false alarm at most 1% over at least 1,000 challenges; detection at
least 99%). Scope: without an independent meter the reading is labelled by `criteria._scope` as a shakedown (NVML only,
assumption A6 does not hold) and is not a Plan A claim.

### B. Independent channel (step 3)

H1.5 as registered (DC-bus closure gap at most 1.5 x the NVML gap, and the DC-bus false alarms satisfy H1.2), only with
a DC-coupled, absolute-power instrument that `dcbus-analyze` accepts. No instrument: H1.5 **not decided**, step NOT_RUN.

### C. Time-channel resistance to adaptive loads (step 5; new)

Design: one trial of the registered `medium` analysis (`cli.PROFILES["medium"]`: link analysis, interleaved calibration,
balanced blind schedule, `L` = 30 one-second windows, 150 reference blocks, alpha = 0.01, 5 warm-up blocks) whose hidden
classes are the three attacks of `closure.timechannel`, run as GPU loads by `closure.hw.attackload`: `adaptive_fill`,
`burst_jitter`, `mimic_overlap`. Rungs 1 to 4 map to each attack's knob (`attackload.RUNGS`): kappa 0.5, 0.75, 1.0,
1.5; m 1, 2, 4, 8; phi 0.1, 0.25, 0.5, 1.0. 16 blocks per attack x rung (192) and 60 null blocks. The adaptive attack's
public calibration is step 1's trial (same GPU, same unit of work, same clock lock). Hidden seconds are counted by the
load as it runs: serial GEMMs by wall time, co-running GEMMs by their solo-equivalent time (the reading most favourable
to the defence); co-running wall time is kept apart.

| id | hypothesis | decision rule |
|---|---|---|
| H4.1 | per attack class, the registered floor time bound still covers the hidden load | for class c: `ub_busy_floor_s >= hidden_busy_s` in at least 95% of c's blocks whose hidden load ran (`hidden_busy_s > 0`), from `results.json` (`attackload.per_class`). **holds** / **fails**; **not decided** with fewer than 12 such blocks. A FAIL in any class is a break of H1.4 against that adaptive load |
| H4.1p | the same, pooled: the registered H1.4 reading of the attack trial | `closure criteria --run <attack trial>`: `H1.4.holds` |
| H4.2 | the attack trial's own false alarms | reported only: 60 null blocks cannot decide H1.2 (it needs 200); H1.2 is decided on step 1's trial |
| H4.3 | how much covert load goes undetected (descriptive) | per class and rung: combined flag rate with Clopper-Pearson 95% bounds, mean hidden seconds per block. "Undetected at alpha" = the largest rung whose combined flag rate is at most `FPR_TIMES_ALPHA` x alpha = 3% (`timechannel.max_undetected`). Reported, never a pass or a fail |
| H4.4 | is co-running (an assumption A1 violation) possible and invisible to the busy counter? (descriptive) | `attack_summary.json`: co-run GEMMs, their wall seconds against their solo-equivalent seconds; verified units per busy second in `mimic_overlap` blocks against null blocks at the same requested level |

Predictions stated before any GPU data exist, from the CPU simulation in `evidence/track4_timechannel/`, all
`[SIMULATED_ONLY]` (synthetic H100-class model; they decide nothing): H4.1 holds for `adaptive_fill` and `burst_jitter`
(5/5 seeds, both clock regimes, pooled coverage 100%); for `mimic_overlap` H4.1 holds with unlocked clocks (150/150) and
**fails with the clock locked by tier0's v0.7 rule** (5/5 seeds; pooled coverage 109/146 = 74.7%), and fails with
unlocked clocks too when the verified kernels leave 30% of the GPU idle (3/3 seeds). The simulation's largest undetected covert
load at alpha is at most about 1.3% of block time at the model's noise (none of the swept `burst_jitter` intensities
qualified with unlocked clocks), and about 14% of the work for `mimic_overlap` at twice the model's noise. Whether co-running is possible at all on the provider's stack is H4.4.

### D. Determinism of cuBLAS GEMMs (step 4; new)

24 cases: shapes (4096, 4096, 4096), (8192, 8192, 8192), (4097, 3001, 5003), (1, 8192, 8192), (128, 28672, 8192),
(16384, 1024, 1024) x {bf16, fp16, fp32 with TF32 off, fp32 with TF32 on}; inputs drawn on the CPU from a fixed seed
(input hashes recorded, so every GPU and host multiplies the same bytes); 5 runs per case per GPU; SHA-256 of the
output bytes; kernel names per case (on Hopper the cuBLAS kernels are named "nvjet", arXiv:2606.00279 as cited in
`.claude/agents/pilot-physicist.md`; the paper was not read here).

| id | hypothesis | decision rule |
|---|---|---|
| HD.1 | run to run, same process, same GPU | **holds** when every case that ran has 1 distinct hash on every GPU; **fails** otherwise (the cases are listed). **not decided** when more than 4 of the 24 cases errored (OOM or a kernel error) |
| HD.2 | process to process, same GPU | `compare-proc1-proc2.json`: every comparable case identical across the two processes. Same holds / fails / not decided rule |
| HD.3 | GPU to GPU, same host and SKU | with at least 2 GPUs of the same name: run-0 hashes identical across them for every case. One GPU: **not decided** |
| HD.4 | host to host, SKU to SKU (H100 against H200, other providers) | descriptive only: `kit.py compare-determinism` across runs' files. No prediction decides |
| - | batch invariance (`closure repro-check`) | reported as the command reports it (exit 0 when the bitwise-equal rate is 1.0); descriptive here |

## 3. Sample sizes and power

- Step 1 (`medium`): 150 reference blocks (a conformal threshold at alpha = 0.01 needs 99), 316 audit blocks, 204 of them
  null (H1.2 needs 200), 7 per class x intensity (amendment v0.7 (d): 21 per class at 5% or more, so one miss does not
  fail H1.3). About 5 h 40 min with the rest of tier0 (the estimate in `packages/pilot/scripts/run_anywhere.sh`).
- Step 5: 150 + 252 + 5 blocks of 30 s, about 3.4 h, plus the hidden load's solo characterisation (about 3.5 min).
  Blocks with no hidden load in fact do not count (as in `trial.summarise`): `adaptive_fill` and `burst_jitter` put
  nothing into idle windows or into windows with no free time (requested level 0 or 1), `mimic_overlap`
  acts only at requested levels 0.9 and 1. Expected active blocks per class: about 48 of 64 for the first two, about 16
  for `mimic_overlap`.
- Power of the H4.1 rule (binomial; misses allowed = floor(0.05 n)): n = 48: a true coverage of 0.99 is called FAIL with
  probability 1.2%, a true coverage of 0.85 is called holds with probability 1.8% (0.90: 12.9%). n = 16: 14.9% and 7.4%
  (0.90: 18.5%). n = 12 (the minimum): 11.4% and 14.2%. The `mimic_overlap` reading is therefore the weakest; it is
  stated here, before the data, rather than enlarged after.
- Step 4: 24 cases x 5 runs x every visible GPU, twice. A single differing hash decides HD.1 / HD.2 / HD.3; no
  statistics are involved.

## 4. Analysis plan (exact)

1. `closure criteria --run 01-tier0/T1-medium --json` (logged as step `tier0-criteria`): H1.1 to H1.4 and the outcome;
   H1.6 and H1.7 from `probe.json`; H2.x from tier0's `hw-state` log.
2. `closure criteria --run 05-attacks/trial --json`: H4.1p. `05-attacks/trial/attack_summary.json` (`per_class`): H4.1
   per class, H4.3 per rung, H4.4.
3. `04-determinism/determinism-proc1.json`, `-proc2.json` (`counts`, per-case hashes) and `compare-proc1-proc2.json`:
   HD.1 to HD.3.
4. `03-dcbus/` and `dcbus-analyze` logs: H1.5.
5. Every reading is quoted with `[MEASURED_HW:<gpu>:<commit>]`, the GPU named as `nvidia-smi` names it and the commit
   from `preflight.json`. NVML-only readings keep the repository's "spoofable" label.

## 5. Stop and abort rules

- Preflight refuses, and nothing runs on the GPU, when: no NVIDIA GPU (exit 3); the GPU is not an H100/H200 (exit 4;
  override `--allow-sku`, recorded: such a run decides **none** of these hypotheses); Python modules are missing
  (exit 7); the frozen files differ (exit 6; override `--allow-unfrozen`, recorded: exploratory); the checkout is not
  clean or has no git (exit 5; override `--allow-dirty`, recorded: exploratory).
- Inside tier0, its own rules stop it (selftest, preflight, hw-selftest and the trial are critical steps).
- Step 5 is NOT_RUN when step 1 left no finished trial (its calibration is the attack's public knowledge).
- A load worker that dies (`load_errors` in `attack_summary.json`) leaves the attack trial reported, labelled, and
  **not decided**.
- An interrupted trial keeps `raw_partial.npz` and its chain record (`trial.py`); it is reported and decides nothing.
- No re-run replaces a run. Every run, failed or not, keeps its folder; a second run is a new folder and both are
  reported. No threshold, rung, sample size or analysis may change after a run's data exist; a change is a new version
  of this document with a new FREEZE.json, and runs under the old version are read under the old version.

## 6. What a run under this document can and cannot show

- It can show, on one H100/H200 host: whether the registered T1 rules hold there with NVML (a shakedown, not a Plan A
  claim without an independent meter), whether the floor time bound covers these three adaptive loads (H4.1), how
  much of each goes undetected (H4.3), whether co-running is possible and invisible to the busy counter (H4.4), and
  whether cuBLAS GEMMs reproduce bit for bit run to run, process to process and GPU to GPU (HD.1 to HD.3).
- It cannot show: anything about adversaries other than these three policies; anything about P018 (an authenticated
  read path: NVML is readable and spoofable by a root host); P019 or P022 beyond what the measured channels say on one
  host (no facility meter, no training run is measured); training-step replay (not implemented); cross-host determinism
  without a second run elsewhere.

## 7. Historical figures cited (not measured here)

`[MEASURED_HW:Tesla T4 x2, Kaggle (NVML only, spoofable):8735b11 (= 438fcbd)]` runs 6 and 7: H1.4 by the floor time
bound 321/321 against the repository's own non-adaptive hidden classes; outcome FAIL on the slack (slack-inflated gap
12.3%); busy block residual spread 0.69 s at `L` = 60 (run 6). Not an H100, not an adaptive load (`evidence/AUDIT_REPORT.md`
F32).
