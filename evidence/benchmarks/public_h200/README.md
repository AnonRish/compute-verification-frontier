# Workload detection on published H200 traces: results

Written by `benchmarks/public_h200/` (method, caveats and the evasion map are in
[its README](../../../benchmarks/public_h200/README.md)). Raw data was read from `data_cache/` (git-ignored) and is
not in this repository. Each JSON pins the dataset revision, the code commit and the SHA-256 of the script that
wrote it.

**Tree state.** The runs used a working tree on top of `6683dd2`, with the Phase 3 scripts present but not yet
committed. `commit` in each JSON is therefore the parent commit, not the code that ran. The code is pinned by
`script_sha256`, which equals the SHA-256 of the script as committed in the Phase 3 commit. Re-running the
commands in the benchmark README on that commit reproduces the files.

| File | Dataset | Tag |
|---|---|---|
| `features_eval.json`, `features_eval.log` | `simgar/h200-power-workload-traces-10MHz_5s` @ `bcd3f8d` (feature tables only) | `[MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d]` |
| `kimpson_replication.json`, `kimpson_replication.log` | Zenodo 23521636 v1.0.0, `results-replication.tar` | `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]` |

**Both corpora are AC-coupled Rogowski current on the PCIe auxiliary conductors of one H200 NVL: no DC, so no
power or energy.** The NVML power read beside the Kimpson traces is the board's own software figure.

## Headline numbers

| | Gargiulo and Kulp (930 + 680 windows) | Kimpson replication (300 windows) |
|---|---|---|
| AUROC, training against the rest | 0.9996 [0.9986, 1.0] | 0.8315 [0.66, 1.0] |
| TPR at 1% FPR | 0.990 (ROC point); 0.980 deployed, at 8/420 = 1.9% realised FPR | 0.000 |
| TPR at 0.1% FPR | not resolvable (420 negatives); 0.955 at zero observed false positives | not resolvable (200 negatives) |
| False alarms per hour | not measured (separate captures) | not measured here; the continuous recordings are the `monitor` run, below |
| Latency | 5 s window + 25 us scoring | 5 s window + 107 ms feature extraction |
| Weakest evasion | `lora_dilute`: 46.5% naive, 61.8% adversary-aware | n/a |
| Cross-signal check | n/a | **FAIL as a check**: 20/100 honest inference flagged, 20/100 spoofed training caught |

## Not yet run: continuous monitoring and the NVML replay check

`eval_kimpson.py monitor` and `eval_kimpson.py cross` need the core-panel, episode and negative recordings, about
27 GB. When the Phase 3 commit was made, about 1.5 GB of the panel runs and 4 GB of the negative split had been
downloaded and checked. These two runs (false alarms per monitored hour, episode detection delay, the
cadence-padding, concurrent-mixture and discarded-update conditions, and the replay and swap check) are
**not run**. They will be added in a later commit with their own logs. Nothing in this folder is an estimate of them.
