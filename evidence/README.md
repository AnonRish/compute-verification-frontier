# Guide to `evidence/`

Everything this project has measured, proved, run or audited is here, including every failed run. The folder is **append-only**: results and audits are never edited away. A later entry corrects an earlier one, and the earlier text stays where it was.

This guide is a map. It adds no results; every figure lives in the files it points to.

## Read these first

| File | What it is | How to read it |
|---|---|---|
| [`SUBMISSION_DOSSIER.md`](SUBMISSION_DOSSIER.md) | The results, what is not claimed, the pinned commits and how to reproduce them | Each sign-off is appended at the end. **Read the newest sign-off first**; where sections disagree, the later one wins |
| [`AUDIT_REPORT.md`](AUDIT_REPORT.md) | The full audit: every figure re-derived from its log, every correction, every open gap | About 1,700 lines. The newest sections are at the end; use the heading list to jump |
| [`VERIFIER_CHALLENGE_BRIEF.md`](VERIFIER_CHALLENGE_BRIEF.md) | A short brief on the telemetry audit, run on the Verifier Challenge's published H100 traces | Self-contained |
| [`SAIF_PILOT_BRIEF.md`](SAIF_PILOT_BRIEF.md) | A pilot proposal mapped to the Safe AI Forum's report on US-China verification of frontier AI | Self-contained |
| [`APPLY_FOR_COMPUTE.md`](APPLY_FOR_COMPUTE.md) | Hardware and funding requests: what the project needs and what it commits to | Drafts with a send log |
| [`CLAIM_CARDS/README.md`](CLAIM_CARDS/README.md) | Claim Cards (a)-(h): each system's claims, rated on five "petals" | Start with "How to read these cards" |
| [`CANARY_MATRIX.md`](CANARY_MATRIX.md) | How the work maps to Canary open problems and to AI 2040 *Plan A* coverage rows | Section 5 is the newest status |
| [`benchmarks/BENCHMARK_READINESS.md`](benchmarks/BENCHMARK_READINESS.md) | Whether each benchmark entry could be submitted today | The summary table is at the top |
| [`BLOCKER.md`](BLOCKER.md) | What could not be run during the first merge, and why | Phase 1 only |
| [`ENVIRONMENT.json`](ENVIRONMENT.json), [`MERGE_MANIFEST.json`](MERGE_MANIFEST.json) | The machines and toolchains used, and what was merged from where | Reference |

## The folders

| Folder | What it holds | Start with |
|---|---|---|
| [`benchmarks/`](benchmarks/) | Results for the adapters in the top-level `benchmarks/`: the Verifier Challenge, VerificationArena and Inference Proofs | [Verifier Challenge](benchmarks/verifier_challenge/README.md), [VerificationArena](benchmarks/verification_arena/README.md), [Inference Proofs](benchmarks/inference_proofs/README.md) |
| [`redteam/`](redteam/) | Red-team reports, the residual register, isolation records and the regression tests | [`RESIDUALS.md`](redteam/RESIDUALS.md), [`regressions/README.md`](redteam/regressions/README.md) |
| [`redteam/regressions/`](redteam/regressions/) | One standalone test per confirmed break (R01-R07, plus RP6b), and `run_all.py` | [README](redteam/regressions/README.md) |
| [`redteam/phase7_agent/`](redteam/phase7_agent/) | The agent red team's 11 breaks (RA01-RA11), their reproducers and the attack battery | [`REPORT.md`](redteam/phase7_agent/REPORT.md) |
| [`track2_zk/`](track2_zk/) | The first Lean lookup verifier (`cvf-lookup`), the `cp_verify` bridge and the pebbling crate | [README](track2_zk/README.md) |
| [`track4_bf16/`](track4_bf16/) | The bf16 true-SiLU verifier (`cvf-bf16`): proofs, axiom audits, test battery and timings | [README](track4_bf16/README.md) |
| [`track4_silicon_posix/`](track4_silicon_posix/) | The silicon package's formal gates (SymbiYosys, Lean, SMT, equivalence) run in WSL2 | [README](track4_silicon_posix/README.md) |
| [`track4_timechannel/`](track4_timechannel/) | The adversarial sweep of the busy-time channel, in simulation | [README](track4_timechannel/README.md) |
| [`track4_hw/`](track4_hw/) | The H100/H200 kit: preregistrations v1-v4, their FREEZE files, CPU checks of the kit and its one refused run | [README](track4_hw/README.md) |
| [`runs_t4/`](runs_t4/) | The closure pilot's eight Tesla T4 shakedowns (8-12 November 2026), kept whatever they showed | [README](runs_t4/README.md) |
| [`phase4/`](phase4/) | Gate logs (`verify_oracle.py`, `run_all.py`) at each Phase 4 merge, and the tools that wrote them | - |
| [`phase1_logs/`](phase1_logs/) | Test logs from the first merge | - |
| [`CLAIM_CARDS/`](CLAIM_CARDS/) | The Claim Cards | [README](CLAIM_CARDS/README.md) |

