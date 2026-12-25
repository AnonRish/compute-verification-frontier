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

---

## Phase 4 addendum (Step 5 audit, 2026-12-09)

| Field | Value |
|---|---|
| Audited tree | `main` at `3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158`: Steps 4.0-4.4 merged; working tree clean at audit start |
| Read together with | `AUDIT_REPORT.md`, "Phase 4 / Step 5 audit" (F43-F75, K22-K33, A6-A9); `CLAIM_CARDS/README.md` cards (d)-(h); `CANARY_MATRIX.md` section 5; `redteam/RESIDUALS.md` |
| Hardware used | The same CPU (Intel Core 7 240H, Intel64 Family 6 Model 186), plus WSL2 Ubuntu 26.04. **No GPU in any Phase 4 run** (F43). The kit's one real-mode run refused with exit 3. No new `[MEASURED_HW]` reading exists |

Sections 1-6 above are the Phase 3 dossier and stay as written. Where they conflict with this addendum, read the addendum. The relevant corrections are K24-K28, K32 and K33 in `AUDIT_REPORT.md`. Each item below names its audit finding. Unless marked otherwise, the verdict is VERIFIED.

### 7.1 Verified locally

**Formal** (machine-checked; covers HEAD by package-tree identity):
- **`cvf-bf16` table theorem.** For every finite bf16 code, abs(T(x) - silu(x)) <= 2^-8 abs(silu(x)) + 2^-120, with silu over the reals. NaN, +Inf and -Inf go to fixed outputs. The max ratio to the bound is in [0.996103, 0.996104]. This is FlashProve-Next's silu `Elem_f` bound. `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` at `1e45a37` (F48).
- **Soundness on raw bytes.** `decideBytes_sound` and `decideBytes_true_silu`: a claim whose bytes are not the canonical encoding of the table's output is accepted on at most a 2^-128 fraction of the challenge triples. `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` (F47). Scope: the pure function only. The `verifyCmd` wiring, file IO, the RNG and the compiler are read, not proved.
- **The binary wire format.** u32 LE decoders that round-trip, strict row order, positive multiplicities, and byte-level uniqueness of accepted proofs with high probability (`decideBytes_unique_whp`). `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` (F47; card (e)).
- **Axiom audit and token scan.** The axiom audit covers 184 core, 1 `main` and 558 real declarations, with union {propext, Classical.choice, Quot.sound}. The re-scan found 0 forbidden tokens in 41 `.lean` files (F45, F46).
- **Silicon formal.** 36/36 SymbiYosys tasks `[SBY_PROVED]` at `68e1c8d` (18 prove, 17 cover, 1 prove_rate). Scope: the properties as written, at their parameters and depths, with the crypto stubbed (W1-W5) (F55, F61). In addition:
  - 20 Lean contract theorems `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` (Lean 4.33.1) (F56);
  - SMT contracts 21/21 and RTL-vs-netlist equivalence, both tool-verified (F56, F75).

**Tested on CPU:**
- **`cvf-bf16` battery,** with 0 accepted that should not be `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` (F50):
  - controls C1-C8, P1 and P2: 10/10 as expected;
  - tamper: 512/512 rejected;
  - bit flips: 8,576 exhaustive (n=64) and 4,096 sampled (n=512);
  - mutation families: 8,207 calls.
- **Verifier CPU time,** median of 7 on Windows: 0.219 / 0.781 / 8.73 s at n = 512 / 4,096 / 65,536 `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` (F53).
- **Linux builds reproduce bit for bit:** `cvf-bf16` `cc4c171e`, `cvf-lookup` `77324822` `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:1e45a37]` (F51). Windows builds do not (A3).
- **Verify without weights** on the R01-fixed `cvf-lookup` and on `cvf-bf16`: 0 weight-like and 0 GPU paths opened `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:1e45a37]`. **PARTIAL** (F52): the trace records no executable hash, and there is one run per binary.
- **Black-box red team** at `7dcf6cd` `[MEASURED_CPU:Intel64 Family 6 Model 186:7dcf6cd]`. **PARTIAL** (F66): isolation was by instruction only, and "no break found" is not a proof of security. Findings:
  - no break on `cvf-bf16` (a 65,536-code mpmath table audit plus 62 decoder cases), `cvf-lookup`, `cp_verify`, `pebble_bench`, eBPF or `zk-vcad`;
  - one break, in the time channel (R03).
- **Silicon at `68e1c8d`** `[MEASURED_CPU:Intel64 Family 6 Model 186:68e1c8d]` (F57-F59):
  - pytest: 657 passed, 6 FAILED (CAD tools absent; the FAILs are kept);
  - gate 1: 17 PASS, 2 ERROR;
  - cargo test: firmware 34, gatesim 5, zk_vcad 21;
  - `tb_core`: 29/29;
  - adversarial matrix: 34/34;
  - eBPF: compiles under clang `-Werror` (object `80c37b5f`).
- **Pilot tests:**
  - POSIX-only tests 23/23 on Linux `[MEASURED_CPU:Intel64 Family 6 Model 186:68e1c8d]` (F58);
  - the full suite at `3d2551f`, a tree identical at HEAD: 490 passed on WSL, and 466 passed + 24 skipped on Windows `[MEASURED_CPU:Intel64 Family 6 Model 186:3d2551f]` (F71).
- **Regressions on `main` at `95565d1`:** R01, R02 and R03 PASS, `run_all` exit 0. R01 and R02 are `[MEASURED_CPU:Intel64 Family 6 Model 186:95565d1]`; R03 is `[SIMULATED_ONLY]` (F68). R01's binary is not logged (A9).

**Simulation only** (synthetic H100-class trace model; no GPU):
- **Step 4.3 adversarial sweep** `[SIMULATED_ONLY]` (F62):
  - `adaptive_fill`, `burst_jitter` and `naive_constant` hold 5/5 in both clock regimes;
  - **`mimic_overlap` breaks H1.4 with locked clocks:** coverage 109/146 = 74.7 % (CP95 68.0-80.5 %), failing in 5/5 seeds.
- **Step 4.4 calibration poisoning (R03)** `[SIMULATED_ONLY]` (F67-F69):
  - before the fix: poisoned coverage 0.000 with flag 0.000;
  - after the fix: coverage 1.000, with the flag still 0.000;
  - always_on: H1.4 0/5 -> 5/5 in both regimes.
- **Slope poisoning** (idle_gated) still makes H1.4 fail in 5/5 seeds in both regimes, before and after the fix `[SIMULATED_ONLY]` (F69, F73).
- **The fix as a whole is PARTIAL** (F72). The audit also found a **FAIL** (F70): the anchor can be dropped through the operator-signed pre-registration (A6).

