# Workload detection on published H200 traces: results

- **Problem.** Can a current probe on an H200's auxiliary power conductors tell hidden training from declared
  inference or non-AI work, including training shaped to evade? Two published corpora, re-analysed on CPU inside
  held-out folds.
- **Check it.** `cd benchmarks/public_h200 && python fetch.py simgar && python eval_features.py --data
  ../../data_cache/simgar_h200 --out <dir>` (every command is in the
  [benchmark README](../../../benchmarks/public_h200/README.md)).
- **Biggest limitation.** One H200 NVL and an AC-coupled probe: no DC, so no power or energy. At its 1% threshold
  this repository's logistic-regression monitor (not Kimpson's own detector) alarms on 10.1% of negative windows, and
  diluted LoRA stays open (Phase 8, below).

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
| `dilute_eval.json`, `dilute_eval.log` (Phase 8; run 1, interrupted: `dilute_eval.run1_FAILED_interrupted_exit4.log`) | `simgar/h200-power-workload-traces-10MHz_5s` @ `bcd3f8d` (feature tables only) | `[MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d]` |
| `kimpson_oneclass.json`, `kimpson_oneclass.log` (Phase 18, run 2, `2547d42`) | the monitor's runs and one more, `panel-serving-prefill` | `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]` |
| `kimpson_oneclass.run1_cb275dc.MIXED_DAYS.json`, `.log` (Phase 18, run 1) | the same. **Not evidence about the detector:** our script had the calibration day and a test day mixed up | `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]` |
| `kimpson_crosssignal.json`, `kimpson_crosssignal.log` (Phase 8) | Zenodo 23521636 v1.0.0, `results-replication.tar` | `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]`; the spoofs `[SIMULATED_ONLY]` |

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

**This is not Kimpson's detector.** The 10.1% false-alarm rate and the 0 of 170 concurrent windows belong to this
repository's baseline: a supervised logistic regression, trained on labelled training windows. Kimpson's own paper on
this corpus (arXiv:2611.29982 v1) uses a one-class check fitted only to declared work. With a complete reference
(decode, prefill and idle in the fit), its section 3.1 reports test false-positive rates of 0.6% on decode and 0.1%
on idle, 100% of co-location windows detected (development data) and all 188 scored episodes of the test day.
Section 3.2 shows it failing silently when the reference is incomplete or corrupt:
- with a decode-only fit and idle in the threshold set, it detects 0% of co-location and misses all 188 episodes,
  with no alarm on declared decode;
- at alpha = 5%, adding 18 training windows to the 340 calibration windows takes its detection of the unthrottled
  run to zero.

These figures are the paper's, read on 2026-12-19. Phase 18 re-implements the detector (next section).

## Kimpson's one-class check, re-implemented (`oneclass`, Phase 18)

