# Submission dossier (Phase 3)

| Field | Value |
|---|---|
| Audited tree | `main` at `bcfc5e313457d867c30e3139b7e1da39f766444f` (Phase 2C complete). Phase 3 adds only files under `evidence/`; no implementation package changed. |
| Read together with | `AUDIT_REPORT.md` (ledger, figure checks F01-F42, corrections K1-K21), `CLAIM_CARDS/README.md`, `CANARY_MATRIX.md`, `redteam/RESIDUALS.md` |
| Date | 2026-12-04 |
| Hardware used | One CPU (Intel Core 7 240H, Intel64 Family 6 Model 186) and WSL2 Ubuntu 26.04 / g++ 15.2.0. **No GPU in any workspace run** (`ENVIRONMENT.json`). The only GPU data are the historical Tesla T4 shakedowns (NVML only), recorded upstream before federation. |

Every number below appears in `AUDIT_REPORT.md` with verdict CONFIRMED or CONFIRMED_WITH_CORRECTION and the figure ID given in brackets. Anything the audit downgraded, superseded or could not back is left out of the result summaries and listed in section 4.

## 1. In one paragraph

This workspace federates a preregistered GPU energy- and time-closure pilot (`packages/pilot`, from `plan-a-closure`) with hardware-governance drafts (`packages/silicon`, from `ai-hardware-governance`), a shared receipt and controls contract (`packages/contracts`), and CPU/formal work on inference proofs and memory-exhaustion pebbling (`packages/zk-research`). A separate agent red-teamed the work in Phase 2B (white-box) and the two confirmed findings were fixed in Phase 2C. The formal and CPU results are real and pinned. Every hardware question the project exists for is still open: no H100/H200 has run any of this, and every T4 shakedown on record ended UNDERPOWERED or FAIL.

## 2. Three results

None of the three has been reviewed outside this project. We have not done a systematic literature search, so "new" below means "not found in the upstream repositories we build on", not "novel to the field".

### Result A: canonical, unique proofs for a Lean-verified lookup verifier, and a mutation and sanitizer audit of FlashProve's `cp_verify`

- **What was fixed (R01).** The Phase 2B red team showed that `cvf-lookup verify` accepted proofs padded with zero-multiplicity entries: a second, different proof of the same true statement. `decision` now requires every multiplicity to be at least 1 (`dcc7aee`).
- **What is proved.** `decision_sound` (if any claimed output differs from hard-SiLU of its input, at most 2^-128 of the p^3 challenge triples are accepted, p = 2^64 - 2^32 + 1), `decision_rejects_zero_mult`, `canonical_unique` and `accepted_unique` (two accepted strictly increasing proofs with the same per-value row counts are equal). 59/59 audited declarations use only `propext, Classical.choice, Quot.sound`, with 0 `sorry` and 0 forbidden tokens in 13 `.lean` files `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` (F11, F12, F13).
- **What was tested on the fix.** Mutation families 0/8,083 accepted (Phase 2B: 205), bit flips 0/58,352, tamper 512/512 rejected, controls C1-C8 all rejected `[MEASURED_CPU:Intel64 Family 6 Model 186:dcc7aee]` (F14). R01 went from FAIL to PASS on both the native and the WSL build (F16), and passed again on `main` `[MEASURED_CPU:Intel64 Family 6 Model 186:da8fcdf]` (F18; that log carries no commit of its own).
- **The `cp_verify` bridge (tested, not proved).** FlashProve's C++ verifier at `9e2bdd8`, built with g++ 15.2.0, rejected 6,580 of 6,580 mutated proofs (T1c) `[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4/2660d3d; FlashProve 9e2bdd8]` (F28). Its accepted-reply sweep accepted the stored reply and 0 of the 511 others (F38). The Lean model of its lookup tie agrees with the reference `cp_ref` on 20,000/20,000 E-field operations and 1,203/1,203 tie instances `[MEASURED_CPU:Intel64 Family 6 Model 186:dcc7aee]` (F15). That comparison is against `cp_ref`, not `cp_verify`'s own code path (K20).
- **Sanitizers (T1d).** UBSan, ASan (use-after-scope, use-after-return) and `-ftrivial-auto-var-init=pattern` builds of the unmodified `cp_verify` gave 0 sanitizer reports and 0 verdict differences from the stock build on 121 inputs (the honest proof plus 120 mutations). Peak RSS was 1.88 / 1.50 / 1.37 GB (UBSan / ASan / pattern) `[MEASURED_CPU:Intel64 Family 6 Model 186:FlashProve 9e2bdd8; workspace commit not recorded]` (F29). The gcov coverage build ran on 9 inputs, not 121 (K5).
- **What this result is not.** The proofs cover the pure function `decision`. They do not cover `Main.lean`'s parser and IO, Lean's compiler and runtime, or the OS random source. The verifier reads the input and output in the clear, so it is a reference verifier, not a succinct or zero-knowledge proof system. It proves hard-SiLU (h-swish, Q8.8), not true SiLU: against FlashProve-Next's true-SiLU `Elem_f` bound the error exceeds the bound by about 257x in bf16, 2056x in fp16 and 1.68e7x in fp32 `[SIMULATED_ONLY]` (F30). It must not be cited for true SiLU. Nothing about `cp_verify`'s C++ is proved.