### 7.2 OPEN_UNTESTED_ON_GPU (nothing below has run on any GPU)

- **The time channel against adaptive loads on an H100/H200:** H4.1-H4.4 of `track4_hw/PREREGISTRATION.md`. This includes `mimic_overlap` and whether co-running is possible and invisible to the busy counter (H4.4).
- **Calibration poisoning (R03, always_on) and slope poisoning (idle_gated) on real counters.** These are not in the frozen pre-registration v1. A v2 is needed before any data (A7).
- **TA-BUSY.** Does the busy counter read 0 at idle, and can its reading be attested (NVIDIA device attestation, or a sampler the verifier runs)?
- **Energy closure against an independent, DC-coupled meter** (H1.5). Separately, the energy floor's idle power (TC-POISON-ENERGY).
- **The tier0 T1 outcome on an H100/H200:** H1.1-H1.4, H1.6, H1.7, H2.1 and H2.3.
- **cuBLAS/nvjet GEMM determinism** run to run, process to process and GPU to GPU (HD.1-HD.4). The batch-invariance check.
- **T4-POWERCAP** on a GPU at its power cap.
- **GPU/HBM pebbling.** T3 parallel-recompute latency (NOT_RUN).
- **Canary items:** P018 (an authenticated read path), P022 (a training-run power signature) and training-step replay (NOT_IMPLEMENTED in the kit).

### 7.3 Every residual after the Step 5 audit

| ID | Status | Where |
|---|---|---|
| A6: the R03 anchor can be dropped by pre-registration | **OPEN; FAIL by code reading** (not executed) | AUDIT_REPORT F70 |
| R03 / TC-POISON-C0 | CLOSED in simulation only, under TA-BUSY, for pre-registrations that carry `busy_idle_floor` 0.0. Not re-attacked by an isolated red team | F72; `redteam/RESIDUALS.md:79` (as corrected by K23) |
| TA-BUSY | OPEN trust dependency; unmeasured | `redteam/RESIDUALS.md:80` |
| TC-POISON-SLOPE | OPEN | `redteam/RESIDUALS.md:81`; F69 |
| TC-POISON-ENERGY | OPEN | `redteam/RESIDUALS.md:82` |
| H1.4 `mimic_overlap` with locked clocks | OPEN `[SIMULATED_ONLY]` | F62; card (h) |
| The conformal flag is blind to a load in its own baseline | OPEN | F72 |
| T4-POWERCAP | OPEN_UNTESTED_ON_GPU | 7.2 |
| T4-OPERAND | OPEN | `redteam/RESIDUALS.md:55` |
| T2-SILU | CLOSED for `cvf-bf16`; OPEN for `cvf-lookup` | F48; K27 |
| R01 | CLOSED. Byte-level uniqueness is proved for `cvf-bf16` only | K28; A9 |
| R02 | CLOSED for challenge predictability (single process) | F68 |
| BRG fidelity | OPEN (narrowed) | unchanged |
| W1-W5: silicon formal scope | OPEN | F61 |
| eBPF load and in-kernel verifier | NOT_RUN (no `bpftool`, no root) | F59 |
| CAD (openscad, KiCad) | FAIL: tools absent | F57 |
| MSVC build | NOT_RUN | `track4_silicon_posix/README.md:34-35` |
| `zk-vcad` forge -> verify, `flexheg-sim`, `gatesim` | Not reconstructed / not fully run / not run by the red team | F66 |
| T5-FW quorum | OPEN (static); golden-vector `cargo test` now logged | K24 |
| GPU/HBM pebbling; T3 parallel recompute | OPEN_UNTESTED_ON_GPU; NOT_RUN | unchanged |
| A2: oracle coverage | OPEN | F44 |
| A3: Windows build reproducibility | OPEN | F51 |
| A7: the kit's freeze omits the scoring code | OPEN | F65 |
| A8: red-team isolation by instruction only | OPEN | F66 |
| A9: regression binary provenance | OPEN | F74 |
| `real/` built on Windows only, from cached Mathlib | PARTIAL | F54 |

### 7.4 Claim Cards in brief (Phase 4)

| Card | Integrity | Confidentiality | Fidelity | Formally verified | Trust assumptions |
|---|---|---|---|---|---|
| (d) `cvf-bf16` true-SiLU verifier | Mostly met | Not met | Mostly met | Mostly met | Partly met |
| (e) `cvf-bf16` u32 decoders and canonical order | Mostly met | Not met | Mostly met | Mostly met | Mostly met |
| (f) silicon gates 1/2 on WSL | Partly met | Unverified | Partly met | Mostly met | Partly met |
| (g) time-channel R03 fix | Partly met | Not met | Unverified | Not met | Partly met |
| (h) H1.4 `mimic_overlap` residual | Not met | Not met | Unverified | Not met | Partly met |

No petal is Met. Cards (d)-(f) are capped by C-RT2 (red-team isolation by instruction only), and card (g) by C-FAIL (F70) and C-RT1.

### 7.5 Pinned SHAs verified by the Step 5 audit

