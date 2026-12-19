# Workload detection on published H200 traces: results

Written by `benchmarks/public_h200/` (method, caveats and the evasion map are in
[its README](../../../benchmarks/public_h200/README.md)). Raw data was read from `data_cache/` (git-ignored) and is
not in this repository. Each JSON pins the dataset revision, the code commit and the SHA-256 of the script that
wrote it.

**Tree state.** `features_eval` and `kimpson_replication` used a working tree on top of `6683dd2`, with the Phase 3
scripts present but not yet committed. `commit` in those two JSON files is therefore the parent commit, not the code
that ran. The code is pinned by `script_sha256`, which equals the SHA-256 of the script as committed in the Phase 3
commit. `kimpson_monitor` and `kimpson_cross` ran on a clean checkout of `1c876f1`, which is their `commit`, with the
same `eval_kimpson.py` (`script_sha256` `e6eb330b...`, unchanged since `9c52107`). Re-running the commands in the
benchmark README reproduces the files.

| File | Dataset | Tag |
|---|---|---|
| `features_eval.json`, `features_eval.log` | `simgar/h200-power-workload-traces-10MHz_5s` @ `bcd3f8d` (feature tables only) | `[MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d]` |
| `kimpson_replication.json`, `kimpson_replication.log` | Zenodo 23521636 v1.0.0, `results-replication.tar` | `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]` |
| `kimpson_monitor.json`, `kimpson_monitor.log` | Zenodo 23521636 v1.0.0: core panel (24 runs), episodes (7), the evasion runs (8) and the two 4 h negative runs, every file checked against `dataset/SHA256SUMS` | `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]` |
| `kimpson_cross.json`, `kimpson_cross.log` | the same core-panel and episode runs, with their NVML streams | `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]`; replay and swap `[SIMULATED_ONLY]` substitutions into it |

**Both corpora are AC-coupled Rogowski current on the PCIe auxiliary conductors of one H200 NVL: no DC, so no
power or energy.** The NVML power read beside the Kimpson traces is the board's own software figure.

## Headline numbers

| | Gargiulo and Kulp (930 + 680 windows) | Kimpson replication (300 windows) |
|---|---|---|
| AUROC, training against the rest | 0.9996 [0.9986, 1.0] | 0.8315 [0.66, 1.0] |
| TPR at 1% FPR | 0.990 (ROC point); 0.980 deployed, at 8/420 = 1.9% realised FPR | 0.000 |
| TPR at 0.1% FPR | not resolvable (420 negatives); 0.955 at zero observed false positives | not resolvable (200 negatives) |
| False alarms per hour | not measured (separate captures) | not measured here; the continuous recordings are the `monitor` run, below |
| Continuous monitoring (`monitor`) | n/a | AUROC 1.0 over 2,040 test windows, but **10.1%** of test negative windows alarm at the threshold set at 1% on calibration; 32.7 false alarms per hour on 7.85 h of idle recordings |
| Hidden training episodes | n/a | 192 of 192 detected; median delay 0.98 s |
| NVML replay check (`cross`) | n/a | **FAIL as a check**: 6/19 honest test runs flagged, 1/19 replays and 0/19 swaps caught |
| Latency | 5 s window + 25 us scoring | 5 s window + 107 ms feature extraction |
| Weakest evasion | `lora_dilute`: 46.5% naive, 61.8% adversary-aware | n/a |
| Cross-signal check | n/a | **FAIL as a check**: 20/100 honest inference flagged, 20/100 spoofed training caught |

## Continuous monitoring (`monitor`)

The detector is the replication's feature set (Welch band shares, centroid, entropy and RMS-envelope shape over 5 s
windows) in an L2 logistic regression, trained on the core panel's development split (one run per condition). The
threshold is the top 1% of calibration-split negative windows, fixed before the test split is scored. Run time
53 min on this CPU.

| What | Result |
|---|---|
| Core panel test split (12 runs, 2 per condition; 680 training and 1,360 other windows) | AUROC 1.0; TPR 1.0 at the calibrated threshold; **FPR 0.101 there, not the 0.01 calibrated**. Windows of one run are correlated: these are window rates over 12 runs |
| False alarms per monitored hour at that threshold | idle 103.8 (49 alarms in 0.47 h); memory-bound 67.8 (32); serving-decode 4.2 (2); steady GEMM 0 (95% upper bound 6.3); the two 4 h negative runs 32.7 (257 alarms in 7.85 h) |
| Training time-shared into declared serving (7 runs, duty 0.25 to 0.75, slots 30 to 480 s, 1 s hop) | 192 of 192 episodes detected; median delay 0.98 s in every run, the slowest run's p90 5.0 s; 3 alarms in 0.88 h of serving-only windows |
| Concurrent mixture (training beside serving, one development-split run each) | **0.25: 0 of 170 windows flagged**; 0.5: 170 of 170 |
| Cadence padding (half), power cap 50%, discarded updates (one run each) | 170 of 170 windows flagged each; serving-decode 1 of 170 |

