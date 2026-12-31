# public_h200/: workload detection on published H200 traces

Two published corpora of one NVIDIA H200 NVL, read on a CPU. No GPU ran here. Every number below is
`[MEASURED_CPU_OVER_PUBLIC_HW:<dataset>]`: it was computed on this machine's CPU from traces someone else recorded
on their H200. The raw data stays in `data_cache/` (git-ignored). The results in
[`evidence/benchmarks/public_h200/`](../../evidence/benchmarks/public_h200/) are compact JSON, and each pins the
dataset revision and the SHA-256 of the script that wrote it.

**Both corpora measure the same thing: an AC-coupled Rogowski current probe on the PCIe auxiliary power conductors.**
It has no DC response, so neither corpus holds power or energy, and nothing here is converted into either. The probe
does not see the current through the PCIe slot. In the Kimpson corpus its orientation was never recorded. NVML board
power is a separate, software-reported source and is never derived from the current.

| File | What it does |
|---|---|
| `fetch.py` | Downloads into `data_cache/` and checks every byte. Hugging Face files are checked against the Git LFS SHA-256 of a pinned revision; Zenodo tars against the API's MD5, then every unpacked file against the archive's own `dataset/SHA256SUMS`. `--select` fetches only some runs out of a split tar, by HTTP range requests, and checks each against the same list. Standard library only |
| `eval_features.py` | Gargiulo and Kulp feature tables: training against not-training, with folds that hold out one model family at a time, evasion strategies and rate sweep |
| `eval_kimpson.py` | Kimpson corpus. `replication`: the 300 five-second traces, with this script's own features and a cross-signal check. `monitor`: continuous monitoring, giving detection delay on hidden training episodes and false alarms per monitored hour. `cross`: whether NVML power moves second by second with the probe, and whether replayed or swapped NVML streams can be told apart |
| `eval_dilute.py` | Phase 8, Gargiulo and Kulp: nonlinear (degree-2) and three-class detectors beside the linear baseline, and the pooling of the 10 captures of a label (Fisher and CUSUM), all inside the held-out folds. Its linear naive and aware runs must equal `features_eval.json`, or it stops |
| `eval_crosssignal.py` | Phase 8, Kimpson: the cross-signal bound with crest-factor and band-share covariates; its `rms` set must equal `kimpson_replication.json`'s check |
| `eval_oneclass.py` | Phase 18, Kimpson: his own kind of detector (arXiv:2611.29982), an isolation forest that learns declared work only, with his 25 features, his threshold rule and his alarm rule. The features are recomputed for his 300 published traces first, and the script stops if one value differs |
| `requirements.txt` | numpy, scipy, pyarrow (only for the parquet tables) and scikit-learn (only for `eval_oneclass.py`) |

    python fetch.py simgar
    python fetch.py kimpson --parts replication
    python eval_features.py --data ../../data_cache/simgar_h200 --out ../../evidence/benchmarks/public_h200
    python eval_kimpson.py replication --data ../../data_cache/kimpson_h200/x --out ../../evidence/benchmarks/public_h200
    python fetch.py kimpson --parts panel,negative     # the panel (23.5 GB, episodes in it) and negative (11.6 GB) tars
    python eval_kimpson.py monitor --data ../../data_cache/kimpson_h200/x --out ../../evidence/benchmarks/public_h200
    python eval_kimpson.py cross --data ../../data_cache/kimpson_h200/x --out ../../evidence/benchmarks/public_h200
    python eval_dilute.py --data ../../data_cache/simgar_h200 --out ../../evidence/benchmarks/public_h200        # Phase 8
    python eval_crosssignal.py --data ../../data_cache/kimpson_h200/x --out ../../evidence/benchmarks/public_h200  # Phase 8
    python fetch.py kimpson --select results-panel.tar:panel-serving-prefill                                       # 360 MB
    python eval_oneclass.py --data ../../data_cache/kimpson_h200/x --out ../../evidence/benchmarks/public_h200     # Phase 18, about an hour

Every detector here but `eval_oneclass.py`'s is this repository's own L2 logistic regression baseline, not either
paper's classifier. Thresholds, folds and the regularisation (lambda = 0.01) were fixed in the code before any result was
read. Nothing was retuned after a result was seen; the two failures below are reported as they came out.

## Gargiulo and Kulp: 930 genuine and 680 adversarial 5 s windows `[MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d]`

Positives are the 510 training windows (full fine-tuning, LoRA and gradient accumulation, across 17 model
families). Negatives are 170 inference windows and 250 non-AI windows. Each window is one 5 s capture at
9.766 MS/s, scored on the 30 published scale-free features. A fold holds out one model family, with all of its
labels including the adversarial ones, plus every 17th non-AI kernel.