### Result B: DRSample+BRG overlay vs replace, defects in the reference code, and fresh challenges (R02)

- **Implementation status.** `cvf-pebbling` rewrites DRSample parent sampling from Algorithm 1 of Alwen-Blocki-Harsha (ePrint 2017/443), with SHA-256 written from FIPS 180-4. **It is not a clean-room implementation.** Its author had read the earlier ~30-line port from poc-memory-exhaustion (`PROVENANCE.md:15-17`). The paper PDF returned HTTP 403 and has not been read against.
- **Two variants, two different answers.** Our original `drsample+brg` adds the bit-reversal edge as a third parent (overlay, indegree 3). The reference `index_alpha` in Antiparallel-DRS-BRG `d2fe11d` (`core.c:236-268`) replaces the long edge instead (indegree 2). Both were measured on a fresh `git archive` build of `c36ebe1`, with n = 2^16, 2 repeats x 1,000 fresh challenges, and the cost metric "labels recomputed per challenge", comparing each graph's best space-saving prover against plain DRSample's at the same budget:

  | budget | overlay best/best | replace best/best |
  |---|---|---|
  | 1/2 | 1.47x (1.30-1.64) | 0.95x (0.86-1.05) |
  | 1/4 | **1.81x (1.66-1.96)** | **0.79x (0.70-0.87)** |
  | 1/8 | 1.05x (1.00-1.09) | 0.64x (0.63-0.65) |
  | 1/16 | 0.99x (0.98-1.00) | 0.66x (0.64-0.68) |

  All `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` (F22, F23; `redteam/phase2c/r02/rebench_16_c1000.out.txt`). The ranges in brackets are the minimum and maximum of the 2 repeats, **not confidence intervals** (K1). Reading: at these settings, the overlay makes a space-saving prover recompute more than plain DRSample does, while the replace structure makes it recompute less. A faithful "replace" BRG is therefore not an improvement over plain DRSample in this metric, at this size, on a CPU.
- **Defects in the reference code** (static reading plus a Python transcription of `index_alpha`; the C was not compiled or run) `[SIMULATED_ONLY]` (F25):
  - the bit reversal is hard-coded at 18 bits with a 17-bit mask, so at m = 2^18, 32,640 of 131,069 BRG references point at the block itself or forward, and every target is even;
  - `srand(123456)` is called inside `index_alpha` on every call, so the long-edge offset is one constant per dyadic band (13 of 15 bands at m = 2^16);
  - the long edge is anchored at `a - 1` (off by one).

  Our `drsample+brg-replace` keeps the reference's structure (replace, indegree 2) and fixes all three. Whether the [BHKLXZ19] paper specifies overlay or replace is **not established**, because the paper's text has not been read.
- **R02 fixed.** `pebble_bench` used to draw challenges from a public constant, so a prover could know them in advance. It now draws them from a 32-byte OS-CSPRNG nonce, after the kept set has been hashed (`c36ebe1`). In a crate test, a prover that knew the old constant challenges recomputed 0 labels on them, against 1,984, 2,032 and 1,370 per fresh challenge `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1 (inferred; the log carries no commit)]` (F20). R02 went from FAIL to PASS on `main` (F18).
- **What this result is not.** This is a single-process CPU benchmark. "Commit" means only that the kept set is hashed before the nonce exists: there is no two-party protocol, no Merkle commitment and no remote prover. No GPU, HBM or parallel-recompute latency figure exists (`OPEN_UNTESTED_ON_GPU`, `NOT_RUN`). Superseded figures (not to be cited): the Phase 2A 5.0x / 7.4x / 6.2x at `6880328` (F26) and the Phase 2B single-seed 1.37x (F27).

### Result C: a federated closure suite, and what its T4 shakedowns showed