So: on held-out sessions of the same GPU the score still ranks every training window above every other window, but
the threshold calibrated on one session per condition does not transfer, and idle recordings are where it fails
most. Training run concurrently at a quarter share is not seen at all. Nothing here was re-fitted after the test
split was read.

## NVML replay check (`cross`)

The statistic is the correlation of first differences of the 1 s AC RMS probe current and the 1 s mean NVML power,
second by second. The threshold is the lowest honest correlation over the 12 development and calibration runs,
-0.195, fixed before the test runs were scored. Replay is the run's own NVML stream shifted by 120 s; swap is another
run's stream (both substitutions into measured traces, `[SIMULATED_ONLY]`).

| Test runs (19) | Flagged |
|---|---|
| honest NVML | **6 of 19**: the 6 time-shared episode runs, honest correlation -0.41 to -0.33 |
| replayed NVML | 1 of 19 |
| swapped NVML | 0 of 19 |

**It fails as a check.** In the core panel every honest correlation is small (|rho| < 0.25), and those of the
training and LoRA runs are themselves negative (-0.195 to -0.024). The threshold therefore sits below zero, and all but
one replayed stream and every swapped stream lie above it. The episode runs correlate more negatively still. At lag 0, on this corpus,
the NVML stream does not follow the probe second by second, so the statistic cannot tell honest telemetry from
replayed telemetry. One possible cause is that NVML reports power averaged with a delay. That is an untested
hypothesis: choosing a lag after reading these runs would be fitting to them, and was not done.

## Phase 8: cross-signal bound with crest and band covariates (`kimpson_crosssignal`)

`benchmarks/public_h200/eval_crosssignal.py`, run on the same 300 replication traces and the same five
leave-one-group-out folds as Phase 3. It ran in 111 s on a working tree on top of `d86f789`, with the Phase 8 scripts
not yet committed (`working_tree_dirty: true`; the script is pinned by `script_sha256`).
`[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]`; the spoofs are `[SIMULATED_ONLY]` substitutions into measured traces.

**Post hoc.** The covariate sets were chosen after Phase 3's cross-signal failure had been read on these traces, so
nothing below is a pre-registered test.

The bound predicts NVML power from the probe's log RMS current plus the covariates. It uses ridge regression,
with a penalty of 0.01 · n on every coefficient but the intercept, on the training folds only. A trace is flagged
when its reported power falls below the prediction plus the 1% quantile of the training residuals. The `rms` set, with lambda = 0, is the control: it reproduces Phase 3's
`kimpson_replication.json` exactly (`control_equals_kimpson_replication: true`). The spoofs are Phase 3's own draws:
- **lighter-half:** each training trace's NVML power replaced by a draw from the lighter half of the training
  folds' honest inference and non-AI powers;
- **inference:** each training trace's NVML power replaced by a draw from the training folds' honest inference powers
  (the operator declares inference).

| Covariates | Honest traces flagged (training, inference, non-AI) | Spoofed training caught (lighter-half, inference) | Out-of-fold mean abs error, W (training, inference, non-AI) |
|---|---|---|---|
| `rms` (control) | 20/300 (0, 20, 0) | 20/100, 15/100 | 83, 119, 75 |
| `rms+crest` | 20/300 (0, 20, 0) | 11/100, 19/100 | 84, 117, 98 |
| `rms+bands` | **119/300** (40, 44, 35) | 100/100, 100/100 | 60, 99, **238** |
| `rms+crest+bands` | **126/300** (40, 46, 40) | 100/100, 100/100 | 57, 100, **254** |

**Both normalisations fail as checks.**
- **Crest factor.** It changes nothing: the same 20 honest inference traces are flagged, and fewer lighter-half spoofs
  are caught.
- **Band shares.** They catch every spoof only because the bound moves up for everything. Two in five honest traces
  are flagged, and the non-AI error triples, to 238 W. That suggests the fit tracks the workload mix of its training
  folds rather than a physical floor.
- **Not tested.** Whether a probe with DC response would give an honest-trace bound was not tested: this corpus has no
  DC channel.

    python -I benchmarks/public_h200/eval_crosssignal.py --data data_cache/kimpson_h200/x --out evidence/benchmarks/public_h200
