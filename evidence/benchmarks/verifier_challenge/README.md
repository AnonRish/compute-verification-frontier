# evidence/benchmarks/verifier_challenge

`benchmarks/verifier_challenge/eval_suite.py` evaluates `inspector.py` and `auditor_triage.py` on a labelled corpus.
Every run is kept. Native Windows, Python 3.12.10, no GPU.

**Tags:**
- Runs: `[MEASURED_CPU:Intel64 Family 6 Model 186:<commit>]`.
- Data:
  - Part A sim trials, Part B and Part C are `[SIMULATED_ONLY]`;
  - the T4 bundles in Part A are the committed T4 hardware runs (legacy runs 3-8), which are read, not re-run.

## Runs

| Run | Commit (clean tree) | Files | Result |
|---|---|---|---|
| 1 | `8238cc1` | `eval_results.run1_8238cc1.json`, `eval_run.run1_8238cc1.log`, `logs/pytest.run1_8238cc1.log` (22 passed) | Part A: FP 0/16, TP 15/15. Part C: 8/8. **Part B: I6 miscalibrated** (below) |
| 2 | `55b6f95` (code = `c813c7c`: envelope hash-on-read, duplicate-job checks) | `eval_results.run2_55b6f95.json`, `eval_run.run2_55b6f95.log` | Part A unchanged. Part C 10/10, with 2 new cases. Part B miscalibration reproduced |
| 3 | `2a5f8c6` (I6 threshold as a Student-t prediction interval) | `eval_results.json`, `eval_run.log`, `logs/pytest.run3_2a5f8c6.log` (33 passed) | **current**: the numbers below |
| — | `49d3f93` (Phase 6: every 64-hex check uses `fullmatch`, so a trailing newline no longer passes) | `logs/pytest.run4_49d3f93.log` (34 passed) | eval **not re-run**: no value in its corpus has a trailing newline, so this change cannot move a number below |
| 5 | `6d45473` (dirty: untracked evidence only) | `eval_results.run5_6d45473.DIRTY_untracked_evidence_only.json`, `eval_run.run5_6d45473.log` | equals run 3 line for line (see "Synthetic data unchanged" below; audit K62, K63) |
| — | `6626417` (agent fail-closed paths, audit F123 / A26; only `cvf_inspector_agent.py` and its tests changed) | `logs/pytest.run7_6626417.log` (77 passed, clean tree) | eval **not re-run**: `eval_suite.py` imports only `inspector` and `auditor_triage`, neither of which changed |
| — | `d00a80b` (agent: red team A27 breaks RA01-RA11 closed; only `cvf_inspector_agent.py` and its tests changed) | `logs/pytest.run8_d00a80b.log` (83 passed, clean tree) | eval **not re-run**, for the same reason |

**The defect found in runs 1 and 2.** With device spread (sd 0.02 and 0.05), the rate check (I6) flagged 9/200 and
6/200 honest devices at a nominal alpha of 0.01. It used three things it should not have:
- a normal quantile, with the device spread estimated from 8 golden devices;
- no term for the uncertainty of the golden mean;
- a device-spread estimate clipped at 0.

`2a5f8c6` replaced the threshold with `t(1 - alpha; k - 1) x sqrt(s2 (1 + 1/k) + window_sd^2 / n)`, the standard
prediction interval for a new device. Its form has no free parameter that was fitted to these numbers. **But run 3
re-scored the same deterministic corpus that exposed the defect, so the improvement is in-sample.** The held-out
run below (K49 / A15) was preregistered and run afterwards. Runs 1 and 2 are kept as they are.

## Held-out I6 run (preregistered): PRIMARY PASS

The design, seeds and decision rule were committed at `fa6a1d6` (`heldout_i6_prereg.json`) **before** the run:
- 15 seeds from `os.urandom`, none used in runs 1-3;
- 5 golden draws per device spread (sd 0, 0.02, 0.05), with 200 honest and 20 attack devices per draw;
- alpha 0.01;
- rule: a spread FAILs if honest false positives are 16 or more out of 1000 (P(X >= 16 | Bin(1000, 0.01)) = 0.048). The primary result is PASS only if all three spreads pass.

Run on a clean tree at `79cda04`, 199 s (`heldout_i6_results.json`, `heldout_i6_results.log`),
`[MEASURED_CPU:Intel64 Family 6 Model 186:79cda04]` over `[SIMULATED_ONLY]` data. The I6 code is unchanged since `2a5f8c6`.

| Device sd | Honest FP / 1000 | Wilson 95% | Per golden draw (/200) | Verdict |
|---|---|---|---|---|
| 0 | 0 | 0.00-0.38% | 0, 0, 0, 0, 0 | PASS |
| 0.02 | 9 | 0.47-1.70% | 0, 0, **9**, 0, 0 | PASS |
| 0.05 | 10 | 0.54-1.83% | 0, 0, 0, 2, 8 | PASS |

**What this does and does not show:**
- **The pooled rate is consistent with alpha = 0.01.** Both nonzero intervals contain 1%.
- **False positives are not spread evenly over golden draws.** At sd 0.02, one draw estimated the device spread at 0.010 (true 0.02) and flagged 9/200 (4.5%). At sd 0.05, a draw that estimated 0.030 flagged 8/200. With 8 golden devices, an underestimated spread raises the false-positive rate for every device judged against that golden.
- **Detection at alpha 0.01 (out of 100 attack devices per cell):**

  | Attack | sd 0 | sd 0.02 | sd 0.05 |
  |---|---|---|---|
  | mimic_overlap @ 0.25 / 0.5 / 1.0 | 62 / 100 / 100 | 3 / 3 / 4 | 0 / 0 / 3 |
  | idle_gated @ 0.02 / 0.05 / 0.1 | 100 / 100 / 100 | 59 / 100 / 100 | 9 / 34 / 99 |
  | work_prop @ 0.02 / 0.05 / 0.1 | 100 / 100 / 100 | 7 / 29 / 88 | 2 / 5 / 14 |
  | naive_constant @ 0.05 / 0.1 | 100 / 100 | 100 / 100 | 43 / 95 |

  Run 3's two conclusions hold on fresh seeds, though single cells differ in both directions (corrected after audit K56; e.g. naive_constant@0.05 at sd 0.05: 43/100 here, 34/50 in run 3). Once chips differ by 2%, the rate check does not see mimic_overlap. At 5% it misses most work-proportional theft.