## How the work unfolded

| Phase | When | What happened | Main evidence |
|---|---|---|---|
| 1 | 3 December 2026 | Two earlier repositories merged into `packages/` (`plan-a-closure` as `pilot`, `ai-hardware-governance` as `silicon`), plus the shared `contracts` | `BLOCKER.md`, `MERGE_MANIFEST.json`, `phase1_logs/` |
| 2A | 3 December | Lean lookup verifier, `cp_verify` bridge, pebbling crate | `track2_zk/` |
| 2B, 2C | 4 December | A white-box red team, then fixes for its two confirmed breaks (R01, R02) | `redteam/`, `redteam/phase2c/` |
| 3 | 4 December | First full audit, Claim Cards (a)-(c), the dossier | `AUDIT_REPORT.md`, `SUBMISSION_DOSSIER.md` |
| 4 | 5-9 December | bf16 true-SiLU verifier, silicon formal gates, time-channel sweep, a black-box red team and the fix for its break (R03) | `track4_*/`, `redteam/phase4/`, `phase4/` |
| Step 5 | 9-10 December | Audits and fixes: F70, F76 and F89 closed (regressions R04-R06); the H100/H200 kit's preregistration frozen as v4 | `AUDIT_REPORT.md`, `redteam/phase4/`, `track4_hw/` |
| 6 | 10 December | Benchmark adapters, and a red team on them (RP6a, RP6b) | `benchmarks/`, `redteam/phase6/` |
| Stage A, VC/SAIF | 10-11 December | Arena fix (R07), the telemetry audit on the published H100 traces, the agent red team (RA01-RA11), and the two briefs with their sign-offs | `benchmarks/verifier_challenge/`, `redteam/phase7_agent/` |

## How to read the audit files

**Tags.** Every quantitative claim carries one: `[LEAN_PROVED:<axioms>]`, `[SBY_PROVED]`, `[MEASURED_CPU:<cpu>:<commit>]`, `[MEASURED_HW:<gpu>:<commit>]` or `[SIMULATED_ONLY]`. The [root README](../README.md#how-results-are-labelled) explains each.

**IDs.**

| ID | Meaning | Example |
|---|---|---|
| F | An audit finding about one claim, with a verdict such as VERIFIED, PARTIAL, REFUTED or FAIL | F99: the arena deadline |
| K | A correction: the reading to use in place of an earlier line, which stays as written | K99 |
| A | An open gap or action | A28: a second red team on the agent's fixes |
| R | A regression test for a confirmed break | R06: a null raw-data hash |
| T, RP, RA | Red-team findings from Phase 2B, Phase 6 and the agent red team | T1a, RP6b, RA01 |

**Verdicts and petals.** A Claim Card rates each system on five petals (Integrity, Confidentiality, Fidelity, Formally verified, Trust assumptions) as Met, Mostly met, Partly met, Not met or Unverified. No petal is rated Met yet; the audits note that nothing here has a GPU run or an isolated, OS-enforced red-team check.

**Who audits.** The audits are written by an AI auditor agent, not by a human reviewer, and the red teams are AI agents isolated by instruction only. The root README's section [How this repository is built](../README.md#how-this-repository-is-built) has the details.