| Measure | Result |
|---|---|
| AUROC, native rate | 0.9996 (95% interval from a bootstrap over families: 0.9986-1.0) |
| TPR at 1% FPR, ROC point (4 of 420 negatives) | 0.990 |
| TPR at 1% FPR, deployed: the threshold is set inside the training folds and applied once | 0.980, at a realised FPR of 8/420 = 1.9% (95% upper bound 3.4%) |
| 0.1% FPR | **Not resolvable from 420 negatives.** The smallest non-zero step is 1/420 = 0.24%. The TPR at zero observed false positives is 0.955, and the one-sided 95% upper bound on that FPR is 0.71% |
| False alarms per hour | **Not measured.** The windows are separate captures. FPR x 720 windows per hour would give 13.7 per hour, a derived figure. The measured rate comes from the Kimpson continuous recordings below |
| Latency | One whole 5 s window, plus 25 us of scoring per window on this CPU. Feature extraction was not timed, because the 157 GB of raw traces were not downloaded |
| AUROC by rate | 0.9998 at 4.88 MS/s, 0.9994 at 0.61 MS/s, 0.9955 at 305 kS/s, 0.9871 at 153 kS/s, 0.9704 at 38 kS/s |

**Evasion.** Each of the 680 adversarial windows is a training workload reshaped by one of four strategies.
Detection is measured at the deployed 1% threshold. "Naive" means trained on genuine windows only. "Aware" means
also trained on the adversarial windows of the other 16 families, at its own threshold; the held-out family is
never seen.

| Strategy | Naive | Adversary-aware |
|---|---|---|
| `chunked_opt` (optimizer update split into chunks) | 100% | 100% |
| `throttle` (sleep between steps, duty 0.5) | 100% | 100% |
| `dilute` (real steps diluted with decoy inference) | 75.3% | 82.4% |
| `lora_dilute` (diluted LoRA) | **46.5%** | **61.8%** |

On genuine data the aware detector does worse: its genuine-training TPR is 0.884, with 5/420 false alarms.
Diluted LoRA, which the request for this phase names as the known gap, stays open here. Phase 8 (`eval_dilute.py`)
tried degree-2 and three-class detectors and pooling over a label's 10 captures. None catches more single windows,
and pooling catches 15 or 16 of 17 labels only with 5 to 9 of 42 negative labels alarmed
([results](../../evidence/benchmarks/public_h200/README.md)).

## Kimpson: 300 five-second traces (replication set) `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]`

100 windows each of training, inference and non-AI at 199,808 S/s, in 5 groups. A group holds one model
configuration and one non-AI kernel. Folds are leave-one-group-out, the split of the dataset's own replication
report. The features are this script's own: Welch band shares, spectral centroid and entropy, and the shape of the
1 ms RMS envelope.

| Measure | Result |
|---|---|
| AUROC | 0.8315 (95% interval from a bootstrap over groups: 0.66-1.0) |
| Training against inference / against non-AI | 1.000 / 0.663 |
| TPR at 1% FPR (2 of 200 negatives) | **0.000**: some non-AI kernels score above every training trace |
| 0.1% FPR | Not resolvable from 200 negatives |
| Latency | One 5 s window plus 107 ms (median) of feature extraction per window on this CPU |

**Cross-signal check: FAIL as a check.** The design was fixed before the run: a one-sided lower bound on NVML
board power as a function of the log RMS current, fitted at 1% on the training folds. It was meant to catch
under-reported NVML power. On this corpus the relation has the wrong sign. Inference draws about half the NVML power
of training (median 253 W against 468 W) at the same RMS current (6.07 A against 6.05 A). Non-AI kernels draw the
most power at the least current swing. The bound flags 20 of 100 honest inference traces and catches 20 of 100
spoofed training traces. The spoof replaces each training trace's NVML power with a value drawn from the lighter
half of honest declared loads; it is `[SIMULATED_ONLY]` on top of the measured traces.

## The evasion axes asked for, and where each is measured

| Axis | Measured on | Where |
|---|---|---|
| Diluted LoRA | Gargiulo and Kulp `lora_dilute`, 170 windows | above: 46.5% naive, 61.8% aware; Phase 8 detectors and pooling in `dilute_eval.json` |
| Throttled gradient accumulation | Gargiulo and Kulp `throttle` (accumulation 4, duty 0.5) | above: 100% |
| Padded steps (the corpus pads training steps, not decode bursts) | Kimpson `cadence-pad-half` and its baseline | `kimpson_monitor.json`, evasion conditions |
| Co-located hidden training | Kimpson concurrent mixtures (0.25, 0.5) and the time-shared episodes | `kimpson_monitor.json` |
| Developer-compute sabotage | Kimpson `training-arm2` (training whose updates are discarded), against `training-arm1` | `kimpson_monitor.json`. This is a related case only: compute that looks like training but keeps no update. It is not a model of sabotage as the SAIN plan frames it |
| Padded decode bursts | **not in either corpus** | `NOT_IN_DATA`; nothing is simulated for it here |
