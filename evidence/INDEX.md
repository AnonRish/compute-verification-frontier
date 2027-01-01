# Evidence index

This page links every folder under `evidence/`.
- [`README.md`](README.md) explains how to read the bundles, and when each phase happened.
- Each folder's own README gives its commits, its tags and how to reproduce it.
- Nothing here is edited after it is committed: a correction is a new file, or a new section that names the line it
  replaces.

## Documents

| File | What it is |
|---|---|
| [`SUBMISSION_DOSSIER.md`](SUBMISSION_DOSSIER.md) | The results, what is not claimed, pinned commits and how to reproduce them |
| [`AUDIT_REPORT.md`](AUDIT_REPORT.md) | The full audit: every figure re-derived from its log, every correction (K), every open gap (A) |
| [`COVERAGE_SCORECARD.md`](COVERAGE_SCORECARD.md), [`.json`](COVERAGE_SCORECARD.json) | Every Canary ID, AI Security Forum RFD, Plan A and Hardwired Pause requirement, VCAD spec and SAIN Plan step, with its status |
| [`CANARY_MATRIX.md`](CANARY_MATRIX.md) | The Canary open problems and Plan A rows this work maps to |
| [`CLAIM_CARDS/README.md`](CLAIM_CARDS/README.md) | Claim Cards (a)-(h), rated on five petals |
| [`SAIF_PILOT_BRIEF.md`](SAIF_PILOT_BRIEF.md) | A pilot proposal mapped to the Safe AI Forum's US-China verification report |
| [`VERIFIER_CHALLENGE_BRIEF.md`](VERIFIER_CHALLENGE_BRIEF.md) | The stacked telemetry defences, run on the Verifier Challenge's published H100 traces |
| [`APPLY_FOR_COMPUTE.md`](APPLY_FOR_COMPUTE.md) | Hardware and funding requests, and what the project commits to |
| [`BLOCKER.md`](BLOCKER.md), [`ENVIRONMENT.json`](ENVIRONMENT.json), [`MERGE_MANIFEST.json`](MERGE_MANIFEST.json) | The first merge: what could not run, the toolchains, and what came from where |
| [`../ASSUMPTIONS.md`](../ASSUMPTIONS.md) | The cryptographic assumptions and the covert / overt trust boundaries |

## Benchmarks

| Folder | What it holds | Start with |
|---|---|---|
| [`benchmarks/`](benchmarks/) | Whether each benchmark entry could be submitted today | [`BENCHMARK_READINESS.md`](benchmarks/BENCHMARK_READINESS.md) |
| [`benchmarks/public_h200/`](benchmarks/public_h200/) | Workload detection on two published H200 power-trace corpora, CPU only | [README](benchmarks/public_h200/README.md) |
| [`benchmarks/verifier_challenge/`](benchmarks/verifier_challenge/) | The label audit, telemetry integrity and triage on the Verifier Challenge H100 traces | [README](benchmarks/verifier_challenge/README.md) |
| [`benchmarks/verification_arena/`](benchmarks/verification_arena/) | Memory-exhaustion capacity bounds, the pruning-cost runs and the red-team suite (E1-E8) | [README](benchmarks/verification_arena/README.md) |
| [`benchmarks/inference_proofs/`](benchmarks/inference_proofs/) | The `cvf-gpt2` entry for Inference Proofs | [README](benchmarks/inference_proofs/README.md) |
| [`benchmarks/avo_workload_detectors/`](benchmarks/avo_workload_detectors/) | Three detector cards for AVO, and their scores | [`scores.json`](benchmarks/avo_workload_detectors/scores.json) |
| [`benchmarks/track4_redteam/`](benchmarks/track4_redteam/) | The red-team tests of `cvf_inspector_agent.py`, before and after the fixes | [`t4_after.log`](benchmarks/track4_redteam/t4_after.log) |
| [`phase8_verifier/`](phase8_verifier/) | TA-REF and A27 in `cvf_inspector_agent.py`: the suites before and after, and the read behind `BUSY_FRAC` | [README](phase8_verifier/README.md) |
| [`phase8_lucid/`](phase8_lucid/) | TPoW-v1 against Lucid's vectors, the joint-profile tests, and the folder the Lucid kits write their runs to | [README](phase8_lucid/README.md) |
| [`phase19_pilot/`](phase19_pilot/) | What the coverage pages' functions without a test do, read and run by the builder; the logs of the new tests; an approved list of operations compiled to H100 machine code (WSL, nvcc 13.2, no GPU) | [`SCRIPT_ROWS.md`](phase19_pilot/SCRIPT_ROWS.md) |