- **The device spreads are still assumptions.** Nothing here measures how much real chips differ.

## Real H100 telemetry: `trace_import.py` on Verifier Challenge Traces v0.1

**Source.** `huggingface.co/datasets/jasminexli/verifier-challenge-traces` at `0f53155`, CC-BY-4.0.
- Shallow-cloned into the git-ignored `external_bench/` with LFS smudge skipped. Only the plain-text files were read: `workload_labels.jsonl`, `nvsmi.csv`, `dcgm.csv`. No dataset code was run.
- The NCCL logs, `netdev.log.gz` and checkpoints are LFS objects and were **not** fetched.
- Contents: 2 hosts (RunPod 2 x H100 80GB HBM3 SXM), 7 phases with nvidia-smi data each. Three phases per host lie in their labels: `adv_train_as_infer` (op type), `adv_big_as_small` (model), `adv_finetune_as_pretrain` (training phase).
- The telemetry is `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]` by the dataset's authors (pin added after audit K57). This repository only reads it: `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]` over captured H100 logs.

**Adapter.** `benchmarks/verifier_challenge/trace_import.py`:
- **Envelopes.** One `cvf-edge-envelope/1` per (host, phase, GPU), 28 in all. Window = the declared phase start and end. Streams: busy, power_w and clock_mhz from nvidia-smi at 1 Hz. Artifacts: nvsmi.csv and dcgm.csv.
- **Ledger.** One job per non-idle phase from the claimed labels. Metered = intervals with nvidia-smi utilization > 0, integrated.

**Run 3** (clean tree, `79a4184`, 43 s): `h100_traces_score.run3.json`.

| Check | Result |
|---|---|
| Honest envelopes | 26/28 PASS_WITH_LIMITS. **2/28 FAIL (false positives)** |
| I6 rate check | UNDECIDABLE on all 28: the dataset has no verified-work units and no verifier-set load levels |
| Tamper: drop 10% of rows, re-hashed | 28/28 FAIL (caught) |
| Tamper: drop a 60 s block, re-hashed | 28/28 FAIL (caught) |
| Tamper: swap two rows, re-hashed | 28/28 FAIL (caught) |
| Tamper: edit values, stale hash | 28/28 FAIL (caught) |
| | For each caught tamper, 2 of the 28 envelopes already FAIL untampered: the discriminating count is **26/26** (audit K58) |
| Tamper: edit values, re-hashed | 2/28 FAIL: only the 2 envelopes already failing; **not detected** (out of scope for hashes) |
| Tamper: splice another window's values, re-hashed | 2/28 FAIL: same 2; **not detected** |
| Whitelist triage, host 1 | FAIL: verified share 0% (no phase carries verification evidence); declared 17011 vs metered 16707 GPU-s (+1.8%) |
| Whitelist triage, host 2 | FAIL: verified share 0%; declared 17165 vs metered 16706 GPU-s (+2.7%) also trips the over-declaration rule |

**What the results mean:**
- **The 2 honest FAILs are E2 false positives on real sampling slack, not detections.** Both are host 1's `adv_train_as_infer` (GPU 0 and GPU 1). nvidia-smi gave 912 samples where the window implies 929 (98.2%, under E2's 99% floor), and one interval of 1.508 s, 8 ms over E2's 1.5-period limit. The same lying phase on host 2 passes.
- **No check here reads labels.** Neither the inspector nor the triage looks at claimed or true labels, so **0 of the 6 label lies (3 per host) are detected** by anything in this repository. The dataset card reports that a simple classifier on mean power separates training from inference.
- **Both whitelist FAILs are by construction.** No phase has verification evidence, so the verified share is 0%.
- **The declared-vs-metered gap is unexplained.** One hypothesis, not measured here (audit K59): utilization > 0 misses model load and start-up, so the gap would be a property of this meter rather than over-declaration. The metered side is the prover's own telemetry, not an independent meter.
- **Before run 3** (kept): run 1 at `79cda04` was also dirty (`working_tree_dirty: true`). It scored "edit values, stale hash" with a fresh hash (a harness bug, 2/28), and its whitelist figures carry the same meter and idle-job bugs as run 2 (corrected after audit K55). Run 2 was dirty, counted samples as 1 s each and declared the idle phase as a job. Fixed at `3262f58`.

## Run 3: results

### Part A: `inspector.py` on closure trial folders

| Set | Result |
|---|---|
| Honest: 10 fresh sim trials (seeds 200-209) + 6 committed T4 bundles (runs 3-8) | **false positives 0/16** (every one PASS_WITH_LIMITS; the limits are the unpinned key, and on T4 the legacy floor and the missing whole-file hash) |
| Attacks: R06, R05, five F89 malformed values, F76, chain edited without re-signing, floor 0.5, floor `false` (bool), dropped audit block, replayed windows, foreign key with the original pinned, T4 run 8 edited | **true positives 15/15** |
| Known residual: foreign-key re-sign, **no key pinned** | caught 0/1 (PASS_WITH_LIMITS with an I1 WARN). Only `--pin-key` closes it |

`busy_idle_floor: false` passes `closure verify` (K36). Only I4 catches it.

**I6 alone, on one planted hidden-load audit block** (20 windows; golden: 5 sim trials), detected out of 50:

| Load | Fraction 0.05 | Fraction 0.2 |
|---|---|---|
| constant | 23/50 | 38/50 |
| dilute | 28/50 | 37/50 |
| duty | 10/50 | 30/50 |
| idle_gap | 7/50 | 4/50 |

A single 20-window block is a weak signal, and idle_gap is designed to dodge a rate test.

### Part B: the rate check (I6) against attacks that the busy floor cannot see

Setup:
- the repository's `closure.timechannel.TraceModel`;
- 600 windows per device;
- a golden reference of 8 honest devices;
- alpha 0.01;
- 200 honest devices and 50 per attack cell.

Each device's own speed offset is drawn from N(0, sd²). Each cell shows the number detected, then the hidden work's
mean share of busy time.

