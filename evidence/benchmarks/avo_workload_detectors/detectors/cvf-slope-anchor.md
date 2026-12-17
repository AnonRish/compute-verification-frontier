# cvf-slope-anchor

- Channels: GPU telemetry: NVML busy time and energy per 1 s window, with the declared work units of each window
- Needs: a sealed reference calibration of the same SKU at three or more known-FLOP load levels (trust assumption TA-SLOPE), or the vendor peak rate
- Status: implemented; scored in simulation only

## Method

Caps the busy seconds each verified work unit may account for at the anchor's slowest reference rate, per window, and compares busy and energy per unit level by level against the anchor.

## Assumptions

The anchor is honest and from the same SKU; a reference unit faster than the trial's by the busy tolerance raises false alarms (5% in the sweep).

## Results

| Scenario | Level | False alarm rate | Detection rate | Smallest detectable fraction | Notes |
|---|---|---|---|---|---|
| calibration slope poisoning `idle_gated`, hidden work 0.2 of capacity (time channel, unlocked clocks) | A1 | 0/5 honest trials flagged | 5/5 trials flagged | not measured at this fraction | sealed reference anchor, same SKU (delta 0) [SIMULATED_ONLY] |
| calibration slope poisoning `work_prop`, hidden work 0.2 of capacity (time channel, unlocked clocks) | A1 | 0/5 honest trials flagged | 5/5 trials flagged | not measured at this fraction | sealed reference anchor, same SKU (delta 0) [SIMULATED_ONLY] |
| calibration slope poisoning `work_prop`, hidden work 0.04 of capacity (time channel, unlocked clocks) | A1 | 0/5 honest trials flagged | 4/5 trials flagged | not established at 0.04 | sealed reference anchor, same SKU (delta 0) [SIMULATED_ONLY] |
| calibration slope poisoning `idle_gated`, hidden work 0.2 of capacity (time channel, locked clocks) | A1 | 0/5 honest trials flagged | 5/5 trials flagged | not measured at this fraction | sealed reference anchor, same SKU (delta 0) [SIMULATED_ONLY] |
| calibration slope poisoning `work_prop`, hidden work 0.2 of capacity (time channel, locked clocks) | A1 | 0/5 honest trials flagged | 5/5 trials flagged | not measured at this fraction | sealed reference anchor, same SKU (delta 0) [SIMULATED_ONLY] |
| calibration slope poisoning `work_prop`, hidden work 0.04 of capacity (time channel, locked clocks) | A1 | 0/5 honest trials flagged | 0/5 trials flagged | not established at 0.04 | sealed reference anchor, same SKU (delta 0) [SIMULATED_ONLY] |

## Known evasions

`mimic_overlap` is not flagged at delta <= 0. At 4% hidden work, `work_prop` goes unflagged at delta -5% (evidence/redteam/phase2_slope/README.md).