| What | Value | How verified |
|---|---|---|
| Audited tree | `3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158` | resolved; clean at audit start |
| Step 4.1 code / merge | `1e45a3731f6d87c9eafa804e0d13b906fc4677d0` / `c0b0c73086e372f0d913f8c314970b0af3f79ced` | resolved |
| Step 4.2 code under test / merge | `68e1c8dba36cfb7f54699e3897df0719f370b4eb` / `ee9218c3226b4435f4d748933e5a0a6210f144c0` | resolved |
| Step 4.3 sweep / kit freeze / kit real-mode run / merge | `ec2cddbb19c0c0b2fd0c72968d96168e7a553d08` / `89c19a62488b487b7d9436082495dbbab6f472cd` / `fe49be3bf3c36ecfb9f7a15ec0f62fb1b65dfe02` / `0b33ef3e8ad961ccc962e44340b9a0f8ba6aa27b` | resolved |
| Step 4.4 red-team base / merge / blue fix / merge | `7dcf6cd0cf7f8eba7b39ebb9977623ee10587bbc` / `31913efc4a3ee71ad106ca00de190a83af70d66e` / `3d2551fee71f63e5c041c0121d022937519f510a` / `95565d1d790d1c5a98cbaeee73a4e94419b32522` | resolved |
| `packages/zk-research` tree | `b4ca2cc613eed743fca27a42031038846141861c` | identical at `1e45a37`, `c0b0c73`, `7dcf6cd`, `3ab2ea5` |
| `packages/silicon` tree | `674f0cd2fa7d6ff3a0fddf38954c6718062b9f6a` | identical at `68e1c8d`, `7dcf6cd`, `3ab2ea5` |
| `packages/pilot` tree | `e11965eaec58ea66c6054e46d8114ccdf82e52df` | identical at `3d2551f`, `3ab2ea5` |
| `packages/contracts` tree | `fd1cf252ec5465408c22b0e0b9ff99ffbe10a176` | identical at `1e45a37`, `7dcf6cd`, `3ab2ea5` |
| `git archive` of `68e1c8d` (silicon run) | `41f4c2c839901496be970a8bce8f8163d53d547f0a41d266f7a648bc58454a78` | re-derived; equals `track4_silicon_posix/wsl_out/snapshot.sha256` |
| `git archive` of `3d2551f` (WSL pilot pytest) | `a74ce6350a0a5353906e7f4f9a78e6d9bd8bb3c6abf39b9d37fcdb285360bd64` | re-derived; equals the `snapshot_sha256` in `blue_fix/logs/pytest_pilot_wsl.log` |
| bf16 SiLU table (`silu_bf16_table.safetensors`) | `141dd7093219d834ad26b47616bf3cb7c5205f9949370d075305e2aeef6a3146` | logged on Windows and Linux (`track4_bf16/logs/dump-table-win-2.log`); the red team's independent table audit agrees on the content |
| `cvf-bf16`, Linux, `1e45a37` | `cc4c171e68e49ad065e9d2e8eb93809264bc74c8f6d9d0ad1a0f4aff4d8fae64` | logged twice (`wsl-bf16-1.log`, `-2.log`); not re-hashed (in WSL `/var/tmp`) |
| `cvf-lookup`, Linux, `1e45a37` | `773248224659aecae9d694dc10d87d01e0565e725215ad1b0f66046a0f1a35b4` | as above |
| `cvf-bf16.exe`, `main` build of `c0b0c73` (red-team target) | `701dccc9d682091b2e965086433271f11930ce6a60b9bfde384af8864c506570` | `phase4/step4_1_main/verify_oracle.log` (post_run) and `redteam/phase4/BLACKBOX_MANIFEST.json` agree |
| `cvf-lookup.exe` (red-team target) | `18f43d609b664f44e0c4c45c2f118070c2a1d222469601857ed4f1589075047c` | `BLACKBOX_MANIFEST.json` and the red team's run records agree |
| `pod_limiter.bpf.o` | `80c37b5f1accfff18d835f4a79bb79277e85d8368e294cff4e9d0b317e20beec` | re-hashed; equals the red team's export copy |
| `track4_timechannel/sweep.json` | `19e53a10f501a893fa303418576ed67032d85643a46cb52ba53f0042b3dac5f3` | re-hashed |
| `blue_fix/sweep_before.json` / `sweep_after.json` | `542c94414a51be4e44898ec27544044d5e09562e24f2cd9e03e1ffe86dd683ad` / `869947bdfbbf1503cfbf15a4b95577a5b88b9221a3fda07be579734d0c1b0a23` | re-hashed |
| `blue_fix/variants_before.json` / `variants_after_final.json` | `e553aca6c0c3326cadde12c4aca1e2a8c74b24f86eb946258000c5f1e1c52a7a` / `355e404a6b5edd695e9147896ba04ccfd8b67af53a5db1bd5741d2194fe3e18d` | re-hashed |
| `blue_fix/compare.json` | `f0225637807fcd569ddea08441f7182e00d73990be26cc5a323ce2217e9a9441` | re-hashed |
| `track4_hw/FREEZE.json`: 6 frozen files at `89c19a6` | `PREREGISTRATION.md` `d8dfd815...167a`; `run_sidechannel_cloud.sh` `11c57e0b...8733`; `kit.py` `9d9769c8...d886`; `gemm_determinism.py` `e2abc811...1140`; `timechannel.py` `c5270444...1230`; `hw/attackload.py` `cb99f958...e26e` | re-hashed at HEAD; all 6 match |
| `gate2.md` / `gate_level.md` (run 2) | `3172e906b01fa773ed64baa782e0966ea5c67501569c58f9458e9b22c1334a64` / `ca4245a84683e92ec9362fa2147baf6cf85a55219a7ee74f72a0b35ef18ee05c` | re-hashed; equal to the red team's export copies; differ from the upstream copies (fresh) |
| Toolchains | Lean 4.36.0 (`611c117bfaf7b7ae1cfcf246ce6fba31e8f509e9`) for `packages/zk-research`; Lean 4.33.1 for the silicon contracts; Mathlib `fc4f59e5` for `real/`; SBY v0.71-7; Yosys 0.71+205; Z3 4.15.5; clang 21.1.8; Python 3.12.10 (Windows) and 3.14.4 (WSL); torch 2.13.0+cpu | as logged in the bundles |

### 7.6 What is NOT claimed (Phase 4 additions)

- **No new hardware result.** There is no H100/H200 result, and no `[MEASURED_HW]` reading beyond the historical T4 shakedowns cited in sections 2-5.
- **The R03 fix has limits.** It is not claimed to hold:
  - for an operator who writes the pre-registration (A6);
  - on hardware;
  - without TA-BUSY.
- **The time channel is not claimed to resist** slope poisoning, energy-floor poisoning or co-running (`mimic_overlap` with locked clocks).
- **`cvf-bf16` is not claimed to be** zero-knowledge or succinct, to cover more than one operation, or to cover RMSNorm. The executable path is not claimed to be proved.
- **The RTL proofs are not claimed to cover:**
  - MAC or hash security;
  - production widths where the files reduce them;
  - the telemetry observer in the composition;
  - any physical behaviour.
- **The eBPF program is not claimed to** load or pass the kernel verifier, and **the CAD drafts are not claimed to** render or pass ERC.
- **The Phase 4 red team is not claimed to have been** isolated at OS level.
- **No Canary status changed.** None is Done; P018, P019 and P022 are still Blocked (`CANARY_MATRIX.md` section 5).

---

## Step 5 re-audit sign-off (2026-12-10)

| Field | Value |
|---|---|
| Audited tree | `main` at `02b9a8f997414a159364f416ae7fa07ff8e1f0b7`, working tree clean |
| Read together with | `AUDIT_REPORT.md`, "Step 5 re-audit (2026-12-10)": the F70 re-verdict, F76-F82, K34-K39 and A6-A10 |
| Hardware used | The same CPU, and no GPU. Nothing in this sign-off is `[MEASURED_HW]` |

