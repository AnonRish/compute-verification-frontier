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

## Known evasions

Some non-AI kernels score above every training trace, so TPR at 1% FPR is 0.0%. The cross-signal bound is wrong-signed on this corpus: inference draws half the NVML power of training at the same AC swing, so a large swing does not bound power from below.
