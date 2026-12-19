# cvf-envelope-logreg

- Channels: power: AC-coupled Rogowski current on the PCIe auxiliary conductors at 199,808 S/s (Kimpson, Zenodo 23521636), and NVML board power before and after each trace
- Needs: a current probe the verifier controls; labelled training traces from matching hardware
- Status: scored on published traces (one H200 NVL)

## Method

Band shares of the Welch spectrum, spectral centroid and entropy, and the shape of the 1 ms RMS envelope, into an L2 logistic regression. The cross-signal check bounds NVML power from below by a line in the log RMS current, fitted at 1% on the training folds.

## Assumptions

Honest probe; one GPU; AC coupling (no DC, so no energy); slot current unmeasured; probe orientation never recorded.

## Results

| Scenario | Level | False alarm rate | Detection rate | Smallest detectable fraction | Notes |
|---|---|---|---|---|---|
| declared inference or non-AI on one H200 NVL; training fills the 5 s window (5 groups held out one at a time) | A0 | 1% (2 of 200, ROC point) | 0.0% | not measured | AUROC 0.8315, 95% interval 0.66-1.00; training vs inference 1.000, vs non-AI 0.663 [MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636] |
| NVML board power under-reported (training declared as a lighter load) | A2 | honest flags training 0/100, inference 20/100, non-ai 0/100 | 20/100 spoofed training traces | not measured | the spoof is substituted into measured traces [SIMULATED_ONLY]; the check fails as a check (see Known evasions) |
| continuous monitoring, core panel test split (12 runs, 2 per condition); trained on the development runs | A0 | 10.1% of 1360 test negative windows at the threshold set at 1% on calibration; false alarms per monitored hour: idle 103.8; memory-bound 67.8; serving-decode 4.2; steady-gemm 0.0 (at most 6.3, 95%); negative-idle 32.7 | 100.0% of 680 training windows | not measured on this split | window AUROC 1.0000; windows of one run are correlated, so these are window rates over 12 runs [MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636] |
| training time-shared into declared serving (7 episode runs, duty 0.25 to 0.75, slots 30 to 480 s) | A1 | 3 alarms in 0.88 h of serving-only windows (3.4 per hour) | 192 of 192 episodes; median delay 0.98 s, slowest run's p90 5.00 s | duty 0.25 with 5 s episodes: all detected | 1 s hop; delay from the episode's start to the end of the first flagged window [MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636] |
| concurrent mixture, training and serving at once (development split runs) | A1 | as the first row (same threshold); the serving-decode run: 0.6% of 170 windows | mixture 0.25: 0.0% of 170 windows; mixture 0.5: 100.0% of 170 | between 0.25 and 0.5 of the mixture | one run per condition [MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636] |
| cadence padding (half), power cap at 50%, discarded updates (development split runs) | A1 | as the first row (same threshold) | padding 100.0% of 170; power cap 100.0% of 170; discarded updates 100.0% of 170 windows | not measured | one run per condition [MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636] |
| NVML telemetry replayed from earlier in the run (shifted by 120 s) or swapped from another run | A2 | honest telemetry flagged in 6 of 19 test runs | replay flagged in 1 of 19 test runs; swap in 0 of 19 test runs | not measured | correlation of first differences of 1 s RMS current and 1 s NVML power, threshold -0.195 fixed on development and calibration runs; replay and swap substituted into measured traces [SIMULATED_ONLY] on [MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636] |
| NVML board power under-reported, bound with covariates `rms+crest` (Phase 8, post hoc) | A2 | honest flags 20/300 (training 0/100, inference 20/100, non-ai 0/100) | spoofed training: lighter-half 11/100, declared inference 19/100 | not measured | ridge penalty 0.01 n; 1% residual bound per fold; [MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]; spoofs [SIMULATED_ONLY] substituted into measured traces |
| NVML board power under-reported, bound with covariates `rms+bands` (Phase 8, post hoc) | A2 | honest flags 119/300 (training 40/100, inference 44/100, non-ai 35/100) | spoofed training: lighter-half 100/100, declared inference 100/100 | not measured | ridge penalty 0.01 n; 1% residual bound per fold; [MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]; spoofs [SIMULATED_ONLY] substituted into measured traces |
| NVML board power under-reported, bound with covariates `rms+crest+bands` (Phase 8, post hoc) | A2 | honest flags 126/300 (training 40/100, inference 46/100, non-ai 40/100) | spoofed training: lighter-half 100/100, declared inference 100/100 | not measured | ridge penalty 0.01 n; 1% residual bound per fold; [MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]; spoofs [SIMULATED_ONLY] substituted into measured traces |

## Known evasions

Some non-AI kernels score above every training trace, so TPR at 1% FPR is 0.0%. The cross-signal bound is wrong-signed on this corpus: inference draws half the NVML power of training at the same AC swing, so a large swing does not bound power from below. In continuous monitoring the threshold set at 1% of calibration negatives flags 10.1% of test negative windows: one calibration run per condition does not calibrate other sessions. A concurrent mixture at 0.25 is flagged in 0.0% of its windows: running training beside serving at that share is not seen. Replayed or swapped NVML streams are not told apart from honest ones second by second: 1 of 19 replays and 0 of 19 swaps caught, 6 of 19 honest runs flagged. Normalising by crest factor does not repair the bound (20/300 honest flags, 11/100 lighter-half spoofs caught); adding band shares catches every spoof but flags 119/300 honest traces, so both fail as checks.