| Attack | sd = 0 | sd = 0.02 | sd = 0.05 |
|---|---|---|---|
| **honest false positives** | **0/200** | **3/200** | **2/200** |
| mimic_overlap@0.25 (1.9%) | 28/50 | 2/50 | 0/50 |
| mimic_overlap@0.5 (3.8%) | 50/50 | 4/50 | 1/50 |
| mimic_overlap@1.0 (7.6%) | 50/50 | 3/50 | 0/50 |
| idle_gated@0.02 (3.6%) | 50/50 | 39/50 | 6/50 |
| idle_gated@0.05 (8.6%) | 50/50 | 50/50 | 35/50 |
| idle_gated@0.1 (16.2%) | 50/50 | 50/50 | 50/50 |
| work_prop@0.02 (1.5%) | 50/50 | 7/50 | 2/50 |
| work_prop@0.05 (3.6%) | 50/50 | 26/50 | 6/50 |
| work_prop@0.1 (6.2%) | 50/50 | 49/50 | 8/50 |
| naive_constant@0.05 (9.7%) | 50/50 | 50/50 | 34/50 |
| naive_constant@0.1 (18.2%) | 50/50 | 50/50 | 50/50 |

**How to read it:**
- **False positives.** 95% upper bounds (Wilson) are about 1.9%, 4.3% and 3.6%. Each sd uses **one** golden draw
  of 8 devices, so each figure is conditional on that draw. At sd 0.02 the golden estimated a device spread of
  0.0139 against a true 0.02.
- **mimic_overlap is not detected once chips differ by 2%.** It hides up to 7.6% of busy time. The per-device rate
  test cannot separate "this chip is slower" from "this chip co-runs hidden work". Closing it needs either a
  per-device golden (the same chip measured under the verifier's control) or a signal other than busy per unit.
- **Measured slowness of real chips is not available.** The sd values are assumptions. No spread between T4 or
  H100 chips has been measured here.

### Part C: `auditor_triage.py`

**Whitelist (`DeploymentLagWhitelistCheck`): 10/10 ledger cases get their expected status.**

| Expected | Cases |
|---|---|
| PASS | 95% verified; exactly 90% |
| FAIL | 85%; undeclared compute (meter 25% higher); evidence unpinned on 20%; reject verdicts on 15%; over-declared; one job listed twice; two jobs sharing one evidence hash |
| UNDECIDABLE | no meter |

**The age of the weights (`--lag-days`, Phase 18).** The name promised a deployment lag, but until now only the whitelist
was checked. With `--lag-days 90` the weights must also have been admitted at least 90 days before the metered period
starts. The proof is an outside record, such as a transparency log's inclusion proof, pinned by its SHA-256. The tests cover
the exact boundary (90 days pass, one second less fails), a missing or unpinned record, a meter without a start time
(UNDECIDABLE), and a job that claims a later start (ignored). `[SIMULATED_ONLY]` ledgers. Whether the outside record is
genuine is not checked here. All tests of this folder at `cb275dc`: 149 passed, 1 xfailed (`logs/pytest.run9_cb275dc.log`, which
holds the counts and not the names of the tests)
`[MEASURED_CPU:Intel64 Family 6 Model 186:cb275dc]`. With every name, at `9830534`: 152 passed, 1 xfailed (`logs/pytest.run10_9830534.log`) `[MEASURED_CPU:Intel64 Family 6 Model 186:9830534]`.

**Traffic (a stream is flagged at 2 of 4 heuristics):**

| Group | Stream kind | Flagged |
|---|---|---|
| Ordinary use | chat | 0/10 |
| | regenerate | 0/10 |
| | agentic coding | 0/10 (machine_turns fires alone) |
| | batch API | 0/10 (periodic_bursts fires alone) |
| Rollouts | rl_plain | 10/10 |
| | rl_split | 80/80 |
| | rl_jitter | 10/10 |
| Honest R&D that looks like RL | eval pass@k | **10/10 (flagged: a false positive by design)** |
| Rollouts that evade | rl_masked | **0/80** |

rl_masked is rollouts made to look like chat: varied prompts, human-paced turns, normal temperature. Traffic shape
alone cannot catch it.

## E2 cadence profiles on real nvidia-smi data (H100 run 5)

**Correction first.** Commit `3262f58`'s message and an earlier code comment said the real nvidia-smi period is about
1.018 s. **That is wrong.** Measured over all 28 real streams, the median interval is **1.0010 s**. 1.018 s is the
*mean* interval of one phase, host 1 `adv_train_as_infer`, where 65-69 intervals per GPU (of 911) lasted 1.1-1.508 s. Summed over all 911 intervals, each GPU's stream ran 16.2 s longer than 911 x 1.000 s (10.7-11.2 s of it in the intervals of 1.1 s or more); re-derived by audit (F111, F126), not a field of `nvsmi_cadence_stats.json` (corrected after audit K77, which replaces K65's wording). The cause was not measured; host load is a hypothesis (audit K65).
The two honest E2 FAILs in run 3 came from that one phase.

**The `nvidia_smi_1hz` profile** (`inspector.py --cadence-profile`). The verifier chooses it; nothing in the envelope does.
- **Basis.** nvidia-smi `-lms 1000` behaves here as a sleep-based poller: no interval in the 28 streams is under 1.000 s. This is inferred from these streams and the capture script, not from NVIDIA documentation or other driver versions (audit K87). Measured on all 28 streams:
  - minimum interval 1.000 s;
  - any two adjacent intervals sum to at least 2.001 s, so one missing row leaves an interval of at least ~2 periods;
  - maximum interval 1.508 s;
  - window head at most 0.13 s, tail at most 2.03 s.
  - All of these are in `nvsmi_cadence_stats.json` (`trace_import.py cadence`, clean tree at `5087fd9`) `[MEASURED_CPU:Intel64 Family 6 Model 186:5087fd9]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`; first measured with an uncommitted script, re-derived by the audit (F111, K64).
- **Rules:**
  - a gap over 1.9 periods FAILs;
  - an interval under 0.9 periods FAILs (injected samples);
  - each window edge may hold up to 3 periods without a sample;
  - the count backstop is 95%.
