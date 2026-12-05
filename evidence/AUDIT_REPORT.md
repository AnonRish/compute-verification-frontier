# Phase 3 epistemic audit report

| Field | Value |
|---|---|
| Audited commit | `bcfc5e313457d867c30e3139b7e1da39f766444f` (`main`, working tree clean at audit start) |
| Auditor | `epistemic-auditor` agent (`.claude/agents/epistemic-auditor.md`). It is a separate agent from the builders (`zk-lean-prover`, `merge-architect`, `pilot-physicist`) and the breaker (`red-team-breaker`). This is not a human review. |
| Date | 2026-12-04 |
| Scope | Everything under `evidence/` at the audited commit; `packages/*/README.md`; `packages/pilot/docs/{PLAN_A_COVERAGE,DEVIATIONS,COMMIT_HISTORY,VERIFY_IT_YOURSELF}.md`; `packages/silicon/reports/gate{1,2}.md` and `redteam_extensions_findings.md`; `packages/zk-research/crates/pebbling/PROVENANCE.md`; `.claude/agents/*.md` and `.claude/hooks/verify_oracle.py` (read to see what the gate checks); the Lean sources (read with `git show`, to match theorem names); and the read-only clones under `external_bench/`, only for lines that evidence cites (FlashProve `9e2bdd8`, FlashProve-Next `3f2bc4c`, Antiparallel-DRS-BRG `d2fe11d`). |
| Method | For each quantitative figure: find the raw log or JSON it comes from; re-derive the figure by parsing that file (`ConvertFrom-Json`, `Select-String`, `Measure-Object`); re-hash the file where a hash is quoted (`Get-FileHash`); and resolve every cited commit (`git cat-file -t`, `git rev-parse`, `git ls-tree`). |
| Constraint | Read-only. Nothing was built, tested or run: no `lake`, `cargo`, `pytest`, `python -m closure`, compiler or regression. No git state was changed. The only files written are `evidence/AUDIT_REPORT.md`, `evidence/CLAIM_CARDS/README.md` and `evidence/CANARY_MATRIX.md`. No existing evidence file was edited (append-only); corrections are in section 6. Every number in this report re-reads an existing log; none is a new measurement. |

## 0. Tags, verdicts, downgrade rules

Tags:
- Epistemic tags follow CLAUDE.md rule 1.
- The evidence also uses `[MEASURED_CPU:<cpu>:<commit>]` for CPU measurements. The oracle's tag regex accepts it, but rule 1 does not list it. This report keeps it and records the gap once (correction K13).
- `UPSTREAM_REPORTED_NOT_REPRODUCED` is a provenance label, not an epistemic tag. It marks a figure produced in an upstream repository before federation and never re-run here. Such a figure is never a workspace result.

Verdicts:
- **CONFIRMED**: re-derived from the cited raw file, at a commit that resolves.
- **CONFIRMED_WITH_CORRECTION**: re-derived, but the wording, tag, scope or provenance needs the stated correction.
- **DOWNGRADED**: the claim or its tag says more than the evidence supports; the weaker reading given here replaces it.
- **SUPERSEDED**: correct at its own commit, but replaced by a later measurement.
- **UNBACKED**: no log in this workspace supports it.

Downgrade rules (agent duty 3):
1. No pinned commit in the backing log or bundle: the figure cannot be CONFIRMED. At best it is CONFIRMED_WITH_CORRECTION, with the gap named.
2. A single selected run, with no cold start and not every repetition reported: SUPERSEDED, or DOWNGRADED if nothing replaced it.
3. A security claim with no red-team check falls back to the scope actually tested.

The Claim Card petals apply the same three rules as caps; see `CLAIM_CARDS/README.md`.

## 1. Headline findings

1. **No workspace result comes from a GPU.** `ENVIRONMENT.json` shows no nvidia-smi, nvcc or modal, and torch is CPU-only. The only hardware data are the historical T4 shakedowns, runs 1-8, recorded upstream before federation. None of them is a PASS:
   - run 1 stopped at hw-selftest;
   - run 2's bundle was lost;
   - runs 3-5 are UNDERPOWERED;
   - runs 6, 7 and 8, and the 6+7 campaign, are FAIL.

   Tag: `[MEASURED_HW:Tesla T4 (NVML only, spoofable):aeb765c/1437be4/8735b11]`.
2. **Linux-only checks were not faked.**
   - cp_verify was built and run only in WSL (Ubuntu 26.04, g++ 15.2.0).
   - eBPF, SBY/yosys and H100/H200 work are recorded as NOT RUN or OPEN_NO_TOOLS.
   - No log reports a Linux-only check passing on Windows.
   - One gap: the Phase 1 oracle passed its silicon branch only because `evidence/BLOCKER.md` existed. That branch was removed at `7dbee66`, so no current gate covers `packages/silicon` at all.
3. **The Lean proofs hold within their stated scope.**
   - What holds: 59/59 audited declarations use only `{propext, Classical.choice, Quot.sound}`, with 0 `sorry`, at `dcc7aee`. The `packages/zk-research/lean` tree is identical at HEAD (git tree `075eb95b`).
   - What is not proved: the parser and IO in `Main.lean`, the compiler, and the OS RNG.
   - What is not enforced: the oracle does not run the axiom audit.
4. **R01 and R02 are CLOSED.** Both regressions went FAIL -> PASS on `main`. The re-checks were run by the agents that made the fixes. No isolated red team re-attacked the fixed code, so CLAUDE.md rule 6 is only partly met.
5. **Three Phase 2B statements are downgraded:**
   - "Held / not broken / already mitigated" for T4-POWERCAP becomes `OPEN_UNTESTED_ON_GPU`.
   - The 1.37x BRG penalty is SUPERSEDED.
   - 321/321 is the repo's own non-adaptive T4 shakedown, inside a campaign that FAILED. It is not a red-team result.
6. **The BRG tag in `RESIDUALS.md:53` is ambiguous; resolved here:**
   - 1.81x (overlay) and 0.79x (replace) are Rust `pebble_bench` measurements: `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`.
   - Only the statistics on the reference code's defects are `[SIMULATED_ONLY]`.

## 2. Per-package verification ledger

Counts come from the logs named, never from READMEs. "Blocked" means the check could not run here for lack of a tool or a GPU. It is never counted as a pass.

### 2.1 packages/contracts

| Check | Command as logged | Commit | Pass | Fail | Skip | Blocked / not run | Log (path:line) |
|---|---|---|---|---|---|---|---|
| pytest, Phase 1 | `python -m pytest -q packages/contracts/tests` (BLOCKER.md:70) | not in log (the log was added in `29bbe65`) | 144 | 0 | 0 | - | `evidence/phase1_logs/contracts_pytest.log:3` |
| pytest, Phase 2A final | same (log header line 1) | `93f2e27`, no uncommitted changes (header line 4) | 144 | 0 | 0 | - | `evidence/track2_zk/final/pytest-contracts.log:9` |
| pytest, main re-run | same | `df62fa6` (README) | 144 | 0 | 0 | - | `evidence/track2_zk/main_rerun/pytest-contracts.log:3` |
| pytest inside the oracle on `main` | `.claude/hooks/verify_oracle.py` (README) | `da8fcdf` (README only) | exit 0 only | - | - | - | `evidence/redteam/phase2c/main_verify_oracle.log:2` (no per-check lines) |
| claim/1 validation of the new Claim Cards | none (`iproofs validate` not available here) | - | - | - | - | NOT RUN | checked by hand against `packages/contracts/schemas/iproofs/claim/1.schema.json` |

### 2.2 packages/pilot (closure)