This signs off what the evidence shows at `02b9a8f`. It does not say that everything passes: one regression FAILs, and two findings are FAIL. Sections 1-7 stay as written. Where they conflict with this sign-off, read the sign-off.

### 8.1 Status by item

| Item | Status at `02b9a8f` | Where |
|---|---|---|
| F70 / A6: the R03 anchor dropped through the pre-registration | **FAIL (narrowed); not closed.**<br>- Refused for every trial outside the legacy allow-list `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]`.<br>- Open through the allow-list: R04 FAILs (exit 1). Run 8, with poisoned reference data in `raw.npz`, passes `closure verify`, and its floor bound drops from 980.2 s to 0.0 s `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]`. The poison is synthetic | AUDIT_REPORT F70 (re-audit), F77 |
| F76 (new): raw data not checked on re-read | **FAIL.** The signed chain holds digests of the raw arrays, but no command recomputes them. On a new simulated trial, an edit made after signing passes `verify` and lowers the floor bound from 178.5 s to 100.5 s `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]` (`[SIMULATED_ONLY]` data) | F76 |
| Black-box F70 red-team check (`6055d7c`) | Findings confirmed where re-run. Isolation was by instruction only (A8 OPEN) | F82 |
| A7: the kit's freeze omitted the scoring code | **CLOSED as specified.**<br>- `PREREGISTRATION_v2.md` and `FREEZE_v2.json` pin 10 files, including `link.py`, `trial.py`, `cli.py` and `criteria.py`. All 10 match at `82ce559`, at `02b9a8f` and in the working tree.<br>- Fixing F70 or F76 changes the frozen `cli.py`, so a v3 is needed before any GPU data | F78-F80; K36, K38 |
| A9: regression binary provenance | **CLOSED.** R01 builds from the checkout or takes an explicit binary, and it logs the path, the SHA-256 and HEAD. "Fresh build" means "current according to lake" (K37) | F81 |
| A10 (new): no regression for F76 outside the allow-list | OPEN | AUDIT_REPORT P5.14 |
| Regressions | - R03: PASS at `02b9a8f` `[SIMULATED_ONLY]`.<br>- R04: **FAIL** at `02b9a8f` `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]`.<br>- R01 and R02: PASS at `2376ea3` `[MEASURED_CPU:Intel64 Family 6 Model 186:2376ea3]`, not re-run | `phase4/step5_closure/run_all.log`; this audit's runs |
| R03 / TC-POISON-C0 | CLOSED in simulation, under TA-BUSY, for trials outside the legacy allow-list only | F72; AUDIT_REPORT P5.15 |
| A2, A3, A8 | OPEN | Unchanged |

How to read sections 7.3-7.6 now:
- **7.3, rows A6, A7 and A9:** read them as in the table above.
- **7.4, Claim Cards:** no petal changed. Card (g)'s caps are now C-FAIL (F70, F76) and C-RT2 (AUDIT_REPORT P5.16).
- **7.5, row `track4_hw/FREEZE.json`:** "all 6 match" was true at `3ab2ea5`. At `02b9a8f`, 4 of the 6 match, because `run_sidechannel_cloud.sh` and `kit.py` changed for v2 in `82ce559`. v1 is superseded by `FREEZE_v2.json`, which the kit now checks.
- **7.6, "The R03 fix has limits":** an operator can no longer drop the anchor through the pre-registration of a trial outside the legacy allow-list. Two things are still not claimed: that the legacy allow-list is safe (R04), and that `raw.npz` is checked on re-read (F76).

### 8.2 Pinned SHAs verified by the re-audit

