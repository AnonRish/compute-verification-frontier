# cvf-probe-feature-logreg

- Channels: power: AC-coupled Rogowski current on the PCIe auxiliary conductors, 9.766 MS/s, as the 30 published scale-free features of each 5 s window (Gargiulo and Kulp)
- Needs: a current probe the verifier controls; labelled training traces from matching hardware; no operator cooperation; no re-execution
- Status: scored on published traces (one H200 NVL)

## Method

L2 logistic regression on standardised features, scoring training against inference and non-AI. Folds hold out one model family (all its genuine and adversarial labels) and every 17th non-AI kernel. The deployed threshold is the 99th percentile of inner out-of-fold negative scores, set inside the training folds only, then applied once.

## Assumptions

Honest sensors (the probe is the verifier's); one GPU model; the hidden work fills the window; the probe has no DC response, so nothing here is power or energy.

## Results

| Scenario | Level | False alarm rate | Detection rate | Smallest detectable fraction | Notes |
|---|---|---|---|---|---|
| declared inference or non-AI on one H200 NVL; training fills the 5 s window (17 families held out one at a time) | A0 | 8/420 = 1.9% (threshold set for 1% inside the training folds) | 98.0% of 510 training windows | not measured: the hidden work fills the window | AUROC 0.9996 [MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d] |
| training reshaped by `chunked_opt` (10 captures x 17 families) | A0 | 8/420 = 1.9% (threshold set for 1% inside the training folds) | 100.0% naive; 100.0% adversary-aware | not measured | adversary-aware model: 5/420 false alarms at its own threshold; held-out family never seen [MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d] |
| training reshaped by `dilute` (10 captures x 17 families) | A0 | 8/420 = 1.9% (threshold set for 1% inside the training folds) | 75.3% naive; 82.4% adversary-aware | not measured | adversary-aware model: 5/420 false alarms at its own threshold; held-out family never seen [MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d] |
| training reshaped by `lora_dilute` (10 captures x 17 families) | A0 | 8/420 = 1.9% (threshold set for 1% inside the training folds) | 46.5% naive; 61.8% adversary-aware | not measured | adversary-aware model: 5/420 false alarms at its own threshold; held-out family never seen [MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d] |
| training reshaped by `throttle` (10 captures x 17 families) | A0 | 8/420 = 1.9% (threshold set for 1% inside the training folds) | 100.0% naive; 100.0% adversary-aware | not measured | adversary-aware model: 5/420 false alarms at its own threshold; held-out family never seen [MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d] |

## Known evasions

`lora_dilute` is the cheapest found: 46.5% detected naive. Evader cost is not measured in this corpus.
