# WORK_PLAN: every target, its status, and the phase that works on it

Written at the start of the Phase 0-7 upgrade, on `main` at `c5a8256`. The status columns record what the repository
has evidence for today. Nothing here upgrades a claim: every status comes from a file named in its row. Phase 18
(30 December 2026) brought the tables below up to date. The machine-generated inventory behind the counts is [`evidence/work_plan/inventory.json`](evidence/work_plan/inventory.json)
(`python -B evidence/work_plan/inventory.py`). Each phase appends its outcome to the [phase log](#phase-log) at the end.

## Status vocabulary

| Status | Meaning |
|---|---|
| `PASS` | Done, with a test, proof or log in the tree that shows it |
| `PARTIAL` | Some of it is shown; the row says what is missing |
| `OPEN_BREAK` | A confirmed or registered break with no fix yet |
| `CPU_FIXABLE` | Open, and can be fixed or tested on a CPU in this repository |
| `GPU_REQUIRED` | Open, and needs an H100/H200 (or other GPU) run, which this machine cannot do |
| `NOT_IN_REPO` | The source the target comes from (catalogue, paper, dataset) is not in the tree, so a mapping cannot be checked. Kept apart so that it is never counted as covered |
| `OWNER_DECISION` | Needs a decision by the repository owner (a licence, a publication), not code |
| `PHYSICAL` / `POLICY` | Outside software: fabrication, inspections, diplomacy. Never counted as covered |

## Baseline gates at `c5a8256` (run at the start of Phase 0)

| Gate | Result | Tag |
|---|---|---|
| `python .claude/hooks/verify_oracle.py` | exit 0 | `[MEASURED_CPU:c5a8256]` |
| `evidence/track4_hw/FREEZE_v4.json` | 11/11 files match, on disk and in the `HEAD` blob | `[MEASURED_CPU:c5a8256]` |
| `python evidence/redteam/regressions/run_all.py` | 8 regressions: 0 FAIL, 8 PASS, 0 SKIP (native Lean and Rust builds) | `[MEASURED_CPU:c5a8256]` |
| GitHub Actions `cpu-checks.yml`, `lean-proofs.yml` | both `success` on `c5a8256` (runs of 2026-12-11) | GitHub |

Tools present on this machine (checked in Phase 0): Windows has Lean 4.36.0 via elan, `cargo`, `uv`, `gh` and Python
3.12. WSL `Ubuntu` has `sby`, `yosys`, `iverilog`, `verilator` and `z3` (oss-cad-suite), `clang`, `g++`, `cargo` and a
Python venv with pytest. Neither side has an NVIDIA GPU, `nvidia-smi` or `nvcc`.

## Inventory (from `inventory.json` at `c5a8256`)

| Item | Count |
|---|---|
| Tracked files | 4,298 |
| Python test suites / test functions | 66 / 3,045 (`def test_` count; parametrised cases are not expanded) |
| Rust `#[test]` functions | 103 in 7 crates |
| Lean packages | 3 (`packages/zk-research`, `packages/zk-research/real`, `packages/silicon/formal/contracts`) |
| SymbiYosys `.sby` files | 18 |
| Python files with skip markers | 19 |
| Patch files | 1 (`packages/contracts/checks/controls.upstream.diff`, an applied, recorded vendoring diff) |
| Tracked third-party PDFs | 5, all in `packages/silicon/docs/` |
| Tracked files over 1 MB | 5 (4 of the PDFs and `evidence/redteam/phase4/runs.jsonl`) |
| Tracked files that contain a home-folder path | 873 (605 under `evidence/redteam/`). History is not rewritten; see Phase 1 |
| Audit findings F0-F148 | 147 with a verdict row (F89 and F99 are named in text only). Latest verdicts: VERIFIED 63, PARTIAL 30, CONFIRMED_WITH_CORRECTION 14, CONFIRMED 12, other 38 |
| Corrections K1-K100 | 100. K99 and K100 are applied (`117ff0b`) |
| Gaps A1-A28 | 28; table below |

## Gates the plan adds (all phases)

Every phase ends with: the oracle exit 0; FREEZE_v4 11/11; `run_all.py` 0 FAIL; the tests of every component the phase
changed; a commit on a phase branch; a merge into `main`; `git push`. No force-push. Phase 1 and Phase 7 also wait for
the GitHub Actions runs to finish green.

## Targets

### Audit gaps A1-A28 (`evidence/AUDIT_REPORT.md`, latest row of each)

| ID | Latest audit status | Plan status | Phase | Note |
|---|---|---|---|---|
| A1, A8 | NARROWED / OPEN | `PARTIAL` | 3, 18-20 | Red-team isolation is by instruction only. The red teams of Phases 18 to 20 left a log of what they read, which is their own word. Isolation by the operating system needs an account of its own for the agent: needs: the owner's decision |
| A2 | OPEN | `PASS` | 2, 20 | When their code has uncommitted changes, the oracle runs `run_all.py` and, since Phase 20, all seven test folders under `benchmarks/`: a second reader found that it had run three (`.claude/hooks/verify_oracle.py`). It runs neither the axiom audit nor the chip's proofs: GitHub does, on each push (`lean-proofs.yml`, `silicon-formal.yml`) |
| A3 | OPEN | `PASS` | 20 | Linux builds reproduce. Windows builds do too, with two settings that keep the link time out of the files: `cvf-lookup.exe`, `cvf-bf16.exe` and `pebble_bench.exe` are the same in two folders, and without the settings each differs `[MEASURED_CPU:Intel64 Family 6 Model 186:6736122]` ([script](evidence/phase20_runs/windows_builds.py), [third run](evidence/phase20_runs/windows_builds.run3.log); in the first two a flag and a control of the script were wrong). One machine, one version of each compiler. An ordinary `lake build` or `cargo build` still writes the time |
| A4 | RUN; PARTIAL | `PASS` | 4, 20 | `cvf-bf16`: the exp and sigmoid traces carry `exe_sha256`, the reproducible build's `45a93265...`, in two clean runs at `620aa79`. Checked by a second reader in Phase 20. `cvf-lookup` was traced again in Phase 20, twice, from two clean builds that give the same file: each trace carries its SHA-256, `96e63bef...`, and opens no weight file and no GPU `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:6736122]` ([traces](evidence/phase20_runs/lookup_trace/console.log)) |
| A5, A6, A7, A9-A11, A13, A15, A23, A26 | CLOSED | `PASS` | - | |
| A12 | OPEN (low) | `PARTIAL` | 20 | `cli.py` and `kit.py` are frozen. The fix is written and tested, and not applied: [`a12_private_copy.patch`](evidence/redteam/phase20_isolated/fixes/README.md). It takes a new pre-registration and freeze: needs: the owner's decision |
| A14 | OPEN | `PASS` | - | `8f0083f` is kept by the tag `redteam-phase6-8f0083f`, which is on `origin` (`git ls-remote --tags origin`, Phase 0). Checked by a second reader in Phase 20 |
| A16 | OPEN (narrowed) | `PASS` | 2 | R07 passes on a clean tree in a committed log, `evidence/redteam/regressions/runs/run_all.b175a99.log`. The arena's `protocol.py` changed after it; `evidence/phase7_release/windows_clone_f9f5f7f/run_all.log` has today's. Checked by a second reader in Phase 20 |
| A17 | OPEN | `PASS` | 4, 18 | `availability: research` (since `f88f08e`); `upstream.commit` and every source pinned to `a95322b` since `cb275dc` (before, to `0acfc72`), on the public `origin`; `reviewed_by: []`, because nobody has reviewed it: needs: another person. Corrected after a second reader in Phase 20 |
| A18 | OPEN (low) | `PASS` | 2 | Fixed at `77fbc4c`, and tested with `jsonschema` (`benchmarks/verifier_challenge/tests/test_verifier_challenge.py`). Checked by a second reader in Phase 20 |
| A19 | OPEN | `PASS` | 2 | `run_all.py --log` saves a log with the commit, tree state, UTC time and command; "clean" leaves out untracked files. Checked by a second reader in Phase 20 |
| A20 | OPEN | `PARTIAL` | 3 | Cadence and window constants are in-sample, on two hosts. New recordings are needed: needs: a GPU |
| A21, A22 | MOSTLY CLOSED | `PASS` | 3, 18, 20 | The arena's timing file names its provers, its tree state and its start time (run 6). The label-audit and trace-score JSONs have a start time since Phase 20 (`label_audit_loho.run2_9830534.json`, `h100_traces_score.run6_9830534.json`). Checked by a second reader in Phase 20 |
| A24 | OPEN | `NOT_IN_REPO` | 3 | No v0.2 phases and no third host: needs: a GPU |
| A25 | OPEN (narrowed to SAIF K99) | `PASS` | 7, 20 | K99 applied at `117ff0b`. Checked by a second reader in Phase 20, who found that its text had gone out of date on 25 December, when the arena's kernels ran on a T4. The brief, the guide and the README now say so |
| A27 | CLOSED WITH RESIDUALS | `PARTIAL` | 3, 8, 20 | A job or a busy GPU left out of the records is caught since Phase 8, as long as its telemetry is in the capture. If the prover deletes that folder too, only a signed capture shows it, and the key for it is optional. Making it compulsory is written and tested, and not applied, because it changes what six tests mean: [`a27_capture_key_required.patch`](evidence/redteam/phase20_isolated/fixes/README.md). needs: the owner's decision |
| A28 | OPEN | `PARTIAL` | 3, 18, 20 | Second red team on the agent fixes. Phase 18: an isolated one, white-box, found no break in false labels, chip ids, omitted work, both bundle signatures and a Windows junction ([results](evidence/redteam/phase18_isolated/README.md)). Phase 20: another, black-box, reached what was left: the slack at the edges of a window, work on one GPU only, phases shorter than 120 s, links and mounts on Linux, and every option of the command line. Six breaks (RB01 to RB06), all in the rules on coverage, labels and signatures and all fixed; short phases and links were refused ([results](evidence/redteam/phase20_isolated/README.md)). Nobody has attacked the fixes: needs: a phase of its own (2 hours) |

### Red-team residuals (`evidence/redteam/RESIDUALS.md`)

| ID | Status in the register | Plan status | Phase |
|---|---|---|---|
| R01, R02, R03, F70, F76, R04-R07, RP6b | CLOSED in software | `PASS` (8/8 regressions PASS) | gate |
| TC-POISON-SLOPE (the "R04 slope poisoning" of the upgrade request) | CLOSED in simulation only, by a check outside the registered criteria, under the trust assumption TA-SLOPE (R08) | `PARTIAL` (TA-SLOPE needs a GPU) | 2 |
| TC-POISON-ENERGY | OPEN (reported-only bound) | `GPU_REQUIRED` (needs a sealed idle-power figure) | - |
| TA-BUSY | OPEN trust dependency | `GPU_REQUIRED` | - |
| T4-POWERCAP | OPEN_UNTESTED_ON_GPU | `GPU_REQUIRED` | 5 (kit only) |
| T4-OPERAND | OPEN by design | `GPU_REQUIRED` | - |
| T2-SILU | OPEN spec gap for `cvf-lookup`; closed for `cvf-bf16` | `PARTIAL` | 4 |
| BRG fidelity | OPEN (narrowed) | `PARTIAL` | 5 |
| packages/silicon RTL, eBPF | "OPEN_NO_TOOLS" in Phase 2C; since then 36/36 SBY tasks ran in WSL (`68e1c8d`) and 40/40 in CI at `00b88f7`, where the eBPF program was also loaded through the kernel's own checker ([log](evidence/phase6_silicon/ci_00b88f7.log)) | `PARTIAL` (eBPF never on a NIC) | 1, 6 |
| T5-FW quorum | tested in Phase 18, no break found: the builder's random tests on all six messages, then an isolated red team, white-box, on heartbeats and licences (too few signers, another kind of message, another authority, replays) and on the stored state after a power cut; the other four kinds of message were only read ([results](evidence/redteam/phase18_isolated/README.md)) | `PARTIAL` | 18 |
| GPU/HBM pebbling, T3 parallel recompute | OPEN_UNTESTED_ON_GPU / NOT_RUN | `GPU_REQUIRED` (bound B2, in `benchmarks/verification_arena/README.md`, holds for any number of processors, but the label time in it has to be measured on the device) | 5 |

**Naming.** The upgrade request asks for `R04_time_channel_slope_poison.py`. `R04` is already
`R04_f70_busy_floor_allowlist_omit.py`, and IDs are never reused, so the slope-poisoning regression is **`R08`**.
**Frozen code.** `closure/timechannel.py`, `link.py` and `criteria.py` are pinned by FREEZE_v4 and are not edited.
Any slope defence is a separate, versioned post-audit validator. It is not part of the frozen v4 criterion H1.4 and is
never reported as if it were.

### Canary Open Problems (`evidence/CANARY_MATRIX.md`)

| ID | Title | Plan status | Note |
|---|---|---|---|
| P018 (Area C03) | Telemetry read-path integrity | `GPU_REQUIRED` | No authenticated read path has run on hardware |
| P019 (Area C03) | Bounding compute from power and analog measurement | `GPU_REQUIRED` | Simulation and a frozen kit only |
| P022 (Area C03) | Training-run power signature | `GPU_REQUIRED` | CPU over published H200 traces (Phase 3, `kimpson_monitor.json`): training windows ranked above all others, but the calibrated false-alarm rate does not transfer (10.1% for 1%). Phase 18: the paper's one-class check, re-implemented, gives the paper's figures ([results](evidence/benchmarks/public_h200/README.md)); still no own run |
| Area C11 (P088 to P092) | Verifiable computation, ZK | `PARTIAL` | `cvf-bf16` Lean-proved; not ZK, one operation |
| Area C08, C10 | Roots of trust; replay | `PARTIAL` / `GPU_REQUIRED` | RTL proofs; GEMM determinism kit not run |
| The published list, P001-P127 (Phase 18) | [canaryinstitute.ai](https://canaryinstitute.ai/research/open-problems/) | `PARTIAL` | 63 touched (10 started, 49 analyzed, 4 blocked), 64 not addressed, none solved: [`evidence/COVERAGE_SCORECARD.md`](evidence/COVERAGE_SCORECARD.md) |

### AI Security Forum RFDs (`packages/pilot/external/aisecurity-rfds/docs/STATUS.md`)

| Item | Plan status | Note |
|---|---|---|
| RFDs 001, 002, 031, 032, 033, 034, 035, 037 (8 packages) | `PASS` (recorded upstream run: 1,443 passed, 68 skipped, Linux, 2026-11-07) | Re-run in Phase 2 |
| The other 34 RFDs | `PARTIAL` / `PHYSICAL` / `NOT_ADDRESSED` | Phase 6 scorecard ([`evidence/COVERAGE_SCORECARD.md`](evidence/COVERAGE_SCORECARD.md)): 4 are cited by a component that names the RFD itself (017, 023, 024, 027), 18 are mapped by title only (the RFD texts are not in the repository), 3 have a CAD draft only (006, 020, 028), 9 are not addressed (004, 009, 010, 021, 038-042). Every cited path is checked to exist. No new RFD package is claimed |
| Missing `LICENSE` upstream | `OWNER_DECISION` | Both `aisecurity-rfds` and `cuda-guard` are the owner's own repositories with no licence file |

### Policy sources

| Source | In repo | Coverage today | Plan status | Phase |
|---|---|---|---|---|
| AI 2040 *Plan A* (79 requirements) | `packages/pilot/docs/PLAN_A_COVERAGE.md` (generated) | implemented 27, hardware-gated 22, partial 11, physical 12, policy 7 | `PARTIAL` (hardware-gated rows are `GPU_REQUIRED`) | 2 (traceability test), 6 |
| *Hardwired Pause* | `HARDWIRED_PAUSE_COVERAGE.md` (75 requirements) and `closure pause claims` (114 printed numbers: 111 OK, 3 WORDING) | implemented 40, hardware-gated 7, partial 11, physical 3, policy 14 | `PARTIAL` | 2, 6 |
| MIRI ASI Agreement and FLI Draft Articles | `AGREEMENTS_COVERAGE.md` (99 rows) | software rows 61: implemented 49, hardware-gated 8, partial 4 | `PARTIAL` | 6 |
| RAND mechanisms, AI 2027, VCAD / *Pacing AI* | `TREATY_COVERAGE.md`, `packages/silicon` (`hwgov.vcad`), `packages/contracts` (`vcad_hw_telemetry`) | code and tests per row | `PARTIAL` | 6 |
| Draft bill (`bill.pdf`, a ControlAI discussion draft) | PDF only; "not one of the seven sources and is not used" (`packages/silicon/ARCHITECTURE.md:31`) | none | `NOT_IN_REPO` after the PDF is removed (cited in `SOURCES.md`) | 1, 6 |
| *The SAIN Plan* (sain-plan.ai) | cited in `packages/silicon/docs/SOURCES.md` (PDF not committed); contracts in `packages/contracts/cvf_contracts/` (`sain`, `census`, `regime`) and `schemas/sain/` | Steps 1-4 receipts with covert and overt mechanisms kept apart, the census and tit-for-tat escrow, moratorium versus regulation (45 tests); note 7 exhaustive attestation in `benchmarks/verification_arena` (Phase 5) | `PARTIAL`: contracts tested on invented counts; the mechanisms behind the steps are RTL-proved, simulated, physical or policy (scorecard) | 1 (citation), 6 |

### Vendored packages (`packages/pilot/external/`, all from the owner's own GitHub account)

| Package | Licence file | Recorded tests (MANIFEST, Linux, 2026-11-07) | Plan status |
|---|---|---|---|
| ai-2040-plan-a-toolkit | Apache-2.0 | 282 passed | `PASS`; re-run in Phase 2 |
| ai-2040-verification | Apache-2.0 | 4 passed | `PASS`; re-run |
| aisecurity-rfds | **none** | 1,443 passed, 68 skipped | `OWNER_DECISION` (licence); re-run |
| assurance-curves, compute-ledger, continental-load-registry, covert-timing-warden, fides, frontier-verify, packet-forge, tap-logger-rtl, weight-diode | yes | recorded in MANIFEST | `PASS`; re-run in Phase 2 |
| cuda-guard | **none** | recorded in MANIFEST | `OWNER_DECISION` (licence); re-run |

There are 13 packages; the upgrade request's list of 10 names omits `ai-2040-plan-a-toolkit`, `ai-2040-verification`
and `frontier-verify`.

### Silicon stack (`packages/silicon/`)

| Part | Status today | Plan status | Phase |
|---|---|---|---|
| SymbiYosys | 36/36 tasks `[SBY_PROVED]` at `1133acf` (WSL, oss-cad-suite 20261204) and in CI | `PASS` | 1 (CI), 6 (re-run: [`phase6_silicon`](evidence/phase6_silicon/README.md)) |
| Sealed link between the chips of a hardwired model (Phase 17) | the second fix of *Hardwired Pause* §4.3, at toy scale: 4 more SymbiYosys tasks, 37 tests, auditor rule R6 ([one page](packages/silicon/docs/SEALED_LINK.md)) | `PARTIAL` (toy model; key provisioning and physical attacks out of scope) | 17 |
| RTL simulation, gatesim, zk_vcad, FlexHEG firmware | at `1133acf`: pytest 658 passed in WSL, the 6 CAD tests failing there only for want of the tools and passing on Windows; Rust 34 + 5 + 21 passed. The ct-bench PUF timing failure on some CI runners was a harness artifact, fixed in Phase 6 | `PASS` | 6 |
| `netgw` eBPF | compiled and loaded through the kernel's BPF verifier in CI (job `ebpf`); never attached to a NIC | `PARTIAL` (no NIC, no traffic) | 1 (CI), 6 |
| OpenSCAD / KiCad drafts | 3/3 models render as valid solids, 3/3 schematics ERC-clean (Windows and CI, `1133acf`); drafts, never built | `PARTIAL` (drafts only) | 6 |
| Lean contracts (`formal/contracts`) | 20 theorems, Lean 4.33.1 | `PASS` | 1 (CI) |

### External benchmarks and partners

| Target | Where | Status today | Plan status | Phase |
|---|---|---|---|---|
| The Verifier Challenge | `benchmarks/verifier_challenge/` | label audit 6/6 lies flagged, 0/8 honest; rewritten values pass, and so does training mixed into inference (Phase 18, mixes of real recordings `[SIMULATED_ONLY]`) | `PARTIAL` | 3, 18 |
| Published H100 traces (`jasminexli/verifier-challenge-traces`) | `external_bench/` (ignored) at `0f53155` | used | `PASS` as input | 3 |
| Published H200 corpora (Kimpson on Zenodo; Gargiulo and Kulp on Hugging Face) | `data_cache/` (ignored), checked by checksum | detectors and cross-checks | `PASS` as input | 3, 8, 18 |
| AVO `workload-detectors` | `evidence/benchmarks/avo_workload_detectors/` | 3 detector cards in its template at `1c1c0b0`, which has no trace format or scoring code; nothing submitted | `PARTIAL` | 3, 8 |
| Inference Proofs (`cvf-gpt2`) | `benchmarks/inference_proofs/` | A transparent prover and verifier, not zero-knowledge. On GPT-2 at 512 + 512, both proofs accepted and C1/C6 rejected `[MEASURED_CPU:f88f08e]`. The benchmark's own checks on the tiny twin, at its rules of December 2026: 0 failing steps (run 5) | `PASS` on CPU. The level's own fidelity check is `GPU_REQUIRED` (not run); an estimate on a CPU, with our judge, passes at 81.7% against a bar of 66.6% `[MEASURED_CPU:WSL Ubuntu, Intel64 Family 6 Model 186:cb275dc]`. No image is built | 4, 18 |
| FlashProve (`cvf-bf16`, `cvf-lookup`) | `packages/zk-research/` | SiLU, exp, sigmoid, cos and sin tables Lean-proved over all 65,536 codes; byte-level soundness for all five (cos and sin since Phase 18) | `PASS` for the five tables. FlashProve's committer binding and scale-file block zeroing (Priority B (ii)): `OPEN`, not attempted (Phase 4 log) | 4, 18 |
| VerificationArena (`cvf-pebbling`) | `benchmarks/verification_arena/`, `crates/pebbling` | Phase 5: kernels, chained challenges, bounds B1-B7, an exhaustive-attestation profile and a red team. The defaults stop 2 of 9 evasions; the derived counter-configuration stops 9 of 9 `[SIMULATED_ONLY]`. Phase 12: that rule left out two costs, and with them no simulated timing has a deadline beside a host core at 0.33 us a round | Half storage: closed in simulation only. B7 (scattered reclaim with a cheap label) is refused, not solved. CUDA kernels run on a T4 only (Phase 14); H200 and H100 timings and HBM `GPU_REQUIRED` | 5 |
| Apart AI Verification Grand Challenge, tracks 1-4 | spread over the above | a fuzzer for track 2 and a red team of the track 4 inspector; no entry submitted | `PARTIAL` | 3, 4 |
| SAIF, Side Channel Cloud, AISTOF | `evidence/*_BRIEF.md`, `APPLY_FOR_COMPUTE.md`, `scripts/` | briefs signed off with residuals; kit frozen, not run | `GPU_REQUIRED` | 7 |
| Evitable / SAIN | `packages/contracts` (`sain`, `census`, `regime`); `benchmarks/verification_arena` (exhaustive attestation) | contracts and the CPU reference tested; nothing on hardware | `PARTIAL` | 6, 7 |

### Hygiene, legal and operational security

| Item | Status today | Plan status | Phase |
|---|---|---|---|
| Five third-party PDFs in `packages/silicon/docs/` | removed; `SOURCES.md` cites them with their SHA-256 | `PASS` | 1 |
| `THIRD_PARTY_NOTICES.md` | in the tree | `PASS` | 1 |
| Home-folder paths in tracked files | 873 files | new files: `PASS` (redacted on write, leak scan in CI). Existing files and history: `OWNER_DECISION` (rewriting history needs a force-push, which this plan never does) | 1 |
| `.gitignore` for `data_cache/`, archives, parquet, raw traces | in the tree | `PASS` | 1 |
| Arena test `test_registration_anchors_match_the_pinned_arena_exactly_once` | runs in CI with the arena suite, against the pinned upstream file | `PASS` | 1 |
| `silicon-formal.yml`, link, `actionlint`, schema, `CITATION.cff` checks | in CI | `PASS` | 1 |
| `packages/zk-research/real/` (Mathlib) in CI | job `real` of `lean-proofs.yml` | `PASS` | 1 |

## Scope rules for this plan

- **No GPU result is claimed.** A target that needs an H100/H200 stays `GPU_REQUIRED` however much CPU work goes in.
- **No source is invented.** A catalogue, paper or dataset that is not in the tree, and has not been fetched and
  checksummed, is `NOT_IN_REPO`. No title, number or claim is attributed to it.
- **Time-boxed proofs.** A Lean theorem that is not finished is recorded with the lemmas that are proved and the
  exact open statement. No `sorry`, no weakened statement.
- **Frozen files are never edited.** FREEZE_v4 is checked before every commit.

## Phase log

### Phase 0 (this commit)

- Read `README.md`, `CLAUDE.md`, `.claude/` (settings, five agents, the oracle), both workflows, `CITATION.cff`,
  `evidence/BLOCKER.md`, `redteam/RESIDUALS.md`, `redteam/regressions/README.md`, the latest sections of
  `AUDIT_REPORT.md` (FS, RK, the A-gap rows), `CANARY_MATRIX.md` sections 1, 4 and 5, the coverage-matrix headers, the
  RFD status page and the vendored-package manifest. The 1 MB of other audit and design text was read by
  scripted extraction, not in full.
- Subagent definitions: all five pin `claude-opus-5-5`, at effort `high` (merge-architect, pilot-physicist) or
  `xhigh`/`max` (epistemic-auditor, zk-lean-prover, red-team-breaker). None pins an older model or a low effort.
- Upstream clones: `external_bench/` (ignored) already holds FlashProve `9e2bdd8`, inference-proofs `25769c4` (empty
  working tree, sparse checkout), verification-arena `9dfbc91`, poc-memory-exhaustion `ad5a14a`, FlashProve-Next
  `3f2bc4c`, zk-inference-prover `eb95bfa`, inspector-agents `3828b76` and the H100 traces `0f53155`. They are used
  read-only from there instead of being cloned a second time into `data_cache/upstream/`.
- Baseline gates: see the table above.

### Phase 1: hygiene, licences, CI, OPSEC

| Item | Outcome | Evidence |
|---|---|---|
| `lean-proofs.yml` | Rewritten on `leanprover/lean-action` v1.7.1 (pinned by commit SHA): job `core` (build, axiom audit, regressions), job `real` (Mathlib cache, build of `real/`, axiom audit of its 558 declarations), job `pebbling` (Rust 1.100.0: `cargo fmt --check`, `clippy -D warnings`, `cargo test --release`). The audit check (`.github/scripts/axiom_check.py`) also fails when a listed declaration gives no answer | locally: core audit 185/185 answered, none outside the three axioms `[MEASURED_CPU:9283e0d]`; the logged `real/` audit 558/558 |
| Pebbling crate | `cargo fmt` applied (formatting only); clippy clean; 16/16 tests pass | `[MEASURED_CPU:9283e0d]` |
| `silicon-formal.yml` (new) | oss-cad-suite 2026-12-04 (the WSL build behind 36/36 SBY), pinned by the release asset's SHA-256; `tools/verify.py --gate 1` and `--gate 2` with OpenSCAD and KiCad 9 installed; eBPF compile and a load through the runner kernel's BPF verifier | GitHub run (see below) |
| `repo-hygiene.yml` (new) | Markdown relative links, actionlint 1.7.12 with shellcheck, `check-jsonschema` (14 schemas, workflows, issue forms), `cffconvert --validate`, leak scan of added lines | all pass locally |
| `cpu-checks.yml` | Adds the VerificationArena suite (CPU torch), with the upstream file of the anchor test fetched at the pinned commit and checked by SHA-256 | |
| PDFs | The 5 third-party PDFs (17.5 MB) removed; [`packages/silicon/docs/SOURCES.md`](packages/silicon/docs/SOURCES.md) cites each with its SHA-256. The SAIN Plan is cited there, not committed: its PDF (27 pp.) has note 7 on "exhaustive attestation" on p. 6 | |
| `THIRD_PARTY_NOTICES.md` (new) | All 13 vendored packages and every adapted upstream. `aisecurity-rfds` and `cuda-guard` have no licence: `OWNER_DECISION`. `fides`: copyright holder differs from the GitHub copy: `OWNER_DECISION` | |
| OPSEC | `cvf_contracts.redact` (21 tests); `run_all.py` and `refresh_env.py` redact what they write; [`OPSEC_NOTES.md`](OPSEC_NOTES.md) records the history trade-off (873 files with a home path, 8 run-folder names with a machine name, one non-noreply author e-mail on all commits; history not rewritten) | |
| Arena suite | The skip is gone: 55 passed, 1 deselected (the `gpu`-marked live CUDA test, deselected unless `CVF_RUN_GPU=1`). New torch-free file `test_arena_protocol_cpu.py`: fresh randomness per session, challenge binding and uniformity, the state machine, the wire format, the exact answer-size formula and the capacity figures at the defaults (2 MiB of labels, at most 69,632 answer bytes per session: the CPU reference does not fill HBM) | `[MEASURED_CPU:9283e0d]` |
| Found while doing it | The local upstream checkout of `cheater.py` has CRLF line endings; the anchor test now pins the LF blob's SHA-256 (`9359163f...`) and normalises CRLF | |

**Phase 1 CI, as it ran on GitHub (2026-12-16).** At `03abc13` CPU checks, Lean proofs (core, `real/` with Mathlib,
pebbling) and Repository hygiene passed. Silicon formal failed gate 2 (run 49925397565): 45 of 47 checks passed,
including all 36 SBY tasks, but its pytest step stopped at 5 collection errors, and `adversarial_1_34` depends on that
step. The cause was `ModuleNotFoundError: jsonschema`. `hwgov.audit` and `hwgov.vcad.disclosure` import it at module
level, but `packages/silicon/pyproject.toml` never declared it; the local WSL venv happened to have it. Fixed at
`0216b50` by declaring it. Also missed in Phase 1: audit gap A2 (oracle gating). It is done in Phase 2.

### Phase 2: slope poisoning, audit gaps, fault injection, vendored sweep, traceability

| Item | Outcome | Evidence |
|---|---|---|
| TC-POISON-SLOPE ("R04 slope poisoning" in the request; the regression ID is R08, because R04 is taken and IDs are never reused) | `closure/slope_anchor.py`: a registered anchor `cvf.slope-anchor/1` with several known-FLOP load points from a sealed reference unit, validated fail-closed; busy floor per window = min(fitted floor, anchor cap); per-level busy and energy comparison, with a power-per-extra-busy-second attribution. A secondary analysis: the v4 H1.4 is frozen and still poisonable. R08 FAIL → PASS. `idle_gated` coverage 0.217/0.194 → mean 0.99-1.000 (lowest single trial 0.95), flagged 5/5 at every unit offset. False alarms appear when the reference unit is faster than the trial unit by tol_busy. New trust assumption TA-SLOPE | `evidence/redteam/phase2_slope/`, `RESIDUALS.md` Phase 2 addendum `[SIMULATED_ONLY]` |
| A2 | The oracle runs `run_all.py` when `packages/`, `benchmarks/` or the regressions change, and the three benchmark suites when `benchmarks/` changes | `.claude/hooks/verify_oracle.py` |
| A18 | Already fixed at `77fbc4c` (`minLength`/`maxLength` 64) but untested. A test now validates with `jsonschema` and refuses `<64 hex>\n` in streams and artifacts | `benchmarks/verifier_challenge/tests/test_verifier_challenge.py` |
| A19 | `run_all.py` prints a header (commit, tree state, UTC, command, Python); `--log PATH` saves it redacted | `evidence/redteam/regressions/runs/` |
| Fault injection | NVML (via `HwSource`), DC-bus CSV, PowerSensor3 and pcap: 38 tests, 27 of which fail on the pre-fix code. Fixed: impossible readings, a power limit changed during a block and a CPU-starved sampler stop the block; NaN/inf traces are refused; hostile pcap record lengths are refused before an up-front allocation (measured 256 MiB → 0). DCGM: `NOT_IN_REPO`, no reader exists. Not covered: clock droop (no throttle-reason read), dropped pcap frames (classic pcap has no drop counter) | `evidence/phase2_faults/` `[MEASURED_CPU:0216b50]` |
| Vendored sweep | All 13 suites, re-run on WSL2 from a `git archive` copy: 12 pass. `tap-logger-rtl` FAILs 1 test (`test_verilator_agrees_with_icarus_record_for_record`) because WSL has no `make` and no passwordless sudo to install it. More skips than recorded for tools absent here (tshark/tcpdump, root, node, GPU). All 34 tests the matrices cite pass. MANIFEST.json (the 2026-11-07 run) is not rewritten | `evidence/traceability/external_sweep_raw.json` `[MEASURED_CPU:0216b50]` |
| Plan A and Hardwired Pause traceability | Every cited test was run, not only looked up: 132 pilot tests pass, plus 34 vendored. Plan A, 79 requirements: 49 traced, 11 partial (their tests pass), 19 outside software. Hardwired Pause, 75: 47 traced, 11 partial, 17 outside software. The 114 printed numbers: 111 OK, 3 WORDING, 0 INCONSISTENT. Hardware-gated rows are traced on simulated or mock hardware only | `evidence/traceability/TRACEABILITY.md` `[MEASURED_CPU:0216b50]` |

### Phase 3: public H200 detection, cross-signal check, AVO adapter, Track 4 red team

All numbers are `[MEASURED_CPU_OVER_PUBLIC_HW:<dataset>]` (CPU over someone else's H200 traces) or
`[SIMULATED_ONLY]`. No GPU ran.

| Item | Outcome | Evidence |
|---|---|---|
| Fetch and checksum | `benchmarks/public_h200/fetch.py` (standard library). Hugging Face: Git LFS SHA-256 at a pinned revision. Zenodo: the API's MD5 per part, then every unpacked file against the archive's `dataset/SHA256SUMS`; `--select` takes single runs out of the 23.5 GB panel tar by HTTP range requests. Raw data only in `data_cache/` | `benchmarks/public_h200/README.md` |
| Gargiulo and Kulp, 930 + 680 windows | AUROC 0.9996; TPR 0.980 at the deployed 1% threshold (realised 8/420); 0.1% FPR not resolvable from 420 negatives. Diluted LoRA evades: 46.5% caught naive, 61.8% adversary-aware | `evidence/benchmarks/public_h200/features_eval.json` |
| Kimpson replication, 300 windows | AUROC 0.8315; TPR at 1% FPR 0, because some non-AI kernels score above every training trace. The cross-signal lower bound (NVML power against probe current) **fails as a check**: inference draws half the NVML power of training at the same current, so 20/100 honest inference traces are flagged and 20/100 spoofed training traces caught | `kimpson_replication.json` |
| Kimpson continuous monitoring, replay check | **Not run**: needs about 27 GB of recordings, still downloading at commit time (about 1 MB/s). Code committed (`eval_kimpson.py monitor`, `cross`); results to follow in their own commit | `evidence/benchmarks/public_h200/README.md` |
| Verifier Challenge Traces | Metrics of the committed label audit, nothing re-fitted: AUROC 1.000 (descriptive: the score was chosen after the results were read); 6/6 lies at 0/8 false positives; 0 false alarms in 3.21 h (95% upper bound 0.93 per hour); median latency 922 s, one phase | `evidence/benchmarks/verifier_challenge/label_audit_metrics.json` |
| Evasion suite | Diluted LoRA, dilution, throttled accumulation and chunked optimiser on Gargiulo and Kulp. Cadence padding, co-located mixtures and discarded-update training are in the Kimpson panel (with the monitoring run). Padded decode bursts are in neither corpus: `NOT_IN_DATA` | benchmark README, evasion map |
| AVO adapter | The upstream `OpenLabAIVerification/workload-detectors` at `1c1c0b0` is a scaffold: a detector template and adversary levels A0-A2, with no trace format or scoring code. `avo_adapter.py` renders 3 detector cards in its template from the committed results, with a false alarm rate beside every detection rate, and stops if the template changes | `evidence/benchmarks/avo_workload_detectors/` |
| Track 4 inspector red team | 24 tests: injected instructions (records, claim, `job_id`, `chip_id`, commitment, label log, telemetry), reordered and backdated timestamps, truncated windows, corrupt and poisoned references, swallowed violations. One finding fixed (T4-ECHO: refused prover values were echoed verbatim into the public rationale): 4 tests fail before, all pass after. One strict xfail: a poisoned reference plus job omission passes a lie (TA-REF, with A27) | `evidence/benchmarks/track4_redteam/`, `evidence/redteam/RESIDUALS.md` Phase 3 addendum |

### Phase 4: Lean bf16 function tables, cvf-gpt2, Track 2 fuzzer

| Item | Outcome | Evidence |
|---|---|---|
| Priority A: exp and sigmoid tables | `expTable_correct`, `_tight` (994,159/10^6), `_attained` (994,158/10^6 at 0x3B7F); `sigTable_correct`, `_tight` (996,104/10^6), `_attained` (996,103/10^6 at 0x3C00), over all 65,536 codes `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`. `cvf-bf16 verify-fn` checks both with the byte verifier (`decideBytesExp`, `decideBytesSig`). Clean runs: run 0 at `a589c79` had 3 failing steps, an audit-path bug, and is kept; runs 1 and 2 at `620aa79` had 0 | `evidence/phase4_expsig/` |
| Priority B (i): cos and sin tables | `cosTable_correct`, `_tight` (985,802/10^6), `_attained` (985,801/10^6 at 0x7EC8); `sinTable_correct`, `_tight` (988,299/10^6), `_attained` (988,298/10^6 at 0x7C85), over all 65,536 codes `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`. The range reduction covers the whole bf16 range, with π between two 180-bit fractions (`PiBounds`, by Mathlib's `pi_lower_bound`/`pi_upper_bound`). Clean run at `7065e1e`: 0 failing steps; the audits list 248 + 1 + 2,699 declarations, none outside the three axioms. cos and sin have no byte verifier. The development builds, failures included, are in `dev/` | `evidence/phase4_trig/` |
| Priority B (ii): FlashProve's committer binding (GAPS §55) and scale-file block zeroing (§54(e)) | **Not attempted**: the time box went to (i), and no `sorry` stands in for it. Open: binding in the opening form, and correctness of extraction, for a committer tied to `cp_commit` (a cryptographic extractor statement). "No block is zeroed" is false of FlashProve's verifier as it stands, so it needs a new check before it can be proved. FlashProve's `lean/` is 29,563 files at Lean v4.29.1 and Mathlib `5e932f97` | `evidence/phase4_trig/README.md` |
| Upstream packaging | A technical summary for FlashProve and inference-proofs, the module's file list and a `git archive` command. Not built at FlashProve's pins; no pull request opened | `evidence/phase4_trig/README.md` |
| 4.2 `cvf-gpt2` | A transparent prover and verifier for `l1-gpt2-p512-o512`, not zero-knowledge. On GPT-2 at 512 + 512 tokens, CPU `[MEASURED_CPU:f88f08e]`: commit 298.6 s; prove 84.5 s and 77.8 s; verify without the model folder 67.3 s and 67.7 s, both `ACCEPT`; 513 MB per proof; C1 and C6 rejected. Against an FP32 torch GPT-2, the matched prefix is 6 and 0 of 512 and the teacher-forced top-1 agreement 506 and 477 of 512. The level's fidelity check is `[GPU_REQUIRED_UNRUN]` | `evidence/phase4_cvfgpt2/` |
| The benchmark's own checks (`harness_ci`) | Runs 1-4 on a tiny twin, in WSL2. Run 1 **FAIL** (5 steps: the scratch tree was not a git checkout); runs 2-4 have 0 failing steps. In run 4, with the card pinned, `validate` fails only the `image` rule, every applicable control passes, and the traced verifier opens no model file and no GPU device | `evidence/phase4_cvfgpt2/harness_ci/runs/` |
| Track 2 fuzzer | 3 forgeries, each rejected by the real verifier and accepted with its one defense removed; all 1,500 random mutations rejected `[MEASURED_CPU:9f58c4b]` | `evidence/phase4_cvfgpt2/track2_fuzz.json` |
| A17 | The `cvf-gpt2` card is pinned to `0acfc72`, with `availability: research` and `reviewed_by: []` | `benchmarks/inference_proofs/systems/cvf-gpt2/claim.yaml` |
| Not done in this phase | Kimpson continuous monitoring and the replay check (Phase 3). The recordings, about 27 GB, are now on disk, but the runs were not made | |

**Phase 4 CI, as it ran on GitHub (2026-12-17), at `92596b5`.**

- **On `main`**, all four workflows passed: Lean proofs, CPU checks, Repository hygiene and Silicon formal.
  - Lean proofs took 7m31s. Its `real/` job built all 32 cos and sin chunk modules, `PiBounds`, `Trig`, the AllCodes
    files and `TrigTheorem` from source.
  - Its audit listed 2,699 declarations: none uses an axiom outside the three, and none uses `sorryAx`.
- **On `phase4-formal`**, the same commit, Silicon formal **failed** gate 2 (run 50047445549).
  - One test failed, in `packages/silicon`:
    `tests/ext_i_sidechannel/test_constant_time.py::test_puf_reconstruction_timing_is_noise_bounded_and_the_branchy_control_is_not`.
  - It measured |t| = 13.294 for `puf_reconstruct` against its bound of 10. That is a Welch t-statistic over
    wall-clock timings, taken on a shared runner. `adversarial_1_34` depends on that test, so it failed too.
  - This is the test's first failure in the workflow's history. The only other failed run (49925397565, Phase 1)
    stopped at pytest collection.
  - The same commit passed it on `main` (run 50047451911). Phase 4 changed nothing under `packages/silicon`.
  - The test was not changed and the run was not repeated. Whether it is runner noise or a timing leak that
    usually stays under the bound is open; telling them apart needs repeated runs on a quiet machine.

### Phase 3, completed: Kimpson continuous monitoring and the NVML replay check (2026-12-17)

Both ran on a clean checkout of `1c876f1`, with `eval_kimpson.py` unchanged since `9c52107` (`script_sha256`
`e6eb330b...`), so the method was fixed before these recordings were read. The negative split's 11.6 GB tar was
deleted after `cmp` showed it byte-identical to its six Zenodo parts; the unpacked files (989 checked against
`dataset/SHA256SUMS`, 0 bad) are what the script reads. All numbers are
`[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]`; replay and swap are `[SIMULATED_ONLY]` substitutions into it.

| Item | Outcome | Evidence |
|---|---|---|
| `monitor`, core panel test split (12 runs) | Window AUROC 1.0, TPR 1.0, but **FPR 0.101 at the threshold set at 1% on calibration**: it does not transfer to other sessions | `evidence/benchmarks/public_h200/kimpson_monitor.json` |
| False alarms per monitored hour | idle 103.8; memory-bound 67.8; serving-decode 4.2; steady GEMM 0 (at most 6.3, 95%); two 4 h negative runs 32.7 | as above |
| Hidden training episodes (7 runs) | 192 of 192 detected, median delay 0.98 s; 3 alarms in 0.88 h of serving-only windows | as above |
| Evasion runs | **Concurrent mixture at 0.25: 0 of 170 windows flagged**; mixture 0.5, cadence padding, power cap 50% and discarded updates: 170 of 170 | as above |
| `cross` (NVML against the probe, second by second) | **FAIL as a check**: threshold -0.195 (the lowest honest correlation in development and calibration); 6/19 honest test runs flagged (the episode runs), 1/19 replays and 0/19 swaps caught | `kimpson_cross.json` |
| AVO cards | `cvf-envelope-logreg` gains the monitoring, episode, mixture, padding and replay rows, each with its false alarm rate; the other two cards regenerate unchanged | `evidence/benchmarks/avo_workload_detectors/` |
| `label_audit.py` RuntimeWarnings | A reference with no honest phase no longer takes a NumPy mean of an empty array; `mu` and `sd` stay undefined as before, and every verdict is unchanged (`UNDECIDABLE`); one new test, which fails before the change | `1c876f1` |

### Phase 5: VerificationArena kernels, capacity bounds, exhaustive attestation, red team (2026-12-17)

Code at `5bf2c6a`; no `nvcc` on this machine (Windows or WSL Ubuntu). Details: `benchmarks/verification_arena/README.md`
and `evidence/benchmarks/verification_arena/README.md`.

| Item | Outcome | Evidence |
|---|---|---|
| `kernels/cvf_arena_core.h` (host and device) | byte-exact against `protocol.py` and `exhaustive.py`: parents, labels, Merkle roots, instance roots, challenges, chained challenges, noise. Built with g++ 15.2 `-Werror` and MSVC `/W4 /WX` | `logs/pytest_wsl.run1_5bf2c6a.log`, `logs/pytest_native_msvc_core.run1_5bf2c6a.log` `[MEASURED_CPU:5bf2c6a]` |
| PyTorch C++ extension (CPU path) | built with MSVC and checked against Python (16/16 native tests). Not built in WSL (no `Python.h`); CI's ubuntu-latest builds it | `logs/pytest_native_msvc.run1_5bf2c6a.log` |
| `kernels/cvf_arena_cuda.cu` (fill, Merkle, gather, link saturation, attestation stream, chase) | first compiled and run in Phase 14, on a T4: equal to the CPU path. The attestation stream and the chase have not run | `rehearsal_redteam_20261225T072109Z/` `[MEASURED_HW:Tesla T4:068d993]` |
| Chained challenges (`Verifier(chained=True)`, off by default) | each challenge depends on the previous label; unchained sessions unchanged | arena tests |
| `capacity.py`, bounds B1-B7 | the arena's 0.83 ms answer room and 2,000 GB/s butterfly regeneration allow borrowing 1.66 GB, close to its reported 1.9 GiB unverified. B6 is consistent with Box X (0.43 GB/s implied, inside 0.3-0.6) | `capacity.json` `[SIMULATED_ONLY]` |
| Exhaustive attestation (SAIN note 7) | memory, link and compute exhaustion for one GPU, CPU reference only | `cvf_arena_blue/exhaustive.py` `[GPU_REQUIRED_UNRUN]` |
| Red team E1-E7 | the defaults reject 2 of 9 evasions; the counter-configuration (k = 17, 22,181 chained challenges) rejects 9 of 9 and accepts the honest prover 5/5. The first counter-configuration was wrong, and its own tests found that out. The second left out the hash between two chained reads and a prover that answers from host memory (E8): corrected in Phase 12, `benchmarks/verification_arena/README.md` | `redteam_cpu.json` `[SIMULATED_ONLY]` |
| B7, found by the red team | with a label of a few lookups, a scattered reclaim of a few per cent is invisible to timing. `counter_config` refuses such a device (24 of 45 sweep points) | as above |
| Label time on this CPU | 0.84-1.14 us per label with a kept parent table; 2.0-2.6 us with parents computed (two runs, one core) | `logs/core_selftest_bench.run1_5bf2c6a.log` `[MEASURED_CPU:5bf2c6a]` |
| H200 runner (`redteam/run_h200_redteam.sh`) | one command: build, GPU tests, measure the device, red team at the measured timings, serving with and without attestation | rehearsed on a T4 in Phase 14; not run on an H200 or H100 `[GPU_REQUIRED_UNRUN]` |
| Bulk check (Phase 16, `BULK.md`) | slow labels, walks of whole granules, and a bound on the share of the arena missing from the device, from the rates of the link, the host and hashing; CPU reference, C++ and CUDA, measurement step in the runner | tested on the CPU path; CUDA compiles for sm_75 and sm_90; never run on a GPU `[GPU_REQUIRED_UNRUN]` |
| Rented GPU (Phase 17, `scripts/run_rented_gpu.sh`) | one command on a fresh Ubuntu machine: installs, runs the memory kit and Lucid's harness, removes the GPU's IDs, packs the results, switches the machine off; B200 and B300 accepted | tried end to end on Ubuntu 24.04 with a stand-in for the GPU; never run on a GPU `[GPU_REQUIRED_UNRUN]` |
| Both checks on one GPU (Phase 17, `lucid_studio/joint_measure.py`) | Lucid's solver and the bulk check at the same time: the solver's rate, the answer's time and the bound, alone and together | tested on the CPU path, with a stand-in solver in the tests and with Lucid's own reference solver by hand; never run on a GPU `[GPU_REQUIRED_UNRUN]` |
| The GPU code without a GPU (Phase 19, `benchmarks/verification_arena/sim/`) | an emulator runs the CUDA file and compares its bytes with the CPU path; the hash's cycles counted from the machine code; what an H100 NVL should measure, written down before the run. The walk's reads now go out in groups instead of one by one | bytes equal, since Phase 20 for three of the five kernels also at 94 GB; the count is within half a percent of a T4; `evidence/benchmarks/verification_arena/h100_prediction.md` `[SIMULATED_ONLY]` |
| Merkle trees (Phase 16) | found not attested: a prover rebuilds any path from the labels. `fill_plan` and the joint profile now credit labels only, a third of what they credited | `benchmarks/verification_arena/README.md`, "Merkle trees are not attested" |

### Phase 6: silicon checks, the ct-bench diagnosis, SAIN contracts, coverage scorecard (2026-12-18)

Details: [`evidence/phase6_silicon/README.md`](evidence/phase6_silicon/README.md),
[`evidence/COVERAGE_SCORECARD.md`](evidence/COVERAGE_SCORECARD.md).

| Item | Outcome | Evidence |
|---|---|---|
| Silicon gates 1 and 2 at `1133acf`, WSL2 Ubuntu | gate 1 17/19, gate 2 44/47. Every failure is a tool missing from this WSL: OpenSCAD and KiCad (gate 1, and 6 pytest cases), `lake` (Lean contracts), and the adversarial item that cites the Lean build. 36/36 SymbiYosys tasks `[SBY_PROVED]`; gate-level equivalence; Rust 34 + 5 + 21 | `evidence/phase6_silicon/wsl_gates_1133acf/` `[MEASURED_CPU:1133acf]` |
| The same checks on Windows | OpenSCAD 3/3, KiCad ERC 3/3, the CAD tests 12/12, Lean contracts 20 theorems with standard axioms only | `evidence/phase6_silicon/windows_cad_lean_1133acf/` `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |
| ct-bench PUF timing failure in CI (\|t\| = 13.3 and 16.3 > 10) | **A harness artifact**: class 0 copied its helper data from one buffer, class 1 from 64. On the one CI host that failed (AMD EPYC 9V45), the null control (identical content, different sources) failed as often (7/40) as the test (6/40); the symmetric-source control never did (0/40; 0/280 on 5 CPU models) | `evidence/phase6_silicon/ct_bench_diag/` |
| ct-bench fix | both classes copy from 64 rotating sources. The bound (\|t\| < 10), seeds and positive control (\|t\| > 10) are unchanged. After the fix: 0/60 over the bound, branchy control 60/60 over it; the old harness stays observable as `diag`'s `puf_single_source` | `1d0b68d`, `wsl_postfix_7c03017.log` `[MEASURED_CPU:7c03017]` |
| RCP1 round trip | the receipt the RTL emits and the firmware countersigns passes `packages/contracts`' own checker (schema, decode, MAC, device binding, countersignature) | `tests/ext_a_cycle_auth/test_e2e_annexc.py` step 4 |
| SAIN Plan contracts | Steps 1-4 receipts, covert and overt mechanisms kept apart, census and tit-for-tat escrow, moratorium versus regulation (monitored or inference-only); 45 tests, contracts suite 210/210 | `packages/contracts/cvf_contracts/{sain,census,regime}.py` |
| Coverage scorecard | Canary: 3 supplied IDs Blocked, 124 `NOT_IN_REPO`. RFDs: 8 packaged and tested, 4 cited by a component, 18 by title only, 3 CAD drafts, 9 not addressed. Plan A 79 and Hardwired Pause 75 from `TRACEABILITY.json`; 114 printed numbers re-derived (111 OK, 3 WORDING); VCAD 7 rows tested or proved; SAIN 8 steps, 6 primitives (lithography census: no data, not addressed) | `evidence/COVERAGE_SCORECARD.{md,json}` |
| Not done | No new RFD package and no new defence for an unaddressed RFD; the Canary catalogue is still not in the repository; `TRACEABILITY.json` is the Phase 2 run (`0216b50`), not re-run | - |

### Phase 7: summaries, assumptions, figures, one-command checks, release checks (2026-12-18)

Details: [`evidence/phase7_release/README.md`](evidence/phase7_release/README.md). Nothing in this phase adds a
measurement of the system: it presents results already in `evidence/` and checks that they reproduce.

| Item | Outcome | Evidence |
|---|---|---|
| 60-second summaries | At the top of `SAIF_PILOT_BRIEF.md` (489 words), `VERIFIER_CHALLENGE_BRIEF.md` (402) and `APPLY_FOR_COMPUTE.md` (411): the ask, what is verified today with tags, what GPU hours unlock, the stop criteria, a one-line repro. The Verifier Challenge's stop criteria are labelled as proposed, to be preregistered | the briefs |
| Dossier section 11 | The results since the Phase 6 sign-off, each copied with its tag from the README named in its row (a builder summary, not an audit), and the policy-neutral mapping: SAIN Plan (exhaustive attestation, Steps 1-4), Hardwired Pause, SAIF, VCAD, AVO, SASH, Side Channel Cloud, AISTOF | `evidence/SUBMISSION_DOSSIER.md` §11 |
| `ASSUMPTIONS.md` | The repository's own signature, MAC and hash primitives with versions and quantum status; NVIDIA's P-384 attestation chain (not verified here); P-256, BLAKE3 and SipHash only in vendored code; no post-quantum signature and no hash-based IOP. Covert defection against overt defection and physical retrofit, with the trust roots and open gaps of each | `ASSUMPTIONS.md` |
| `evidence/INDEX.md` | Every evidence folder, with a link and a starting file | `evidence/INDEX.md` |
| Figures | Five, light and dark: bf16 bounds (read from the theorem statements, each reference checked inside its interval), H200 detection, calibration and slope poisoning (R03, R08), pebbling and exhaustive attestation, the SAIN covert/overt matrix (from `sain.py`). `repo-hygiene.yml` redraws them on every push and fails on any difference | `docs/assets/` |
| `Makefile`, `Dockerfile` | `make verify` and one target per workflow job, with the workflows' commands; `make h200-preflight`, `make h200-run`, `make h200-arena`. The Dockerfile pins the workflows' toolchains; `docker-image.yml` builds it when the Makefile or the image changes. The image was not built on this machine (no Docker build here, by the anti-OOM rule) | `Makefile`, `Dockerfile` |
| README refresh | Five proved tables, `cvf-gpt2`, the H200 results, silicon at `1133acf` and `70943fa`, regressions 9/9, contracts 210, Verifier Challenge 109 passed and 1 strict xfail (a known break), figures, the policy mapping | `README.md`, `packages/zk-research/README.md`, `evidence/README.md` |
| ct-bench after the fix, on CI | 0/160 seeds over the bound for `puf_reconstruct` on four CPU models; on the EPYC 7763 runner `ct_eq` crossed its bound in 2 of 40 diagnostic seeds and its positive control in only 9 of 40. Recorded, test unchanged | `evidence/phase6_silicon/README.md` §1 |
| Clean clone on Windows at `f9f5f7f` | FREEZE 11/11; contracts 210; pilot 595 passed, 24 skipped; Verifier Challenge 109 passed, 1 strict xfail; Inference Proofs 20 passed, 1 skipped; `run_all` 9 PASS, 0 FAIL, 0 SKIP; core Lean build and audit (249 declarations, standard axioms only, no `sorryAx`); gate exit 0. **Arena: 1 failed**, 84 passed: an honest answer was rejected once. Three re-runs pass 85/85, and 5,000 honest sessions give 0 rejections (slowest 1.9 ms against a 50.1 ms deadline). Cause not shown; test unchanged | `evidence/phase7_release/windows_clone_f9f5f7f/` `[MEASURED_CPU:Intel64 Family 6 Model 186:f9f5f7f]` |
| The gate under load | The Stop hook ran the gate while the WSL check was running, which broke the one-at-a-time rule. The pebbling crate's `memory_probe_reports` failed (`peak >= now`); it passed 3/3 when nothing else was running. Test unchanged | `evidence/phase7_release/windows_gate_hook/` |
| Makefile in WSL2 at `78a172a` | Two contracts failures under Python 3.14.4: the SAIN hour-24 bug below, and jsonschema 4.19.2's wording | `evidence/phase7_release/wsl_make_78a172a/` |
| SAIN fix (`5267a8f`) | Python 3.14's `fromisoformat` reads `T24:00:00` as the next midnight, so `check_receipt` accepted an hour RFC 3339 does not allow. `sain.issued()` now refuses it on every Python. jsonschema 4.21 or later is now asked for (README, Dockerfile) | `packages/contracts/cvf_contracts/sain.py` |
| Makefile in WSL2 at `5267a8f` | `freeze`, `cpu` (contracts 210, pilot 619, Verifier Challenge 109 and 1 xfail, Inference Proofs 20, arena 98), `rust`, `ebpf` (compile), `oracle`, `figures` (byte-identical on Linux) and `h200-preflight` (dry run: a real run refuses, exit 3) pass. `lean-core` fails (no `lake`), and `regressions` fails on R01's SKIP, as the target requires | `evidence/phase7_release/wsl_make_5267a8f/` `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:5267a8f]` |
| Workflow lint | actionlint 1.7.12 (the CI pin) with shellcheck 0.11.0: 0 problems over all five workflows; check-jsonschema 0.36.0: the workflows validate | `evidence/phase7_release/wsl_env/actionlint_5267a8f.log` |
| Not done | The Docker image was not built here; `docker-image.yml` builds it on GitHub. No GPU work, and no claim was upgraded | - |

### Where things stand after Phase 7

- **Proved:**
  - five bf16 tables (SiLU, exp, sigmoid, cos, sin), each within one unit roundoff of the real function on every
    finite code, with tight constants `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`;
  - the lookup verifiers' soundness;
  - 36/36 SymbiYosys tasks `[SBY_PROVED]`.
- **Measured on CPU:**
  - the H100 label audit over third-party telemetry (6/6, 0/8);
  - the H200 detection results, with their false-alarm rates;
  - `cvf-gpt2` on the Inference Proofs GPT-2 rung;
  - 9/9 regressions.
- **Open:** every GPU result. No H100 or H200 has run the frozen kit, TA-BUSY is unmeasured, the arena's CUDA kernels
  are uncompiled, and no telemetry check yet reads a sensor the prover does not control. `APPLY_FOR_COMPUTE.md` gives
  the requests and their preregistered stop criteria.

### Phase 8: FlashProve gaps, TA-REF and A27, diluted LoRA and cross-signal, cvf-gpt2 drift, Lucid (2026-12-18)

Details: the READMEs of [`evidence/phase8_flashprove/`](evidence/phase8_flashprove/README.md),
[`phase8_verifier/`](evidence/phase8_verifier/README.md), [`phase8_cvfgpt2/`](evidence/phase8_cvfgpt2/README.md),
[`phase8_lucid/`](evidence/phase8_lucid/README.md) and [`benchmarks/public_h200/`](evidence/benchmarks/public_h200/README.md).
No GPU ran in this phase. Nothing frozen in `FREEZE_v4.json` changed.

| Item | Outcome | Evidence |
|---|---|---|
| FlashProve gaps, Lean | Three new core files: `ScaleFile` (blocks switched off, `allBlocksActive`, reference words pass, `wIdle` fails), `HardenedEntry` (`hardenedAccept_iff`; no check of the four is implied by the others) and `TableBinding` (another commitment or argument is rejected; an opened table agrees; a corrupted hit is rejected; a second opening is a collision). 106 new declarations; core audit 354, union {propext, Classical.choice, Quot.sound}, no `sorryAx` `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | `packages/zk-research/FLASHPROVE_GAP_MAP.md`, `evidence/phase8_flashprove/axiom_audit_core.json` |
| Time box | No blocker: every sub-theorem closed within its attempts. The repairs were a match equation in `TableBinding` and one `simp` argument | the gap map, section 5 |
| FlashProve gaps, CPU | Scale files: all four stored examples pass at every layer; a 48-layer `wIdle` file passes at none; the check decides 79,002 of 96,672 attention words; 0 mismatches against `#eval` on 3,004 layers. Sparse corruption of 1, 16 and 256 table entries: rejected whenever a request hits a corrupted entry (1/1, 16/16, 256/256 single-hit calls), accepted with the canonical claim when it misses, rejected over all codes `[MEASURED_CPU:Intel64 Family 6 Model 186:d86f789]` (dirty) | `scale_activity.json`, `bf16_sparse_corruption.json` |
| TA-REF and A27 | `cvf_inspector_agent.py`: `reference_bundle_binding` (an Ed25519-signed `cvf.run-bundle/1` reference, per-file SHA-256) and `capture_time_coverage` (busy rows outside every declared window; `capture_bundle_binding` with `--capture-key`). The former xfail, a poisoned reference plus omitted honest jobs, now passes. Suites 109 passed and 1 xfailed before, 122 passed and 1 xfailed after (the new strict xfail: a deleted phase folder without a capture key). Leave-one-host-out run 7: the omitted-jobs case is verdict 0 / 0 (was 1 / 1); run 8, clean at `803571a`, equals it case by case, and both suites there give 122 passed and 1 xfailed | `evidence/phase8_verifier/`, `evidence/redteam/RESIDUALS.md` Phase 8 addendum |
| Diluted LoRA (Gargiulo and Kulp) | Fixed before any result; run 2 alone at clean `9257788` (run 1 interrupted, exit 4, no output; logged); control equals Phase 3. Single windows: no degree-2 or three-class detector beats the linear baseline on `lora_dilute` (41.2 to 44.7% naive against 46.5%; 30.0 to 60.0% adversary-aware against 61.8%). Pooling a label's 10 captures (Fisher, CUSUM) catches 15 or 16 of 17 labels adversary-aware, but alarms on 5 to 9 of 42 negative labels (12 to 21%) against the 1% each test was set for. Diluted LoRA stays open `[MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d]` | `evidence/benchmarks/public_h200/dilute_eval.json` |
| Kimpson cross-signal | The `rms` control equals Phase 3. Crest factor: 20/300 honest flagged, 11/100 and 19/100 spoofs caught. Band shares: every spoof caught, but 119/300 honest traces flagged and the non-AI error 238 W. Both fail as checks; post hoc `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]` | `kimpson_crosssignal.json` |
| AVO cards | `avo_adapter.py` adds the Phase 8 rows (diluted-LoRA detectors and pooling, cross-signal covariates), each beside its false-alarm rate | `evidence/benchmarks/avo_workload_detectors/` |
| `cvf-gpt2` drift | All approximations off: 512/512 teacher-forced and the full 512-token greedy reply equal FP32, so the adapter is correct. The int8 weights carry the error, and the tied output head carries most of that (mean centred logit error 0.34, against at most 0.055 for any other group). A wider head (int10, the widest the field allows, or float32) cuts the logit error by 60 to 69% and fixes prompt 1's first token, but the greedy prefix stays 2 to 29 tokens. No code defect; the format is unchanged. The benchmark's harness at clean `803571a` (WSL2 Ubuntu): `iproofs validate` fails only the expected `image` rule, 22 adapter tests pass, 8 of 8 applicable controls pass, and the traced verifier opens no weight file and no GPU device. Gate G9 with the benchmark's scanner: FAIL at `803571a` (4 SEC-5 hits, clause numbers read as IPv4 addresses), PASS at `99f47ad` after rewording them; FAIL at `fe1cd0d` (4 hits in the raw harness logs: a kernel version and gcc source locations), PASS at `757aff4` after the benchmark's own log redaction (126 Phase 8 files, 0 hits) | `evidence/phase8_cvfgpt2/` |
| Lucid | TPoW-v1 restated from `SPEC.md`, bit-exact against `tpow-v1.json` and `tpow-tiny.json` (clean `803571a`; 51 tests pass at `99f47ad`); the joint TPoW + cvf-pebbling epoch (`INTEGRATION.md` 10's memory gap) with a verifier that refuses faked units, dropped instances and edited openings; the RCP1 and Sovereignty Certificate map (RCP1's Ed25519 cannot sign an Annex A token); kits `run_lucid_studio.sh` and `run_lucid_lab.sh`, never run | `benchmarks/lucid_studio/`, `evidence/phase8_lucid/` |
| Requests | `APPLY_FOR_COMPUTE.md`: Lucid Research Access and Lab Access sections with report outlines; Side Channel Cloud and AVO updates; AISTOF narrowed to multi-node NVLink or InfiniBand and extra H200 hours | `evidence/APPLY_FOR_COMPUTE.md` |
| README and CLAUDE.md | "What is uniquely new here" at the top; the policy table stays below the results and figures; figures redrawn at the end, byte-identical (no figure's input changed). The tag table and CLAUDE.md rule 1 now list every tag in use (`MEASURED_CPU_OVER_PUBLIC_HW`, `GPU_REQUIRED_UNRUN`, `UNCOMPILED_NO_NVCC` were missing); CLAUDE.md gains the one-job-at-a-time WSL rule | `README.md`, `CLAUDE.md` |
| Not done | No GPU work. The joint epoch has no GPU code. The answer deadline of the memory part is unmeasured. The RFC 6962 code has no external known-answer roots. No isolated red team re-attacked TA-REF or A27 | - |

### Phase 18: the work that needs no GPU (2026-12-30 and 31)

No GPU ran in this phase. Nothing frozen in `FREEZE_v4.json` changed. Phases 9 to 17 have no entry here; their results are in
the tables above and in the pages under `evidence/`.

| Item | Outcome | Evidence |
|---|---|---|
| cos and sin | A byte verifier for both, with the theorems, controls, mutation battery and trace that exp and sigmoid have | [`phase4_trig/`](evidence/phase4_trig/README.md) |
| `cvf-gpt2` | Brought to the benchmark's rules of December 2026, and its fidelity check estimated on a CPU | [`phase4_cvfgpt2/`](evidence/phase4_cvfgpt2/README.md) |
| Hidden training | Mixes of real recordings show how much training the label audit misses `[SIMULATED_ONLY]` | [`verifier_challenge/`](evidence/benchmarks/verifier_challenge/README.md) |
| Kimpson's one-class check | Re-implemented. Run 1 had two days mixed up; run 2 gives the paper's figures | [`public_h200/`](evidence/benchmarks/public_h200/README.md) |
| Lucid | The beacon's signature can be checked, and the RFC 6962 code agrees with outside vectors | [`phase8_lucid/`](evidence/phase8_lucid/README.md) |
| Firmware | Random tests of the signed messages | [`RESIDUALS.md`](evidence/redteam/RESIDUALS.md) |
| Canary | The published list of 127 problems mapped | [`COVERAGE_SCORECARD.md`](evidence/COVERAGE_SCORECARD.md) |
| Audit | Findings F149 to F163. Since Phase 20: the beacon check and the hidden-training mixes were run again with their commit and start time, both test logs name every test, the pages give the time of the two long runs (K109, K110, K112), the label audit and the trace score have a start time (A21, A22), and Canary's files are pinned (K104) | [`AUDIT_REPORT.md`](evidence/AUDIT_REPORT.md) |
| Isolated red team | Four targets, one break: RB01, a verified share above 100% in the whitelist check. Fixed in Phase 20 | [`phase18_isolated/`](evidence/redteam/phase18_isolated/README.md) |

### Phase 20: what Phases 18 and 19 left open (31 December 2026)

No GPU ran. Part A is `9830534`.

| Item | Outcome | Evidence |
|---|---|---|
| The chip's proof | RB12 and RB13 closed, RB14 in part, and the four changes of this phase's red team: the proof passes on the design `[SBY_PROVED]`, and on none of those that a red team changed: FAIL or UNKNOWN. Still open in RB14: one flipped bit (needs: the owner's decision) | [`proof.log`](evidence/phase20_runs/proof.log), [`proof.run2_063e966.log`](evidence/phase20_runs/proof.run2_063e966.log) |
| Whitelist check | RB01 of Phase 18 closed: no more counts as verified than the meter saw | [`rb01.log`](evidence/phase20_runs/rb01.log) |
| Checks together | Three sentences corrected (RB04 to RB06), two theorems added `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | [`compose_ci_9830534.log`](evidence/track2_zk/compose_ci_9830534.log) |
| The GPU code at full size | The emulator had cut every address to 32 bits. With that fixed, walks, slow labels and chained answers over 94 GB give the CPU path's bytes, and four planted faults that a small size misses are noticed `[SIMULATED_ONLY]` | [`sim.run2_9830534.log`](evidence/benchmarks/verification_arena/logs/sim.run2_9830534.log) |
| Cited scripts | One test now runs six functions that coverage rows cite and no test covered | [`test_script_rows.py`](packages/pilot/tests/test_script_rows.py) |
| Agents | The five definitions in `.claude/agents/` move from Opus 5.5 to Opus 5.6, which the main sessions already ran on | `.claude/agents/` |
| Result files | The beacon check and the hidden-training mixes were run again with their commit and start time, both test logs name every test, the pages give the time of the two long runs (K109, K110, K112), the label audit and the trace score have a start time (A21, A22), and Canary's files are pinned (K104) | [`phase8_lucid/`](evidence/phase8_lucid/README.md), [`verifier_challenge/`](evidence/benchmarks/verifier_challenge/README.md) |
| Isolated red team | Five targets, ten breaks, all fixed or corrected: six in the inspector agent, and one each in the proof of the weight lock, two sentences about `Compose.lean`, the whitelist check and the emulator runner | [`phase20_isolated/`](evidence/redteam/phase20_isolated/README.md) |
| Gateway check | One test had failed with the numpy that Ubuntu ships: the tolerance flagged honest toy answers, about as often as its 1% says. It now has a margin of four | [`gateway_wsl.log`](evidence/phase20_runs/gateway_wsl.log) |
| Vendored suites | At `9830534` one of 2,780 tests failed: `tap-logger-rtl` counted no flip-flops, because Yosys 0.71 prints its table with the count before the name. The vendored parser now reads both orders. At `6736122` all 13 suites pass: 2,689 tests passed, 91 were skipped and none failed `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:6736122]`. The same change in the repository of `tap-logger-rtl` itself: needs: the owner's decision | [`run2`](evidence/traceability/external_sweep_raw.run2_9830534.json), [`run3`](evidence/traceability/external_sweep_raw.run3_6736122.json) |
| Traceability | At `9830534`, on Windows, 137 of the 138 cited tests passed and one was skipped for want of `nvcc`, so the page was left alone. At `6736122`, in WSL with `nvcc`, all 138 passed and none was skipped | [`TRACEABILITY.md`](evidence/traceability/TRACEABILITY.md) |
| Second reader | An agent new to this work read eleven functions and nine rows of the table of gaps. It found one coverage row that promised more than its code (VP-IO.4), two gaps with a wrong note (A2, A17) and sentences about GPU runs that were out of date since 25 December. All corrected | [`SECOND_READER.md`](evidence/phase20_runs/SECOND_READER.md), [`SCRIPT_ROWS.md`](evidence/phase19_pilot/SCRIPT_ROWS.md) |
| Old gaps | A3 (Windows builds) and A4 (the trace of `cvf-lookup`) closed; the gate runs every test folder under `benchmarks/` (A2) | [`windows_builds.run3.log`](evidence/phase20_runs/windows_builds.run3.log), [`lookup_trace/`](evidence/phase20_runs/lookup_trace/console.log) |
| Fixes that wait | Three, written and tested but not applied, because they change a frozen file, the chip's design or what tests mean: A12, A27 and the rest of RB14 (needs: the owner's decision) | [`fixes/`](evidence/redteam/phase20_isolated/fixes/README.md) |
| Audit | 15 findings, F179 to F193: every number that has a result file matches it; four sets of runs had not been kept, two sentences were wrong, one closure was partial. All answered: the runs were made again and kept, the sentences corrected. The auditor may read only `evidence/` and the packages' front pages. The builder compared the numbers on the ten other pages that changed and found one out of date; a check by somebody else: needs: another person | [`AUDIT_REPORT.md`](evidence/AUDIT_REPORT.md), [`phase20_runs/`](evidence/phase20_runs/README.md) |

### Phase 21: the newest GPUs, before we have one (1 January 2027)

No GPU ran. Part A is `eb1d4a0`.

| Item | Outcome | Evidence |
|---|---|---|
| What the memory check should measure | Written down for the H100, H200, B200, B300 and Rubin before a run, from the machine code and other people's measurements `[SIMULATED_ONLY]` | [`gpu_estimates.md`](evidence/benchmarks/verification_arena/gpu_estimates.md) |
| The GPU code beyond 137 GB | Three kernels over 310 GB give the CPU path's bytes, and a planted fault that 94 GB misses is noticed there `[SIMULATED_ONLY]` | [`sim.run4_eb1d4a0.log`](evidence/benchmarks/verification_arena/logs/sim.run4_eb1d4a0.log) |
| The timing model | Two wrong settings corrected: the shuffle's latency, and 20% too much memory bandwidth for the H100 NVL, which the frozen `h100_prediction.md` was made with. An H200 and a B300 added | [README](evidence/benchmarks/verification_arena/README.md) |
| Approved operations | The digest had left out the second form of the code that files for Blackwell hold, and the symbols, which say where a kernel starts. Now it covers the whole file, tested for the H100, B200, B300 and Rubin | [`approved_ops.log`](evidence/phase21_runs/approved_ops.log) |
| Power against temperature | On four real H100 recordings, 27 of 38 windows show it when a fifth of the power is left out, and no honest window is flagged; the forgery is simulated | [`verifier_challenge/`](evidence/benchmarks/verifier_challenge/README.md) |
| What a token costs | A declared number of tokens leaves the energy open by 154.9% (median) on a B200; with the batch size declared too, 4.2% | [`verifier_challenge/`](evidence/benchmarks/verifier_challenge/README.md) |