| What | Value | How verified |
|---|---|---|
| Audited tree | `02b9a8f997414a159364f416ae7fa07ff8e1f0b7` | resolved; clean at start and at end |
| F70 fix: code / evidence / merge / builder note | `3cae191d7c708d3ab7893a3594096c86b36af18d` / `743840f9526c068acd164f091213b3c70de96672` / `6db93f9ba1b060d8395f838e5d54a560b2838df8` / `7392c56ab8a9030f6340ba756f11daffa939d36a` | resolved |
| A9: R01 change / closure run | `f38b6e193b42afae760d049f559536c5fe3f9406` / `f776ffc68896271d84a0a010a7442df46b8745dd` (the log's git_head is `2376ea3496a7e28d77bcff5d489614e762d595cd`) | resolved |
| A7: v2 and kit / FREEZE_v2 / kit tests | `82ce559c63ab1a420bb138c6039646ec4cf4f5b6` / `aa20e5b46f4829dc5dc5b5c8df3a9257e1ae350d` / `2376ea3496a7e28d77bcff5d489614e762d595cd` | resolved |
| Red-team check / aborted attempt / merge | `6055d7c2f75954ae7e9bbc5fee825e4e40bcd5c8` / `54262b3624618c2c1efd5766f22668c3bbb6ef2d` / `02b9a8f997414a159364f416ae7fa07ff8e1f0b7` | resolved |
| `packages/pilot` tree | `ea7dc4ab3baed2e57641ecb13e205336d909831f` | identical from `3cae191` to `02b9a8f` |
| `git archive` of `3cae191` (WSL pytest) | `bd8308eaba63fc7a20f3a2f9564a3d284ce46187c28e6d45e6318126bcb1e499` | re-derived; equals `redteam/phase4/f70_fix/pytest_pilot_wsl.log` |
| `track4_hw/FREEZE_v2.json` | the file: `3441a3c27616d6b8b79cbd68f5b17a50cdc360b5d4b44ccf2b93e24f5158814d`; 10 pinned hashes, among them `cli.py` `951412352f7a6a802f00f8b5c0813f96d078780fa9120273b5f7d689bc5964fb` | all 10 re-hashed at `82ce559`, at `02b9a8f` and in the working tree |
| `cvf-lookup.exe` used by R01 at `2376ea3` | `18f43d609b664f44e0c4c45c2f118070c2a1d222469601857ed4f1589075047c` | re-hashed on disk; last written 2026-12-05T08:11:23Z (UTC) |
| Run 8 bundle / its allow-listed pre-registration | `3efade48adb610882a635fc18f7644b4fbba4b4a09800e43510d5d445911f569` / canonical `2d4d20895ecb7ab357d5e2188fc376fc01b4b176ef2ac53d2270106cde623cdd` | re-hashed / recomputed |
| `redteam/regressions/R04_f70_busy_floor_allowlist_omit.py` | `e1195d057dc6c89ce67269c1fdce2af890bbe5335b98b94a149e2f59aa9bee03` | re-hashed; run here, exit 1 |

### 8.3 What this sign-off does not claim

- That F70 is closed, or that `closure verify` checks raw data.
- Any GPU result. Nothing here ran on an H100, an H200 or any other GPU.
- That the red team was isolated at OS level.
- Any Canary status change. P018, P019 and P022 stay Blocked, and none is Done.

---

## Step 5 final sign-off (2026-12-10)

| Field | Value |
|---|---|
| Audited tree | `main` at `245ffbc727ad1e95f18dc3c49969472fb0d21581`, working tree clean (this addendum and its two companion sections are not committed) |
| Read together with | `AUDIT_REPORT.md`, "Step 5 final sign-off (2026-12-10)": P5.19-P5.28 (F70 and F76 final, F83-F90, K40-K46, A2 and A6-A12) |
| Hardware used | The same CPU, and no GPU. Nothing in this sign-off is `[MEASURED_HW]` |

This signs off what the evidence shows at `245ffbc`. It does not say that everything passes: one new finding is FAIL (F89), and two checks are PARTIAL. Sections 1-8 stay as written. Where they conflict with this sign-off, read the sign-off.

### 9.1 Status by item

| Item | Status at `245ffbc` | Where |
|---|---|---|
| F70 / A6: the R03 anchor dropped through the pre-registration | **CLOSED** in software.<br>- R04 PASSes (exit 0) `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]`.<br>- The six legacy T4 runs are exempt only as their exact signed bundles (prereg, `raw.npz` file, results, pinned key, verifying signature); all 24 values re-derived from `runs_t4`.<br>- The anchor still rests on TA-BUSY, which is unmeasured | AUDIT_REPORT F70 (final) |
| F76: raw data not checked on re-read | **CLOSED** in software. `verify`, `reanalyze`, `dcbus-analyze`, `criteria`, `drift`, `pool` and `kit.py busy-idle` refuse a signed trial folder edited after signing; `physics` warns `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]` (`[SIMULATED_ONLY]` data) | F76 (final) |
| B1 / R05: a chain without the whole-file hash was accepted | **PARTIAL.** R05 PASSes and the exact bypass is closed. The orchestrator's change to two existing tests is not a weakening (stronger attacker, same assertions) | F83 |
| F89 (new): a null `raw_npz_sha256` is accepted | **FAIL.** After re-signing, a non-legacy chain with a null file hash passes `verify`, and re-derived H1.4 can move from 100.0% to 14.7% of 34 blocks `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]` (`[SIMULATED_ONLY]` data). It needs a re-signed chain, which new-trial keys already allow | F89 |
| Black-box red-team check of the fix (`ec463ee`) | **PARTIAL.** Every row re-run agrees; the read log was kept as it went. Isolation is by instruction only (A8), and B1's impact was under-measured (K43) | F84 |
| A7: the kit's freeze and the scoring code | **CLOSED for v3.** `FREEZE_v3.json` (frozen at `0d610fe`) pins 11 files, `evidence.py` included; all 11 match at `0d610fe`, at `245ffbc` and in the working tree; `kit.py` checks it. A fix to F89 needs a v4 | F85-F87 |
| A10: a regression for F76 outside the allow-list | **CLOSED by tests** (`tests/test_bundle_integrity.py`), not by a `run_all` regression | AUDIT_REPORT P5.24 |
| A2, A8, A11 (new), A12 (new) | OPEN | P5.24 |
| Regressions | - R04 and R05: PASS at `245ffbc` (run by this audit).<br>- R01-R05: 5/5 PASS at `f1b3101` (log) `[MEASURED_CPU:Intel64 Family 6 Model 186:f1b3101]`; R03 `[SIMULATED_ONLY]`; R01's "fresh build" label as in K37 | F88 |
| Pilot tests | - At `092398d` (logs): Windows 503 passed + 24 skipped `[MEASURED_CPU:Intel64 Family 6 Model 186:092398d]`; WSL 527 passed `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:092398d]`.<br>- At `245ffbc`, by this audit: `test_bundle_integrity.py`, `test_busy_floor_prereg.py` and `test_runs_on_record.py`, 58 passed `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]` | F88 |

How to read 8.1-8.3 now:
- **8.1, rows F70 / A6 and F76:** superseded by 9.1. Row A7: v3 (`FREEZE_v3.json` at `0d610fe`) replaces v2. Row A10: closed by tests. Row "Regressions": R04 now PASSes.
- **8.3, "That F70 is closed, or that `closure verify` checks raw data":** both now hold in software, with the limits in 9.3.
- **7.4, Claim Cards:** no petal changed. Card (g)'s C-FAIL cap is lifted, and C-RT2 applies (AUDIT_REPORT P5.26).

### 9.2 Pinned SHAs verified by this sign-off

| What | Value | How verified |
|---|---|---|
| Audited tree | `245ffbc727ad1e95f18dc3c49969472fb0d21581` | resolved; clean at start and at end |
| F76/F70 fix: code / pre-registration v3 and kit / evidence / merge / full runs | `25aa8d1bb7d48f7476d76838921dc0c70af00b18` / `6d5f45af5ea2743c12b497fc29f11cda0e4b671b` / `db42cb20cf27fd510db846ba4e9357116191892e` / `d6b58f8e931251ab422c4bfa6230fc039a424dde` / `e72b2c78bc07da27585ec5dfe091eeeba42a74da` | resolved |
| Red-team check / merge | `ec463ee7b79d2f19627ccf66df074d6cda5752ad` / `efb08cd36aec68be52eed2342fc0a0c65c9708f1` | resolved |
| B1 fix / its pre-registration paragraph / logs | `092398d19fcc757f88ec380cc9b10ad088804f04` / `aaedf1a7d855750f36477c03f0e190ea4b994a79` / `f1b31019e3044991eb6589da3f70e4c4d850de6f`, `0d610fee4af5e4f815494840cb11a3ec4cb0c273` | resolved |
| FREEZE_v3: frozen at / file committed in / kit checks | `0d610fee4af5e4f815494840cb11a3ec4cb0c273` / `c1208c9ebfea3a1d4ac2b34a1c7c8a3fd6d93268` / `2b70201b57238a445c4aa06ff20dba24aa76bc9a` | resolved. The file is `daeb818e85dac86d5ba5b6feb86a2307f16675b2b4b118344554f38bfabf4cc4`; its 11 hashes were re-hashed at `0d610fe`, at HEAD and in the working tree |
| Builder notes | `245ffbc727ad1e95f18dc3c49969472fb0d21581` | resolved; no earlier text changed |
| `packages/pilot` tree | `4923b6303d41ccc9031275c4aa9c6461d8a765ed` (`092398d` to `245ffbc`); `8da3a7f31dbff3a4bdfed989978bcd13342a8059` (`25aa8d1` to `efb08cd`) | `git rev-parse` |
| `git archive` of `092398d` / of `db42cb2` (the WSL pytest snapshots) | `f8f509cfc32dc25c02f0340562cb436ae9677e1911d705e1eff88886687713b4` / `b79b605afe35bc73e97f672ba7f3b448a3be53cedfbe58a98c26c644ecfddb64` | re-derived; equal to the logs |
| `cli.LEGACY_FITTED_FLOOR` | 24 values for T4 runs 3-8 | re-derived from the committed `runs_t4` tarballs |
| `redteam/regressions/R04_*.py` / `R05_*.py` | `e1195d057dc6c89ce67269c1fdce2af890bbe5335b98b94a149e2f59aa9bee03` / `8719678a7b3be6414129bc8e85621166168161c3b4a9fc8877924b4bdc914043` | re-hashed; both run here, exit 0 |
| `cvf-lookup.exe` used by R01 | `18f43d609b664f44e0c4c45c2f118070c2a1d222469601857ed4f1589075047c` | re-hashed; last written 2026-12-05T08:11:23Z (UTC) (K37) |

### 9.3 What this sign-off does not claim

- Any GPU result. Nothing here ran on an H100, an H200 or any other GPU, and TA-BUSY has never been measured.
- That `raw_npz_sha256` is required: a null value passes after re-signing (F89).
- That `closure verify` authenticates a new trial's signer. Its key is not pinned; `verify` shows consistency with the key in the folder, and the binding to a hardware session is out of band.
- That unsigned non-legacy folders are refused (they are read with a warning), that `physics` refuses, or that files are not re-read after the check (A12).
- That the red team was isolated at OS level (A8).
- That the kit was seen to exit 6 on a tampered file (K38).
- That this audit re-ran the full pilot suite or `run_all.py`: their counts are read from logs whose pins were re-derived.
- Any Canary status change. P018, P019 and P022 stay Blocked, and none is Done.

## Phase 6 audit sign-off (2026-12-10)

| Field | Value |
|---|---|
| Audited tree | `main` at `65199edb01939da4d292542e41c92bd098ae6e39`, working tree clean (this addendum and its companion sections are not committed) |
| Read together with | `AUDIT_REPORT.md`, "Phase 6 audit (2026-12-10)": P6.1-P6.10 (F91-F106, K47-K54, A13-A18); `benchmarks/BENCHMARK_READINESS.md` |
| Hardware used | The same CPU, and no GPU. Nothing in this sign-off is `[MEASURED_HW]`. **Zero GPU runs were made in Phase 6** |

This signs off what the evidence shows at `65199ed`. It does not say that everything passes: one new finding is FAIL (F99), and eight are PARTIAL. Sections 1-9 stay as written. Where they conflict with this sign-off, read the sign-off.

### 10.1 Status by item

| Item | Status at `65199ed` | Where |
|---|---|---|
| F89: a null or malformed `raw_npz_sha256` accepted after re-signing | **CLOSED** in software.<br>- Fix `53740f2`. R06 FAIL -> PASS, and PASS at `65199ed` (run by this audit).<br>- `test_bundle_integrity.py`: 42 passed here.<br>- Eight further malformed values (trailing newline, list, `0x` prefix and others) refused here.<br>All `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`, `[SIMULATED_ONLY]` data | AUDIT_REPORT F91 |
| PREREGISTRATION_v4 and `FREEZE_v4.json` | **Signed off.** 11 files frozen at `e14247c`. 66 of 66 hashes match (five commits plus the working tree), and no pinned file changed after `7797ad3` `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`. One wording correction (K47). Exit 6 still unobserved (K38) | F92-F94 |
| Pilot tests at `46ae317` (logs) | - Windows run 1: FAIL (1 timing failure in `test_torch_cpu`, kept on record).<br>- Windows run 2: 513 passed, 24 skipped `[MEASURED_CPU:Intel64 Family 6 Model 186:46ae317]`.<br>- WSL: 537 passed `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:46ae317]`. The snapshot hash was re-derived here | F93 |
| Regressions | - R01-R06: 6/6 PASS at `46ae317` and `49d3f93` (logs) `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]`; R03 `[SIMULATED_ONLY]`.<br>- R04-R06 re-run here: PASS.<br>- The arena reproducers are not in `run_all` (A13) | F96 |
| Benchmarks | Inference Proofs `cvf-gpt2`: **not submittable**. Verifier Challenge: **draft only**. VerificationArena: **draft only** | `benchmarks/BENCHMARK_READINESS.md` |
| Phase 6 red team (`8f0083f`) | **PARTIAL.** Two real breaks (RP6a, RP6b), both fixed at `49d3f93`.<br>- RP6b PASSes. RP6a's reproducer SKIPs, which is no evidence; its break is closed by tests and an auditor probe.<br>- The findings are a builder transcription with no red-team log; isolation is by instruction (A8); the commit is referenced by nothing (A14) | F100-F102 |
| **F99 (new): arena deadline** | **FAIL.** At n = 1024 a prover keeping no labels between commit and reveal is accepted 10/10 `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`, and a half-storage prover is accepted in every session at n = 1024 and 4096 `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]` | F99 |

How to read 9.1-9.3 now:
- **9.1, row F89:** superseded by 10.1 (CLOSED).
- **9.1, row A7:** v4 (`FREEZE_v4.json` at `e14247c`) replaces v3.
- **9.3, "That `raw_npz_sha256` is required":** now holds in software, for every non-legacy trial, relative to the key in the folder.

### 10.2 Pinned SHAs verified by this sign-off

| What | Value | How verified |
|---|---|---|
| Audited tree | `65199edb01939da4d292542e41c92bd098ae6e39` | resolved; clean at start and at end |
| F89 fix / PREREGISTRATION_v4 and kit pointer / logs / FREEZE_v4 file / kit checks | `53740f261831fa4eaf873bd0b499f7bd3457870a` / `46ae31740f890bcc9a8eaff3922faa81c3a34ec8` / `e14247c67f75153e3d10e8a17163064afc14dc70` / `bcbf8edce573b352daff5bc0e5ca620dcaf77fbc` / `7797ad3d98fac7c34cf6c27cf0de6771d1636ce3` | resolved |
| `FREEZE_v4.json` | SHA-256 `31320537e1183b7f39521fff73fa37765953c225feab1045ff3a28c8f0903410`; `frozen_at_commit` `e14247c` | its 11 hashes re-hashed at `e14247c`, `bcbf8ed`, `7797ad3`, `49d3f93`, HEAD and in the working tree |
| WSL pytest snapshot (`git archive` of `46ae317`) | `7da1aeec0b739a0da3991070534d7dc6e5ab5215132a6f3c0ee4a86bcf144b9c` | re-derived; equal to the log |
| `regressions/R06_f89_null_raw_npz_sha256.py` | `02ee09146f8be886567f22ae3892ae8852fe7400a1731a675c274b2e4141753e` | re-hashed; run here, exit 0 |
| Benchmarks code / evidence | `8238cc165d713eb35422eb29f9ccaf080f4634f3`, `c813c7cdb0075fce83907a012d3260ba955b5c4c`, `2a5f8c68f4fcb10502a823eb03f08207bb698297` / `55b6f95c90d0f2e3c44e68a3953438254e95b607`, `ff32f79089cba5049c9a903b925c9f11077de819` | resolved; the eval JSONs record their commits and a clean tree |
| Red-team reproducers / the fix | `8f0083fba27c53b4c8a9607060f0e744c0ed5e17` (no ref points at it) / `49d3f93cfd39cf72bced2f9df096b9eec1e6137b` | resolved; the reproducers' blobs are identical at both. RP6a `ee34494b...152b`, RP6b `8c080f2b...a0e5` (SHA-256) |
| `packages/pilot` tree | `f4664d1c` from `53740f2` to `65199ed` | `git rev-parse` |
| `cvf-lookup.exe` used by R01 | `18f43d609b664f44e0c4c45c2f118070c2a1d222469601857ed4f1589075047c` | re-hashed; last written 2026-12-05T08:11:23Z (K37) |

### 10.3 What this sign-off does not claim

- Any GPU result. Nothing in Phase 6 ran on an H100, an H200 or any other GPU, and TA-BUSY has never been measured on a GPU.
- That `closure verify` authenticates a new trial's signer. New-trial signing keys are not pinned: a whole-chain re-sign with a foreign key, over a recomputed file hash, is accepted. This is the foreign re-sign residual; `inspector.py --pin-key` refuses it only when the key is known from elsewhere.
- That the red team was isolated at OS level (A8), or that its "attacked and not broken" rows are evidence (K52).
- That RP6a PASSes: it SKIPs (F100).
- That the arena deadline enforces storage at n = 1024 (F99), or that the verifier-challenge I6 threshold is calibrated outside its own corpus (K49).
- That any benchmark entry is ready to submit (`benchmarks/BENCHMARK_READINESS.md`).
- That the `cvf-gpt2` card's repository is available (K51).
- Any Canary status change. P018, P019 and P022 stay Blocked, Area C11 stays Started at Area level, and none is Done.

## Phase 7 builder summary (2026-12-18): results since the Phase 6 sign-off, and the policy mapping

**This is the builder's summary, not an audit sign-off.** No auditor has re-derived these figures. Each one is
copied, with its tag, from the evidence README named in its row. Sections 1-10 stay as written. Phases 2-6 of
[`WORK_PLAN.md`](../WORK_PLAN.md) give the detail.

### 11.1 Results added since the Phase 6 sign-off

| Result | Tag | Evidence |
|---|---|---|
| Five bf16 function tables, each within 2^-8 \|f(x)\| + 2^-120 of the real function on every finite code. The worst error is proved to a 10^-6 interval of that bound: SiLU 0.996103-0.996104, exp 0.994158-0.994159, sigmoid 0.996103-0.996104, cos 0.985801-0.985802, sin 0.988298-0.988299 | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | [`track4_bf16/`](track4_bf16/README.md), [`phase4_expsig/`](phase4_expsig/README.md), [`phase4_trig/`](phase4_trig/README.md) |
| `cvf-gpt2`, a transparent (not zero-knowledge) prover and verifier for the Inference Proofs GPT-2 rung, at 512 + 512 tokens on CPU: commit 298.6 s, prove 84.5 s and 77.8 s, verify without the model folder 67.3 s and 67.7 s (both `ACCEPT`), 513 MB per proof. The benchmark's own `validate` still fails its `image` rule | `[MEASURED_CPU:f88f08e]`; the level's fidelity check `[GPU_REQUIRED_UNRUN]` | [`phase4_cvfgpt2/`](phase4_cvfgpt2/README.md) |
| Published H200 traces, Gargiulo and Kulp: AUROC 0.9996 [0.9986, 1.0]; TPR 0.980 at the deployed 1% threshold (realised 8/420 = 1.9%); diluted LoRA caught 46.5% (naive) and 61.8% (adversary-aware) by our detector (the paper's own rescue rule reports 90-100%, not re-run; corrected 2026-12-21) | `[MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s]` | [`benchmarks/public_h200/`](benchmarks/public_h200/README.md) |
| Kimpson H200 corpus: replication AUROC 0.8315 and TPR 0.000 at 1% FPR. Our continuous monitor (an L2 logistic regression, not Kimpson's own one-class detector; corrected 2026-12-21): AUROC 1.0 over 2,040 test windows, but **10.1%** of negative test windows alarm at the threshold set at 1%. 192 of 192 hidden episodes caught (median delay 0.98 s). Training beside serving at 25%: **0 of 170** windows flagged | `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]` | as above |
| The NVML replay check and the cross-signal check **fail as checks**: 6/19 honest runs flagged with 1/19 replays caught; 20/100 honest inference flagged with 20/100 spoofed training caught | the same; replay and swap `[SIMULATED_ONLY]` | as above |
| Arena: the portable C++ core is byte-exact against the Python reference (g++ `-Werror`, MSVC `/W4 /WX`). The CUDA kernels equal it on a T4 | `[MEASURED_CPU:5bf2c6a]`; `[MEASURED_HW:Tesla T4:068d993]` | [`benchmarks/verification_arena/`](benchmarks/verification_arena/README.md), [`WORK_PLAN.md`](../WORK_PLAN.md) Phase 5 |
| Arena red team E1-E7: the defaults reject 2 of 9 evasions. The counter-configuration (k = 17, 22,181 chained challenges) rejects 9 of 9 and accepts the honest prover 5/5. **Corrected in Phase 12:** that model left out the hash between two chained reads and a prover that answers from host memory; with both charged, no simulated timing has a deadline beside a host core that needs 0.33 us a round or less | `[SIMULATED_ONLY]` | `redteam_cpu.json`; [`../benchmarks/verification_arena/README.md`](../benchmarks/verification_arena/README.md) `redteam/` |
| Exhaustive attestation (SAIN note 7): memory, link and compute exhaustion for one GPU, as a CPU reference | `[GPU_REQUIRED_UNRUN]` | `cvf_arena_blue/exhaustive.py`; [`WORK_PLAN.md`](../WORK_PLAN.md) Phase 5 |
| Silicon at `1133acf`, in WSL2: 36/36 SymbiYosys tasks; gate 1 17/19 and gate 2 44/47, every failure a missing tool. On Windows: OpenSCAD 3/3, KiCad ERC 3/3, 20 Lean contract theorems | `[SBY_PROVED]`, `[MEASURED_CPU:1133acf]`, `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | [`phase6_silicon/`](phase6_silicon/README.md) |
| Silicon on CI at `70943fa` (run 50199840689): gates 1 and 2 passed, and the eBPF program loaded through the kernel's BPF verifier | `[MEASURED_CPU:70943fa]` on GitHub-hosted runners | the same |
| ct-bench's PUF timing failure (\|t\| up to 16.3 > 10) was a harness artifact. After the fix: 0/60 seeds over the bound in WSL, and 0/160 on four CI CPU models. The bound and the positive control are unchanged | `[MEASURED_CPU:7c03017]`, `[MEASURED_CPU:70943fa]` | the same |
| SAIN Plan contracts (Steps 1-4 receipts, census, tit-for-tat escrow, moratorium against regulation): 45 tests | `[MEASURED_CPU:70943fa]` | `packages/contracts/tests/test_sain_contracts.py` |
| Coverage scorecard: Canary 3 supplied IDs Blocked, 124 not in the repository; 8 RFDs packaged and tested; 114 Hardwired Pause printed numbers re-derived (111 OK, 3 WORDING) | generated at `9fed2c1` | [`COVERAGE_SCORECARD.md`](COVERAGE_SCORECARD.md) |

### 11.2 The policy mapping

**What the mapping is.** It places each programme's own terms next to what this repository has for it. It is
policy-neutral: it does not say which programme should be adopted, and no programme endorses this work.
- **SAIN Plan steps.** The status of each step comes from `COVERAGE_SCORECARD.json` (`sain`).
- **Covert or overt.** A mechanism's kind is fixed in `packages/contracts/cvf_contracts/sain.py`.
- **The trust boundaries.** [`ASSUMPTIONS.md`](../ASSUMPTIONS.md) §2 separates covert defection from overt defection
  and physical retrofit.

| Programme | What it asks for, in its own terms | What this repository has | What it does not have |
|---|---|---|---|
| **SAIN Plan** (D. Krueger, Evitable, Dec 2026) | Step 1: unplug, verified by national technical means, with **exhaustive attestation** (note 7: fill every resource so that none is left for hidden work). Step 2: chips decommissioned, an on-chip mechanism, or whole-lab inspection. Step 3 (optional): inference-only chips for white-listed models. Step 4: chips destroyed, or moved to internationally monitored facilities. Also a supply-chain census (p. 5), tit-for-tat escrow (p. 8), and moratorium against regulation (p. 2) | <ul><li>A receipt contract for every step, with covert and overt mechanisms kept apart;</li><li>the census and the escrow as contracts;</li><li>the regime model;</li><li>exhaustive attestation as a CPU reference `[GPU_REQUIRED_UNRUN]`;</li><li>inference-only AWIC RTL `[SBY_PROVED]`</li></ul> | <ul><li>No step verified on hardware;</li><li>Steps 1 (unplug), 2 (inspection) and 4 (transition) are `POLICY`;</li><li>decommissioning and destruction are `PHYSICAL`;</li><li>the lithography census has no data</li></ul> |
| **Hardwired Pause** (*The Feasibility of a Hardwired Pause of Frontier AI Training*) | On-chip enforcement against covert evasion, overt breakout and private evasion | 75 requirements traced (47 to code and tests, 17 outside software, 11 partly); 114 printed numbers re-derived (111 OK, 3 WORDING) | No fabricated chip; TA-BUSY unmeasured |
| **SAIF** (Safe AI Forum, *US-China Verification of Frontier AI*) | Oversight-, proof- and infrastructure-based mechanisms; voluntary pilots, simulations and red teaming (§5.2, §6.2) | [`SAIF_PILOT_BRIEF.md`](SAIF_PILOT_BRIEF.md): the H100 label audit (6/6 lies flagged, 0/8 honest phases flagged), telemetry integrity, report triage, signed chains | Independent sensors; any GPU pass; workload-shaping tests |
| **VCAD** (Verified Compute Allocation Disclosures, Pacing AI) | Signed per-chip telemetry receipts that metered compute can be reconciled against | RCP1 receipt from the RTL, countersigned by the firmware and passing `packages/contracts`' checker; 7 VCAD rows tested or proved (`vcad_meter` `[SBY_PROVED]`) | No silicon; the Pedersen layer is `[PROTOTYPE_CRYPTO_REQUIRES_AUDIT]` |
| **AVO** (AI Verification Observatory: Inference Proofs, workload detectors) | `claim/1` cards for inference proofs; detector cards with false-alarm rates | `cvf-bf16` Claim Cards (d) and (e); the `cvf-gpt2` card, pinned; 3 workload-detector cards, each with a false-alarm rate beside every detection rate | `cvf-gpt2` is not zero-knowledge and fails the benchmark's `image` rule; no card is submitted |
| **SASH** (SG AI Safety Hub, VerificationArena) | Memory-and-link exhaustion verification, red team against blue team | Capacity bounds B1-B7; the E1-E8 red team; chained challenges; a byte-exact C++ core; an H200 runner script | CUDA kernels run on a T4 only; no H200 run; at the defaults a prover keeping half the labels passes |
| **Side Channel Cloud** (Amodo Design) | Bare-metal H100/H200 with an instrumented DC bus | The frozen v4 kit (`scripts/run_sidechannel_cloud.sh`, `make h200-preflight`, `make h200-run`), preregistered, with stop rules | `OPEN_UNTESTED_ON_GPU`: never run on a GPU |
| **AISTOF** (AI Safety Tactical Opportunities Fund) | Tactical grants from a pooled, multi-donor fund | The requests in [`APPLY_FOR_COMPUTE.md`](APPLY_FOR_COMPUTE.md): GPU hours, a PowerSensor3 meter, researcher time, an OS-isolated external red team | Nothing funded or sent |