- **What it is.** `packages/pilot` (`plan-a-closure` at `95b8f5f`) is a preregistered energy- and time-closure pilot: hidden-load detection against a conformal threshold, decision rules H1.1-H1.4, bundle verification, a PCAP traffic closure and a DC-bus analyzer. It is joined to `packages/contracts` (shared RCP1 receipts and RFC-0008 negative controls) and `packages/silicon` (`ai-hardware-governance` at `25eaacc`).
- **Hardware record: no pass.** All eight runs were on Tesla T4s, with the GPU's own NVML counters (which the operator can spoof) as the only meter `[MEASURED_HW:Tesla T4 (NVML only, spoofable):aeb765c/1437be4/8735b11]` (F31). The code commits are those of the `AnonRish/plan-a-closure` clone; the `60a2d38` / `1656ad4` / `438fcbd` printed in the bundles no longer resolve (K7).
  - run 1 stopped at `hw-selftest`;
  - run 2's bundle was lost;
  - runs 3-5 were UNDERPOWERED;
  - runs 6, 7 and 8 and the declared 6+7 campaign were FAIL. The campaign's closure gap was 5.6%, and 12.3% with the measured efficiency slack, against a preregistered threshold of at most 5%.
- **On 321/321.** H1.4's time bound covered the hidden load's true use in 321/321 hidden blocks of the 6+7 campaign `[MEASURED_HW:Tesla T4 x2 (NVML only):8735b11]` (F32). This is the repo's own non-adaptive measurement inside a FAIL campaign. It is not a red-team result and not an H100/H200 result.
- **Test ledger (Phase 1, Windows, workspace at federation; the logs carry no commit, `29bbe65` is inferred; F01-F05).**
  - contracts: 144 passed;
  - pilot: 444 passed, 24 skipped. 23 Windows failures became win32 skips through a conftest list added at federation and were never run on Linux (K15);
  - silicon: 64 failed, 416 passed, 183 errors, out of 663.

  The silicon formal gates did not run: `sby` and `yosys` are absent, so no `[SBY_PROVED]` claim exists (F08).

## 3. Claim Cards in brief

| Card | Integrity | Confidentiality | Fidelity | Formally verified | Trust assumptions |
|---|---|---|---|---|---|
| (a) `cvf-lookup` hard-SiLU lookup | Mostly met | Not met | Not met | Mostly met | Partly met |
| (b) `cp_verify` bridge | Partly met | Unverified | Partly met | Not met | Partly met |
| (c) DRSample / BRG pebbling | Partly met | Not met | Not met (overlay) / Partly met (replace) | Not met | Partly met |

No petal is Met. No Phase 2C fix has been re-attacked by an isolated red team, and the Phase 2B red team was white-box (CLAUDE.md rule 6; audit A1).

## 4. What is NOT claimed

- Any H100/H200, HBM or GPU-latency result. `T4-POWERCAP` (time channel) and GPU pebbling are `OPEN_UNTESTED_ON_GPU`. The Phase 2B wording "held" / "not broken" is superseded (`RESIDUALS.md`; K3).
- Any `[SBY_PROVED]` RTL property, or any eBPF load or verifier result (`OPEN_NO_TOOLS`).
- True-SiLU soundness (257x bf16 spec gap), proofs of `Main.lean` IO or the compiler, zero knowledge, or succinctness.
- FlashProve 1,317x / SASH 62,160x overheads (unbacked here; K14). Upstream pilot counts of 438 / 461 / 2,708 tests (K9). Silicon "18 items addressed" (F09).
- Any Canary P-ID status beyond `Started` / `Analyzed` / `Blocked` / `Failed`. The catalogue is not in the repo, so every P-ID mapping is unverified (`CANARY_MATRIX.md`).

## 5. Pinned commits

| What | Commit |
|---|---|
| Audited workspace tree | `bcfc5e3` (`main`) |
| Phase 2C merge on `main` | `da8fcdf` |
| R01 fix (Lean) | `dcc7aee` |
| R02 fix, BRG overlay tag, replace variant | `c36ebe1` |
| DRSample rewrite from Algorithm 1 | `d7dfc9d` |
| T1c bundle | `2660d3d` / `7f739e4` |
| `plan-a-closure` (federated) / T4 code | `95b8f5f` / `aeb765c`, `1437be4`, `8735b11` |
| `ai-hardware-governance` (federated) | `25eaacc` |
| FlashProve / FlashProve-Next | `9e2bdd8ff5bf9c62f18263d7dac189b0400b260c` / `3f2bc4c9eedbfc8cc6fb103c85deee9d3268edae` |
| inference-proofs / poc-memory-exhaustion (AVO) | `25769c4a10ae4e14681c886da0f64ef64e1d4db6` / `ad5a14aeda119c61ed01bd9fef619c64ae8083da` |
| verification-arena / zk-inference-prover (SASH) | `9dfbc91469c4c4e388fab4827f72da4813d04164` / `eb95bfa887299d1637550228d42086c27cbb2b3b` |
| Antiparallel-DRS-BRG (reference) | `d2fe11d` |
| Toolchain | Lean 4.36.0 / lake 5.0.0 (no Mathlib); rustc and cargo 1.100.0; Python 3.12.10; WSL g++ 15.2.0 |