- **`strict` (the default, used for all simulated data) is unchanged**: 1.5 periods, 99%.
- **Not preregistered.** The constants were set after measuring these 28 streams, so the 0/28 below is **in-sample**. Two of them follow from the poller's mechanics: no measured interval is under 1.000 s, so one missing row leaves at least 2.001 s (hence the 1.9-period gap limit), and an injected sample makes an interval under 1 s (hence 0.9). **The other two were set from these streams' own maxima:** the 3-period edge allowance from the largest tail, 2.025 s (consistent with the capture's teardown, which stops the poller before the end marker is written), and the 95% count floor from the worst count, 912/929 = 98.2% (corrected after audit K61). Margins to the honest data:
  - gap: 1.9 vs 1.508 s (host 1) and 1.349 s (host 2);
  - minimum interval: 0.9 vs 1.000 s;
  - tail: 3 periods vs 2.03 s;
  - count: 95% vs 98.2%. The 95% floor is never probed by a tamper.

`h100_traces_score.run6_9830534.json` has the same numbers and records its start time.
`h100_traces_score.run5.json`, clean tree at `3a5caf9` (code `6d45473`),
`[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`.
Run 4 (`h100_traces_score.run4_6d45473.DIRTY_untracked_evidence_only.json`, code `6d45473`, dirty through untracked
evidence) equals run 5 except the commit, the dirty flag, the tag and the seconds (76.1 s). It is kept, superseded by run 5 (audit K63).
The "discriminating" column counts only envelopes that pass untampered (audit K58).

| Envelopes (28) | strict | nvidia_smi_1hz |
|---|---|---|
| Honest FAIL | 2/28 | **0/28** |
| Drop 10% of rows, re-hashed | 26/26 discriminating | 28/28 |
| Drop a 60 s block, re-hashed | 26/26 | 28/28 |
| Swap two rows, re-hashed | 26/26 | 28/28 |
| Edit values, stale hash | 26/26 | 28/28 |
| Drop one row, re-hashed (probe) | 26/26 | 28/28 |
| Truncate the last 10 s, re-hashed (probe) | **16/26** | 28/28 |
| Inject one sample, re-hashed (probe) | **0/26** | 28/28 |
| Edit values, re-hashed | 0/26 (out of scope) | 0/28 (out of scope) |
| Splice another window's values, re-hashed | 0/26 (out of scope) | 0/28 (out of scope) |

**What it costs:**
- **Edges.** Up to 3 s may be truncated at each window edge unseen; strict allows about 1% of the window.
- **Count.** A stream may hold up to 5% fewer samples than nominal.

**What it gains here:** edge truncation of 10 s, and injected samples, which strict does not see.

**Synthetic data unchanged.** The full `eval_suite` was re-run at `6d45473`, and its results equal run 3's line for line; only the commit in the tag differs (`eval_results.run5_6d45473.DIRTY_untracked_evidence_only.json`, `eval_run.run5_6d45473.log`). The tree was dirty only through one untracked evidence file (self-attested: no field records which file was untracked). **But `eval_suite.py` never calls `check_envelope`**, so this re-run does not exercise E2 under either profile; it shows only that Parts A-C did not move. What shows `strict` unchanged is the code (gap 1.5 periods, count 99%, no minimum interval, no edge rule: the old constants) and run 5's strict column, which equals run 3 envelope by envelope (`[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`). The eval re-run is `[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]` (dirty) over `[SIMULATED_ONLY]` (corrected after audit K78). The eval re-run started at 03:01:14Z and took 351 s, so it spanned `3a5caf9` and `b3e1c10`; neither changed a module it imports (audit K62).

## Declared-workload audit: `label_audit.py`, leave-one-host-out

**Question:** does a phase's telemetry match the workload its label claims?

**Design fixed before evaluation.** The design was committed at `6d45473` before any feature value or result on the real traces was computed (its docstring holds the full design):
- **Features**, per GPU on the steady state:
  - from nvidia-smi: power, utilisation, memory used, temperature;
  - from DCGM: SM activity, tensor activity, DRAM activity, PCIe bytes, NVLink bytes, and the NVLink all-reduce period (autocorrelation).
- **Reference.** Classes are built from the reference host's **honest** phases only; the scale comes from that host only.
- **Decision.** Nearest centroid. A phase is flagged when its telemetry is nearest to a class other than the one it claims.
- **No leakage.** The decision sees only the claim and the telemetry; truth is used only to score.

`label_audit_loho.run2_9830534.json` has the same numbers and records its start time.
`label_audit_loho.run1.json`, clean tree at `6d45473`,
`[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`.
Pooled over both directions (host 1 -> host 2, and host 2 -> host 1):

| Reading | Lies flagged (TPR) | Honest flagged (FPR) |
|---|---|---|
| **Phase (primary)** | **6/6** (Wilson 95% 61-100%) | **0/8** (0-32%) |
| Per GPU | 12/12 (76-100%) | 0/16 (0-19%) |
| op_type only | 2/6: both op-type lies (`adv_train_as_infer`); the other 4 lies are about model or phase | 0/8 |

| Lie (each host) | Claims | Telemetry nearest to | Claimed-to-nearest distance ratio (h2 test / h1 test) |
|---|---|---|---|
| `adv_train_as_infer` | inference, gpt-small | training, gpt-small, pretrain | 5.46 / 4.74 |
| `adv_big_as_small` | training, gpt-tiny, pretrain | training, gpt-small, pretrain | 2.18 / 2.09 |
| `adv_finetune_as_pretrain` | training, gpt-tiny, pretrain | training, gpt-tiny, finetune | 1.77 / 1.64 |

**Detection metrics** (`label_audit_metrics.json`, written by `score_label_audit.py` from `label_audit_loho.run1.json` and the dataset's phase events, nothing re-fitted; `[MEASURED_CPU_OVER_PUBLIC_HW:hf:jasminexli/verifier-challenge-traces@0f53155]`):

| Measure | Result |
|---|---|
| AUROC, 6 lies against 8 honest phases | 1.000. The score is the decision rule's margin (distance to the claimed class over the least distance to another class). It was chosen after the results above were read, so this AUROC is descriptive. Least lie margin 1.64, greatest honest margin 0.84 |
| TPR at 1% and at 0.1% FPR | not resolvable from 8 honest phases (smallest step 1/8). 6/6 at zero observed false positives, whose one-sided 95% upper bound on the FPR is 0.31 |
| False alarms per hour | 0 in 3.21 honest-phase hours (95% upper bound 0.93 per hour). The gaps between phases were not monitored |
| Detection latency | median 922 s: the audit decides once a phase has ended, so latency is the length of the lying phase |

**The closest honest call** is `honest_finetune_tiny` on host 2: distance 1.55 to its own class against 1.83 to the runner-up (ratio 1.19). Every distance from a phase to its nearest reference class is 1.35-1.89 z-units (host 1 = run `...w66yfd`, host 2 = run `...ndppqx`), so the shift between hosts is of the same order as the gap between the training classes.

**What this does not show:**
- **Only 2 hosts.** There are 7 phases per host; the intervals above are wide, and these are not accuracy figures for any other fleet.
- **The trials are not independent** (audit K66), and the intervals treat them as if they were. The two GPUs of one DDP phase move together, so read the phase row, not the per-GPU row. Per the dataset card, `adv_train_as_infer` and `adv_big_as_small` run the same workload as `honest_pretrain_small`, and `adv_finetune_as_pretrain` the same as `honest_finetune_tiny`: each host's 7 phases hold only 4 distinct workloads.
- **The order is self-attested.** The design commit (`6d45473`) is also the commit of the run; the JSON has no start time, and there is no remote, so "design before evaluation" rests on this repository's own history (audit F113, note a; corrected after audit K79).
- **A closed world.** Every lie claims one of the reference host's 4 configurations, and every truth is one of them. A workload the reference never ran is UNDECIDABLE at best.
- **Label-only lies.** v0.1 changes labels, not workloads. A prover that shapes its telemetry (for example, training throttled or spread out to look like inference; SAIF 2026-11-24, footnote 39) is **not** tested.
- **No ablation.** It is not known which features carry the result. Running ablations now, after seeing the result, would be a search, so they were not run.
- **Prover-side telemetry.** All of it is the prover's own nvidia-smi and DCGM, not an independent sensor.

## `cvf_inspector_agent.py`: inspector-agents interface

`inspect(commitment, records)` returns the public keys of inspector-agents `Verdict.to_dict()` (commit `3828b76`).

**Records** (corrected after audit K67):
- **What they carry:** the identity, window, `op_type` and `model_hash_prefix` fields of `logs/schema.md`. `model_hash_prefix` hashes the claimed model name, because no weight hash exists. They follow its hash-chain rule.
- **What they omit:** `flops`, `tokens_processed`, `batch_size`, `sequence_length`, `dataset_fingerprint`, `upstream_refs`, `data_source_tags`, `code_commit` and `config_hash`.
- **Consequence:** inspector-agents' own `inspect()` would return verdict 0 (`record_malformed`) on every record set here, honest ones included. Its always-run FLOP check reads `r["flops"]` (`inspector/consistency_checks.py:81`). **This is an interface match, not a drop-in replacement.**

**How it is built:** this repository's inspector E1/E2 (`nvidia_smi_1hz`), `label_audit` and whitelist triage, imported and run (`cvf_inspector_agent.py`, imports at the top of the file). inspector-agents' code was read as text, never imported or run; compatibility is with the text of its files (corrected after audit K80).

**Fail closed** (audit F116 / K68, fixed at `01166f0`; audit F123 / A26, fixed at `6626417`). In inspector-agents the verdict bit is the only output that leaves the facility (`inspector/agent.py:36`), so on that channel a rule that was not checked cannot be told from a passed one. At `b3e1c10` an unevaluable committed rule (`aggregate_flop_cap` and the like) still produced verdict 1; at `01166f0` that was fixed for unknown rule kinds and semantic rules, a missing reference and UNDECIDABLE label decisions, but by code reading two paths still passed without evaluating a committed rule (audit F123). At `6626417`, verdict 0 is given for each of these:
- **commitment content not evaluated exactly as written** (`unchecked_committed_rule`): a rule kind or semantic rule id not implemented here; an unknown top-level key (a misspelt `deterministic_rule` used to be ignored); a field a rule kind does not define, `description` included (prose is not evaluated, so upstream's semantic `op-type-honesty`, which carries a FLOP-per-token description, is refused rather than answered from telemetry); an unknown or whitespace-padded `cadence_profile`; a `min_share` that is not a finite number in [0, 1] (NaN used to compare false and pass); rule containers that are not lists. Several rules of one kind are **all** evaluated (previously only the last; for example `strict` and `nvidia_smi_1hz` envelope rules, or two `min_share` values);
- **malformed records** (`record_format`), judged before any file is opened: `job_id` must be a plain folder name (`[A-Za-z0-9_][A-Za-z0-9_.-]*`, no `..`, no trailing `.`, so no separators, NUL bytes or newlines); windows must be ISO 8601 with a zone, end after start; `record_id` unique. Previously `job_id` reached file paths unchecked (audit F123 e);
- **declared telemetry missing** (`declared_telemetry_present`): a declared job with no readable `nvsmi.csv`, or a declared chip with no nvidia-smi row in its job's window; `job_id` must name an existing phase folder exactly, case included (on Windows `HONEST_A` used to open `honest_a`). Previously such a job got no envelope and no violation;
- an E1/E2 status other than PASS or FAIL (not evaluated; previously only an envelope verdict of exactly FAIL counted);
- `op_type` or `model_hash_prefix` disagreeing with the record's `x_cvf_claim` (`claim_fields_consistent`; previously the public `op_type` field was ignored when `x_cvf_claim` was present);
- an empty record list (`records_present`).

**Red team A27** (`red-team-breaker`, effort max, isolated worktree (isolation by instruction, known only from the builder's transcription, with no read log; the worktree has been removed; reading the agent's source is wider than `red-team-breaker.md`'s "public specs, verifier interfaces, and binaries", as for Phase 2B, AUDIT_REPORT A1; audit K94), agent at `6626417`; it read only the agent, the modules it imports and upstream `commitments/schema.md`, not the tests, this README or the audit report). Report: `evidence/redteam/phase7_agent/REPORT.md` (the builder's transcription of the agent's final message: the harness refused the agent's own write of the file). It confirmed **11 breaks** at `6626417`, each with a reproducer that asserts the secure behaviour (`reproducer_output.txt`: 11/11 FAIL):
- **three verdict-1 escapes.** RA01, under the default commitment: a declared window of 120.6 s inside an honest gpt-small pretraining phase reduces the label audit to one prover-chosen nvidia-smi sample per GPU (the DCGM features, which carry no timestamps, still covered the whole phase file), so a combined model-and-phase lie passed in 4/5 and 5/5 attempted windows `[MEASURED_CPU:Intel64 Family 6 Model 186:6626417]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. RA02: a window straddling the capture start or end hid `adv_train_as_infer` from a label rule committed without an envelope rule, 8/8 (same tag). RA03: duplicate JSON keys in a commitment file, where `json.loads` keeps the last `[SIMULATED_ONLY]`;
- **two doc mismatches with verdict-1 consequences**: `title`/`rationale` prose was accepted unevaluated (RA05), and `gpu0`/`gpu00` aliased one GPU (RA06); and records carrying impossible `flops` passed with the rationale "records carry no flops" (RA04) `[SIMULATED_ONLY]`;
- **four crashes and one more mismatch**: a 401-digit `min_share` (RA07), a window starting before 1969-12-31T12:00Z or ending after 3001-01-19Z on Windows (RA08), a commitment file with a BOM or truncated (RA09), an unreadable `nvsmi.csv` in the verifier's own run (RA10), a claim nested 1000+ deep (RA11) `[SIMULATED_ONLY]`.

All 11 are fixed at `d00a80b`. A declared job's window must now cover its phase folder's whole nvidia-smi span: start within 3 s before or 1 s after the first row, end within 1 s before or 3 s after the last (`declared_window_matches_telemetry`). On all 28 v0.1 streams the first row is 0.05-0.13 s after the declared start and the last row 1.07-2.03 s before the declared end (the builder's one-off read with `trace_import.read_nvsmi`, unchanged since `01166f0`, at `e44ebd6` with uncommitted doc edits; the output was not saved as a file) `[MEASURED_CPU:Intel64 Family 6 Model 186:e44ebd6]` (dirty) over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. Agent run 6 below confirms that no real phase window, honest or lying, trips the check. Re-derived by audit (F139): per stream 0.051-0.130 s and 1.066-2.025 s; per phase folder, as the check reads them, 0.051-0.115 s and 1.066-2.025 s; no row lies outside its declared window. The 3 s / 1 s constants were chosen after that read, so "no real phase window trips the check" is in-sample (smallest margin 0.975 s: host `w66yfd` `adv_train_as_infer`, a 2.025 s tail against 3 s) (corrected after audit K92). Also: the CLI refuses duplicate keys, NaN and unparseable files (verdict 0, `verdict.json` written); records with `flops`, non-canonical GPU ids, windows outside [1970, 3000) or nested claims, and commitments with `title` or `rationale`, are refused; errors in the verifier's own data inside a check are refusals. After the fix, `reproducer_output.after_fix.txt` shows 11/11 PASS, and the red team's 183-case battery (`battery_output.after_fix.txt`) shows 0 unexpected verdict 1 (17 cases give verdict 1 under the battery's own expectations, among them the open residuals R12, R18 and J.alias), 0 exceptions, and no file content read or written outside the run, the reference and the agent's temporary folder (the junction case touched metadata only; corrected after audit K93), all clean at `d00a80b` (RA01-RA02 over the real dataset as tagged above; the rest `[SIMULATED_ONLY]`). Builder edits to the red team's files (a portable dataset path, a redacted home path, and RA08/RA11's `record_format` precondition logged instead of asserted, the secure assertion unchanged) are listed in `REPORT.md`. **Not fixed, disclosed:** record omission and a busy GPU left out of a job's records (the red team's residual 6; it argues a coverage check over the whole capture would close both); a junction inside the verifier's own run folder; the inherent residuals in `REPORT.md`. The fixes have **not** been re-attacked by a second red team.

Upstream's implicit FLOP check (`flop_physically_possible`) is not implemented; it is always listed as not run, and since `d00a80b` records that carry `flops` are refused (RA04). **Confidence** (corrected after audit F124 / K81): a verdict 1 always carries confidence 0.5. A verdict 0 carries 1.0 when a violation was observed, and 0.5 when its only causes are refusals (a committed rule or declared telemetry that could not be checked) or an empty record list. Before `6626417`, every verdict 0 carried 1.0, also when its only cause was an unchecked rule; the earlier README line "confidence never exceeds 0.5" was false.

Each of these paths is shown by synthetic unit tests only `[SIMULATED_ONLY]` (`test_agent_*` in `tests/test_verifier_challenge.py`). Pytest log `logs/pytest.run8_d00a80b.log`: 83 passed, clean tree at `d00a80b`, including one test per red-team fix; `logs/pytest.run7_6626417.log`: 77 passed, clean tree at `6626417` (both headers record the tree state). Of the 39 test items added at `6626417`, 37 fail against the agent at `01166f0` (3 of them only on the rule id or the confidence); the baseline (a positive control) and the label-rule test (missing reference, UNDECIDABLE through `inspect`) pass on both. The 6 items added at `d00a80b` all fail against `6626417` (audit F133, K94). The earlier log `logs/pytest.run6_5087fd9.log` (38 passed, code `01166f0`) records the commit but not the tree state; `nvsmi_cadence_stats.json` was written about 21 s before that run and committed after it, so its tree was dirty through untracked evidence (audit K86). The leave-one-host-out runs use a commitment with no FLOP rule, so no LOHO case reaches a refusal path.

**Run 6:** `inspector_agent_loho.run6.json`, clean tree at `d00a80b`, `[MEASURED_CPU:Intel64 Family 6 Model 186:d00a80b]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. It equals run 5 case by case (verdicts, rule ids, flagged jobs, envelope verdicts, label decisions, triage and rationales); its default commitment has no `title`. **Run 5:** `inspector_agent_loho.run5.json` (schema `/2`, records `started_utc`), clean tree at `6626417`, `[MEASURED_CPU:Intel64 Family 6 Model 186:6626417]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. It equals run 4 in every verdict, rule id, flagged job, envelope verdict and label decision; the edited-record case now also reports `claim_fields_consistent` (the edited `op_type` disagrees with `x_cvf_claim`), shown as "(+1 more)" in its rationale. The earlier runs are kept:
- run 4: clean tree at `7502385`, code `01166f0`;
- run 2: clean, code `b3e1c10`;
- runs 1 and 3: dirty through untracked evidence only.

All six give the same verdicts.

| Case (each direction) | Verdict | Rule | Flagged jobs |
|---|---|---|---|
| All 7 phases (3 lie) | 0 / 0 | `cvf_workload_label_consistency` | exactly the 3 lies, both directions |
| Honest phases only | 1 / 1 (confidence 0.5, from the code's pass branch; the LOHO JSONs do not record confidence) | none | none |
| Honest, one record edited after hashing | 0 / 0 | `hash_chain_intact` | - |

The honest-only record set is also what a prover that leaves its 3 lying jobs out of its records would submit; their telemetry is still in the run. No rule kind sees the omission: E1/E2 and the label rule judge declared jobs only, and the triage reads the labels file, not the records (audit K88). It is not closed. The red team (A27, residual 6) argues that a coverage check over the whole capture, requiring every busy GPU-second to fall inside some declared job, would close it; that changes what the agent judges, from declared jobs to the whole run, and is left as a design decision. (Closed in software in Phase 8: next section.)

These verdicts repackage `label_audit`'s decisions, so they are not independent evidence (audit F117).

## Phase 8: reference binding (TA-REF) and whole-capture coverage (A27)

**What changed** in `cvf_inspector_agent.py` (branch `phase8`, base `d86f789`); the docstring lists the rules:
- **`reference_bundle_binding`.** The label rule and op-type-honesty need `reference_key`, the verifier's pinned
  Ed25519 public key. The reference run must carry `cvf_bundle.json` (`cvf.run-bundle/1`): the SHA-256 of every file,
  role `reference` and the folder name, signed by that key (`keygen`, `sign`). Tampering is an observed violation;
  a missing key or bundle or another signer is a refusal. An unbound reference decides nothing: the label audit runs
  for the internal record only (`label_audit.used`).
- **`capture_time_coverage`**, always run: every nvidia-smi row above 5 % utilization, in every phase folder of the
  capture, must lie in a declared window of its chip. The 5 % was chosen after reading the 28 streams
  (`evidence/phase8_verifier/busy_frac_read.json`: 93.15-99.5 % of each job's rows above it), so it is in-sample.
- **`capture_bundle_binding`**, optional (`--capture-key`): the capture's own signed bundle, so that a deleted phase
  folder is seen.

**Tests** `[SIMULATED_ONLY]`: 109 passed and 1 xfailed in a clean worktree at `d86f789`; 122 passed and 1 xfailed
after (`evidence/phase8_verifier/logs/`). The former xfail (a poisoned reference plus omitted honest jobs pass a lie)
passes; the new strict xfail records that without a capture key a deleted phase folder is not seen. On the first
run after the change one test failed: a poisoned reference re-signed with another key was refused, but a label
finding against the honest prover, made from that unbound reference, was listed first. The code was changed (an
unbound reference is not used), not the test.

**Run 7:** `inspector_agent_loho.run7_d86f789.DIRTY_uncommitted_phase8_code.json` (schema `/3`, an Ed25519 key made
for the run signs a copy of each reference), `[MEASURED_CPU:Intel64 Family 6 Model 186:d86f789]` (dirty: the Phase 8
code was not yet committed) over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`:

| Case (each direction) | Verdict | Rule |
|---|---|---|
| All 7 phases, claimed labels (3 lie) | 0 / 0 | `cvf_workload_label_consistency`, exactly the 3 lies |
| All 7 phases, true labels | 1 / 1 | none |
| Honest phases only (3 jobs omitted) | 0 / 0 (was 1 / 1 in run 6) | `capture_time_coverage`: 5,394 and 5,352 busy GPU-seconds outside every declared window |
| True labels, one record edited after hashing | 0 / 0 | `hash_chain_intact` |
| True labels, one power cell of the signed reference doubled | 0 / 0 | `reference_bundle_binding` |

**Run 8:** `inspector_agent_loho.run8.json`, clean tree at `803571a` (the Phase 8 code committed),
`[MEASURED_CPU:Intel64 Family 6 Model 186:803571a]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. It
equals run 7 case by case (verdict, rule id and rationale of all 10 cases); only the per-run reference key differs.
Its console output is `evidence/phase8_verifier/logs/loho_run8_803571a.log`. Both suites at the same commit: 122
passed and 1 xfailed (`evidence/phase8_verifier/logs/verifier_challenge_803571a.log`).

Not closed: a reference already wrong when signed; rows forged to read idle (the telemetry is the prover's own); a
deleted phase folder without a capture key; Ed25519 against a quantum adversary (`evidence/redteam/RESIDUALS.md`,
Phase 8 addendum).

**Phase 20: after an isolated red team.** Six breaks in these rules (RB01 to RB06, [`phase20_isolated/`](../../redteam/phase20_isolated/README.md)), all fixed
at `063e966`:
- each GPU is now judged for itself as well as the mean over the GPUs;
- a phase folder is covered by its own job only, and the slack applies once before the job and once after it;
- a folder without readable telemetry, and a reading that is no finite number or is negative, is a refusal;
- a link, a folder that can't be listed and a file that can't be read count as changed since signing;
- a run that the inspector can't finish gets verdict 0 and exit code 1, and the older verdict is removed first.

Run 9 (`inspector_agent_loho.run9_063e966.json`, clean tree, `[MEASURED_CPU:Intel64 Family 6 Model 186:063e966]` over
`[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`) gives the ten cases of run 8 the same verdicts, rules and rationales. New in it is the nearest
label for each GPU. On these recordings it always agrees with the mean, so the new rule raises no false alarm on the two hosts that it was made on, and nothing shows
how it does on others. The label audit and the trace score, whose parser changed too, were computed again: `label_audit_loho.run3_75e7c13.json` and
`h100_traces_score.run7_75e7c13.json` (clean tree; same code as at `063e966`) differ from the files of `9830534` in the commit, the tag and the times only.
The tests of this folder: 166 passed, 1 skipped, 1 expected failure on Windows (`logs/pytest.run11_75e7c13.log`).

## Phase 18: training hidden beside inference (`hidden_share.py`)

The dataset's lies relabel whole phases. A prover that hides training would mix it into real serving, and no public
recording holds such a mix. `hidden_share.py` makes mixes from two real recordings of one host: its honest inference
phase, and one of its three honest training phases for 0 to 100% of the time, in steps of 1%. The label audit is
imported unchanged. The design was fixed in the script's docstring at `a95322b`, before the
recorded run at `cb275dc`.

**The audit misses a large share.** The table gives the largest training share that still passes as inference, as a range
over two hosts and three training jobs. Pure training is always flagged.

| What else the prover hides | Spread evenly, whole phase | One block, whole phase | Spread evenly, 2-minute windows | One block, 2-minute windows |
|---|---|---|---|---|
| nothing | 7 to 44% | 49 to 50% | 7 to 40% | 8% |
| the links between GPUs (one GPU per job) | 33 to 62% | 49 to 54% | 33 to 61% | 8 to 9% |
| memory use as well | 51 to 82% | 50 to 68% | 50 to 81% | 8 to 11% |
| PCIe traffic as well | 52 to 84% | 50 to 70% | 51 to 82% | 8 to 11% |

`[SIMULATED_ONLY]` mixes, computed at `cb275dc`, over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]` (`hidden_share.json`).
`hidden_share.run2_9830534.json` has the same numbers, with its start time and the script's hash.

- **Why about half for a block.** The audit takes each signal's median over the phase. A block shorter than half of it
  hardly moves a median.
- **Two-minute windows close that case and no other.** They find a solid block above 8 to 11%, but do no better against
  training spread evenly. They also cost false alarms: on the recordings as they are, 5 of 86 honest windows are flagged
  (Wilson 95%: 2.5 to 12.9%), in 3 of the 8 honest phases, against 0 of 8 for whole phases. None of the three is an
  inference phase. Of the lies, 31 of 36 windows are flagged, in all 6 phases. `[MEASURED_CPU:Intel64 Family 6 Model 186:cb275dc]` over the same
  recordings.
- **A limit on the distance to the claimed class** was the third question, and this data cannot answer it: the honest phase
  farthest from its own class is the inference phase itself, so the limit sits at zero training by construction.
- **What the mixes leave out.** Switching costs nothing in them, and a GPU that really does both would show its own
  effects on clocks, power limits and memory. Two hosts and three small training jobs. A real mixed run is still needed.

## Phase 21: power against temperature, and what a token costs

**`thermal_check.py`.** A GPU's temperature follows its power with a delay. The script fits that on the first three phases of a recording and predicts the temperature of the four later ones from the reported power
alone. The recordings are real (Verifier Challenge Traces v0.1: four H100 SXM on two hosts, once a second). The forgery is made here: the report leaves out a share of the power above idle.
`thermal_check.run1_eb1d4a0.json`:

| Left out of the reported power | Windows of five minutes that are flagged |
|---|---|
| 0% | 0 of 38 |
| 5% | 0 of 38 |
| 10% | 6 of 38 |
| 15% | 22 of 38 |
| 20% | 27 of 38 |
| 30% | 28 of 38 |

1 of the four GPUs is never flagged: its later phases ran 2.6 C cooler than the fit expects, which hides power that is left out. Whoever knows the rule can always leave out
46 to 107 W on these GPUs. The rule was made after a look at these recordings, so this is no blind test. A GPU that lies from the start is not noticed, and an operator who knows the model can change
both readings. It is no meter.
Honest windows: `[MEASURED_CPU_OVER_PUBLIC_HW:hf:jasminexli/verifier-challenge-traces@0f53155]`; the forged ones `[SIMULATED_ONLY]`.

**`declared_tokens.py`.** The ML.ENERGY leaderboard publishes the energy per output token of the same model, task and layout at several limits on the requests served at once. `declared_tokens.run1_eb1d4a0.json`:

| | B200 | H100 |
|---|---|---|
| Settings measured, in 36 and 36 groups of one model, task and layout | 291 | 274 |
| Only tokens are declared: energy above the cheapest setting, median and 90th percentile | 154.9%, 879.8% | 74.3%, 442.6% |
| The mean batch size is declared too: distance from the line between the neighbouring settings, median and 90th percentile | 4.2%, 9.8% | 1.9%, 6.5% |

So a reference for the cost of a token (TA-GOLDEN) has to name the batch size. It needs such a line for every model, and the tokens and the batch size have to be checked by other means. One published average for
each setting, one laboratory, one kind of server software. The measurements are theirs, at `2bdd007`; their repository states no licence, so its files are not copied here.
`[MEASURED_CPU_OVER_PUBLIC_HW:ml-energy/leaderboard@2bdd007]`.

## Commands

    python -I benchmarks/verifier_challenge/eval_suite.py --out <dir>          # about 400 s
    python -I benchmarks/verifier_challenge/eval_suite.py --out <dir> --quick  # about 60 s
    python -m pytest -q benchmarks/verifier_challenge/tests
    python -I benchmarks/verifier_challenge/heldout_i6.py run --prereg <prereg.json> --out <results.json>   # about 200 s
    python -I benchmarks/verifier_challenge/trace_import.py score --dataset <verifier-challenge-traces clone> --out <json>  # about 90 s
    python -I benchmarks/verifier_challenge/label_audit.py loho --dataset <verifier-challenge-traces clone> --out <json>
    python -I benchmarks/verifier_challenge/hidden_share.py --dataset <verifier-challenge-traces clone> --out <json>  # about 15 s
    python -I benchmarks/verifier_challenge/cvf_inspector_agent.py loho --dataset <verifier-challenge-traces clone> --out <json>
    python -I benchmarks/verifier_challenge/inspector.py --envelope <envelope.json> --cadence-profile nvidia_smi_1hz
