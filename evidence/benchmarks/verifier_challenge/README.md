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

**The defect found in runs 1 and 2.** With device spread (sd 0.02 and 0.05), the rate check (I6) flagged 9/200 and
6/200 honest devices at a nominal alpha of 0.01. It used three things it should not have:
- a normal quantile, with the device spread estimated from 8 golden devices;
- no term for the uncertainty of the golden mean;
- a device-spread estimate clipped at 0.

`2a5f8c6` replaced the threshold with `t(1 - alpha; k - 1) x sqrt(s2 (1 + 1/k) + window_sd^2 / n)`, the standard
prediction interval for a new device. Its form has no free parameter that was fitted to these numbers. **But run 3
re-scored the same deterministic corpus that exposed the defect, so the improvement is in-sample.** A held-out run
(new seeds, fixed in advance) has not been done (Phase 6 audit, K49 / A15). Runs 1 and 2 are kept as they are.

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

## Commands

    python -I benchmarks/verifier_challenge/eval_suite.py --out <dir>          # about 400 s
    python -I benchmarks/verifier_challenge/eval_suite.py --out <dir> --quick  # about 60 s
    python -m pytest -q benchmarks/verifier_challenge/tests