## 6. Reproducing it

All commands run from the workspace root on Windows (PowerShell or `cmd`) unless marked WSL. **Logged** means the command appears in the cited log. **Reconstructed** means the log has no command line, and the command comes from the script's docstring or README. A reconstructed command has not been run in exactly this form.

| # | Purpose | Command | Status | Log or source |
|---|---|---|---|---|
| 1 | Workspace gate | `python .claude/hooks/verify_oracle.py` | Logged (R01 worktree at `dcc7aee`; Phase 2A at `93f2e27`); rerun on `main` in Phase 3 | `redteam/phase2c/r01/runs.jsonl:38,44`; `track2_zk/final/verify-oracle.log` |
| 2 | Lean build | `cd packages/zk-research` then `lake build` | Logged | `track2_zk/lean/lake-build.log`; `redteam/phase2c/main_lake_build.log` |
| 3 | Axiom audit | `cd packages/zk-research` then `lake env lean scripts/AxiomAudit.lean` | Logged at `dcc7aee` | `redteam/phase2c/r01/runs.jsonl:22`, `logs/final-axiom-audit.log` |
| 4 | R01 and R02 regressions | `python evidence/redteam/regressions/run_all.py` (needs the `lake build` from row 2 for R01, and `cargo` for R02, which builds `pebble_bench` in a temp copy) | Reconstructed (from the README and docstring) | `redteam/phase2c/main_run_all.out.txt` |
| 5 | R01 alone, against the WSL build | `wsl.exe -d Ubuntu -- env PYTHONDONTWRITEBYTECODE=1 CVF_LOOKUP_EXE=<wsl build>/packages/zk-research/.lake/build/bin/cvf-lookup python3 /mnt/c/<repo>/evidence/redteam/regressions/R01_lean_zero_mult_malleability.py` | Logged at `dcc7aee` | `redteam/phase2c/r01/runs.jsonl:30` |
| 6 | R01 controls and tamper | `cd packages/zk-research` then `python harness/hswish_lookup.py setup <work>`, `... controls <work>`, `... tamper <work>` | Logged at `dcc7aee` | `redteam/phase2c/r01/runs.jsonl:24-26` |
| 7 | R01 differential | `python harness/diff_cp.py --seed c333bf0c7ed23c66e877d72849810492 --lean .lake/build/bin/cvf-lookup.exe --ref "wsl.exe -e /var/tmp/cvf-bridge/tools/cp_ref" --work <scratch> --out <out>.json` | Logged at `dcc7aee` | `redteam/phase2c/r01/runs.jsonl:27` |
| 8 | Pebbling crate tests | `cd packages/zk-research/crates/pebbling` then `cargo test` | Logged (the log has no commit) | `redteam/phase2c/r02/cargo_test_1.log` |
| 9 | BRG rebench, 2 x 1,000 | `python evidence/redteam/phase2c/r02/rebench.py --rev c36ebe1 --sizes 16 --repeats 2 --count 1000 --out <dir>` (builds from `git archive`; about 80 min of CPU) | Reconstructed. Its inner `cargo build --release --bin pebble_bench` and `pebble_bench.exe sweep <dir> 16 1000` calls are logged | `redteam/phase2c/r02/rebench_1000/runs.jsonl` |
| 10 | T1d sanitizer builds (WSL) | `python3 t1d_sanitizer_seq.py --variant <ubsan or asan or pattern or gcov> --out-dir <dir>`. The full g++ argv for each variant is in the log | g++ argv logged; driver call reconstructed | `redteam/runs/t1d/phase2c/phase2c_runs.jsonl` (lines 1, 3, 5, 7) |
| 11 | T4 bundle re-read | `python -m pytest -q packages/pilot/tests` (`test_runs_on_record.py` re-verifies every bundle in-process). Standalone: `python evidence/runs_t4/reread.py evidence/runs_t4/<run folder>` | pytest logged; `reread.py` was not run in this workspace | `phase1_logs/pilot_pytest_run2.log:42` |
| 12 | Contracts | `python -m pytest -q packages/contracts/tests` | Logged | `track2_zk/final/pytest-contracts.log` |

The binaries are not bit-reproducible on Windows: `pebble_bench` `0dad91a4` and `cvf-lookup.exe` `e60a8c5c` were not kept. To reproduce, rebuild from the pinned commit; do not compare hashes.