| Check | Command as logged | Commit | Pass | Fail | Skip | Blocked / not run | Log (path:line) |
|---|---|---|---|---|---|---|---|
| pytest run 1 (native Windows, CPU) | `python -m pytest -q packages/pilot/tests` (BLOCKER.md:67) | not in log | 443 | 24 | 1 | - | `evidence/phase1_logs/pilot_pytest_run1.log` (last line) |
| pytest run 2 (final) | same (BLOCKER.md:68) | not in log; log committed in `29bbe65` | 444 | 0 | 24 | 23 POSIX-only items NOT RUN on Linux (WSL has no pip, numpy or pytest) | `evidence/phase1_logs/pilot_pytest_run2.log:42` |
| T4 bundle re-read by `tests/test_runs_on_record.py` (bundle hash, `closure verify`, registered analysis from raw data, runs table and SLACK_LEFT up to date) | part of run 2 | as run 2 | inside the 444 (`-q` prints no per-test lines; none of these tests is among the 24 skips) | 0 | 0 | standalone `reread.py` and `closure verify` are in no workspace log | `pilot_pytest_run2.log:42` |
| `closure external test` (vendored suites) | none | - | - | - | - | NOT RUN (the README's 2,708 is an upstream figure) | - |
| Track 1 on H100/H200 (closure, hw-probe, DC-bus, cross-GPU bit-exactness, training replay) | none | - | - | - | - | BLOCKED: no GPU; `evidence/track1_hw/` does not exist | `evidence/BLOCKER.md:56`, `evidence/ENVIRONMENT.json` |
| Historical T4 runs 1-8 (upstream, before federation) | Colab / Kaggle notebooks | `60a2d38` / `1656ad4` / `438fcbd` (do not resolve) = `aeb765c` / `1437be4` / `8735b11` (resolve) | 0 PASS | FAIL: runs 6, 7, 8 and campaign 6+7. UNDERPOWERED: runs 3-5 | - | run 1 stopped at hw-selftest; run 2's bundle was lost | `evidence/runs_t4/README.md:9-17` |

The 24 skips in run 2:
- 23 items FAILED on native Windows in run 1 (bash/WSL paths, an extensionless fake `nvidia-smi`, POSIX `resource` and `/proc`). This workspace added a win32-only `POSIX_ONLY` skip list to `packages/pilot/tests/conftest.py` at `1e6413a`; upstream has no such list (`plan-a-closure@95b8f5f`).
- 1 is the upstream skip at `test_probe.py:324` ("pynvml is installed here").

The conversion is disclosed (BLOCKER.md:72-104). Under rule 3 those 23 items read as "FAIL on Windows, not run on Linux" (correction K15).

### 2.3 packages/silicon (hwgov)

| Check | Command as logged | Commit | Pass | Fail | Skip | Blocked / not run | Log (path:line) |
|---|---|---|---|---|---|---|---|
| pytest (native Windows) | `python -m pytest` in `packages/silicon` (BLOCKER.md:69) | not in log | 416 | 64 failed + 183 errors | 0 | - | `evidence/phase1_logs/silicon_pytest_run1.log` (last line); `silicon_pytest_run1_junit.xml` (tests=663, failures=64, errors=183, skipped=0) |
| causes of the 247 non-passing items | - | - | - | 225 yosys `ToolchainError`; 22 z3 `WinError 2` | - | kept as FAIL | BLOCKER.md:106-112 |
| Gate 1 (`verify.py --gate 1`); Gate 2 formal (`formal/*.sby`) | none | - | - | - | - | BLOCKED, OPEN_NO_TOOLS (no sby or yosys on Windows or in either WSL distro) | BLOCKER.md:52-53; RESIDUALS.md:58 |
| eBPF `netgw/*.bpf.c` build and load | none | - | - | - | - | BLOCKED, OPEN_NO_TOOLS (no clang, bpftool or root eBPF) | BLOCKER.md:54; RESIDUALS.md:59 |
| `netgw/tb_core.h` (red team T5-TB, WSL gcc) | `gcc -O0`/`-O2`/`-fsanitize=undefined,address` builds; `./tb_test_O0`, `./tb_test_O2`, `./tb_fuzz_O0 500000 0x1234`, `./tb_fuzz_O2 500000 0x1234`, `./tb_fuzz_ubsan 200000 0xBEEF` | not recorded | 29/29 tests at both -O0 and -O2; 500k + 500k + 200k fuzz trials, 0 violations | 0 | 0 | - | `evidence/redteam/runs/t5-tb.json` |
| firmware `cargo test` (red team T5-FW) | not recorded | - | note says "lib unit tests + 6 golden vectors pass" | - | - | UNBACKED ("stdout only; not captured to file") | `evidence/redteam/runs.jsonl`, id `T5-firmware-cargo-test` |
| upstream `reports/gate1.md`, `reports/gate2.md` (SBY tasks PASS, pytest 663 passed, cargo 34, 20 Lean contract theorems) | `python tools/verify.py --gate 2` on the upstream host | `ai-hardware-governance@3c04f99` (resolves; not re-run) | - | - | - | UPSTREAM_REPORTED_NOT_REPRODUCED | `packages/silicon/reports/gate2.md:3,9-20` |
| oracle coverage | - | - | - | - | - | none: the silicon branch was removed at `7dbee66` | `.claude/hooks/verify_oracle.py` |

### 2.4 packages/zk-research

| Check | Command as logged | Commit | Pass | Fail | Skip | Blocked / not run | Log (path:line) |
|---|---|---|---|---|---|---|---|
| `lake clean` + `lake build` (Phase 2A final) | `lake build` in `packages/zk-research` | `93f2e27`, clean | 39 jobs, exit 0, 52.3 s | 0 | - | - | `evidence/track2_zk/final/lake-build.log:6,32` |
| Lean build from a fresh tar in WSL, then a rebuild (R01 fix) | `wsl.exe -d Ubuntu -- nice -n 10 bash .../bridge/wsl_lean_build.sh <scratch>/zk-dcc7aee.tar /var/tmp/cvf-p2c-r01/lean-dcc7aee` | `dcc7aee`, clean | 2 of 2; both binaries `d70fdb3a...fb6a` | 0 | - | - | `evidence/redteam/phase2c/r01/logs/final-wsl-lean-build.log:35,38`; `final-wsl-lean-rebuild.log:35,38` |
| `lake build` on `main` | not in log | `da8fcdf` (README only) | "Build completed successfully (39 jobs)." | - | - | no header, no evidence of a clean build, no binary hash in the log | `evidence/redteam/phase2c/main_lake_build.log:1` |
| axiom audit | `lake env lean scripts/AxiomAudit.lean` | `dcc7aee`, clean | 59/59 declarations within the standard three; 0 `sorryAx` | 0 | - | not re-run on `main`; not run by the oracle | `evidence/redteam/phase2c/r01/logs/final-axiom-audit.log`; `r01/runs.jsonl:22` |
| forbidden-token scan (13 `.lean` files) | R01 scan, plus this audit's scan of `git show bcfc5e3:<file>` | `dcc7aee` / `bcfc5e3` | 0 hits | 0 | - | - | `evidence/redteam/phase2c/r01/sorry-scan.txt` |
| `cargo test` (pebbling crate), four runs | `cargo test` | `6880328` / `df62fa6` / `d7dfc9d` / not logged (Phase 2C) | 8 / 8 / 12 / 16 | 0 | 0 | - | `track2_zk/pebbling/cargo-test.log:33`; `track2_zk/main_rerun/cargo-test.log:36`; `track2_zk/housekeeping/cargo-test-after-rewrite.log:38`; `redteam/phase2c/r02/cargo_test_1.log:47` |
| regressions on `main` | `run_all.py` (the command is not in the log) | `da8fcdf` (README only) | 2 (R01, R02) | 0 | 0 | - | `evidence/redteam/phase2c/main_run_all.out.txt:4-5,7,10` |
| FlashProve cp_verify build (Linux-only) | `bash verifier/build.sh` in WSL Ubuntu 26.04, g++ 15.2.0 | FlashProve `9e2bdd8` (tar `b4af4c30...`) | exit 0, 116.7 s, sha `55eed802...ad3b` | 0 | - | - | `evidence/track2_zk/bridge/build.json` |
| cp_verify mutation campaign T1c (WSL) | `t1c_cpverify.py run ... --jobs 6` | records tagged `7f739e4` / `2660d3d` | 6,580 of 6,580 rejected | 0 accepted | - | - | `evidence/redteam/runs/t1c/cp.jsonl` |
| cp_verify sanitizer builds T1d (WSL, one at a time) | g++ -O2 with UBSan / ASan / pattern-init; -O0 --coverage | FlashProve `9e2bdd8`; no workspace commit recorded | 4 builds exit 0; 0 sanitizer reports; 0 verdict divergences | 0 | - | - | `evidence/redteam/runs/t1d/phase2c/phase2c_runs.jsonl:1-9` |
| FlashProve CUDA prover on H100/H200 | none | - | - | - | - | BLOCKED (no GPU) | BLOCKER.md:55-56 |
| GPU/HBM pebbling | none | - | - | - | - | BLOCKED, OPEN_UNTESTED_ON_GPU | RESIDUALS.md:61 |

### 2.5 The oracle (`.claude/hooks/verify_oracle.py`)

| Run | Command as logged | Commit | Result | Log |
|---|---|---|---|---|
| Phase 1 | `"" \| python .claude/hooks/verify_oracle.py` from the workspace root (BLOCKER.md:118) | not in log | exit 0, 1128.8 s. Silicon "passed" only because BLOCKER.md existed (older oracle) | `evidence/phase1_logs/oracle_run.log` |
| Phase 2A final | `python .claude/hooks/verify_oracle.py` | `93f2e27` | exit 0, 4.7 s and 5.3 s | `evidence/track2_zk/final/verify-oracle.log:6`; `verify-oracle-after-readme.log:8` |
| main re-run | same (README:13) | `df62fa6` | the README says "exit 0, empty stderr"; **the log is 0 bytes** | `evidence/track2_zk/main_rerun/verify-oracle.log` |
| housekeeping | same | `d7dfc9d` (README) | **the log is 0 bytes** | `evidence/track2_zk/housekeeping/oracle-after-cleanup.log` |
| R01 worktree | `python .claude/hooks/verify_oracle.py` | `dcc7aee`, clean | exit 0 (43.7 s, then 16.7 s) | `evidence/redteam/phase2c/r01/runs.jsonl:38,44` |
| `main` after the merge | not in log | `da8fcdf` (README) | `verify_oracle exit=0 wall_s=18` | `evidence/redteam/phase2c/main_verify_oracle.log:2` |

What the oracle at HEAD covers:
- **Checks:**
  - contracts pytest;
  - `lake build`;
  - `cargo test`;
  - a scan of `packages/zk-research/src` and `/lean` for `sorry`, `admit` and `--unsound-skip-`;
  - a tag lint on evidence `.md` files that contain `tok/s`, `slowdown` or `MFU`;
  - pilot pytest, but only when `packages/pilot` or `packages/contracts` is dirty.
- **Does not check:**
  - the axiom audit;
  - `scripts/`, where `AxiomAudit.lean` lives;
  - anything in `packages/silicon`;
  - the cp_verify bridge.
- **Two bypasses keyed on `evidence/BLOCKER.md` remain:**
  - With a stdin payload where `stop_hook_active` is true, it returns 0 before running any check (`verify_oracle.py:14-15`).
  - When `lake` is missing, the Lean check is skipped instead of failing (`verify_oracle.py:54-55`).

  Both are documented behaviour, but each turns a missing check into exit 0. An oracle exit 0 is therefore evidence only of the checks actually listed in its log, and the `main` log lists none (F19).
## 3. Figure table

Notes on the columns:
- "SHA verified": y means the commit that the backing log or bundle names resolves in this repository (or in the cited clone), and any file hash quoted was re-computed and matches. n means no commit is recorded in the backing log. Partial means part of the provenance resolves and part does not; the row says which.
- Paths without a prefix are under `evidence/`.

| # | Claim | Stated at | Source log | SHA verified | Tag as stated | Tag after audit | Verdict |
|---|---|---|---|---|---|---|---|
| F01 | contracts pytest: 144 passed (Phase 1) | BLOCKER.md:70 | phase1_logs/contracts_pytest.log:3 | n (log added in `29bbe65`) | none | `[MEASURED_CPU:Intel64 Family 6 Model 186:29bbe65 (inferred)]` | CONFIRMED_WITH_CORRECTION: the commit is inferred from git history, not logged |
| F02 | contracts pytest: 144 passed at `93f2e27` and at `df62fa6` | track2_zk/README.md:564-566; track2_zk/main_rerun/README.md | track2_zk/final/pytest-contracts.log:4,9; track2_zk/main_rerun/pytest-contracts.log:3 | y | `[MEASURED_CPU:...:93f2e27]` | unchanged | CONFIRMED |
| F03 | pilot run 1: 24 failed, 443 passed, 1 skipped | BLOCKER.md:67 | phase1_logs/pilot_pytest_run1.log (last line) | n | none | `[MEASURED_CPU:Intel64 Family 6 Model 186:29bbe65 (inferred)]` | CONFIRMED (kept as a FAIL record) |
| F04 | pilot run 2: 444 passed, 24 skipped | BLOCKER.md:68 | phase1_logs/pilot_pytest_run2.log:42 | n | none | as F03 | CONFIRMED_WITH_CORRECTION: 23 of the skips are Windows FAILs that a workspace-added win32 skip list (`1e6413a`) turned into skips; they never ran on Linux. Cite as "444 passed; 23 POSIX-only items failed on Windows and were not run on Linux; 1 upstream skip" |
| F05 | silicon pytest: 64 failed, 416 passed, 183 errors (663 items, 0 skipped) | BLOCKER.md:69, 106-112 | phase1_logs/silicon_pytest_run1.log (last line); silicon_pytest_run1_junit.xml | n | none | `[MEASURED_CPU:Intel64 Family 6 Model 186:29bbe65 (inferred)]` | CONFIRMED: all 247 non-passing items are tool failures (225 yosys, 22 z3) and stay FAIL |
| F06 | Phase 1 oracle: exit 0 after 1128.8 s | BLOCKER.md:118-121 | phase1_logs/oracle_run.log | n | none | as F03 | CONFIRMED_WITH_CORRECTION: silicon "passed" only because BLOCKER.md existed. That branch was removed at `7dbee66`, and no current gate covers silicon |
| F07 | pilot: "438 tests (461 with torch)", "plus 23", "2,708 tests passed here (`closure external test`)" | packages/pilot/README.md:63-65, 235, 305 | none in this workspace | n | none | UPSTREAM_REPORTED_NOT_REPRODUCED | UNBACKED here. The workspace collected 468 items; the external suites never ran |
| F08 | silicon Gate 2: SBY tasks PASS, pytest 663 passed, cargo 34 passed, 20 Lean contract theorems with standard axioms, zk_vcad prove 36 ms / verify 18 ms | packages/silicon/reports/gate2.md:3, 9-20 | upstream `reports/logs/` only | partial: `ai-hardware-governance@3c04f99` resolves; nothing was re-run | upstream status tags | UPSTREAM_REPORTED_NOT_REPRODUCED; no `[SBY_PROVED]` exists in this workspace | DOWNGRADED. In the workspace, silicon pytest is 416/663 and sby/yosys are absent |
| F09 | silicon red-team extensions: 18 items, all addressed | packages/silicon/reports/redteam_extensions_findings.md:28, 164 | upstream | n | none | UPSTREAM_REPORTED_NOT_REPRODUCED | UNBACKED here |
| F10 | Lean axiom audit: 33 declarations, standard axioms only | track2_zk/README.md:72, 565 | track2_zk/final/print-axioms.txt | y (`346a48b`, `93f2e27`; `AxiomAudit.lean` has 33 `#print axioms` at `346a48b` and `7f739e4`) | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | unchanged, at `93f2e27` | SUPERSEDED by F11. It is still true of the `93f2e27` tree |
| F11 | Lean axiom audit: 59/59 declarations within `{propext, Classical.choice, Quot.sound}`; 0 `sorryAx` | redteam/phase2c/README.md:10; redteam/RESIDUALS.md:51; redteam/phase2c/r01/README.md:32, 83 | redteam/phase2c/r01/logs/final-axiom-audit.log; r01/runs.jsonl:22 (git_head `dcc7aee`, packages_dirty false) | y. The `packages/zk-research/lean` tree (`075eb95b`) is identical at `dcc7aee` and `bcfc5e3`, and `AxiomAudit.lean` at HEAD has 59 `#print axioms` | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | unchanged | CONFIRMED_WITH_CORRECTION: the note at r01/runs.jsonl:22 says "62 declarations"; the correct count is 59. The audit was not re-run on `main`, the oracle does not run it, and it covers HEAD only because the Lean tree is identical |
| F12 | 0 forbidden tokens (`sorry`, `admit`, `native_decide`, `axiom`, `implemented_by`, `extern`, `--unsound-skip-`) in 13 `.lean` files | redteam/phase2c/r01/README.md; track2_zk/README.md:73 | redteam/phase2c/r01/sorry-scan.txt; this audit's scan of the 13 files at `bcfc5e3` (also `unsafe`, `opaque`, `sorryAx`: 0 hits) | y | statement | unchanged | CONFIRMED. The oracle's own scan skips `scripts/` |
| F13 | `decision_sound`: if any claimed code differs from hswish of its request code, `decision` accepts at most a 2^-128 fraction of the challenge triples | track2_zk/README.md:5, 45, 88 | `packages/zk-research/lean/ZkResearch/Verifier.lean:37` plus F11 | y | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | unchanged; scope: the pure function `decision` | CONFIRMED_WITH_CORRECTION (scope only). The executable path is not proved: `Main.lean` `verifyCmd` (lines 142-170), the file parsing, `IO.getRandomBytes` (line 135), and the Lean compiler |
| F14 | R01 fix, empirical checks: families 0 of 8,083 accepted (16 families); flips 0 of 58,352 accepted; tamper 3/3 trials and 512/512 sweep rejected; controls C1-C8 rejected, P1 `prover_failed`, P2 `not_applicable` | redteam/phase2c/README.md:10; RESIDUALS.md:51 | r01/families-summary.json; r01/flips-summary.json (jsonl sha `b083ea7e...`); r01/tamper.json; r01/controls.json; r01/summary.json; r01/runs.jsonl:25-26, 33-34 | y (`dcc7aee`, clean) | `[MEASURED_CPU:Intel64 Family 6 Model 186:dcc7aee]` | unchanged | CONFIRMED. Flips: 32,704 in mult.bin, 1,072 in meta.txt and 7,956 in claimed.txt rejected; 16,620 in claimed.txt INVALID (exit 2); none accepted |
| F15 | diff_cp: e3 20000/20000 and tie 1203/1203 agree | redteam/phase2c/README.md:10; RESIDUALS.md:51 | r01/diff_cp.json; r01/runs.jsonl:27; r01/logs/final-cp-ref-sha.log (cp_ref `cd861361...e4e5`) | y | `[MEASURED_CPU:...:dcc7aee]` | unchanged | CONFIRMED_WITH_CORRECTION. The comparison is Lean `cvf-lookup` against `cp_ref`, a C++ reference built from FlashProve's `vf_common.h` arithmetic plus this repo's own `tieLine` transcription. It is not a comparison against `cp_verify`'s own code path. 34 mutated tie inputs were accepted by both sides (key_outside 14, move_mult 10, row_changed 10; `accepted_mutated.json`). Non-canonical inputs were not compared |
| F16 | R01 FAIL -> PASS. The WSL build `d70fdb3a` reproduces bit for bit; the native build is `9fc825d4`; the pre-fix builds are `f237d7ea` and `fd48303a` | redteam/regressions/README.md:23-28 | r01/logs/final-wsl-lean-build.log:38; final-wsl-lean-rebuild.log:38; r01/runs.jsonl:2, 23, 30, 36 | y | `[MEASURED_CPU:...:dcc7aee]` | unchanged | CONFIRMED |
| F17 | on `main` (`da8fcdf`): `lake build` 39 jobs; `cvf-lookup.exe` SHA-256 `e60a8c5c...2731` | redteam/phase2c/README.md:28 | redteam/phase2c/main_lake_build.log (1 line: no command, commit or hash) | n | `[MEASURED_CPU:...:da8fcdf]` | `[MEASURED_CPU:...:da8fcdf (attributed by the README, not by the log)]` | DOWNGRADED. One line backs the build. The binary hash appears in no log. Nothing shows a clean build |
| F18 | on `main`: R01 PASS, R02 PASS; sweep `(8423, 241, 527, 686)` against public `(7496, 185, 540, 644)`; run_all exit 0 | redteam/phase2c/README.md:29-31 | redteam/phase2c/main_run_all.out.txt:4-5, 7, 10 | n (no header) | `[MEASURED_CPU:...:da8fcdf]` | unchanged, with the gap noted | CONFIRMED_WITH_CORRECTION. The results match. Neither the commit nor the SHA of the `cvf-lookup` binary under test is in the log |
| F19 | oracle on `main`: exit 0, 18 s | redteam/phase2c/README.md:32 | redteam/phase2c/main_verify_oracle.log:2 | n | `[MEASURED_CPU:...:da8fcdf]` | unchanged | CONFIRMED_WITH_CORRECTION. The log holds only the exit code. Which checks ran is inferred from the oracle source: on a clean tree it does not run the axiom audit, pilot or silicon |
| F20 | R02: 16/16 crate tests; a prover that pre-knows the seed recomputes 0 labels; fresh challenges cost about 1.4-2.0k labels each | redteam/phase2c/README.md:11; RESIDUALS.md:52 | redteam/phase2c/r02/cargo_test_1.log:47 (printed totals 198,409 / 203,242 / 137,032 over 100 challenges) | n (no git head in the log; the crate tree at `c36ebe1` equals HEAD, `b67d8a6f`) | `[MEASURED_CPU:...:c36ebe1]` | unchanged; commit inferred | CONFIRMED_WITH_CORRECTION. Per challenge: 1,984 (DRSample), 2,032 (overlay), 1,370 (replace). The commit is not logged |
| F21 | R02 PASS (Phase 2C), sweep `(9619, 326, 519, 683)` | redteam/regressions/README.md:35-36 | redteam/phase2c/r02/R02_run1_worktree.log | n | `[MEASURED_CPU:...:c36ebe1]` | unchanged; commit inferred | CONFIRMED_WITH_CORRECTION. The file name says "worktree", but the crate path it prints is the main checkout |
| F22 | BRG best-vs-best at the 1/4 budget, n = 2^16, 2 x 1,000 challenges: overlay 1.81x [1.66-1.96], replace 0.79x [0.70-0.87] | redteam/phase2c/README.md:11; RESIDUALS.md:53; PROVENANCE.md:58-59 | r02/rebench_16_c1000.out.txt:1-2, 5; r02/rebench_1000/summary_16.json; r02/rebench_1000/runs.jsonl (3 lines, all exit 0) | y (output header has `c36ebe1`; crate tree `b67d8a6f` = HEAD) | `[MEASURED_CPU:...:c36ebe1]` (phase2c README); "the numbers come from a Python transcription, [SIMULATED_ONLY]" (RESIDUALS.md:53) | `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` | CONFIRMED_WITH_CORRECTION. These are Rust `pebble_bench` measurements of this repo's overlay and replace variants; `[SIMULATED_ONLY]` applies only to F25. The bracket is the minimum and maximum of exactly two per-repetition ratios (1.659 and 1.956), not a confidence interval. The `pebble_bench` binary `0dad91a4` was not kept. Cold build from `git archive`; both repetitions reported; 54/54 answers correct, each with its own OS-CSPRNG seed |
| F23 | other budgets, best/best overlay / replace: 1/2 1.47x / 0.95x; 1/8 1.05x / 0.64x; 1/16 0.99x / 0.66x. Greedy/greedy at 1/4: 5.32x / 6.21x | r02/rebench_16_c1000.out.txt:4-7 | same | y | `[MEASURED_CPU:...:c36ebe1]` | unchanged | CONFIRMED |
| F24 | 100-challenge rebench at 1/4: overlay 2.02x [1.06-2.94], replace 0.77x [0.61-1.01] | redteam/phase2c/README.md:19 | r02/rebench_16.out.txt | y (`c36ebe1` header) | `[MEASURED_CPU:...:c36ebe1]` | unchanged | CONFIRMED, as a run too noisy to give a delta. Not citable as a penalty |
| F25 | reference DRS+BRG defects. m = 2^18: 32,640 of 131,069 BRG refs point forward or at the block itself; 65,535 land in the first half. m = 2^16: 8,064 forward, 8,192 distinct. m = 2^10: 2 distinct. Every target is even. 13 of 15 DRS bands have one offset. R1, R2 = 9977, 22818 | PROVENANCE.md:46, 48; RESIDUALS.md:53 | redteam/phase2c/brg/brg_reference_transcription.json | y. Reference `d2fe11d` resolves. This audit re-hashed `core.c` (`84a6de03...c0f2`, matches) and read `core.c:236-268` (`srand(123456)` on every call, mask `0x1FFFF`, loop `i = 0; j = 17`) | `[SIMULATED_ONLY]` | unchanged | CONFIRMED, as statistics of a Python transcription. The C was never compiled. There is no run log; only the JSON output and the command in the docstring |
| F26 | Phase 2A pebbling at 1/4, greedy, overlay: 11,831 / 61,901 / 209,939 labels, i.e. 5.0x / 7.4x / 6.2x plain DRSample at n = 2^16 / 2^18 / 2^20 | track2_zk/README.md:479 | track2_zk/pebbling/summary.json (11830.61 / 2346.83 = 5.04; 61900.9 / 8350.81 = 7.41; 209938.98 / 34014.13 = 6.17) | y (`6880328`) | `[MEASURED_CPU:...:6880328]` | unchanged | SUPERSEDED. Valid only at `6880328` (track2_zk/README.md:585; PROVENANCE.md:21). HEAD builds different graphs, those challenges came from a public constant (R02), only the overlay variant was measured, and the ratio is greedy against greedy, not best against best |
| F27 | Phase 2B best-vs-best BRG penalty about 1.37x at 1/4 (BRG spaced 3,938 vs DRS greedy 2,872) | redteam/REDTEAM_REPORT.md:90, 107, 387-392, 467 | Phase 2B T3 run files under redteam/runs/ | partial: worktree pinned at `7f739e4` by ISOLATION.md; the hybrid at `2660d3d`; redteam/runs.jsonl has no git_head field | none / `[MEASURED_CPU]` | `[MEASURED_CPU:...:2660d3d]` | SUPERSEDED by F22. A single fixed public-constant challenge seed; REDTEAM_REPORT.md:33 already says so |
| F28 | T1c: 6,580 mutated cp_verify inputs, 0 accepted, 0 neither | redteam/REDTEAM_REPORT.md:84, 101, 121, 219, 243, 662 | redteam/runs/t1c/cp.jsonl (re-hashed: SHA-256 `C2BA412C...B1049`, matches; 6,581 lines = header + 6,580 records, each exit 1 with `NO:`. By region: leading 4,096, element 428, tail-flip 512, truncate 4, extend 4, stratified 1,536. Max wall 13.28 s) | y (records tagged `7f739e4` / `2660d3d`; cp_verify `55eed802`) | `[MEASURED_CPU]` | `[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4/2660d3d; FlashProve 9e2bdd8]` | CONFIRMED |
| F29 | T1d: 121 inputs, 0 sanitizer reports, 0 verdict divergences. Builds: UBSan 1.88 GB / 181 s, ASan 1.50 GB / 254 s, pattern 1.37 GB / 116 s, gcov 1.39 GB / 48 s. `lin_frame.h:176` ran 48 times and its body 36 times | redteam/phase2c/README.md:12; RESIDUALS.md:57 | redteam/runs/t1d/phase2c/{ubsan,asan,pattern,gcov}.json; phase2c_runs.jsonl:1-9 (`dmesg_oom_tail` empty for all four) | partial. The code under test is FlashProve `9e2bdd8`, and stock cp_verify `55eed802` matches Phase 2B. No workspace commit was recorded: the JSON tag says `<see commit in README>`. The driver was committed after the runs (`2d86f4e`) | `[MEASURED_CPU:...:FlashProve 9e2bdd8 (code under test); driver committed in this Phase 2C bundle]` | `[MEASURED_CPU:Intel64 Family 6 Model 186:FlashProve 9e2bdd8; workspace commit not recorded]` | CONFIRMED_WITH_CORRECTION. UBSan, ASan and pattern each ran 121 inputs (honest + 48 header flips + 72 random). gcov ran 9 (honest + 8), and its "Runs:12" for 9 inputs is unexplained. Each variant had 1 stdout byte divergence on the honest run (stage-timing lines). Cold builds, one variant at a time, all four reported |
| F30 | T2-SILU: hard-SiLU exceeds FlashProve-Next's `Elem_f` SiLU bound by 257x (bf16), 2056x (fp16), 1.68e7x (fp32) | redteam/REDTEAM_REPORT.md:78, 129, 326, 332; RESIDUALS.md:56; redteam/phase2c/README.md:13 | redteam/runs/t2-silu-gap.json (257.002, 2056.016, 16,842,880.17, each at code 32767, x = -1/256). FlashProve-Next `3f2bc4c` `specs/06-tolerance-and-cheats.md:33` (`Elem_f`, eta_silu = 2^-120) read with git show | partial: the FlashProve-Next commit resolves; the run has no workspace commit (redteam/runs.jsonl has no git_head) | `[SIMULATED_ONLY]` | unchanged | CONFIRMED (CPU float64 model, not a GPU measurement). The JSON note's remark about x = -3 explains the order of magnitude (about 1/u_f). The maximum is at x = -1/256 |
| F31 | T4 runs 1-8. Run 1 stopped at hw-selftest; run 2's bundle was lost; runs 3-5 UNDERPOWERED; runs 6, 7 and 8 FAIL; campaign 6+7 FAIL | runs_t4/README.md:9-17; packages/pilot/README.md:34-47; packages/pilot/docs/DEVIATIONS.md | the bundles (SHA-256 prefixes of runs 1 and 3-8 re-hashed, all match), re-read by `test_runs_on_record.py` inside phase1_logs/pilot_pytest_run2.log:42 | partial. Bundle hashes y. Code commits `60a2d38` / `1656ad4` / `438fcbd` do not resolve in the plan-a-closure clone; packages/pilot/docs/COMMIT_HISTORY.md:12-16 maps them to `aeb765c` / `1437be4` / `8735b11`, which resolve. This audit did not recompute `src_sha256` | "HARDWARE (NVML energy counter; spoofable)" | `[MEASURED_HW:Tesla T4 (NVML only, spoofable):aeb765c/1437be4/8735b11 (= 60a2d38/1656ad4/438fcbd)]` | CONFIRMED_WITH_CORRECTION. No run and no campaign is a PASS. Cite the code commits in their mapped form |
| F32 | 321/321 hidden blocks inside the time bound (H1.4, campaign 6+7) | runs_t4/README.md:17; packages/pilot/docs/DEVIATIONS.md:326; packages/pilot/README.md:47; redteam/REDTEAM_REPORT.md:74, 519, 635; RESIDUALS.md:25 | bundles of runs 6 and 7 (`b0d99770...`, `9a136d86...`), re-read as in F31 | as F31 | "HW-measured ... mitigated" (REDTEAM_REPORT) | `[MEASURED_HW:Tesla T4 x2, Kaggle (NVML only, spoofable):8735b11 (= 438fcbd)]` | CONFIRMED_WITH_CORRECTION. It is the repo's own preregistered, non-adaptive shakedown, using the floor time bound, inside a campaign whose outcome is FAIL: the slack-inflated gap is 12.3%, and the outcome needs 5% or less. gpu1's non-slack time coverage is 0.981. It is not a red-team result, was not on an H100/H200, and is not evidence that the time channel resists an adaptive load |
| F33 | T4-POWERCAP is "documented, HW-measured, already-mitigated"; the time channel "was not broken" / "held" | redteam/REDTEAM_REPORT.md:72-74, 109, 130-132, 508-523, 526, 552-554, 635; redteam/regressions/README.md:46-47 | none: no probe of `link.py` or of the H1.4 time bound exists | - | "documented + HW-measured + mitigated" | `OPEN_UNTESTED_ON_GPU` | DOWNGRADED. Already corrected in RESIDUALS.md:14-45, REDTEAM_REPORT.md:49-54 and regressions/README.md:48-50; the original lines stay (append-only) |
| F34 | at the power cap, the energy channel is blind: block residual flat at 567.08 J and flagged fraction 1.0 from 0.1x to 2x the headroom | RESIDUALS.md:37, 54 | redteam/runs/t4-closure-sim.json (`power_cap_saturation`) | n (no commit in the file) | `[SIMULATED_ONLY]` | unchanged | CONFIRMED (synthetic H100-spec traces; no GPU) |
| F35 | T5-TB: 29/29 tests at -O0 and -O2; 500k + 500k fuzz trials and 200k UBSan+ASan trials, 0 violations | redteam/REDTEAM_REPORT.md:123; RESIDUALS.md:59 | redteam/runs/t5-tb.json | n | `[MEASURED_CPU]` | `[MEASURED_CPU:WSL gcc; commit not recorded]` | CONFIRMED_WITH_CORRECTION (no commit recorded) |
| F36 | T5 firmware `cargo test`: lib unit tests plus 6 golden vectors pass | redteam/runs.jsonl (`T5-firmware-cargo-test`) | "(stdout only; not captured to file)" | n | none | none | UNBACKED |
| F37 | cp_verify build in WSL: 116.7 s, peak RSS 1,365,084 KiB, 3 `-Wdangling-reference` warnings, SHA-256 `55eed802...ad3b` | track2_zk/README.md (bridge section) | track2_zk/bridge/build.json; build-x.warning-count.txt (3) | partial: FlashProve `9e2bdd8` tar `b4af4c30...`; no workspace commit in build.json | `[MEASURED_CPU]` | `[MEASURED_CPU:WSL Ubuntu 26.04 g++ 15.2.0:FlashProve 9e2bdd8]` | CONFIRMED |
| F38 | y-sweep: of 512 candidates, 1 accepted (the stored y = 199) and 511 rejected with `NO: reply-differs` | track2_zk/README.md | track2_zk/bridge/ysweep.json | n | `[MEASURED_CPU]` | unchanged | CONFIRMED |
| F39 | verify without weights: 0 weight-like paths and 0 GPU device or driver paths opened; the positive control works | track2_zk/README.md section 5 | track2_zk/bridge/trace.json (`pass` true; `CUDA_VISIBLE_DEVICES` ""; `/dev/dxg` present, no `/dev/nvidia*`); tracectl.json | partial (the README says `557b2af`; the trace binary is the Phase 2A build) | `[MEASURED_CPU]` | `[MEASURED_CPU:...:557b2af]` | CONFIRMED_WITH_CORRECTION. Not re-run on the R01-fixed binary (`dcc7aee`) |
| F40 | `cargo test` on the pebbling crate: 8 passed (`6880328`), 8 (`df62fa6`), 12 (`d7dfc9d`), 16 (Phase 2C) | track2_zk READMEs; redteam/phase2c/README.md:11 | track2_zk/pebbling/cargo-test.log:33; track2_zk/main_rerun/cargo-test.log:36; track2_zk/housekeeping/cargo-test-after-rewrite.log:38; redteam/phase2c/r02/cargo_test_1.log:47 | partial (the Phase 2C log has no commit) | none | `[MEASURED_CPU:...:<commit as listed>]` | CONFIRMED |
| F41 | "FlashProve 1,317x, SASH 62,160x" | .claude/agents/zk-lean-prover.md:9 | none | n | none | none | UNBACKED: external figures, never reproduced and not cited in evidence |
| F42 | T4 slack left per run (13.5%, 12.6%, >= 9.6%, >= 9.1%, >= 8.4%, 10.8%) | runs_t4/SLACK_LEFT.md | the bundles, through `test_the_slack_left_page_is_current_and_reproduces_what_each_trial_signed` (pilot pytest run 2) | as F31 | descriptive, post hoc | `[MEASURED_HW:Tesla T4 (NVML only):mapped commits]`, post hoc | CONFIRMED_WITH_CORRECTION: post hoc and descriptive, not preregistered |
## 4. Failed-run index

Every failed, killed, lost or abandoned run found in `evidence/`. None has been removed or re-labelled.

### 4.1 Phase 1 (federation)

| Run | Outcome | Record |
|---|---|---|
| pilot pytest, run 1 | 24 failed (1 federation path error, later fixed; 23 POSIX-only, skipped on win32 since `1e6413a`) | `phase1_logs/pilot_pytest_run1.log`; BLOCKER.md:72-99 |
| silicon pytest | 64 failed, 183 errors; kept as FAIL | `phase1_logs/silicon_pytest_run1.log`; BLOCKER.md:106-112 |
| silicon test side effect | the KiCad ERC test rewrote 12 tracked files with CRLF; they were restored byte-exact | BLOCKER.md:113-116 |

### 4.2 Phase 2A, F0-F7 (`track2_zk/failed_runs.jsonl`; `track2_zk/README.md:494-500`)

| ID | jsonl line | What failed |
|---|---|---|
| F0 | 6 | Probe files outside the repo: `decide` and term `rfl` hit maxRecDepth; kernel `eq_false_of_decide` mismatch |
| F1 | 1 | First `Ext3.lean` (grind inside long proofs over `Fin p`). **Stopped by hand** after about 22 min, about 800 s CPU and about 33.7 GB of private bytes |
| F2 | 2 | Second `Ext3.lean`: `ext` recursed into `Fin.ext`; exit 1 |
| F3 | 3 | Third and fourth `Ext3.lean`: numeral and cast elaboration failures, then **`(kernel) excessive memory consumption`** at `length_all`; exit 1 twice |
| F4 | 4 | `lake build`: type mismatch at `Main.lean:63-64`; exit 1 |
| F5 | 5 | `cvf-lookup.exe dump-table` while the instances held computable element lists. **Stopped by hand at about 24.4 GB** |
| F6 | 7 | WSL bridge build step (harness at `d13ec72`): exit 1 after 36 s, `FileNotFoundError` because the step opened its log before it created `logs/`; `build.sh` never started |
| F7 | 8 | WSL bridge build, second try: the tarball from `git archive` with `core.autocrlf=true` had CRLF line ends, so `build.sh` exited 2 in 0.37 s; nothing compiled |

Also recorded: a laptop restart during Phase 2A that interrupted no run (`track2_zk/README.md:273`); `main_rerun/verify-oracle.log` and `housekeeping/oracle-after-cleanup.log` are 0 bytes.

### 4.3 Phase 2B red team (`redteam/failed_runs.jsonl`, 10 lines)

| Line | ID | What failed |
|---|---|---|
| 1 | T5-tb-build-inline-FAILED | bash syntax error: PowerShell mangled a multi-line loop passed through `wsl.exe bash -lc`. Replaced by the driver `poc/t5_tb_build_run.py` (`runs/t5-tb.json`) |
| 2 | T4-sim-single-feature-MISLEADING | invalid calibration, not a crash: NNLS with one FLOPs feature and no intercept gave a null-model residual sd of about 5,800 J. Fixed by adding the duration feature |
| 3 | T3-all-16-18-SLOW-killed | the full 2^16-2^18 T3 sweep was too slow and was **killed**; re-scoped (`redteam/runs.jsonl:8`) |
| 4 | T3-bg-wrapper-respawn-FAILED | `Stop-Process` killed only the current child; the background loop respawned `t3adv`, two ran concurrently and starved the cp_verify campaign; the wrapper exited 255 |
| 5 | T1c-cpverify-TIMEOUT | 3000 s timeout at about 77% (4,753 records) |
| 6 | T1c-full-jobs16-CUTOFF | session API-rate-limit cutoff after 1,828.6 s (exit 1); the partial file `runs/t1c/cp-full-interrupted.jsonl` (1,126 records) was kept |
| 7 | T1c-full-jobs16-OOM-REAP | **killed by the low-memory reaper** at `--jobs 16`; re-run at `--jobs 6` |
| 8 | T3-hybrid-STALE-BINARY | the driver ran the previous `t3adv.exe`, which lacked the `hybrid` subcommand (usage error, exit 2); re-run |
| 9 | R02-v1-HONEST-NOT-DISCRIMINATING | first R02 used the `honest` strategy, which cannot discriminate; it correctly printed SKIP |
| 10 | T1d-sanitizer-OOM-REAP | **killed by the low-memory reaper** during the ASan compile; not restarted in Phase 2B (`runs/t1d/sanitizer.log` holds only a header) |

`redteam/runs.jsonl` also has correction lines for six entries that left out exit code and wall time: T1a-families, T2-silu-gap, T3-build, T3-sweep-head-bounded, T5-tb-build-run and T5-firmware-cargo-test.

### 4.4 Phase 2C (`redteam/phase2c/`)

| Record | What failed |
|---|---|
| `r01/runs.jsonl:2` | baseline R01 on the native pre-fix build (`da22735`), exit 1: the expected FAIL |
| `r01/runs.jsonl:7` | correction line: a pathspec bug in `runlog.py` |
| `r01/runs.jsonl:8` | dev probe 4, exit 1 |
| `r01/runs.jsonl:9` | dev full build after the fix, exit 1 |
| `r01/runs.jsonl:18` | forbidden-token positive control planted 6 of 7 patterns (no `--unsound-skip-`). Redone completely at line 41 (both exit 1 = tokens detected, as expected) |
| `r01/runs.jsonl:35` | **failed commit attempt 1**: PowerShell split the message into pathspecs; nothing was committed; retried with `-F` |
| `r01/runs.jsonl:36` | R01 on the old Linux build `fd48303a`, exit 1: the expected FAIL |
| `r01/README.md:120-121` | `final-summarize` counted 50 declarations (a 50-line cap in `runlog.py`); `final-summarize-2` counted 59 |
| `phase2c/README.md:20` | **failed commit attempt 2**: stated in the README; **no log record** exists |
| `runs/t1d/phase2c/phase2c_runs.jsonl:9` | **gcov wrong-directory run**: the first gcov call produced a header-only `.gcov`. The re-run gave line 176 = 48 and line 177 = 36. The re-run command is in no log (usage: `bash gcov_rerun.sh OUT_DIR`) |
| `r02/rebench/`, `r02/rebench_16.out.txt` | 5 x 100-challenge rebench, kept although too noisy to give a delta |
| `redteam/main_rerun_baseline.log`, `redteam/runs/run_all.out.txt` | R01 FAIL and R02 FAIL before the fixes |

### 4.5 T4 hardware (`runs_t4/`)

| Run | Outcome | Record |
|---|---|---|
| 1 | stopped at `hw-selftest`, before any trial (r2 0.719 < 0.9) | `runs_t4/README.md:9` |
| 2 | **bundle lost** (sha `eb9dbb78...`); console only; hw-state exit 1; code 0.6.0 | `runs_t4/README.md:10`; `packages/pilot/docs/DEVIATIONS.md:79-90`; `MERGE_MANIFEST.json` (runs_t4 note) |
| 3, 4, 5 | UNDERPOWERED (run 5: H1.2 fails with 11/204 false alarms, H1.3 fails 99/102) | `runs_t4/README.md:11-13` |
| 6, 7, 8 | FAIL (slack-inflated gap 12.3%, 11.7%, 25.9%; run 8 H1.3 fails 43/45) | `runs_t4/README.md:14-16` |
| campaign 6+7 | FAIL (3/408, 210/210, 285/290; H1.4 321/321 on the floor bound) | `runs_t4/README.md:17` |

### 4.6 OOM and killed logs

- **Search terms:** a case-insensitive search for `OOM`, `MemoryError`, `Killed`, `exit 137`, `out of memory`, `oom-kill`, `low-memory reaper`, `excessive memory` and `private bytes`.
- **Where:** every file under `evidence/`; `packages/pilot/docs/*.md`; `packages/silicon/reports/**`; `packages/zk-research/**/*.md`; `packages/*/README.md`.
- **Result:** no file contains a `MemoryError`, an exit 137, a CUDA out-of-memory error or a dmesg oom-kill line. Memory exhaustion and kills appear only as entries in failure records:
  - redteam failed_runs.jsonl lines 3 (killed), 7 and 10 (OOM reap);
  - track2_zk failed_runs.jsonl lines 1 (F1, 33.7 GB), 3 (F3, kernel excessive memory) and 5 (F5, 24.4 GB);
  - `redteam/runs.jsonl:8` (the killed slow run).
- **T1d driver:** the Phase 2C T1d driver records `dmesg_oom_tail` for each build. All four are empty (`phase2c_runs.jsonl:1, 3, 5, 7`).

## 5. Residual register (restated from `redteam/RESIDUALS.md`; no row upgraded)

| ID | Status in RESIDUALS.md | Status after audit | Audit note |
|---|---|---|---|
| R01 / T1a-MALLEABILITY | CLOSED | CLOSED | R01 FAIL -> PASS on `main`. The fixing agent re-checked it; no isolated red team re-attacked it (rule 6 partly met). Not proved: the parser and IO, the compiler, the OS RNG, and the byte-level uniqueness of `mult.bin` |
| R02 / T3-CLAIRVOYANT | CLOSED | CLOSED for challenge predictability only | Single process. No two-party protocol and no Merkle commitment. `replay` still accepts an explicit seed. Parallel recompute NOT_RUN |
| BRG fidelity (B5) | OPEN (narrowed) | OPEN (narrowed) | Tag corrected (K1). The paper's text is unread; the reference C was not compiled. The replace variant (structure only) shows no penalty at 1/4 (0.79x) |
| T4-POWERCAP | OPEN_UNTESTED_ON_GPU | OPEN_UNTESTED_ON_GPU | Every "held / mitigated / not broken" line in REDTEAM_REPORT.md is superseded (K3) |
| T4-OPERAND | OPEN | OPEN | Simulation only |
| T2-SILU | OPEN (spec gap) | OPEN | The Lean proof is about `hswish` and must not be cited for true SiLU |
| T1d | CLOSED as a false positive | CLOSED as a false positive on the sampled inputs only | gcov ran 9 inputs. No workspace commit was recorded. The warnings are still emitted |
| packages/silicon RTL | OPEN_NO_TOOLS | OPEN_NO_TOOLS | No gate covers silicon (oracle branch removed at `7dbee66`) |
| packages/silicon eBPF | OPEN_NO_TOOLS | OPEN_NO_TOOLS | Only `tb_core.h` was executed |
| T5-FW quorum | OPEN (CANDIDATE, static) | OPEN | The golden-vector `cargo test` has no log (F36, UNBACKED) |
| GPU/HBM pebbling | OPEN_UNTESTED_ON_GPU | OPEN_UNTESTED_ON_GPU | All pebbling memory figures are CPU-process figures |
| T3 parallel-recompute latency | NOT_RUN | NOT_RUN | - |

Rows this audit adds (new gaps, not upgrades):

| ID | Status | Note |
|---|---|---|
| A1 red-team isolation (CLAUDE.md rule 6) | OPEN | The Phase 2B red team read committed sources, i.e. white-box (`redteam/ISOLATION.md`). That is wider than `red-team-breaker.md` allows ("public specs, verifier interfaces, and binaries"). No red team re-attacked the Phase 2C fixes |
| A2 oracle coverage | OPEN | No axiom audit, no scan of `scripts/`, nothing in silicon, no bridge rebuild. Exits 0 without checking when `stop_hook_active` is set and BLOCKER.md exists (`verify_oracle.py:14-15`) |
| A3 Windows build reproducibility | OPEN | `cvf-lookup.exe` is `9fc825d4` at `dcc7aee` and `e60a8c5c` at `da8fcdf`, with an identical Lean tree. `pebble_bench` Windows builds differ too. The WSL Lean build does reproduce (`d70fdb3a`, twice) |
| A4 verify-without-weights after the R01 fix | NOT_RUN | The trace (F39) is of the Phase 2A binary |
| A5 pilot POSIX-only tests on Linux | NOT_RUN | 23 items (F04) |

## 6. Corrections

Each correction applies to text that stays in place (append-only). Where a correction and the original disagree, the correction is the reading to use.

| # | File:line (as of `bcfc5e3`) | Original | Correction |
|---|---|---|---|
| K1 | redteam/RESIDUALS.md:53 | BRG row: tags 1.81x / 0.79x `[MEASURED_CPU:...:c36ebe1]`, and also says "the numbers come from a Python transcription, `[SIMULATED_ONLY]`" | 1.81x and 0.79x are Rust `pebble_bench` measurements of this repo's overlay and replace variants, `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`. `[SIMULATED_ONLY]` covers only the reference-defect statistics (F25). "1.66x and 1.96x" (and "[1.66-1.96]", phase2c/README.md:11) are the two per-repetition ratios, not an interval estimate |
| K2 | redteam/RESIDUALS.md:16 | cites REDTEAM_REPORT.md lines "36, 93, 484, 487-488" and regressions/README.md line 30 | Those are pre-addendum line numbers (true at `2d54ed7`). At `bcfc5e3` the wording is at REDTEAM_REPORT.md:72-74, 109, 130-132, 508-523, 526, 552-554, 635 and regressions/README.md:46-47 |
| K3 | redteam/REDTEAM_REPORT.md:72-74, 109, 130-132, 508-523, 526, 552-554, 635; redteam/regressions/README.md:46-47 | T4-POWERCAP "documented, HW-measured, already-mitigated"; the time channel "was not broken", "held in my probe", "which held"; "I did not find a bypass of either in simulation" (the time channel was never simulated) | Read every one as `OPEN_UNTESTED_ON_GPU`. No probe of `link.py` or of the H1.4 time bound exists. 321/321 is F32 |
| K4 | redteam/phase2c/r01/runs.jsonl:22 (note) | "(62 declarations)" | 59 declarations (the log and r01/README.md:83) |
| K5 | redteam/phase2c/README.md:12; redteam/RESIDUALS.md:57 | "honest + 120 mutations" for all sanitizer variants; "over 12 recorded runs" | UBSan, ASan and pattern: 121 inputs. gcov: 9 inputs (`min(n, 8)` mutations), with "Runs:12" unexplained. The T1d JSON tag has the placeholder `<see commit in README>`; no workspace commit was recorded; the driver was committed afterwards (`2d86f4e`) |
| K6 | packages/pilot/docs/COMMIT_HISTORY.md:21 | "runs 1 and 2 cite `579a533`" | Run 2 ran plan-a-closure 0.6.0 (DEVIATIONS.md:79). Only run 1 can cite `579a533` |
| K7 | runs_t4/README.md:11-16 | code commits `60a2d38`, `1656ad4`, `438fcbd` | These do not resolve in the plan-a-closure clone (history rewritten). Cite `aeb765c`, `1437be4`, `8735b11` (COMMIT_HISTORY.md:12-16; these resolve) |
| K8 | CLAUDE.md (architecture, item 1) | "Claim Card JSON specs (`RFC-0004/0007`)" | The Claim Card schema is `claim/1`, from RFC-0002 (`packages/contracts/schemas/iproofs/claim/1.schema.json`). RFC-0004 covers metrics and timing grades; RFC-0007 covers evidence tiers (`reported` only). The petals come from `board/1` (RFC-0012 change log), which is not vendored here |
| K9 | packages/pilot/README.md:63-65, 235, 305 | "438 tests ... plus 23", "2,708 tests passed here", "461 with torch installed" | Upstream counts. In this workspace 468 items were collected: 444 passed, 23 POSIX-only items not run on Linux, 1 upstream skip. The external suites never ran |
| K10 | packages/silicon/README.md; packages/silicon/reports/gate1.md, gate2.md | PASS statuses, SBY proofs | UPSTREAM_REPORTED_NOT_REPRODUCED. Never cite them as workspace `[SBY_PROVED]` |
| K11 | redteam/phase2c/README.md:28 | `cvf-lookup.exe` SHA-256 `e60a8c5c...2731`, tagged at `da8fcdf` | The hash is in no log; `main_lake_build.log` is one line with no command, commit or hash (F17 DOWNGRADED) |
| K12 | redteam/phase2c/r02/R02_run1_worktree.log (file name) | "worktree" | The crate path the log prints is the main checkout (`...\compute-verification-frontier\packages\...`); no commit is recorded |
| K13 | all evidence using `[MEASURED_CPU:...]` | - | CLAUDE.md rule 1 lists only `MEASURED_HW`, `LEAN_PROVED`, `SBY_PROVED` and `SIMULATED_ONLY`. `MEASURED_CPU` is a workspace extension that the oracle's regex accepts. Either add it to rule 1, or read it as "measured on CPU; not hardware evidence for any GPU claim" |
| K14 | .claude/agents/zk-lean-prover.md:9 | "FlashProve 1,317x, SASH 62,160x" | UNBACKED here (F41). They must not appear in evidence without a source and a tag |
| K15 | evidence/BLOCKER.md:68; phase1_logs/pilot_pytest_run2.log | "444 passed, 24 skipped" | 23 of the skips are win32 skips added in this workspace (`1e6413a`; absent upstream) for tests that FAILED in run 1. Under rule 3 they read as FAIL on Windows and NOT RUN on Linux |
| K16 | redteam/phase2c/README.md:20 | "Two commit attempts failed" | Only one is logged (`r01/runs.jsonl:35`). The second has no record |
| K17 | redteam/runs/t2-silu-gap.json:74 (note) | "at x=-3 the relative error is ~100%" | True (hswish(-3) = 0, SiLU(-3) = -0.142), but the maximum excess, 257.002 for bf16, is at code 32767 (x = -1/256). This is a clarification, not an error |
| K18 | track2_zk/README.md | two sections numbered "10" | Cosmetic; section references to "10" are ambiguous |
| K19 | track2_zk/main_rerun/README.md:13; track2_zk/housekeeping/README.md:43 | the oracle result "exit 0, empty stderr" / "in `oracle-after-cleanup.log`" | Both logs are 0 bytes, so the exit code is in no log. The README is the only record |
| K20 | redteam/phase2c/README.md:10; RESIDUALS.md:51 | "diff_cp 20000/20000 + 1203/1203" | The comparison is against `cp_ref` (FlashProve arithmetic plus this repo's own `tieLine` transcription), not against `cp_verify` itself (F15) |
| K21 | track2_zk/README.md:45-49 | `[LEAN_PROVED:std]` | Shorthand. Read it as `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`; some declarations use a subset (`final-axiom-audit.log`). CLAUDE.md rule 1 asks for the axioms to be listed |

## 7. What this audit could not verify

- **The Canary Open Problems catalogue (`P001-P127`, `C11`)** is not in the repository. Titles, and whether P018, P019, P022 and C11 mean what the agent files imply, cannot be checked (`CANARY_MATRIX.md`).
- **[BHKLXZ19]:** the paper's text (HTTP 403 in Phase 2A). So whether it specifies overlay or replace is unknown. The attribution of Antiparallel-DRS-BRG to its authors rests on the repository name and the commit author.
- **T4 code identity:**
  - the original commits do not resolve;
  - `src_sha256` was not recomputed;
  - run 2's numbers cannot be checked (bundle lost).
- **Binaries that are gone or unlogged:**
  - `pebble_bench` builds `0dad91a4` and `0732e37f` (temp directories removed);
  - the `main` `cvf-lookup.exe` `e60a8c5c` (in no log);
  - the Phase 2A Windows `cvf-lookup.exe` `0bd396b1` (gone, per track2_zk/README.md).
- **T1d:** the workspace commit, and gcov's "Runs:12".
- **The second failed commit attempt** (no record).
- **Unlogged oracle detail:**
  - which checks the `main` oracle ran (the log holds the exit code only);
  - the `main_rerun` and housekeeping oracle results (empty logs).
- **Upstream-only figures:** silicon gate reports, the pilot external suites (2,708), and the FlashProve/SASH speed-ups in `zk-lean-prover.md`.
- **Individual pilot test outcomes.** `pytest -q` prints no per-test lines. A pass is inferred from 0 failures plus the explicit skip list.
- **The T5 firmware `cargo test`** (no log).
- **FlashProve's own soundness and zero-knowledge statements for cp_verify.** Not re-checked. FlashProve's `guide/what-is-proved.md:272-273` (at `9e2bdd8`) itself says nothing is proved of the C++ verifier.