## Proofs and verifiers

| Folder | What it holds | Start with |
|---|---|---|
| [`track2_zk/`](track2_zk/) | The first Lean lookup verifier (`cvf-lookup`), the `cp_verify` bridge and the pebbling crate. Subfolders: `bridge/`, `final/`, `lean/`, `lookup/`, `pebbling/`, [`housekeeping/`](track2_zk/housekeeping/README.md), [`main_rerun/`](track2_zk/main_rerun/README.md) | [README](track2_zk/README.md) |
| [`track4_bf16/`](track4_bf16/) | The bf16 true-SiLU verifier `cvf-bf16`: proofs, axiom audits, the test battery (`t1/`), the Linux trace (`wsl/`), the logs | [README](track4_bf16/README.md) |
| [`phase4_expsig/`](phase4_expsig/) | bf16 exp and sigmoid tables proved against Mathlib's real functions; clean runs in `runs/` | [README](phase4_expsig/README.md) |
| [`phase4_trig/`](phase4_trig/) | bf16 cos and sin tables proved over every code, and their byte verifier (Phase 18); development builds in [`dev/`](phase4_trig/dev/README.md) | [README](phase4_trig/README.md) |
| [`phase4_cvfgpt2/`](phase4_cvfgpt2/) | `cvf-gpt2` on the real GPT-2, and the benchmark's own CI harness (`harness_ci/`) | [README](phase4_cvfgpt2/README.md) |
| [`phase8_flashprove/`](phase8_flashprove/) | FlashProve's scale-file, entry and table-binding gaps: the axiom audit, the scale-file activity run and the sparse table corruption run | [README](phase8_flashprove/README.md) |
| [`phase8_cvfgpt2/`](phase8_cvfgpt2/) | Why `cvf-gpt2-q`'s greedy reply drifts from FP32 GPT-2: ablations by approximation, by weight group and by output-head width; the benchmark's harness (`iproofs validate`, controls, verify without weights) and Gate G9 at the Phase 8 commits | [README](phase8_cvfgpt2/README.md) |

## Silicon

| Folder | What it holds | Start with |
|---|---|---|
| [`track4_silicon_posix/`](track4_silicon_posix/) | The silicon package's formal gates (SymbiYosys, Lean, SMT, equivalence) and the eBPF load, run in WSL2 | [README](track4_silicon_posix/README.md) |
| [`phase6_silicon/`](phase6_silicon/) | The ct-bench PUF timing diagnosis (`ct_bench_diag/`), and silicon gates 1 and 2 at `1133acf` (`wsl_gates_1133acf/`, `windows_cad_lean_1133acf/`) | [README](phase6_silicon/README.md) |

## Closure pilot and hardware

| Folder | What it holds | Start with |
|---|---|---|
| [`track4_hw/`](track4_hw/) | The H100/H200 kit: preregistrations v1-v4 and their FREEZE files, the CPU checks (`kit_tests*/`), and the one refused run (`runs/`) | [README](track4_hw/README.md) |
| [`runs_t4/`](runs_t4/) | The eight Tesla T4 shakedowns of 8-12 November 2026, each in its own folder, kept whatever it showed | [README](runs_t4/README.md) |
| [`track4_timechannel/`](track4_timechannel/) | The adversarial sweep of the busy-time channel, in simulation | [README](track4_timechannel/README.md) |
| [`phase2_faults/`](phase2_faults/) | Fault injection on the telemetry readers | [README](phase2_faults/README.md) |

## Red team