`benchmarks/public_h200/eval_oneclass.py`, at `2547d42`, in 126 minutes on this CPU (finished on 31 December 2026 at 10:13 UTC, by the log's file time; later runs record their start). It learns declared work only: decode, prefill
and idle recordings of the development days. No code of the paper was read or run. The features' formulas are not in the
paper. They were worked out from their names and from ten of the 300 five-second traces for which the dataset publishes
the values. This run recomputes all 300 rows first: the largest relative difference is 8e-13.

| Complete reference | Paper | Here, seed 0 | Here, seeds 0 to 19 |
|---|---|---|---|
| Threshold | 0.629 | 0.631 | 0.622 to 0.641 |
| Declared decode windows flagged, test day | 0.6% | 2 of 340 (0.6%) | 0.6% |
| Declared idle windows flagged, test day | 0.1% | 4 of 5994 (0.1%) | 0.1 to 0.2% |
| Training beside serving at 25% and 50%, windows flagged (a development day) | 100% | 100.0% and 100.0% | 100.0% and 100.0% |
| Alarms on declared decode, in 0.475 h | 0 | 0 | 0 |
| Alarms on declared idle, in 8.35 h | 1 | 0 | 0 to 2 |
| Hidden training episodes seen, of 188 | 188 | 188 | 188 |
| Episodes that begin with the alarm already on | 47 | 47 | 46 to 47 |
| Median delay | 3.0 s | 3.0 s | 3.0 to 4.0 s |

| Smaller reference | Paper | Here, seed 0 | Here, seeds 0 to 19 |
|---|---|---|---|
| **No prefill:** declared prefill windows flagged | 100% | 100.0% | 100.0% |
| Declared idle windows flagged | not given | 0.1% | 0.0 to 0.1% |
| **Decode alone,** for the fit and the threshold: threshold | 0.569 | 0.569 | 0.566 to 0.586 |
| Declared idle windows flagged | 100% | 100.0% | 100.0% |
| Training beside serving at 25% and 50%, windows flagged | 100% | 100.0% and 100.0% | 100.0% and 100.0% |
| Episodes that begin with the alarm already on, of 188 | 164 | 164 | 134 to 165 |
| **Decode alone for the fit, idle added to the threshold:** threshold | 0.786 | 0.786 | 0.771 to 0.795 |
| Training beside serving at 25% and 50%, windows flagged | 0% | 0.0% and 0.0% | 0.0% and 0.0% |
| Episodes seen, of 188 | 0 | 0 | 0 to 187 |
| Alarms on declared decode | 0 | 0 | 0 |
| Alarms on declared idle | 0 | 0 | 0 to 1 |
| Declared idle windows flagged | not given | 0.0% | 0.0% |

- **Agreement.** For the complete reference the paper's figure lies within the range of our twenty seeds in 10 of 10 comparisons.
- **A forest that has not seen idle can hardly tell idle windows apart.** It gives the 5,994 idle windows of the test day only 244 different scores
  (seed 0). With idle added to the threshold the paper reports no alarm on idle and no episode seen. Of our twenty seeds, 19 raise no alarm on idle and 14 see no episode.
- **What to compare.** Our logistic regression above, set to 1%, flags 10.1% of the windows without training on the
  same test day, and 0 of 170 windows with training beside serving at 25%. It learned from training as well; this check did not.
  The two rates are not comparable: the 10.1% counts steady GEMM and memory-bound runs as windows without training, and this
  check flags 340 of 340 windows of each.
- **What it does not show.** One GPU, one probe, and one recording for each share of training. The paper used one fixed
  seed and does not give it, so the last column shows how much the seed matters.
- **Run 1 was wrong, and the mistake was ours.** At `cb275dc` the script set the threshold on a recording of the test day and
  tested on one of the calibration day. It flagged 30.3 to 37.3% of the idle windows. The counts and the hours were the same, so
  no check noticed. The script now compares its lists with the dataset's index and refuses any other split.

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

## Phase 8: diluted LoRA, nonlinear and three-class detectors, and pooling over captures (`dilute_eval`)

`benchmarks/public_h200/eval_dilute.py`, run 2. It ran alone, on a clean checkout of `9257788`
(`working_tree_dirty: false`), in 1,997 s with OpenBLAS limited to 8 threads. Run 1 was interrupted (exit 4, no
output) and is kept as `dilute_eval.run1_FAILED_interrupted_exit4.log`.
`[MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d]`

**Fixed before any result.** The four detectors, the two training modes, both pooling rules and their thresholds
were written into the script before run 1, and neither run printed anything before run 2 ended. The control (`lin2`,
naive and adversary-aware) equals `features_eval.json` in all 13 values compared; the script stops if it does not.

- **Folds and thresholds.** As in Phase 3: 17 model families held out one at a time, with every 17th non-AI kernel.
  The 1% threshold is set inside the training folds only.
- **Detectors.** `quad` adds the 465 squares and pairwise products of the 30 standardised features. `3` is
  multinomial over training, inference and non-AI, scored by the log-odds of training.
- **Training modes.** Naive trains on genuine windows only. Adversary-aware also trains on the other 16 families'
  adversarial windows, labelled training.

**Single windows, at the deployed 1% threshold.** "Upper" is the one-sided 95% Clopper-Pearson bound on the
false-alarm rate.

| Detector | Training | AUROC | Training windows caught | False alarms (95% upper) | `lora_dilute` caught | `dilute` caught |
|---|---|---|---|---|---|---|
| `lin2` (control) | naive | 0.9996 | 98.0% | 8/420 (3.4%) | 46.5% | 75.3% |
| `lin2` (control) | adversary-aware | 0.9950 | 88.4% | 5/420 (2.5%) | 61.8% | 82.4% |
| `quad2` | naive | 0.9998 | 99.4% | 1/420 (1.1%) | 44.1% | 65.9% |
| `quad2` | adversary-aware | 0.9944 | 82.0% | 9/420 (3.7%) | 32.9% | 50.6% |
| `lin3` | naive | 0.9991 | 96.7% | 0/420 (0.7%) | 44.7% | 72.9% |
| `lin3` | adversary-aware | 0.9937 | 88.8% | 4/420 (2.2%) | 60.0% | 87.6% |
| `quad3` | naive | 0.9991 | 96.3% | 2/420 (1.5%) | 41.2% | 51.2% |
| `quad3` | adversary-aware | 0.9935 | 81.6% | 10/420 (4.0%) | 30.0% | 48.8% |

**Pooled over the 10 captures of a label.** There are 42 negative labels (17 inference, 25 non-AI) and 17
`lora_dilute` labels. Each Fisher test (one per n) and the CUSUM threshold h (8.38 to 8.84 across folds) were set
for 1%. CUSUM's last column also gives the median number of windows before the alarm.

| Detector | Training | n = 1: negative labels (inference, non-AI) | Fisher, n = 10: negative labels; upper | Fisher, n = 10: `lora_dilute` | CUSUM: negative labels; upper | CUSUM: `lora_dilute` (median windows) |
|---|---|---|---|---|---|---|
| `lin2` | naive | 1/42 (1, 0) | 7/42 (6, 1); 29.0% | 10/17 | 7/42 (6, 1); 29.0% | 10/17 (2) |
| `lin2` | adversary-aware | 1/42 (1, 0) | 6/42 (6, 0); 26.3% | 16/17 | 6/42 (6, 0); 26.3% | 16/17 (3) |
| `quad2` | naive | 1/42 (1, 0) | 7/42 (5, 2); 29.0% | 12/17 | 7/42 (5, 2); 29.0% | 12/17 (2) |
| `quad2` | adversary-aware | 1/42 (1, 0) | 9/42 (6, 3); 34.4% | 16/17 | 9/42 (6, 3); 34.4% | 16/17 (4) |
| `lin3` | naive | 0/42 (0, 0) | 7/42 (5, 2); 29.0% | 9/17 | 7/42 (5, 2); 29.0% | 9/17 (2) |
| `lin3` | adversary-aware | 1/42 (1, 0) | 5/42 (4, 1); 23.4% | 15/17 | 6/42 (5, 1); 26.3% | 15/17 (3) |
| `quad3` | naive | 1/42 (1, 0) | 6/42 (4, 2); 26.3% | 11/17 | 6/42 (4, 2); 26.3% | 11/17 (2) |
| `quad3` | adversary-aware | 1/42 (1, 0) | 7/42 (5, 2); 29.0% | 16/17 | 7/42 (5, 2); 29.0% | 16/17 (4) |

**Diluted LoRA stays open on this corpus at a 1% false-alarm rate.**
- **Single windows.** No nonlinear or three-class detector catches more `lora_dilute` windows than the linear
  baseline: 41.2 to 44.7% naive, against 46.5%. The degree-2 detectors lose most when trained adversary-aware (32.9%
  and 30.0%, against 61.8%). Their lower naive false-alarm counts (0, 1 and 2 of 420) come with fewer detections, not
  more.
- **Pooling.** Adversary-aware, pooling catches 15 or 16 of the 17 `lora_dilute` labels (9 to 12 naive), but it also
  alarms on 5 to 9 of the 42 negative labels: 12 to 21%, with upper bounds 23 to 34%. Each test was set for 1%, and
  at n = 1 the same tests alarm on 0 or 1 of 42. Most of the excess is inference labels (4 to 6 of 17).
- **A reading, not a test.** One explanation is that all 10 windows of a held-out negative label shift together. That
  would break the independence the pooled p-values assume.
- **Three classes.** By argmax on genuine windows, `lin3` and `quad3` score accuracy 0.947 and 0.948 (macro F1 0.931
  and 0.933). Every one of the 510 training windows is classed as training, and so are 32 and 26 of the 420 negative
  windows.
- **Caveat.** The 10 captures of a label are independent runs, each with a fresh model load, not consecutive windows
  of one session. Pooling them is therefore an optimistic model of continuous monitoring.
- **The paper's own rescue rule, not run here.** Gargiulo and Kulp (arXiv:2609.00309 v2, Appendix A.1) relabel a
  recording as training when the dip depth of its 0.5 ms RMS envelope (the lowest 20 ms rolling mean against the
  median) passes a threshold tau and more than half of that 20 ms window's spectral power lies below 10 kHz. Their
  Table 1 gives diluted LoRA detection with the rule of 90-100% (genuine detector), 98-100% (unseen strategy) and
  100% (unseen model), against 30-74%, 48-88% and 86-100% without it. With tau calibrated out of fold, the rule adds
  0.6, 2.5 and 1.4 percentage points of false alarms. This repository reads only the two published feature tables,
  which do not hold the raw current the rule needs, so it has neither run nor checked the rule. These figures are
  the paper's, read on 2026-12-19.

    cd benchmarks/public_h200 && python -I eval_dilute.py --data ../../data_cache/simgar_h200 --out <dir> --baseline ../../evidence/benchmarks/public_h200/features_eval.json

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