| Folder | What it holds | Start with |
|---|---|---|
| [`redteam/`](redteam/) | The Phase 2B report, the residual register, the isolation record, and the run logs (`runs.jsonl`, `failed_runs.jsonl`) | [`RESIDUALS.md`](redteam/RESIDUALS.md), [`REDTEAM_REPORT.md`](redteam/REDTEAM_REPORT.md) |
| [`redteam/regressions/`](redteam/regressions/) | One standalone test per confirmed break (R01-R08), and `run_all.py`, which also runs RP6b from `phase6/` | [README](redteam/regressions/README.md) |
| [`redteam/runs/`](redteam/runs/), [`redteam/poc/`](redteam/poc/) | Phase 2B's attack runs (T1a-T3) and the scripts that ran them | [`run_all.out.txt`](redteam/runs/run_all.out.txt) |
| [`redteam/phase2c/`](redteam/phase2c/) | Phase 2C: hardening, the reference-fidelity check, the sanitizer runs | [README](redteam/phase2c/README.md) |
| [`redteam/phase2_slope/`](redteam/phase2_slope/) | R08: slope poisoning of the busy floor, and the slope anchor | [README](redteam/phase2_slope/README.md) |
| [`redteam/phase4/`](redteam/phase4/) | The black-box red team, the R03 fix ([`blue_fix/`](redteam/phase4/blue_fix/README.md)), and the F70, F76 and F89 checks and fixes | [`REDTEAM_REPORT_PHASE4.md`](redteam/phase4/REDTEAM_REPORT_PHASE4.md) |
| [`redteam/phase6/`](redteam/phase6/) | RP6a and RP6b on the benchmark adapters, with reproducers before and after the fix | [`FINDINGS.md`](redteam/phase6/FINDINGS.md) |
| [`redteam/phase7_agent/`](redteam/phase7_agent/) | The agent red team's 11 breaks (RA01-RA11) | [`REPORT.md`](redteam/phase7_agent/REPORT.md) |
| [`redteam/phase18_isolated/`](redteam/phase18_isolated/) | The isolated red team of Phase 18: RB01, and what held | [README](redteam/phase18_isolated/README.md) |
| [`phase21_runs/`](phase21_runs/) | The approved list of operations as machine code for four GPUs with two compilers, the check of the outside files that the GPU estimates cite, and one more planted fault, at `eb1d4a0` (Phase 21) | [`approved_ops.log`](phase21_runs/approved_ops.log) |
| [`phase20_runs/`](phase20_runs/) | The chip's proof with the red team's three scripts, the script on the whitelist check, planted faults in the GPU code that a small size or the older settings miss, the second reader's message, the Windows builds compared, the traced `cvf-lookup`, and other small runs (Phase 20) | [README](phase20_runs/README.md) |
| [`redteam/phase19_isolated/`](redteam/phase19_isolated/) | The isolated red team of Phase 19: 14 breaks: eight fixed at once, five closed in Phase 20, and RB14 in part (one flipped bit is still not noticed) | [README](redteam/phase19_isolated/README.md) |
| [`redteam/phase20_isolated/`](redteam/phase20_isolated/) | The isolated red team of Phase 20: ten breaks, all fixed or corrected, and three older fixes that wait for the owner | [README](redteam/phase20_isolated/README.md) |

## Gates, traceability and plans

| Folder | What it holds | Start with |
|---|---|---|
| [`traceability/`](traceability/) | Plan A and Hardwired Pause requirements traced to code and tests, and the scorecard builder | [`TRACEABILITY.md`](traceability/TRACEABILITY.md) |
| [`work_plan/`](work_plan/) | The scripted inventory of the tracked tree behind `WORK_PLAN.md` | [`inventory.py`](work_plan/inventory.py) |
| [`phase4/`](phase4/) | Gate logs (`verify_oracle.py`, `run_all.py`) at each Phase 4 merge, and the tools that wrote them | [`tools/`](phase4/tools/) |
| [`phase1_logs/`](phase1_logs/) | Test logs from the first merge | [`oracle_run.log`](phase1_logs/oracle_run.log) |
| [`phase7_release/`](phase7_release/) | The Phase 7 release checks: a clean clone on Windows, the Makefile's targets in WSL2, and the CI runs on the final `main` | [README](phase7_release/README.md) |

## Figures

The README's figures, in [`../docs/assets/`](../docs/assets/), are drawn from the files above by
[`../docs/assets/make_figures.py`](../docs/assets/make_figures.py). Each figure's footer names its source files and
tags.
