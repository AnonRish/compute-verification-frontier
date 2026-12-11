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

---

## Phase 4 / Step 5 audit (2026-12-09)

This section was appended by the Step 5 epistemic audit. Sections 0-7 above are the Phase 3 audit and are unchanged (append-only). Where a line below disagrees with an earlier one, the earlier line stays in place, and the correction table (P5.4) says which reading to use.

| Field | Value |
|---|---|
| Audited commit | `3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158` (`main`, working tree clean at audit start) |
| Phase 4 range | The 27 commits after `bcfc5e3`: <br>- Phase 3 audit `376f341`<br>- Step 4.0 `ceec064` / `9685dd0`<br>- merges of Step 4.1 `c0b0c73`, Step 4.2 `ee9218c`, Step 4.3 `0b33ef3`, Step 4.4 `31913ef` and `95565d1`<br>- evidence commit `3ab2ea5` |
| Auditor | The `epistemic-auditor` agent for Step 5. This is not a human review. It did not build, fix or red-team anything in Phase 4 |
| Scope | Everything under `evidence/` at `3ab2ea5`, plus `packages/*/README.md`. To judge two claims, the audit also read code with `git show` / `git diff`, without running it:<br>- the blue-fix diff `31913ef..95565d1` of `packages/pilot/src/closure/{link,trial,cli}.py`;<br>- the `[tasks]` sections and header comments of `packages/silicon/formal/*.sby`;<br>- `packages/zk-research/lean/CvfBf16.lean:62-80` and `ZkResearch/Bf16Verifier.lean:49-55`;<br>- `.claude/hooks/verify_oracle.py`, to see what the gate checks;<br>- the `claim/1` schema, for the Claim Cards.<br>This is wider than the agent's "evidence, READMEs and logs" scope, which is why it is listed here |
| Method | - Each figure re-derived from the raw log or JSON it cites (`ConvertFrom-Json`, `Select-String`).<br>- Each quoted file hash re-computed (`Get-FileHash`).<br>- Each cited commit resolved (`git rev-parse`).<br>- `git archive` tarball hashes re-derived for `68e1c8d` and `3d2551f`.<br>- Package trees compared across commits (`git rev-parse <commit>:<path>`).<br>- The 41 tracked `.lean` files re-scanned for forbidden tokens at HEAD.<br>- Every line added since `bcfc5e3` scanned for `[MEASURED_HW` |
| Constraint | - Nothing was run by this audit: no package code, build, test, regression or oracle.<br>- No git state was changed and nothing was committed.<br>- Files written: new sections appended to `AUDIT_REPORT.md`, `CLAIM_CARDS/README.md`, `CANARY_MATRIX.md`, `SUBMISSION_DOSSIER.md` and `APPLY_FOR_COMPUTE.md`.<br>- No GPU exists on this host and none was used. This section contains no new `[MEASURED_HW]` reading |

### P5.0 Verdicts used in this section

The Step 5 brief asks for four verdicts. Each maps onto section 0, and the section 0 downgrade rules apply unchanged.

| Verdict | Meaning | Section 0 equivalent |
|---|---|---|
| **VERIFIED** | Re-derived from the cited raw file, at a commit that resolves, with the scope the claim states | CONFIRMED |
| **PARTIAL** | Re-derived, but one of two things holds. Either the provenance, scope, tag or wording needs the stated correction, or the claim says more than the evidence shows | CONFIRMED_WITH_CORRECTION or DOWNGRADED |
| **UNBACKED** | No log in this workspace supports it | UNBACKED |
| **FAIL** | The evidence or code contradicts the claim as stated, or a claimed fix has a defect that re-opens what it closes | (new) |

`[MEASURED_CPU:<cpu>:<commit>]` keeps the meaning given in K13: measured on a CPU, and never hardware evidence for a GPU claim. "CPU" below means Intel64 Family 6 Model 186 (Intel Core 7 240H) unless stated otherwise.

### P5.1 Headline findings

1. **No new hardware reading.** 20 lines added since `bcfc5e3` contain `[MEASURED_HW` (0 of them in JSON or JSONL). Every one of them is one of three things:
   - a citation of the historical T4 shakedowns;
   - the template at `track4_hw/PREREGISTRATION.md:118`;
   - the negation at `track4_timechannel/README.md:121`.

   The H100/H200 kit's only real-mode run refused with exit 3, "no NVIDIA GPU" (F43, F64).
2. **The Step 4.1 Lean claims hold at HEAD.** The `packages/zk-research` tree (`b4ca2cc6`) is identical at `1e45a37`, `c0b0c73`, `7dcf6cd` and `3ab2ea5`. What holds:
   - The axiom union is {propext, Classical.choice, Quot.sound} over 184 core, 1 `main` and 558 real declarations.
   - The re-scan found 0 forbidden tokens.
   - True SiLU on bf16 is proved against FlashProve-Next's silu `Elem_f` bound, with tightness ratio <= 0.996104 (F45-F49).
3. **Silicon gate 2 is reproduced in this workspace.** 36/36 SBY tasks are `[SBY_PROVED]` at `68e1c8d`, and the silicon tree (`674f0cd2`) is identical at HEAD. The count is 36: no evidence file or Phase 4 commit message says 37. The 6 CAD pytest FAILs and 2 gate-1 ERRORs stay FAIL. eBPF was compiled, not loaded (F55-F61).
4. **The time channel was broken and partly repaired, in simulation only.** R03 (calibration poisoning) went FAIL -> PASS, and is PASS on `main` at `95565d1` `[SIMULATED_ONLY]`. But the repair is opt-in through a pre-registration that the operator writes and signs. A `prereg.json` without `busy_idle_floor`, or with `null`, is silently scored with the old fitted floor. That is **FAIL, F70**, found by code reading. Three attacks stay OPEN: slope poisoning, energy-floor poisoning and the locked-clock `mimic_overlap` break (F62, F72, F73).
5. **Red/blue isolation improved but is not enforced.** The Step 4.4 red team worked from a black-box export (binaries, usage text and three pilot interface files) and found the one break. However:
   - isolation was by instruction, in a full git worktree;
   - the read log was kept by the red team itself;
   - no isolated red team re-attacked the R03 fix (F66, F72).

### P5.2 Figure and claim table (F43-F74)

Paths without a prefix are under `evidence/`. "SHA verified" has the meaning given in section 3.

| # | Claim | Stated at | Backing evidence (re-derived) | SHA verified | Tag after audit | Verdict and note |
|---|---|---|---|---|---|---|
| F43 | No GPU in any Phase 4 run, and no new hardware reading | `ENVIRONMENT.json` (`phase4_refresh.gpu`); `track4_hw/PREREGISTRATION.md:5`; `track4_timechannel/README.md:121` | - `phase4_refresh.gpu.local_nvidia_gpu_visible` = false ("nvidia-smi/nvcc absent on Windows and in WSL Ubuntu; no /dev/nvidia* in WSL").<br>- Kit preflight `track4_hw/runs/20261209T202503Z-DESKTOP-7KRFGJH/00-preflight/preflight.json`: `gpus.available` false; torch `2.13.0+cpu` with `cuda_available` false.<br>- Scan of the lines added in `bcfc5e3..3ab2ea5`: see P5.1 item 1 | y (`fe49be3` for the preflight; `3ab2ea5` for the scan) | statement | **VERIFIED** |
| F44 | Oracle exit 0 at each Phase 4 merge | `phase4/{step4_0,step4_1_main,step4_2_main,step4_3_main,step4_4_main}/verify_oracle.log` | Lines 2 and 6 of each log: `ceec064`, `c0b0c73`, `ee9218c`, `0b33ef3` and `95565d1`, all exit 0 | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:<commit as listed>]` | **PARTIAL.** The exit codes are as stated, but:<br>- `step4_0` ran with `evidence/CANARY_MATRIX.md` and `ENVIRONMENT.json` modified (`step4_0/verify_oracle.log:3`; evidence only, packages clean).<br>- `step4_4_main` ran with its own log folder untracked (line 3).<br>- On a clean packages tree, the oracle runs only the token scan, contracts pytest, `lake build` and the tag lint (`verify_oracle.py:21-72`). It runs no axiom audit, regression, silicon check or pilot pytest.<br>So an oracle exit 0 is not evidence for any Step 4.1-4.4 headline (A2 persists) |
| F45 | Axiom audit: core 184/184, `cvf-bf16` `main` 1/1, real 558/558. Union {propext, Classical.choice, Quot.sound} | `track4_bf16/README.md:30` | - `track4_bf16/axiom_audit_core-2.json`, `axiom_audit_mainbf16-2.json`, `axiom_audit_real-2.json`.<br>- `logs/axiom-audit-*-2.log` (git_head `1e45a37`) | y. The `packages/zk-research` tree `b4ca2cc6` is identical at `1e45a37`, `c0b0c73`, `7dcf6cd` and `3ab2ea5` | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | **VERIFIED** at `1e45a37`. It covers HEAD by tree identity. It was not re-run on `main`, and the oracle does not run it (as for F11) |
| F46 | 0 forbidden tokens in the Lean sources (core and `real/`) | `track4_bf16/scan_forbidden.txt`, with a positive control in `scan_forbidden_posctl.txt` | This audit's re-scan at `3ab2ea5` of the 41 tracked `.lean` files under `packages/zk-research` found 0 hits. Searched for: `sorry`, `admit`, `native_decide`, `implemented_by`, `unsafe`, `@[extern`, `--unsound-skip-` and `axiom` declarations | y | statement | **VERIFIED** |
| F47 | Theorems on raw bytes:<br>- `decideBytes_sound`: a wrong claim is accepted on at most a 2^-128 fraction of the challenge triples;<br>- `decideBytes_true_silu`: end to end on raw bytes;<br>- `decideBytes_rejects_zero_mult`;<br>- `decideBytes_lengths` | `track4_bf16/README.md:29, 158-211` | as F45 | y | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | **VERIFIED.** Scope: the pure function `decideBytes`. This audit read `CvfBf16.lean:62-80` and `Bf16Verifier.lean:49-55`, and agrees with `track4_bf16/README.md:213-236`:<br>- `verifyCmd` prints YES exactly when `decideBytes commitArg req claim metaB mult [a1, a2, a3]` is true;<br>- an undecodable request or claim gives INVALID (exit 2);<br>- a missing meta or mult file gives NO.<br>Not proved: that wiring, `readBinFile`, `IO.getRandomBytes` and the compiler |
| F48 | The table theorem. For every finite bf16 code, abs(T(x) - silu(x)) <= 2^-8 abs(silu(x)) + 2^-120. NaN -> 0x7FC0, +Inf -> +Inf, -Inf -> -0. Max error / bound is in [0.996103, 0.996104] | `track4_bf16/README.md:25-27, 238-261, 489-495` | - `logs/axiom-audit-real-2.log`: `siluTable_correct`, `siluTable_tight`, `siluTable_attained`.<br>- `t2_silu_gap_bf16.json`: 0.99610390, and 0 of 65,280 finite codes over the bound | y | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`; the numeric re-run is `[SIMULATED_ONLY]` | **VERIFIED.** u = 2^-8 and eta_silu = 2^-120 are FlashProve-Next's silu `Elem_f` constants at `3f2bc4c` (read in Phase 3, F30). This closes T2-SILU for `cvf-bf16` only: `cvf-lookup` is still hard-SiLU |
| F49 | The pinned table SHA-256 `141dd709...3146` is the same on Windows (both builds) and Linux. The Python port matches all 65,536 entries | `track4_bf16/README.md:40` | - `logs/dump-table-win-2.log`; `silu_reference.json`.<br>- Independently, the Step 4.4 black-box red team audited all 65,536 codes with 240-bit mpmath and found the table to be exactly the correctly rounded true SiLU (`redteam/phase4/REDTEAM_REPORT_PHASE4.md:44-48`) | y (`1e45a37`; red team `7dcf6cd`) | - `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` (dumps)<br>- `[SIMULATED_ONLY]` (Python port)<br>- red-team audit `[MEASURED_CPU:Intel64 Family 6 Model 186:7dcf6cd]` | **VERIFIED** |
| F50 | - Controls: C1-C8 rejected, P1 `prover_failed`, P2 rejected (10/10).<br>- Tamper: 3/3 trials and 512/512 positions rejected.<br>- Bit flips: 0 accepted (n=64 exhaustive, 8,576 calls; n=512, a sample of 4,096 of 65,856).<br>- Mutation families: 8,207 calls in 27 families, 0 accepted | `track4_bf16/README.md:33-36, 308-376` | - `controls-2.json`; `tamper-2.json`; `t1/run2/*`; `t1/run2/families-summary.json` (git_head `1e45a37`).<br>- Mutation JSONL hashes re-computed: `b57d23a2...`, `11f2d576...`, `04f46d07...` | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | **VERIFIED.** The n=512 flip run is a sample (`track4_bf16/README.md:474`). A runs.jsonl note gives the population as 65,792; use the summary's 65,856 (`track4_bf16/README.md:358`) |
| F51 | The Linux builds reproduce: `cvf-bf16` `cc4c171e...` and `cvf-lookup` `77324822...` in both WSL builds. Windows builds differ by their link timestamps | `track4_bf16/README.md:428-445` | `logs/wsl-bf16-1.log`, `-2.log`; `logs/pe-diff-1.log` (2 differing bytes: the COFF and CodeView TimeDateStamp) | y (`1e45a37`) | `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:1e45a37]` | **VERIFIED** as logged. The Linux binaries live in WSL `/var/tmp` and were not re-hashed by this audit. A3 (Windows reproducibility) stays OPEN, though a cause has now been shown for relinks |
| F52 | A4 run: verify-without-weights on the R01-fixed Linux `cvf-lookup` and on `cvf-bf16` opened 0 weight-like and 0 GPU paths, and the positive controls pass | `track4_bf16/README.md:378-410, 498-500` | `wsl/run2/trace.json`, `tracectl.json`; `wsl/a4-cvf-lookup/trace.json`, `tracectl.json` | y (`1e45a37`) | `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:1e45a37]` | **PARTIAL.**<br>- The traces do not record the SHA-256 of the traced executable. Its identity rests on the build log of the same session.<br>- `/dev/dxg` (the WSL GPU paravirtualisation device) exists and was not opened. "No GPU visibility" (rule 5) holds because this host has no NVIDIA GPU, not because the run was sandboxed.<br>- There is one run per binary |
| F53 | Timing on Windows, 7 repetitions, all reported: verifier CPU median 0.219 / 0.781 / 8.73 s at n = 512 / 4,096 / 65,536 | `track4_bf16/README.md:412-426` | `timing.json` re-parsed: 0.21875, 0.78125 and 8.734375 s; min, max and stdev are present | y (`logs/timing-1.log` git_head `1e45a37`; binary `3394785c`, the relinked build) | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | **VERIFIED.** Windows only. The timed binary is the relink, not the clean build `85fc5540` |
| F54 | The Mathlib `real/` package built clean | `track4_bf16/README.md:263-306, 471-472, 523-524` | `logs/clean-build-real-b1.log` to `-b5.log`; `mathlib_closure.json` | y | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` for the theorems | **PARTIAL.**<br>- `real/` was built only on Windows, against Mathlib (`fc4f59e5`) oleans from the downloaded cache.<br>- The "clean" build deleted `real/.lake/build` but kept `real/.lake/packages`.<br>- The Linux build covers the core only.<br>So `siluTable_correct` and `decideBytes_true_silu` have one build, on one platform, against cached Mathlib oleans |
| F55 | SymbiYosys: 36/36 gate-2 tasks PASS (18 `prove`, 17 `cover`, 1 `prove_rate`) | `track4_silicon_posix/README.md:15` | - `wsl_out/gate2.run2.log` and the 36 `gate2_reports.run2/logs/gate2_sby_*.log`.<br>- Task count re-derived from the `[tasks]` sections of the 18 `packages/silicon/formal/*.sby` files: 17 have `cover` (`awic_top.sby` has none), and `op_limits_gate.sby` adds `prove_rate` | y.<br>- The `git archive` of `68e1c8d` was re-derived: `41f4c2c8...4a78`, matching `wsl_out/snapshot.sha256`.<br>- The silicon tree `674f0cd2` is identical at `68e1c8d`, `7dcf6cd` and `3ab2ea5` | `[SBY_PROVED]` (SBY v0.71-7, Yosys 0.71+205, Z3 4.15.5). Scope: the properties as written in `formal/*.sby`, at their depths and under their assumptions | **VERIFIED.** "37 tasks" appears in no evidence file or Phase 4 commit message; the count is 36 |
| F56 | Gate-2 checks:<br>- Lean contracts: 20 root theorems, standard axioms only (Lean 4.33.1).<br>- RTL-vs-netlist equivalence, with 4/4 planted edits rejected.<br>- Adversarial matrix: run 1 33/34, run 2 34/34 | `track4_silicon_posix/README.md:16-19` | - `gate2_reports.run2/logs/gate2_lean_contracts.log`, `gate2_adversarial_1_34.log`.<br>- `gate2_reports.run2/gate_level.md` (SHA-256 `ca4245a8...`, identical to the red team's export copy) | y (`68e1c8d`) | - Contracts: `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`.<br>- Equivalence: tool-verified (Yosys `equiv_induct`); no `[SBY_PROVED]` is claimed for it | **VERIFIED.** Run 1's 33/34 is kept. The SMT contracts' "21/21" was not re-derived by this audit (P5.8) |
| F57 | - silicon pytest: 657 passed, 6 FAILED, all in `test_cad.py` (openscad x3, kicad-cli x3).<br>- Gate 1: 17 PASS, 2 ERROR (`openscad`, `kicad_erc`).<br>- Both gates exit 1 | `track4_silicon_posix/README.md:20, 25, 36-39` | `gate2_reports.run2/pytest-junit.xml`; `wsl_out/gate1.log`; `track4_silicon_posix/failed_runs.jsonl` (S42-F3, S42-F4) | y (`68e1c8d`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:68e1c8d]` | **VERIFIED.** The FAILs and ERRORs stay FAIL (rule 3); they were not turned into skips |
| F58 | - cargo test: firmware 34, gatesim 5, zk_vcad 21, 0 failed.<br>- `tb_core` 29/29.<br>- pilot POSIX-only tests 23/23 on Linux | `track4_silicon_posix/README.md:21-22, 27` | `wsl_out/cargo_test_flexheg.log`; the gate-2 logs; `wsl_out/pilot_posix.log`, `pilot_posix_junit.xml` | y (`68e1c8d`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:68e1c8d]` | **VERIFIED.** This backs Phase 3 F36 and closes A5 (K24, K26). S42-F1, a pilot run without torch (exit 4), lost its log to an overwrite and survives only as a hand record |
| F59 | eBPF `pod_limiter.bpf.c` compiles (`clang -O2 -g -target bpf -Wall -Werror`, clang 21.1.8). Object SHA-256 `80c37b5f...beec` | `track4_silicon_posix/README.md:26, 40` | `wsl_out/ebpf_clang.log`, `ebpf_object.txt`. `pod_limiter.bpf.o` re-hashed: it matches, and equals the red team's export copy | y (`68e1c8d`) | `[MEASURED_CPU:WSL Ubuntu 26.04 clang 21.1.8:68e1c8d]` (compile only) | **VERIFIED** for compilation only. The kernel load and the in-kernel verifier were NOT_RUN (no `bpftool`, no root) |
| F60 | - `zk_vcad` bench (median of 5): quota 24,864 B, prove 57.8 ms, verify 36.7 ms; lag 126,720 B, prove 240.6 ms, verify 136.8 ms.<br>- Power calibration: held-out median 0.37 % (max 1.76 %) | `track4_silicon_posix/README.md:23-24` | `gate2_reports.run2/zk_vcad_bench.md:5-8`; `power_calibration.md:7-13` | y (`68e1c8d`) | - Bench: `[MEASURED_CPU:Intel64 Family 6 Model 186:68e1c8d]`; the package labels it `[PROTOTYPE_CRYPTO_REQUIRES_AUDIT]`.<br>- Calibration: `[SIMULATED_ONLY]` (a gate-level energy model; no silicon) | **VERIFIED.** The bench reports medians only, not every repetition |
| F61 | Red-team weaknesses W1-W5:<br>- W1: crypto replaced by free stubs.<br>- W2: ACG1 stale-completion acceptance is not formally covered (a depth-172 cover timed out; CXXRTL co-simulation was used instead).<br>- W3: proofs at reduced parameters.<br>- W4: `awic_top.sby` has no `cover`.<br>- W5: `gov_compose` runs with `WITH_TELEMETRY 0` | `redteam/phase4/REDTEAM_REPORT_PHASE4.md:183-199` | Read in the `.sby` files at HEAD:<br>- `acg1_receiver.sby:2, 12-14`;<br>- `op_limits_gate.sby:8, 32`;<br>- `awic_top.sby`, whose `[tasks]` is `prove` only;<br>- `gov_compose.sby:14, 43`;<br>- `pod_rate_limiter.sby`, `prove` depth 4 | y (silicon tree `674f0cd2`) | review finding; no tag | **VERIFIED** as scope limits of the `[SBY_PROVED]` result, not as unsoundness. The 3,600 s timeout is a comment at `acg1_receiver.sby:12-13`, not a run in this workspace |
| F62 | Time channel `[SIMULATED_ONLY]`:<br>- `mimic_overlap` with the clock locked breaks H1.4: coverage 109/146 = 74.7 % (CP95 68.0-80.5 %), failing in 5/5 seeds. Unlocked, it holds (150/150).<br>- `adaptive_fill`, `burst_jitter` and `naive_constant` hold 5/5 in both regimes.<br>- Null false alarms: 8/1200 (unlocked) and 1/1200 (locked) | `track4_timechannel/README.md:54-73, 86-88`; `track4_hw/PREREGISTRATION.md:68-72` | - `track4_timechannel/sweep.json` (SHA-256 `19e53a10...c5f3`); `logs/S43-sweep.log` (git_head `ec2cddb`, clean).<br>- Reproduced at `31913ef` and `3d2551f`: `redteam/phase4/blue_fix/sweep_before.json`, `sweep_after.json`, `compare.json` | y | `[SIMULATED_ONLY]`; the CPU run is `[MEASURED_CPU:Intel64 Family 6 Model 186:ec2cddb]` | **VERIFIED.** This is a negative result, and it is kept. The sensitivity rows (`track4_timechannel/README.md:79-82`) were not re-derived one by one; `compare.json` shows that the fix left their flags unchanged |
| F63 | Step 4.3 tests: the WSL time-channel tests, 22 passed; the full Windows pilot suite, 466 passed and 24 skipped | `track4_timechannel/runs.jsonl` | `track4_timechannel/logs/S43-wsl-pytest-timechannel.log`, `logs/S43-pilot-pytest-full-win.log` | partial: git_head `ec2cddb` with `packages_dirty` true (diff SHA-256 `200ec0cd...`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:ec2cddb + uncommitted packages diff 200ec0cd]` | **PARTIAL.** These ran on an uncommitted diff. For the pilot tree now on `main`, they are superseded by F71 (clean tree, identical at HEAD) |
| F64 | The kit is frozen (6 files, `FREEZE.json` at `89c19a6`), refuses to run without a GPU, and passes its CPU self-tests | `track4_hw/README.md`; `track4_hw/FREEZE.json` | - The 6 frozen SHA-256 hashes re-checked against the files at HEAD: all match.<br>- The real-mode run `track4_hw/runs/20261209T202503Z-DESKTOP-7KRFGJH/`: its `MANIFEST.sha256` matches (6/6 files re-hashed).<br>- `preflight.json`: verdict REFUSED, exit 3. Refusals: `no_gpu`; `deps` (pynvml); `dirty` (WSL cannot read git state for a Windows worktree).<br>- `kit_tests/gemmcpu/compare.json`: 12/12 CPU cases identical across two processes | y (`fe49be3`; gemmcpu at `ec2cddb`, before the freeze) | statement; gemmcpu is `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:ec2cddb]` | **VERIFIED.** The CPU determinism cases are toy shapes, 1 to 128 wide, run on the CPU; they say nothing about cuBLAS or nvjet. A real run must be made from a Linux checkout, because the kit could not read git state from a Windows worktree |
| F65 | The H100/H200 pre-registration's base rules are "unchanged", and the kit "refuses a real run when any of them differ" | `track4_hw/PREREGISTRATION.md:6, 9, 133-134`; `FREEZE.json` | - `FREEZE.json` pins 6 files: the pre-registration, `run_sidechannel_cloud.sh`, `kit.py`, `gemm_determinism.py`, `timechannel.py` and `hw/attackload.py`.<br>- It does not pin `link.py`, `trial.py`, `cli.py` or `criteria.py`.<br>- `link.py` changed after the freeze (blob `1fb82b7f` at `89c19a6`, `6c7f3b3e` at HEAD), and so did `trial.py` and `cli.py`. `criteria.py` did not (`75c6cc3a` at both) | y | statement | **PARTIAL.**<br>- A kit run at HEAD passes the freeze check, but scores H1.4 / H4.1 with the post-freeze floor bound (`busy_idle_floor` 0.0 in every new pre-registration).<br>- The registered predictions are unaffected: every Step 4.3 row is identical before and after the fix (`blue_fix/compare.json`).<br>- No GPU data exist, so the rule at lines 133-134 has not been broken. But the document should say which scoring code applies before any data exist (A7) |
| F66 | Step 4.4 black-box red team:<br>- 1 BREAK: the time channel (R03), HIGH, `[SIMULATED_ONLY]`.<br>- NO BREAK FOUND on `cvf-bf16.exe`, `cvf-lookup.exe`, `cp_verify`, `pebble_bench.exe`, eBPF and `zk-vcad`.<br>- `flexheg-sim` not fully run; `gatesim` not run | `redteam/phase4/REDTEAM_REPORT_PHASE4.md:14-30` | - `runs.jsonl` (1,460 records, each with the target's SHA-256); `failed_runs.jsonl` (6).<br>- `BLACKBOX_MANIFEST.json` (source commit `7dcf6cd`); `READ_LOG.txt`; `ISOLATION.md`; `verify_oracle.log` (worktree head `7dcf6cd`).<br>- The attacked `cvf-bf16.exe` `701dccc9...6570` is the `main` build of `c0b0c73` (`phase4/step4_1_main/verify_oracle.log`, post_run) | partial. The commit is in the report header, the manifest and the oracle log, but 1,458 of the 1,460 run records carry no commit (2 do) | `[MEASURED_CPU:Intel64 Family 6 Model 186:7dcf6cd]` (binary runs); `[SIMULATED_ONLY]` (time channel) | **PARTIAL.**<br>- Isolation was by instruction: "the red-team agent runs in a full git worktree and is told to read only this directory" (`BLACKBOX_MANIFEST.json`, note). The read log is the agent's own. Read "full isolation" (`REDTEAM_REPORT_PHASE4.md:4`) as isolation by instruction with no reported breach (K30).<br>- "NO BREAK FOUND" is not a security result (`REDTEAM_REPORT_PHASE4.md:29-30`).<br>- The `zk-vcad` forge -> verify path was not reconstructed (lines 232-236).<br>- The silicon part reviewed only the `.sby` configuration and the reports |
| F67 | R03 FAILs before the fix. Poisoned: hidden work share 0.354, flag 0.000, coverage 0.000. Audit-only control: 0.332, 1.000, 1.000 | `redteam/phase4/REDTEAM_REPORT_PHASE4.md:122-132`; `redteam/phase4/blue_fix/README.md:59` | `blue_fix/logs/R03_before.log` (git_head `31913ef`, clean) | y | `[SIMULATED_ONLY]` | **VERIFIED** |
| F68 | R03 PASSes after the fix (coverage 0.000 -> 1.000; the poisoned flag stays 0.000), and R01, R02 and R03 all PASS on `main` | `blue_fix/README.md:60`; `redteam/RESIDUALS.md:74` | - `blue_fix/logs/R03_after.log` (`3d2551f`).<br>- `phase4/step4_4_main/run_all.log:2, 9-13` (`95565d1`, exit 0). R02's sweep is (8028, 285, 514, 710) against the public (7496, 185, 540, 644) | y | R03: `[SIMULATED_ONLY]`. R01, R02: `[MEASURED_CPU:Intel64 Family 6 Model 186:95565d1]` | **VERIFIED** for the regressions as written. `run_all.log` does not name the `cvf-lookup` binary that R01 used (F74) |
| F69 | Poisoning variants, and the Step 4.3 attacks, before and after the fix | `blue_fix/README.md:63-101`; `redteam/RESIDUALS.md:79, 81` | - `variants_before.json` (`e553aca6...`); `variants_after_final.json` (`355e404a...`).<br>- `sweep_before.json` (`542c9441...`; header git_head `31913ef`, clean); `sweep_after.json` (`869947bd...`).<br>- `compare.json` (`f0225637...`): all checks hold | y (`31913ef`, `3d2551f`) | `[SIMULATED_ONLY]` | **VERIFIED.**<br>- always_on: H1.4 0/5 -> 5/5 in both regimes.<br>- idle_gated: 0/5 both before and after (coverage 0.217 unlocked, 0.194 locked).<br>- work_prop: holds, with flag 0.000.<br>- Every Step 4.3 row is identical except one sensitivity coverage (61/90 -> 62/90).<br>- Null false alarms are unchanged |
| F70 | "Trials registered before the field ... reproduce exactly as signed", and R03 is closed | `blue_fix/README.md:15-22`; `redteam/RESIDUALS.md:70-75, 79` | Code read at `3ab2ea5`, not run:<br>- `cli.py:1175-1180`: `_load_cfg` does `cfgd.setdefault("busy_idle_floor", None)`;<br>- `trial.py:80` (default 0.0) and `trial.py:279` (`{} if cfg.busy_idle_floor is None`, i.e. the fitted `c0`);<br>- `link.py:302-319`: `c0_max.get(c.name)` gives `None`, i.e. the fitted level;<br>- `cli.py:118-141`: `verify_checks` checks the chain, signatures, commitments and hashes, but no cfg value;<br>- `cli.py:707-708`: the `pool` design tuple omits `busy_idle_floor`;<br>- `cli.py:65-75`: the signing key is created in the run folder by whoever runs the trial.<br>Also: `redteam/regressions/R03_timechannel_calibration_poison.py` never loads a `prereg.json` (no match for `prereg`, `TrialConfig` or `busy_idle_floor`) | y | code reading; no tag (nothing was run) | **FAIL.**<br>- The anchor is opt-in through `prereg.json`, which the operator writes and signs before the trial.<br>- Suppose a new trial's `prereg.json` omits `busy_idle_floor`, sets it to `null`, or sets it at or above the fitted level. The verifier's own `reanalyze`, `verify`, `criteria` and `pool` then score it with the fitted `c0`: the bound that R03 defeats.<br>- Nothing reports the value or refuses the file, and nothing distinguishes a legacy trial from a new trial that dropped the field.<br>This audit did not execute an exploit, and no regression covers this path. Fix (blue side; A6):<br>- fail closed when the field is absent or not 0.0, except for an explicit allow-list of legacy signed bundles (the T4 runs 6-8, by bundle hash);<br>- print the value in the `verify` and `criteria` output;<br>- add it to the `pool` design tuple;<br>- add a regression that writes a pre-registration without the field and asserts refusal |
| F71 | pilot pytest at `3d2551f`: Windows 466 passed, 24 skipped; WSL 490 passed, 0 skipped | `blue_fix/README.md:105-108` | `blue_fix/logs/pytest_pilot_windows.log`, `pytest_pilot_wsl.log` (git_head `3d2551f`, `packages_dirty` false). The snapshot SHA-256 `a74ce635...bd64` equals this audit's `git archive` of `3d2551f` | y. The `packages/pilot` tree `e11965ea` is identical at `3d2551f` and `3ab2ea5` | `[MEASURED_CPU:Intel64 Family 6 Model 186:3d2551f]` | **VERIFIED.**<br>- The failing first version (`pytest_signed_repro_v1`) is kept in `failed_runs.jsonl`, and the test was not changed.<br>- Some logs were committed in `cdd45d9` while still being written; the finished files are in the next commit (`blue_fix/README.md:123-124`) |
| F72 | R03 / TC-POISON-C0 is "CLOSED ... in simulation only, under trust assumption TA-BUSY" | `redteam/RESIDUALS.md:79-80` | F67-F70 | y | `[SIMULATED_ONLY]` | **PARTIAL.** Closed against the always-on load only under three conditions: in simulation; for pre-registrations that carry `busy_idle_floor` 0.0; and if the busy counter cannot be falsified (TA-BUSY, never measured). Further limits:<br>- The conformal flag stays at 0.000 under the attack, so the pass rests on the absolute floor alone.<br>- The blue side checked the fix with the red team's regression. No isolated red team re-attacked it (C-RT1).<br>- A6 (F70) re-opens it for an operator who controls the pre-registration |
| F73 | Residuals stated as OPEN: TC-POISON-SLOPE (idle_gated), TC-POISON-ENERGY and TA-BUSY. The conformal flag is blind to a load that is in its own baseline | `redteam/RESIDUALS.md:80-82`; `blue_fix/README.md:38-52` | `variants_before.json`, `variants_after_final.json` | y | `[SIMULATED_ONLY]` | **VERIFIED** as OPEN statements. The slope variant was written by the blue side, not the red team (`redteam/RESIDUALS.md:81`) |
| F74 | R01 FAILed in the blue worktree "from a stale binary, not from this change" | `blue_fix/README.md:112-115` | `blue_fix/logs/R01_provenance.log`: R01 fell back to a WSL build at `/var/tmp/cvf-lean/...`, dated 2026-12-03, SHA-256 `fd48303a...`. That build predates the Phase 2C fix | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:3d2551f]` | **PARTIAL.** The diagnosis is backed, but it exposes a harness defect. When no `cvf-lookup` is built in the checkout, R01 silently uses whatever older build it finds, so its verdict depends on the machine. The `main` PASS (`phase4/step4_4_main/run_all.log:9`) does not log which binary it ran (A9) |

### P5.3 Count by verdict (F43-F74, 32 findings)

| Verdict | Count | Findings |
|---|---|---|
| VERIFIED | 23 | F43, F45-F51, F53, F55-F62, F64, F67-F69, F71, F73 |
| PARTIAL | 8 | F44, F52, F54, F63, F65, F66, F72, F74 |
| UNBACKED | 0 | - |
| FAIL | 1 | F70 (code reading; not executed) |

No Phase 4 figure was found without a log. The nearest gaps are these:
- S42-F1's log was overwritten and survives only as a hand record (F58).
- 1,458 of the 1,460 red-team run records carry no commit; the commit comes from the report header and the oracle log (F66).
- The A4 traces carry no executable hash (F52).

### P5.4 Corrections (K22-K33)

These follow section 6's rule: each corrected line stays where it is, and this table gives the reading to use.

| # | File:line (as of `3ab2ea5`) | Original | Correction |
|---|---|---|---|
| K22 | track4_bf16/README.md:437, 439 | Cites `logs/clean-build-core-1.log` as the source for `85fc5540...` and `9a676580...` | That log contains no SHA-256. The hashes are logged at `logs/pe-diff-1.log:12` (`85fc5540`) and `logs/r01-direct-win-1.log:8` (`9a676580`) |
| K23 | redteam/RESIDUALS.md:79 | R03 "Not yet re-run on `main`" | Re-run on `main`: R03 PASS at `95565d1` (`phase4/step4_4_main/run_all.log:2, 11, 13`) `[SIMULATED_ONLY]` |
| K24 | AUDIT_REPORT.md F36, and section 5 row "T5-FW quorum" | Firmware `cargo test` UNBACKED | Backed at `68e1c8d`: 34 passed (`track4_silicon_posix/wsl_out/cargo_test_flexheg.log`) `[MEASURED_CPU:Intel64 Family 6 Model 186:68e1c8d]`. The quorum finding itself stays OPEN (static, not fuzzed) |
| K25 | AUDIT_REPORT.md F08 and K10; section 5 rows "packages/silicon RTL" and "packages/silicon eBPF" | UPSTREAM_REPORTED_NOT_REPRODUCED; OPEN_NO_TOOLS | Reproduced at `68e1c8d`: 36/36 SBY `[SBY_PROVED]`, the Lean contracts, the equivalence check, cargo, and adversarial 34/34 (F55-F58). Still not reproduced: CAD (openscad, KiCad), MSVC, and pytest 663/663 (the workspace has 657 passed and 6 CAD FAILs). eBPF is compiled, but its load and in-kernel verifier are NOT_RUN |
| K26 | AUDIT_REPORT.md section 5, rows A4 and A5 | NOT_RUN | A4 ran at `1e45a37` (F52, PARTIAL). A5 ran: 23/23 at `68e1c8d` (F58) |
| K27 | AUDIT_REPORT.md section 5, row T2-SILU | OPEN | CLOSED for `cvf-bf16` (F48). Unchanged for `cvf-lookup`: card (a)'s Fidelity stays Not met, and its proof must still not be cited for true SiLU |
| K28 | AUDIT_REPORT.md section 5, row R01 ("the byte-level uniqueness of `mult.bin`" is not proved) | not proved | Proved for `cvf-bf16`'s binary formats: `decideBytes_unique_whp`, `encode_of_decodeWords`, `decodeWords_encode` (F47). Unchanged for `cvf-lookup`, which uses text formats |
| K29 | track4_bf16/README.md:473 | "No red-team run" | Superseded. The Step 4.4 black-box red team attacked `cvf-bf16.exe` `701dccc9` (the `c0b0c73` `main` build): NO BREAK FOUND (`redteam/phase4/REDTEAM_REPORT_PHASE4.md:18, 34-57`) |
| K30 | redteam/phase4/REDTEAM_REPORT_PHASE4.md:4 | "full isolation (CLAUDE.md rule 6)" | Isolation was by instruction, in a full git worktree, with a read log kept by the red team itself and no reported breach (`BLACKBOX_MANIFEST.json`, note). It was not OS-enforced |
| K31 | track4_hw/PREREGISTRATION.md:9 | "`criteria.py`, unchanged" | True of `criteria.py`. But H1.4's floor bound is computed in `link.py`, which changed after the freeze (F65) |
| K32 | APPLY_FOR_COMPUTE.md:15, 51, 156 | The busy-time bound "has never faced an adaptive adversary" | In simulation it now has: three adaptive policies (Step 4.3) and calibration poisoning (Step 4.4) `[SIMULATED_ONLY]`. One break is still open (`mimic_overlap`, locked clocks) and one is fixed (R03). It has still never run on a GPU |
| K33 | APPLY_FOR_COMPUTE.md:18; AUDIT_REPORT.md section 7, first bullet | The Canary titles are "not in this repo" | The catalogue is still not vendored. On 2026-12-05 the user supplied titles for P018, P019, P022 and the Areas C03, C08, C10 and C11, and they are quoted in `CANARY_MATRIX.md` section 4. They are quoted as supplied, not checked against a catalogue |

### P5.5 New gaps (A6-A9) and the status of A1-A5

| ID | Status | Note |
|---|---|---|
| A1 red-team isolation | NARROWED, see A8 | The Phase 4 red team was black-box (binaries and usage text, three pilot interface files and one README) and worked on the code as it stood at `7dcf6cd`. The Phase 2C fixes to `cvf-lookup` and `pebble_bench` were inside its scope (POST-FIX exports): NO BREAK FOUND |
| A2 oracle coverage | OPEN | Unchanged. No axiom audit, no regressions, no silicon and no `real/` build (F44) |
| A3 Windows build reproducibility | OPEN | A cause has been shown for relinks: 2 timestamp bytes (F51). Linux builds reproduce |
| A4 verify-without-weights after the R01 fix | RUN; PARTIAL | F52. The trace carries no executable hash, and there is one run per binary |
| A5 pilot POSIX-only tests on Linux | CLOSED | 23/23 at `68e1c8d` (F58), and 490/490 in the full WSL suite at `3d2551f` (F71) |
| **A6 pre-registration downgrade of the R03 anchor** | **OPEN (FAIL, F70)** | A `prereg.json` without `busy_idle_floor`, or with `null`, silently restores the poisonable fitted floor in the verifier's own analysis. Fix and regression described in F70 |
| A7 the kit's freeze does not cover the scoring code | OPEN | `FREEZE.json` omits `link.py`, `trial.py`, `cli.py` and `criteria.py`, and `link.py` changed after the freeze (F65). Before any GPU data exist, append a pre-registration version (v2) that states the scoring commit (`95565d1` or later) and `busy_idle_floor` = 0.0, with a new `FREEZE.json` that adds those four files |
| A8 red-team isolation is by instruction only | OPEN | The Step 4.4 red team ran in a full git worktree, under instruction, with a read log it kept itself. OS-level isolation is not in place: a container or separate user with only the export mounted. The R03 fix has not been re-attacked (F66, F72) |
| A9 regression binary provenance | OPEN | R01 falls back silently to whatever `cvf-lookup` it finds, and no `run_all` log records the binary's SHA-256 (F74). The harness should require an explicit binary and log its hash |

### P5.6 Residual register after Phase 4 (no row upgraded beyond its evidence)

| ID | Status after this audit | Note |
|---|---|---|
| R01 / T1a-MALLEABILITY | CLOSED (`cvf-lookup`) | PASS on `main` at `95565d1`, binary not logged (A9). Byte-level uniqueness is proved for `cvf-bf16` only (K28) |
| R02 / T3-CLAIRVOYANT | CLOSED for challenge predictability | PASS at `95565d1`. Unchanged scope (single process) |
| T2-SILU | CLOSED for `cvf-bf16`; OPEN for `cvf-lookup` | F48 |
| R03 / TC-POISON-C0 | CLOSED in simulation, under TA-BUSY, for pre-registrations that carry `busy_idle_floor` 0.0 | F72. Re-opened by A6 for an operator who controls the pre-registration. Not re-attacked by an isolated red team |
| TA-BUSY | OPEN (trust dependency; unmeasured) | Two questions are open: does the busy counter read 0 at idle, and can it be attested? No GPU has been asked |
| TC-POISON-SLOPE | OPEN | idle_gated: H1.4 fails 5/5 in both regimes, before and after the fix `[SIMULATED_ONLY]` (F69) |
| TC-POISON-ENERGY | OPEN | The reported-only energy floor is still fitted |
| H1.4 `mimic_overlap` (locked clocks; an A1 violation) | OPEN | 109/146 = 74.7 %, failing in 5/5 seeds `[SIMULATED_ONLY]` (F62). Registered as a prediction for H4.1. Whether co-running is possible on hardware (H4.4) is untested |
| T4-POWERCAP | OPEN_UNTESTED_ON_GPU | Now tested in simulation against adaptive loads (Steps 4.3 and 4.4). Never on a GPU |
| T4-OPERAND | OPEN | Unchanged |
| BRG fidelity | OPEN (narrowed) | Unchanged |
| packages/silicon RTL | 36/36 `[SBY_PROVED]` within its scope; W1-W5 OPEN | F55, F61 |
| packages/silicon eBPF | Compiled; load and in-kernel verifier NOT_RUN | F59 |
| silicon CAD (openscad, KiCad) | FAIL (tools absent) | F57 |
| T5-FW quorum | OPEN (static) | The golden-vector `cargo test` is now logged (K24) |
| zk-vcad forge -> verify; flexheg-sim; gatesim | Not reconstructed / not fully run / not run by the red team | F66 |
| GPU/HBM pebbling | OPEN_UNTESTED_ON_GPU | Unchanged |
| T3 parallel-recompute latency | NOT_RUN | Unchanged |
| A2, A3, A6, A7, A8, A9 | OPEN | P5.5 |

### P5.7 Actions, in order

1. **A6 (blue side):** fail closed on a missing or non-zero `busy_idle_floor`; add an allow-list of legacy bundles and a regression for it; report the value in `verify` and `criteria`; add it to the `pool` design tuple.
2. **A7:** append pre-registration v2 and `FREEZE.json` v2, pinning the scoring code, before any GPU access. To be decided at the same time: whether calibration poisoning (always_on), slope poisoning (idle_gated) and a TA-BUSY idle read are added to step 5. They are not in the frozen v1 (`track4_hw/PREREGISTRATION.md:49-74` registers only `adaptive_fill`, `burst_jitter` and `mimic_overlap`).
3. **A8:** re-attack the R03 fix and `cvf-bf16` with a red team that is isolated at OS level.
4. **A9:** make R01 take an explicit binary and log its SHA-256.
5. **Silicon, on the human side:** `wsl -d Ubuntu -- sudo apt install -y openscad kicad bpftool`. Then re-run gate 1/2, plus an eBPF load and verifier run as root.
6. **Build `real/` on Linux** from a fresh Mathlib build or a cache, and compare hashes.
7. **A2:** add the axiom audit and `run_all.py` to the oracle.

### P5.8 What this audit could not verify

- **Lean audits:** the axiom audits and builds were not re-run here. They are read from logs at `1e45a37` and carried to HEAD by tree identity.
- **Linux binaries:** the WSL binaries under `/var/tmp` (`cc4c171e`, `77324822`, `fd48303a`) were not re-hashed.
- **Red-team isolation:** the read log is self-reported, so isolation itself cannot be checked from the evidence.
- **The FAIL in F70** comes from code reading only. No exploit was executed.
- **Silicon figures not re-derived:** the SMT contracts' 21/21, the Gate-1 per-check list, and `tb_core` 29/29 were read from the README and report files, not re-derived from per-check logs.
- **Step 4.3 sensitivity rows** (`track4_timechannel/README.md:79-82`) were not re-derived one by one.
- **The Canary catalogue** is still not vendored (K33).
- **California SB 27:** the official text was not retrieved (HTTP 403). `APPLY_FOR_COMPUTE.md` relies on two secondary sources only.

### P5.9 Addendum: provenance of `track4_silicon_posix/wsl_out/gate2_reports.run2/` (F75)

These checks were made after P5.1-P5.8 were written. They add one finding and update two statements; the lines above stay as written.

| # | Claim | Stated at | Backing evidence (re-derived) | SHA verified | Tag after audit | Verdict and note |
|---|---|---|---|---|---|---|
| F75 | `gate2_reports.run2/` holds the gate-2 outputs of run 2 at `68e1c8d` | `track4_silicon_posix/README.md:15-24` | Each file was hashed against its namesake in `packages/silicon/reports/`, the upstream reports committed in the snapshot.<br>- **Differ, i.e. written by this run:** all 36 `logs/gate2_sby_*.log`; `gate2.md` (header "Generated 2026-12-09T19:39:37+00:00"); `gate1.md`; `gate_level.md`; `zk_vcad_bench.md`; `power_calibration.md`; `pytest-junit.xml`; `logs/gate2_{cargo_test,smt_contracts,lean_contracts,gatesim_test,zk_vcad_test,pytest,gate_level}.log`.<br>- **Byte-identical to the upstream copies:** the 78 `logs/lintplus_{iverilog,verilator}_*.log`; `redteam_findings.md`; `redteam_extensions_findings.md`; the folders `baseline_phase0/`, `checkpoint_e/` to `checkpoint_i/`, `postfix/` and `pre_gate3/`; `logs/gate2_adversarial_1_34.log`; `logs/gate2_native_tb_core.log`; 7 of the 19 `logs/gate1_*.log` | y (`68e1c8d`) | as F55-F60 for the fresh files; UPSTREAM_REPORTED_NOT_REPRODUCED for the rest | **PARTIAL.**<br>- The folder is the snapshot's `reports/` directory after the run, so upstream files sit beside fresh ones, and the two cannot be told apart without hashing.<br>- The adversarial and `tb_core` logs are deterministic text (one line per item, no timestamps). The run's own console log shows both results: `wsl_out/gate2.run2.log:15` ("native_tb_core PASS 29 passed, 0 failed") and `:55` ("adversarial_1_34 PASS 34/34"). F56 and F58 therefore stand.<br>- The 78 iverilog/verilator lint logs were **not** produced in this workspace and must not be cited as workspace runs (RESIDUALS.md:58 still applies to those tools).<br>- Gate 1's own evidence is `wsl_out/gate1.log` and `wsl_out/gate1_reports/`, not the `gate1_*` logs in this folder |

Updates to statements above:
- **P5.3 count:** with F75 there are 33 findings: VERIFIED 23, PARTIAL 9, UNBACKED 0, FAIL 1.
- **P5.8, the bullet on silicon figures:** the SMT contracts' 21/21 has since been re-derived. `logs/gate2_smt_contracts.log` has 21 "expected X, z3 said X" lines, all matching, and `gate2.run2.log:18` agrees. `tb_core` 29/29 has also been re-derived (`logs/gate2_native_tb_core.log:1`; `gate2.run2.log:15`). The Gate-1 per-check list was still not re-derived.

### Builder note after the Step 5 audit (2026-12-10): F70 / A6 fix merged. This is not an audit verdict
- **Fix:** branch `f70-busy-floor-prereg`, code commit `3cae191`, evidence `743840f`, merged into `main` as `6db93f9`.
- **What it does:** `cli._load_cfg` now refuses a `prereg.json` whose `busy_idle_floor` is missing, `null`, or differs from `link.IDLE_FLOOR["busy"]`. The six signed T4 runs 3-8 are allow-listed by canonical SHA-256 (`cli.LEGACY_FITTED_FLOOR`). `closure verify` reports `busy_idle_floor_ok`, and `pool`'s design tuple includes the floor.
- **Probe:** before the fix, missing / null / 0.2 all loaded; after it, all three are refused (`redteam/phase4/f70_fix/probe_before_after.log`).
- **Tests:** pilot pytest 471 passed + 24 skipped on Windows, 495 passed on WSL. `run_all` R01-R03 PASS. All `[MEASURED_CPU:Intel64 Family 6 Model 186:3cae191]`.
- **Still open:** F70 should be re-verified by the auditor and is not upgraded here. A7 (pre-registration v2 + FREEZE v2 pinning the scoring code), A8 and A9 remain open.

---

## Step 5 re-audit (2026-12-10)

This section was appended by an independent re-audit of the commits made after the Step 5 audit. Everything above stays as written (append-only). Where a line below disagrees with an earlier one, the earlier line stays in place, and P5.13 says which reading to use. The "Builder note after the Step 5 audit" above is a builder statement, not an audit verdict. This section is the audit verdict on it.

| Field | Value |
|---|---|
| Audited commit | `02b9a8f997414a159364f416ae7fa07ff8e1f0b7` (`main`, working tree clean at start and at end) |
| Commits audited | The commit labels in the request were partly off. This re-audit used the mapping below, and every SHA resolves (`git rev-parse`; `git cat-file -t` gives `commit`):<br>- **F70 fix:** code `3cae191`, evidence `743840f` (`redteam/phase4/f70_fix/`), merge `6db93f9`, builder note `7392c56`.<br>- **A7:** `82ce559` (PREREGISTRATION_v2, kit, TA-BUSY step 1b), `aa20e5b` (`FREEZE_v2.json`, 10 files), `2376ea3` (`track4_hw/kit_tests_v2/`).<br>- **A9:** `f38b6e1` (R01 builds `cvf-lookup` from the checkout), `f776ffc` (`phase4/step5_closure/run_all.log`).<br>- **F70 black-box red-team check:** `6055d7c`, merged at `02b9a8f`. The aborted first attempt is logged at `54262b3`.<br>Also read: `1606ab3` (the oracle at `7392c56`) |
| Code trees | - The `packages/pilot` tree `ea7dc4ab3baed2e57641ecb13e205336d909831f` is identical at `3cae191`, `743840f`, `6db93f9`, `f38b6e1`, `82ce559`, `f776ffc`, `6055d7c` and `02b9a8f`.<br>- `packages/zk-research` (`b4ca2cc6`), `packages/silicon` (`674f0cd2`) and `packages/contracts` (`fd1cf252`) are unchanged since `3ab2ea5`.<br>- Outside `evidence/`, `3ab2ea5..02b9a8f` changes only four paths: `packages/pilot/src/closure/cli.py`, `packages/pilot/tests/test_busy_floor_prereg.py`, `scripts/run_sidechannel_cloud.sh` and `scripts/sidechannel/kit.py`.<br>- The red-team commit `6055d7c` touches only `evidence/` |
| Auditor | The `epistemic-auditor` agent, on a re-audit pass. This is not a human review. It built, fixed and red-teamed nothing in the commits audited |
| Scope | - Everything under `evidence/` that the audited commits add or change.<br>- `packages/*/README.md`, and `packages/pilot/docs/{VERIFY_IT_YOURSELF,PLAN_A_COVERAGE}.md`.<br>- To judge F70 and F76, code was also read (not edited):<br>  - the `3cae191` diff;<br>  - in `cli.py` at `02b9a8f`: `verify_checks`, `cmd_criteria`, `cmd_reanalyze`, `cmd_pool`, `busy_floor_problem`, `_load_cfg`, `_load_run` and `cmd_dcbus`;<br>  - `trial.py` `_digest` and the chain records;<br>  - `evidence.py` `array_digest`;<br>  - `kit.py` `FREEZE_FILE` and `busy-idle`.<br>This is wider than the agent's "evidence, READMEs and logs" scope, which is why it is listed here |
| Method | - Commits resolved, and trees compared across commits.<br>- Files re-hashed with `Get-FileHash`, and git blobs with `git show <commit>:<path>`.<br>- The `git archive` of `3cae191` re-derived.<br>- The canonical SHA-256 of the six committed legacy pre-registrations recomputed.<br>- Read-only checks run (next row) |
| Checks run by this audit | All on native Windows with Python 3.12.10 and no GPU, at `02b9a8f` with a clean tree. CLI and test results are `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]`; simulated trial data and R03 are `[SIMULATED_ONLY]`. Each check writes only to a temp folder or this session's scratch folder; bytecode writing was off, and `git status` was clean afterwards.<br>1. `python -I evidence/redteam/regressions/R04_f70_busy_floor_allowlist_omit.py` gave **exit 1**: "R04 f70-busy-floor-allowlist-omit: FAIL (bypass present) baseline floor_sum=980.2 poisoned floor_sum=0.0 ratio=0.000 (delta +1.0s/ref-window); verify exit=0 busy_idle_floor_ok=True signature_ok=True" (2026-12-10T05:14:45Z).<br>2. `python -I -B evidence/redteam/regressions/R03_timechannel_calibration_poison.py` gave **exit 0**: "PASS poison[ws=0.354 flag=0.000 cov=1.000] clean[ws=0.332 flag=1.000 cov=1.000]".<br>3. In `packages/pilot`, `python -B -m pytest -q -p no:cacheprovider tests/test_busy_floor_prereg.py` gave **exit 0**: 5 passed.<br>4. The same command on `tests/test_runs_on_record.py` gave **exit 0**: 21 passed.<br>5. An auditor script that drives only the `closure` CLI of this checkout as a subprocess gave **exit 0**. It ran `sim-trial --profile smoke --seed 13`, then edited copies of that trial: `cfg.busy_idle_floor` missing, `null`, `0.2`, `0`, `false` or `-0.0`, each followed by `reanalyze`, `verify` and `criteria`; and `aud_B := max(aud_B - aud_hs, 0)` in `raw.npz`, followed by `verify` and `reanalyze`. Results are in F70 and F76.<br>6. Two auditor scripts on a `tar -xzf` copy of the run 8 bundle (`3efade48...f569`) gave **exit 0**. They compared the chain's signed digests with `raw.npz`.<br>**Not run:**<br>- `run_all.py`, R01 and R02: R01 runs `lake build` and R02 builds with cargo, and both write outside `evidence/`;<br>- the oracle;<br>- the full pilot suite |
| Constraint | - No GPU exists on this host, so nothing here is `[MEASURED_HW]`.<br>- Files written: one new section appended to each of `AUDIT_REPORT.md`, `SUBMISSION_DOSSIER.md` and `APPLY_FOR_COMPUTE.md`.<br>- `CLAIM_CARDS/README.md`, `CANARY_MATRIX.md` and `redteam/RESIDUALS.md` were not edited: they are outside this pass's write scope. Their stale lines are listed in P5.13 |

### P5.10 Headline findings

1. **F70 is not closed. It is FAIL, narrowed, and now shown by execution, not code reading only.**
   - **What holds.** For a trial outside the allow-list, the fix works. A pre-registration with `busy_idle_floor` missing, `null` or `0.2` is refused by `reanalyze` (exit 1) and fails `verify` (`busy_idle_floor_ok` false) `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]`.
   - **What fails.** The fix's own allow-list lets the fitted, poisonable `c0` be used on data nobody checks, and R04 FAILs at `02b9a8f` (exit 1). The test takes the allow-listed run 8 and adds 1.0 s to every reference busy reading in `raw.npz`. The bundle still passes `closure verify` (exit 0, with `busy_idle_floor_ok` and `signature_ok` true). `reanalyze --analysis link` then drops sum(`ub_busy_floor_s`) from 980.2 s to 0.0 s `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]`.
   - The poison is synthetic, so this is not a hardware figure.
2. **The raw-binding gap is a new finding: F76, FAIL.** It is wider than F70: it holds for every trial, including new trials that carry the 0.0 anchor.
   - The signed chain already commits to the raw arrays (`ref_digest`, `audit_digest`), but no command recomputes them.
   - `verify` checks only the chain, the signature, the commitments and the prereg/results hashes. `reanalyze` and `dcbus-analyze` check nothing.
   - The test: on a fresh simulated trial, remove the hidden busy seconds from the audit windows. This breaks 1 of the 10 signed digests. Yet `verify` exits 0, and `reanalyze` lowers sum(`ub_busy_floor_s`) from 178.5 s to 100.5 s `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]`, on `[SIMULATED_ONLY]` data.
3. **How the two are classified.**
   - The R04 bypass is counted against F70, because it goes through F70's own allow-list. The Step 5 audit asked for an allow-list "by bundle hash" (F70 row), which would have bound `raw.npz`. The fix keys it on the canonical hash of `prereg.json` only.
   - The underlying gap is that no re-read path checks `raw.npz` against the signed digests. That gap is older than F70 and affects every trial, so it is a separate finding, F76.
   - A digest check in every re-read path (the F76 fix) would also close the R04 path. F70 stays FAIL until R04 PASSes.
4. **A7 is closed as specified, and A9 is closed.**
   - A7: all 10 files in `FREEZE_v2.json` match at `82ce559`, at `02b9a8f` and in the working tree.
   - A9: R01 no longer falls back to a stale WSL build. The run on `main` logs the binary's path and SHA-256 (`18f43d60...047c`, re-hashed here).
   - Caveat 1: the frozen `cli.py` contains the open F70 path and F76. Fixing them changes a frozen file, so a pre-registration v3 is needed before any GPU data (P5.14).
   - Caveat 2: "fresh build" means that `lake build` found the binary current. The binary was not relinked (K37).
5. **The black-box red-team check is confirmed on every point this audit re-ran. Isolation is still by instruction only (A8).**
   - Its read log lists no forbidden path, and no identifier that exists only in `cli.py` appears in its files.
   - But it read outside its worktree (the aborted run's files, in the parent checkout).
   - It wrote part of its read log after the fact.
   - It kept its scratch files, including a simulated trial's signing key, in the shared session scratchpad (F82).

### P5.11 Figure and claim table (F70 re-verdict, F76-F82)

Paths without a prefix are under `evidence/`. "SHA verified" has the meaning given in section 3.

| # | Claim | Stated at | Backing evidence (re-derived) | SHA verified | Tag after audit | Verdict and note |
|---|---|---|---|---|---|---|
| F70 (re-audit) | The F70/A6 fix: "busy-floor anchor cannot be dropped via prereg.json". RESIDUALS: "CLOSED in software on `main` @ `6db93f9`" | merge `6db93f9`; this file, builder note (`7392c56`); `redteam/RESIDUALS.md:86`; `redteam/phase4/f70_fix/README.md` | **What holds**, from this audit's runs at `02b9a8f`:<br>- A fresh simulated trial (not allow-listed), with the field missing, `null` or `0.2`: `reanalyze` exits 1 ("refusing ..."), and `verify` reports `busy_idle_floor_ok` false. These copies were not re-signed, so `verify` also failed `prereg_hash_ok`. On a re-signed copy, the red team's `logs/vsem_omit_resigned.txt` shows exit 1 from the floor check alone.<br>- `tests/test_busy_floor_prereg.py`: 5 passed.<br>- The 6 hashes in `LEGACY_FITTED_FLOOR` (`cli.py:1180-1187`) equal the canonical SHA-256 (compact, sorted JSON) of the committed `runs_t4/*/extracted/**/prereg.json` for runs 3-8. None of those six files carries the field.<br>- `tests/test_runs_on_record.py`: 21 passed, so the T4 runs still re-read as signed.<br>- From the red team (`f776ffc`, same pilot tree): `pool` and `dcbus-analyze` also refuse these mutations, and so do `"0.0"`, `NaN`, `Infinity`, `1e-12` and a duplicate key whose last value is `0.2` (`redteam/phase4/f70_check/logs/a06_floor_battery.json`).<br>**What fails:** R04 exits 1 (see "Checks run", item 1). The mechanism, read in the code:<br>- `busy_floor_problem` accepts a pre-registration without the field when `sha256(canonical(prereg))` is in the allow-list (`cli.py:1195-1197`);<br>- `_load_cfg` then uses `None`, which means the fitted level;<br>- `_load_run` reads `raw.npz` with no digest check (`cli.py:1216-1223`).<br>**Not done from the F70 fix list:**<br>- `verify` prints a boolean, not the value;<br>- `criteria` neither prints nor checks the value: it exited 0 on missing, `null` and `0.2` here | y. The pilot tree `ea7dc4ab` is the same from `3cae191` to `02b9a8f` | `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]` (CLI runs); `[SIMULATED_ONLY]` (simulated trial data) | **FAIL (narrowed).** It is now shown by execution, not code reading only.<br>- **Closed:** the three downgrade paths, for every trial outside the allow-list.<br>- **Open:** the allow-list licenses the fitted `c0` on a `raw.npz` that no command checks. An allow-listed pre-registration with substituted reference data passes `verify`, and its bound is explained away (R04 FAIL). The Step 5 audit asked for the allow-list "by bundle hash", but it is keyed on the pre-registration only.<br>- **Reach:** only the six legacy pre-registrations, which are public. Moved onto another trial's data, a legacy pre-registration fails `verify` (`schedule_commitment_ok` and `probe_hash_ok` false). But `reanalyze` and `dcbus-analyze` still accept it, because they verify nothing (F76). The red team rated that row INCONCLUSIVE for the floor (row 10).<br>- **Spellings equal to 0.0** (`0`, `false`, `-0.0`) are accepted and score exactly as 0.0: the floor sum is 178.503 s, the same as the untouched trial `[SIMULATED_ONLY]`. That is a wording gap (K36), not an evasion.<br>A failing R04 means F70 is not closed |
| F76 | Three claims:<br>- "`closure verify` re-verifies a run directory";<br>- "`closure reanalyze` gives the signed results again, from `raw.npz`";<br>- Plan A GI-WS-13, "Integrity of what the verifier reports" (implemented by `closure.evidence.Chain` / `Signer`) | `cli.py:118-119, 150` (docstrings); `packages/pilot/docs/VERIFY_IT_YOURSELF.md:32-33, 39`; `PLAN_A_COVERAGE.md` GI-WS-13 and GI-OP.5 | **Code at `02b9a8f`:**<br>- The chain's `calibration` and `audit_data` records carry `ref_digest` / `audit_digest`: the `array_digest` (SHA-256 of dtype, shape and bytes) of `X`, `E`, `B` and `t0`, plus `lev` when an analysis reads it (`trial.py:442-445, 495, 526, 529`; `evidence.py:42-44`).<br>- `verify_checks` (`cli.py:118-142`) never opens `raw.npz`.<br>- `reanalyze` and `dcbus-analyze` call `_load_run` only (`cli.py:649-676, 1216-1229`).<br>- `pool` runs `verify_checks`, then pools the block table of any `--results` file (`cli.py:686-706`).<br>**Run 8** (an unpacked copy): all 12 signed digests match the untouched `raw.npz`. After 1.0 s is added to `ref_B`, `ref_digest.B` no longer matches, and `verify` still exits 0 (R04).<br>**Fresh simulated trial** (floor 0.0, not allow-listed):<br>- 10 of 10 digests match the untouched data;<br>- after the hidden busy seconds (78.0 s in total) are subtracted from `aud_B`, 9 of 10 match;<br>- `verify` exits 0 with every check true;<br>- `reanalyze` exits 0: sum(`ub_busy_floor_s`) goes from 178.5 s to 100.5 s, and H1.4 from "holds (100.0% of 34)" to "fails (29.4% of 34)". H1.4 is scored against the simulator's ground truth, which the edit did not touch.<br>**Red team, same mechanism:**<br>- `logs/raw_sim_poison_{ref,aud}_*` and `raw_run8_poison_ref_*`;<br>- `reanalyze` and `dcbus-analyze` accept a flipped signature and mismatched prereg/results hashes (`logs/integ_*`);<br>- `verify` does not cross-check `calibration_head` (`logs/integ_cal_head_verify.txt`, exit 0) | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]` (CLI behaviour); `[SIMULATED_ONLY]` (trial data) | **FAIL (new finding).** The verifier ignores a commitment that it signs itself:<br>- a trial folder whose `raw.npz` was edited after signing passes `verify`;<br>- `reanalyze`, `dcbus-analyze` and `pool` score such a folder with no warning.<br>For the published T4 bundles, the documented manual check is protected only by its separate tarball SHA-256 step (`VERIFY_IT_YOURSELF.md:31`), and none of the four commands takes that step on a folder.<br>`PLAN_A_COVERAGE.md` still lists GI-WS-13 and GI-OP.5 as implemented (not edited here). Read them as covering the chain, the signature and the results, not the raw data.<br>**Who is affected:**<br>- F76 does not change what an operator who controls the measurement can do before signing (the R03 family).<br>- It matters to anyone who receives a trial folder, to the legacy exemption (R04), and to the kit steps that re-read `raw.npz` (`reanalyze`, `dcbus-analyze`, and `kit.py busy-idle` for H5.1).<br>**Fix (blue side):**<br>- recompute the digests in `_load_run` and in `verify_checks`, and refuse on a mismatch;<br>- make `reanalyze` and `dcbus-analyze` refuse a folder that fails `verify`;<br>- add a regression on a trial outside the allow-list (A10) |
| F77 | The F70 fix evidence:<br>- the downgrade probe: LOADED before the fix, REFUSED after;<br>- 5 new tests;<br>- pilot pytest: 471 passed and 24 skipped on Windows, 495 passed on WSL;<br>- `run_all`: R01-R03 PASS;<br>- all `[MEASURED_CPU:Intel64 Family 6 Model 186:3cae191]` | `redteam/phase4/f70_fix/README.md:20-34`; builder note (this file) | - `probe_before_after.log`: "before" is `main` @ `f63ad95`. "After" is "working tree on `f63ad95`", which was uncommitted at run time; the log was committed in `3cae191` itself.<br>- `pytest_pilot_wsl.log`: snapshot `3cae191`, SHA-256 `bd8308ea...e499`, equal to this audit's `git archive` of `3cae191`. 495 passed, exit 0.<br>- `pytest_pilot_windows.log`: 471 passed and 24 skipped, but the log has no header (no command, commit or tree state).<br>- `run_all.log`: no header, no git head and no binary provenance (this R01 predates `f38b6e1`).<br>- This audit, at `02b9a8f` (same pilot tree): 5 of 5 new tests pass, and the gate refuses missing, `null` and `0.2` (F70 re-audit) | partial. The WSL log and the code commit are pinned; the Windows pytest log and the `run_all` log carry no commit | WSL pytest `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:3cae191]`; the rest as in the README, with the gaps noted | **PARTIAL.**<br>- Each figure is in its log, but two logs carry no commit (downgrade rule 1), and the probe's "after" ran on an uncommitted tree.<br>- The gate itself is re-confirmed at `02b9a8f`.<br>- This evidence tested only the three downgrade values the Step 5 audit named. None of it tests the allow-list against changed raw data, which is where the bypass is (F70 re-audit) |
| F78 | PREREGISTRATION_v2 and `FREEZE_v2.json` pin the pre-registration, the kit and the scoring code (10 files at `82ce559`), and the kit refuses a real run when any differ (exit 6) | `track4_hw/PREREGISTRATION_v2.md` ("Frozen", V2.1); `track4_hw/FREEZE_v2.json` | - `frozen_at_commit` `82ce559` resolves. `FREEZE_v2.json` (SHA-256 `3441a3c2...814d`) was added in the next commit, `aa20e5b`.<br>- All 10 file hashes match the git blobs at `82ce559`, the blobs at `02b9a8f` and the working tree (`core.autocrlf` is false). The 10 include `link.py` `66c54849...`, `trial.py` `240801e0...`, `cli.py` `95141235...` and `criteria.py` `d2755a13...`.<br>- `kit.py` has `FREEZE_FILE = "FREEZE_v2.json"`.<br>- v1 (`FREEZE.json`) is unchanged and superseded. At `02b9a8f`, 4 of its 6 files match: `run_sidechannel_cloud.sh` and `kit.py` changed in `82ce559`.<br>- `track4_hw/runs/` holds a single folder, the v1 no-GPU refusal, so no data were taken under v1 | y | statement | **VERIFIED.** A7 is closed as specified: the scoring code (`link.py`, `trial.py`, `cli.py`, `criteria.py`) is pinned together with the kit, before any GPU data. Limits:<br>- The frozen `cli.py` contains the open F70 path and F76. Any fix changes a frozen file, so it needs a v3 pre-registration and a `FREEZE_v3.json` before any GPU data.<br>- Calibration and slope poisoning as GPU loads are NOT_IMPLEMENTED (V2.4), and H5.2 cannot report "attested" (V2.3). Both limits are disclosed in the file |
| F79 | V2.2 of PREREGISTRATION_v2: "A trial whose `prereg.json` lacks `busy_idle_floor`, sets it to `null`, or sets it to anything but `0.0` is refused ... Only the six signed T4 shakedown runs registered before the anchor are exempt, by canonical hash" | `track4_hw/PREREGISTRATION_v2.md:40-41` (frozen) | - This audit's runs and the red team's battery: `0`, `false` and `-0.0` are accepted, and so are `0e0` and `1e-400` (red team). All of them score exactly as 0.0.<br>- R04: the exemption carries no check of the run's data | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]` | **PARTIAL** (K36). The refusal holds for every value that changes the floor, but the text overstates in two places:<br>- "anything but `0.0`" should read "anything not numerically equal to 0.0";<br>- the exemption sentence should say that the exemption does not check the run's raw data (F70, F76).<br>The file is frozen, so the correction is recorded here and should go into v3 |
| F80 | The kit checks under v2:<br>- syntax: exit 0;<br>- dry run: exit 0; the plan includes step 1b; preflight says "freeze: matches FREEZE_v2.json";<br>- real run: refused with exit 3, with `freeze.matches` true at `82ce559`;<br>- busy-idle: the plumbing works;<br>- unfrozen: "preflight refuses with exit 6", naming `link.py` | `track4_hw/kit_tests_v2/README.md:5-11` | `kit_tests_v2/logs/*.log`:<br>- Every header gives `git aa20e5b...`, "nvidia-smi absent; /dev/nvidia* 0", WSL2 Ubuntu 26.04 and Python 3.14.4. The exit codes are as stated.<br>- `dryrun.log`: step 1b is listed, and preflight says "freeze: matches FREEZE_v2.json". Git timed out after 60 s on `/mnt/c`.<br>- `real.log`: `{"present": true, "frozen_at_commit": "82ce559...", "matches": true, "mismatches": []}`, exit 3.<br>- `unfrozen.log`: the "REFUSE (exit 6)" line comes from a `--dry-run --allow-dirty` preflight piped to `grep`. The logged exit 0 is grep's.<br>- `busyidle.log`: the `CC State : OFF` line comes from a fixture that `wsl_kit_v2.sh` writes itself (`printf`) | y (`aa20e5b`; the untracked log folder is disclosed) | `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:aa20e5b]`; the busy-idle numbers are `[SIMULATED_ONLY]` | **PARTIAL** (K38). Each check is as logged, with three limits:<br>- no process was seen to exit 6: a dry run listed the refusal;<br>- the CC line is a test fixture, not a reading;<br>- no check covers a kit run that reads a `raw.npz` which does not match its digests (F76 applies to `busy-idle`) |
| F81 | Two commit messages: "R01: build cvf-lookup from this checkout, no stale fallback" and "R01-R03 PASS on main (R01 on a fresh build, sha256 18f43d60...)" | commit messages of `f38b6e1` and `f776ffc`; `phase4/step5_closure/run_all.log` | - The `f38b6e1` diff removes the WSL `/var/tmp` fallback. R01 now uses `$CVF_LOOKUP_EXE` (labelled as operator-supplied), or runs `lake build cvf-lookup` and uses `.lake/build/bin/cvf-lookup[.exe]`. Otherwise it SKIPs. It prints the path, the SHA-256 and HEAD, and its assertion is unchanged. The R01 blob (`ae0bf551`) is the same at `02b9a8f`.<br>- `step5_closure/run_all.log`: git_head `2376ea3`, exit 0, R01, R02 and R03 PASS. R01 names `cvf-lookup.exe` `18f43d60...047c`, "(fresh `lake build cvf-lookup` of this checkout)".<br>- This audit re-hashed that file: `18f43d60...047c`, last written 2026-12-05T08:11:23Z (UTC), so it was not relinked on 2026-12-10. It is the binary the Step 4.4 red team attacked (`redteam/phase4/BLACKBOX_MANIFEST.json`). The `zk-research` tree `b4ca2cc6` is unchanged from `c0b0c73` to `02b9a8f`.<br>- R03, re-run here at `02b9a8f`: PASS | y | R01, R02: `[MEASURED_CPU:Intel64 Family 6 Model 186:2376ea3]`; R03: `[SIMULATED_ONLY]` | **PARTIAL** (K37). A9 itself is CLOSED.<br>- The defect A9 named, a silent fallback with no logged binary, is fixed, and the log names a binary that this audit re-hashed.<br>- "Fresh build" overstates. `lake build` found the target current and did not relink, and R01 prints the same label whenever lake exits 0. That is acceptable provenance (lake checks the traces of the inputs, and the tree is unchanged), but it is not a fresh build.<br>- The run predates R04. `run_all.py` at `02b9a8f` collects R04, which FAILs, so the suite would now exit 1 (not run end to end here) |
| F82 | The black-box red-team check found:<br>- the `busy_idle_floor` gate HELD on `reanalyze`, `pool`, `dcbus-analyze` and `verify` against every value mutation that changes the floor;<br>- one BYPASS (row 12) on all four commands;<br>- a spec-conformance gap;<br>- that `reanalyze` and `dcbus-analyze` do not re-verify, and `verify` does not cross-check `calibration_head`.<br>It also claimed that no forbidden path was opened | `redteam/phase4/f70_check/README.md:17-57, 92-105`; `READ_LOG.txt`; R04 | - The bypass was reproduced (R04 exit 1, same numbers), and its root cause re-derived from the signed digests (F76).<br>- Gate rows re-run on `verify` and `reanalyze` for missing, `null`, `0.2`, `0`, `false` and `-0.0`: they agree (for `verify`, on `busy_idle_floor_ok`, since the copies were not re-signed). The other rows were read from `logs/a06_floor_battery.json` and the per-run logs, and agree with the matrix.<br>- 158 new `runs.jsonl` records, each carrying `f776ffc` (in F66, 1,458 of 1,460 records carried none). R04 is in `failed_runs.jsonl`.<br>**Isolation**, read from `READ_LOG.txt` and the files:<br>- No forbidden path is listed.<br>- No identifier found only in `cli.py` (`LEGACY_FITTED_FLOOR`, `busy_floor_problem`, `_load_cfg`, `_load_run`, `verify_checks`) occurs anywhere in `f70_check/` or in R04.<br>- The allowed reads contain nothing about the fix: `regressions/README.md` and `link.py` at `f776ffc` have no match for `F70`, `LEGACY`, `allowlist` or `allow-list`.<br>**Deviations:**<br>- Lines 5-11: it read the aborted attempt's files in the parent checkout, outside its own worktree. They are three black-box probe scripts, but the aborted run kept no read log (`54262b3`), so what that run read is unknown.<br>- Lines 25-29 share one timestamp, 05:07:35Z, which is after the runs they describe (run records from 04:40:20Z to 05:07:23Z). That part of the log was written afterwards.<br>- Its scratch files, including a simulated trial's signing key, are in the session's shared scratchpad (`...\scratchpad\f70`, still present). Other agents of the same session can read that folder.<br>- The worktree was a full checkout. It contained `f70_fix/**` and the pilot tests | y (`f776ffc`; the pilot tree is the same at `02b9a8f`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:f776ffc]`; trial data `[SIMULATED_ONLY]` | **PARTIAL.**<br>- The findings are confirmed where re-run, and the bypass is real.<br>- Isolation was by instruction only, and the read log is self-kept and partly retrospective. A8 stays OPEN, and cap C-RT2 applies.<br>- Wording corrections: K39 |

### P5.12 Count by verdict after the re-audit (F43-F82, 40 findings)

| Verdict | Count | Findings |
|---|---|---|
| VERIFIED | 24 | F43, F45-F51, F53, F55-F62, F64, F67-F69, F71, F73, F78 |
| PARTIAL | 14 | F44, F52, F54, F63, F65, F66, F72, F74, F75, F77, F79, F80, F81, F82 |
| UNBACKED | 0 | - |
| FAIL | 2 | F70 (now executed: R04 FAILs), F76 |

No finding was upgraded. F70 stays FAIL. F65 (A7) and F74 (A9) stay PARTIAL as statements about `3ab2ea5`; F78 and F81 supersede them for `02b9a8f`.

### P5.13 Corrections (K34-K39)

These follow section 6's rule: each corrected line stays where it is, and this table gives the reading to use.

| # | File:line (as of `02b9a8f`) | Original | Correction |
|---|---|---|---|
| K34 | `redteam/RESIDUALS.md:86`; in this file, the builder note's bullets "What it does" and "Still open" | F70 / A6 "CLOSED in software on `main` @ `6db93f9`; pending independent re-audit". The fix "refuses a `prereg.json` whose `busy_idle_floor` is missing, `null`, or differs" | Re-audited: **not closed**. F70 is FAIL (narrowed): R04 FAILs at `02b9a8f` through the legacy allow-list (P5.11). The refusal holds only for pre-registrations outside the allow-list |
| K35 | `redteam/phase4/f70_fix/README.md:15` | "Every path that re-reads a finished trial goes through it: `reanalyze`, `pool` and `dcbus-analyze`" | True of the value gate, with three gaps:<br>- `reanalyze` and `dcbus-analyze` check no signature, no hash and no raw-data digest, and `pool` checks no raw data (F76);<br>- `criteria` applies no gate: it exited 0 on missing, `null` and `0.2` at `02b9a8f` `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]`;<br>- `verify` reports `busy_idle_floor_ok`, not the value |
| K36 | `track4_hw/PREREGISTRATION_v2.md:40-41` (frozen in `FREEZE_v2.json`) | "sets it to anything but `0.0` is refused"; "Only the six signed T4 shakedown runs ... are exempt, by canonical hash" | Read it as follows:<br>- Values that compare equal to 0.0 in Python (`0`, `false`, `-0.0`, `0e0`, `1e-400`) are accepted and score exactly as 0.0, so there is no evasion.<br>- The exemption is keyed on the canonical hash of `prereg.json` only, and does not check the run's raw data (F70 re-audit, F76).<br>The file is frozen, so the correction is recorded here, and v3 should carry it |
| K37 | commit message of `f776ffc`; `phase4/step5_closure/run_all.log:9` | "R01 on a fresh build"; "(fresh `lake build cvf-lookup` of this checkout)" | `lake build cvf-lookup` exited 0 with the target already current, and the binary was not relinked. It was last written 2026-12-05T08:11:23Z (UTC), has SHA-256 `18f43d60...047c`, and is the same file the Step 4.4 red team attacked. R01 prints this label whenever lake exits 0. Read "fresh" as "built or confirmed current by lake from this checkout" |
| K38 | `track4_hw/kit_tests_v2/README.md:11` | "preflight refuses with exit 6" | A `--dry-run --allow-dirty` preflight listed "REFUSE (exit 6)", naming `link.py` with both hashes. The logged exit 0 is grep's. No process was seen to exit 6 |
| K39 | `redteam/phase4/f70_check/README.md:23, 31` | "no re-read path binds `raw.npz` to the signed chain"; "The defender's spec enumerates 'int 0 vs float 0.0' and 'bool false' as cases that must be refused" | **Line 23.** The signed chain already binds `raw.npz`: its `ref_digest` and `audit_digest` records hold `array_digest` values (`evidence.py:42-44`), and for run 8 all 12 match the untouched arrays. What is missing is a re-read path that recomputes them. R04's docstring (`R04_f70_busy_floor_allowlist_omit.py:9`) says this correctly.<br>**Line 31.** No repository file contains this "defender's spec" with `int 0` and `false`. The repository's own spec (`cli.py:1178`; PREREGISTRATION_v2, V2.2) asks for the a-priori level, and numeric equality meets that. Row 8 is a wording gap (K36), not a defect |

Lines superseded by this re-audit but not edited here, because they are outside this pass's write scope:
- **`CLAIM_CARDS/README.md:614, 639, 649, 651`.** Card (g) says the anchor is "not enforced" and that "nothing enforces this". Its `binding` statement says that no command reports or refuses a missing field. Its first `residual` says "code reading, not executed". Read the card with P5.16.
- **`CANARY_MATRIX.md:214, 232-233`.** "A pre-registration downgrade path is open (A6)"; "A7 is open". Read with P5.16.
- **`SUBMISSION_DOSSIER.md:198, 220, 222, 262` and `APPLY_FOR_COMPUTE.md:201-202, 209, 221, 264, 283`.** The sign-off sections appended to those files in this pass say which reading to use.

### P5.14 Gaps A2 and A6-A10 after the re-audit

| ID | Status | Note |
|---|---|---|
| A2 oracle coverage | OPEN | Unchanged. The oracle passed at `7392c56` (`phase4/step5_main/verify_oracle.log`, exit 0), but it runs no regression, so it cannot see R04's FAIL. `run_all.py` at `02b9a8f` collects R04 and would exit 1 |
| **A6 / F70** | **OPEN (FAIL, narrowed)** | Closed for every trial outside the allow-list. Open through the allow-list (R04 FAIL) |
| A7 the kit's freeze omits the scoring code | **CLOSED as specified** (F78) | v2 and `FREEZE_v2.json` pin the scoring code, and all 10 hashes match. Any fix to F70 or F76 changes the frozen `cli.py`, so it needs v3 and `FREEZE_v3.json` before any GPU data. Wording: K36 |
| A8 red-team isolation | OPEN | The F70 check was black-box, but isolated by instruction only, and its read log is self-kept and partly retrospective (F82). The R03 anchor has now been probed black-box: in the dose-response, the 0.0 cap holds (`f70_check/logs/a08b_poison_omit_vs_cap.json`). But no OS-isolated red team has probed it |
| A9 regression binary provenance | **CLOSED** (F81) | No stale fallback remains, and the binary's path and SHA-256 are logged. Wording: K37 |
| **A10 (new)** a regression for F76 | OPEN | No regression covers F76 on a trial outside the allow-list. R04 also PASSes when `verify` rejects the changed bundle or `reanalyze` refuses it. So a fix confined to `verify` would turn R04 PASS while `reanalyze` and `dcbus-analyze` still score a changed `raw.npz` |

### P5.15 Residual register changes (no row upgraded beyond its evidence)

| ID | Status after the re-audit | Note |
|---|---|---|
| R03 / TC-POISON-C0 | CLOSED in simulation, under TA-BUSY, for trials outside the legacy allow-list | For a trial that carries the anchor, the 0.0 cap held in the red team's dose-response on run 8 data. With 0.1 / 0.3 / 1.0 s added per reference window, the capped floor sums were 984.0 / 990.1 / 1010.9 s, against 980.2 s untouched `[MEASURED_CPU:Intel64 Family 6 Model 186:f776ffc]`. Through the allow-list it is open (R04; F70). No OS-isolated red team has re-attacked it (A8) |
| F70 / A6 | OPEN (FAIL, narrowed) | P5.11 |
| F76: raw data not checked on re-read | OPEN (FAIL) | P5.11 |
| R04 | FAIL at `02b9a8f` (exit 1), as expected while the bypass exists | Re-run by this audit |
| R03 | PASS at `02b9a8f` `[SIMULATED_ONLY]` | Re-run by this audit |
| R01, R02 | PASS at `2376ea3`; R01's binary is logged | Not re-run here (they build with lake and cargo) |
| A7 | CLOSED as specified; a fix to F70 or F76 needs v3 | F78 |
| A9 | CLOSED | F81 |
| A10 | OPEN | P5.14 |
| Every other row of P5.6 | Unchanged | - |

### P5.16 Claim Card petals and Canary / Plan A mapping

**Claim Card petals.** Only card (g) is touched by new evidence, and no rating changes.

| Card | Integrity | Confidentiality | Fidelity | Formally verified | Trust assumptions | Change |
|---|---|---|---|---|---|---|
| (g) time-channel R03 fix | Partly met | Not met | Unverified | Not met | Partly met | **No rating changed; the basis changed.**<br>- C-RT1 is replaced by C-RT2 for the anchor: a black-box check of the code as it now stands exists, isolated by instruction only.<br>- C-FAIL still applies, now for F70 (shown by execution: R04) and for F76.<br>- Integrity stays Partly met. The relation holds in simulation for trials outside the allow-list, but an accepted bundle does not imply that its raw data are the signed data (F76). It is not lowered to Not met, because no evidence shows the relation failing for a new trial that carries the anchor.<br>- Trust assumptions stays Partly met. TA-BUSY is stated in v2 but never measured, and the legacy exemption trusts raw data that no command checks |
| (a) `cvf-lookup` | Mostly met | Not met | Not met | Mostly met | Partly met | No change. A9 fixes the R01 harness's provenance, and no petal was capped on that |
| (b)-(f), (h) | as in the Step 5 summary | | | | | No change: no new evidence |

Card (g)'s `claim/1` block needs a `card_version` 2 at `upstream.commit` `02b9a8f997414a159364f416ae7fa07ff8e1f0b7`. It was not written here. Replacement text for the fields that changed:
- **`binding.statement`:** "busy_idle_floor is recorded in the signed pre-registration (TrialConfig). cli.busy_floor_problem refuses a pre-registration whose value is missing, null or not equal to 0.0 in reanalyze, pool and dcbus-analyze, and verify reports busy_idle_floor_ok. The six legacy T4 pre-registrations (an allow-list of canonical SHA-256 hashes) may omit it and are scored with the fitted floor. No command recomputes the signed raw-data digests (AUDIT_REPORT F76)."
- **`assumptions[1]`:** "the pre-registration carries busy_idle_floor = 0.0, enforced for every trial outside the legacy allow-list (AUDIT_REPORT F70 re-audit)".
- **`residual[0]`:** "legacy allow-list bypass: an allow-listed pre-registration with substituted raw.npz reference data passes verify and is scored with the poisoned fitted floor (R04 FAIL at 02b9a8f; AUDIT_REPORT F70 re-audit, F76)".
- **A new residual:** "raw.npz is not checked against the signed ref_digest/audit_digest on any re-read path (AUDIT_REPORT F76)".

**Canary and Plan A mapping.** The Canary catalogue is still not vendored (K33). The Plan A row statuses are those in `PLAN_A_COVERAGE.md`, which is unchanged.

| Item | Canary | Workspace status | Plan A rows | Note |
|---|---|---|---|---|
| F70 re-audit, R04, F76, F82 | P019 (C03) | Blocked on hardware (unchanged). Simulation and CPU only | VP-IO.6c (hardware-gated), VP-3.10 (partial), GI-WS-13 (implemented), GI-OP.5 (implemented) | F76 bears on GI-WS-13 and GI-OP.5: what they implement covers the chain, the signature and the results hash, not the raw data on re-read. That is the auditor's reading; the rows are not edited. P018 (read-path integrity) is related but unchanged: F76 concerns stored evidence after signing, not the sensor read path |
| A7: v2, `FREEZE_v2.json`, step 1b (H5.1, H5.2) | P019 and P018 (C03); Area C10 (step 4, unchanged) | Blocked (unchanged) | VP-IO.6c, GI-WS-06, GI-WS-17 (all hardware-gated) | H5.1 and H5.2 are descriptive TA-BUSY readings that would bear on P018. But the kit fetches no attestation report (NOT_IMPLEMENTED), and nothing has run on a GPU |
| A9: R01 provenance | Area C11 (no P-number mapped) | Started, Area level only (unchanged) | VP-3.10 (partial), GI-WS-10 (implemented) | Provenance of a regression only |

None is Done. Nothing moves to Failed: R04 breaks this repository's own verifier on a CPU. It is not a hardware test of a Canary problem.

### P5.17 Actions, in order

1. **F76, then F70 (blue side).**
   - In `_load_run` and `verify_checks`, recompute the `array_digest` of `ref_`/`aud_` `X`, `E`, `B` and `t0` (and `lev` when an analysis reads it), compare it with the signed `ref_digest` / `audit_digest`, and refuse on any mismatch.
   - Make `reanalyze` and `dcbus-analyze` refuse a folder that fails `verify`. The legacy exemption then no longer rests on unchecked data.
   - Finish the F70 list: report the floor value in `verify` and `criteria`, and have `criteria` apply the gate.
2. **Regressions.**
   - Keep R04 as written. It must turn PASS without being changed.
   - Add a regression for F76 on a trial outside the allow-list. It should assert that `reanalyze` and `dcbus-analyze` refuse a changed `raw.npz` (A10).
3. **Pre-registration v3.** Any change to `cli.py` breaks `FREEZE_v2.json` (exit 6). Append v3 and `FREEZE_v3.json` before any GPU data, carrying K36.
4. **A8.** Re-attack the fixed code with an OS-isolated red team. Keep its scratch files outside the shared session scratchpad, and have it write its read log as it works.
5. **A2.** Put `run_all.py` in the oracle. At `02b9a8f` it would fail on R04, which is the correct signal.

### P5.18 What this re-audit could not verify

- **Regressions not re-run:** R01 and R02, because their lake and cargo builds write outside `evidence/`. Their PASS at `2376ea3` is read from the log. `run_all.py` and the oracle were not run at `02b9a8f`.
- **The full pilot suite** was not re-run; only the two relevant test files were.
- **Red-team isolation:**
  - the read log is self-kept;
  - the absence of identifiers found only in `cli.py` is consistent with the isolation claim, but it cannot prove it;
  - what the aborted first attempt read is unknown.
- **Red-team rows not re-run here:** `"0.0"`, `NaN`, `Infinity`, `1e-12`, the duplicate key, `pool`, `dcbus-analyze` and the transplant (row 10). They were read from the red team's logs.
- **Hardware:** nothing ran on a GPU. How much an operator could hide through R04 on real hardware is not measured, because the poison is synthetic.
- **The red team's scratch files** in the shared scratchpad were not opened by this audit.
- **The Canary catalogue** is still not vendored (K33).

---

## Step 5 final sign-off (2026-12-10)

This section was appended by an independent final audit of the commits made after the Step 5 re-audit (`a9a7043`). Everything above stays as written (append-only). Where a line below disagrees with an earlier one, the earlier line stays in place, and P5.23 says which reading to use. The builder notes added at `245ffbc` (in `redteam/RESIDUALS.md`, `CLAIM_CARDS/README.md` and `CANARY_MATRIX.md`) and the orchestrator's update in `redteam/phase4/f76_fix/README.md` are builder statements, not audit verdicts. This section is the audit verdict on them.

| Field | Value |
|---|---|
| Audited commit | `245ffbc727ad1e95f18dc3c49969472fb0d21581` (`main`; working tree clean at start and at end; no git remote is configured) |
| Commits audited | Every SHA resolves (`git show --stat`, parents checked):<br>- **F76 + F70 fix:** code and `tests/test_bundle_integrity.py` `25aa8d1`; PREREGISTRATION_v3 and the kit pointer `6d5f45a`; evidence `db42cb2` (`redteam/phase4/f76_fix/`); merge `d6b58f8`; full runs `e72b2c7`.<br>- **Red-team check of the fix:** `ec463ee` (`redteam/phase4/f76_check/`, R05), merged at `efb08cd`.<br>- **B1 fix (orchestrator):** `092398d`; the PREREGISTRATION_v3 B1 paragraph `aaedf1a`; logs `f1b3101` and `0d610fe`.<br>- **A7:** `FREEZE_v3.json` committed at `c1208c9`, frozen at `0d610fe`; kit checks `2b70201`.<br>- **Builder notes:** `245ffbc` |
| Code trees | - `packages/pilot`: `8da3a7f31dbff3a4bdfed989978bcd13342a8059` from `25aa8d1` to `efb08cd`, then `4923b6303d41ccc9031275c4aa9c6461d8a765ed` from `092398d` to `245ffbc`.<br>- `scripts`: `34f63fcc613427e3e612bd91012c6010aea7dc2a` from `6d5f45a` to `245ffbc`.<br>- `packages/zk-research` (`b4ca2cc6`), `packages/silicon` (`674f0cd2`) and `packages/contracts` (`fd1cf252`) are unchanged.<br>- Outside `evidence/`, `a9a7043..245ffbc` changes six paths: `packages/pilot/src/closure/{cli,evidence,trial}.py`, `packages/pilot/tests/test_bundle_integrity.py`, `scripts/run_sidechannel_cloud.sh` and `scripts/sidechannel/kit.py`. `.claude/` (the oracle included) is unchanged.<br>- R04 is unchanged since `6055d7c`, and R05 since `ec463ee` (`git diff` empty) |
| Auditor | The `epistemic-auditor` agent, on a final sign-off pass. This is not a human review. It built, fixed and red-teamed nothing in the commits audited |
| Scope | - Everything under `evidence/` that the audited commits add or change; `packages/*/README.md`; `packages/pilot/docs/PLAN_A_COVERAGE.md`.<br>- To judge F70, F76, B1 and the test change, code was also read (not edited):<br>  - the `092398d` diff of `cli.py` and `tests/test_bundle_integrity.py`;<br>  - in `cli.py` at `245ffbc`: `_bundle`, `_require_bundle`, `verify_checks`, `cmd_verify`, `cmd_drift`, `cmd_criteria`, `cmd_physics`, `LEGACY_FITTED_FLOOR`, `_legacy_run`, `_legacy_exact`, `_bundle_facts`, `_load_cfg`, `_load_run` and the head of `cmd_dcbus`;<br>  - `evidence.raw_npz_check`;<br>  - lines 1-110 of `tests/test_bundle_integrity.py` (fixtures and helpers);<br>  - `kit.py` and the `closure` package by `Grep` only (`FREEZE_FILE`, `busy-idle`, `np.load`, `raw.npz`).<br>This is wider than the agent's "evidence, READMEs and logs" scope, which is why it is listed here, as in the two earlier Step 5 passes |
| Method | - Commits resolved, and trees compared across commits.<br>- The six legacy tuples re-derived from the committed `runs_t4` tarballs (read in memory) and compared with `LEGACY_FITTED_FLOOR`.<br>- The 11 files of `FREEZE_v3.json` re-hashed as git blobs at `0d610fe` and at HEAD, and in the working tree.<br>- `git archive --format=tar` of `092398d`, `db42cb2` and `3cae191` re-hashed; evidence files and `cvf-lookup.exe` re-hashed (`Get-FileHash`).<br>- Every log cited was read in full.<br>- Read-only checks run (next row) |
| Checks run by this audit | All on native Windows with Python 3.12.10 (numpy 2.5.2, cryptography 43.0.1) and no GPU, at `245ffbc` with a clean tree, one process at a time. CLI and test results are `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]` (the pilot tree is the one of `092398d`). Simulated trials are `[SIMULATED_ONLY]`; the T4 bundles are committed data, edited synthetically where stated. Scratch lived in `%TEMP%\cvf_audit_s5f` and was deleted at the end (it held simulated-trial signing keys).<br>1. `python -I evidence/redteam/regressions/R04_f70_busy_floor_allowlist_omit.py` gave **exit 0**: "PASS (reanalyze refused the raw-poisoned bundle: exit 1; baseline floor sum 980.2)" (2026-12-10T19:11:31Z-19:11:39Z).<br>2. `python -I evidence/redteam/regressions/R05_f76_missing_whole_npz_digest.py` gave **exit 0**: "PASS (verify refused a new trial missing the whole-file raw_npz_sha256) verify exit=1 raw_digest_ok=False" (19:11:43Z-19:11:50Z).<br>3. In `packages/pilot`, `python -B -m pytest -q -p no:cacheprovider --collect-only tests/test_bundle_integrity.py` gave **exit 0**: 32 items.<br>4. In `packages/pilot`, `python -B -m pytest -q -p no:cacheprovider tests/test_bundle_integrity.py tests/test_busy_floor_prereg.py tests/test_runs_on_record.py` gave **exit 0**: 58 passed (32 + 5 + 21), 19:13:37Z-19:14:13Z.<br>5. The auditor script `derive_legacy.py` (`python -I -B`) gave **exit 0**.<br>6. The auditor script `freeze_check.py` gave **exit 0**: 11 of 11 match.<br>7. The auditor probe `probe.py` drives only the `closure` CLI and `kit.py busy-idle` of this checkout, as subprocesses. It made 76 runs; bundles were forged with the package's own `Chain`, `Signer` and `trial._digest`, and one pre-fix trial was written by the `a9a7043` source (from `git archive`). **Exit 0**, 19:15:48Z-19:17:58Z. Follow-ups: `probe2.py` (**exit 0**, 19:19:01Z) and `probe3.py` (**exit 0**, 19:21:24Z).<br>8. `closure <cmd> --help` for `verify`, `reanalyze`, `pool`, `dcbus-analyze`, `criteria`, `drift`, `physics` and `unpack`, and `kit.py busy-idle --help`: exit 0.<br>**Not run:**<br>- the full pilot suite (Windows or WSL);<br>- `run_all.py` (R01 builds with lake, R02 with cargo), and R03;<br>- the oracle and the kit preflight;<br>- anything in WSL or on a GPU |
| Constraint | - No GPU exists on this host, so nothing here is `[MEASURED_HW]`.<br>- Files written: one new section appended to each of `AUDIT_REPORT.md`, `SUBMISSION_DOSSIER.md` and `APPLY_FOR_COMPUTE.md` (UTF-8, LF). The two dossier files are outside the agent definition's write list ("`AUDIT_REPORT.md` and Claim Cards"). They were appended at the caller's request, as in the two earlier Step 5 passes.<br>- `CLAIM_CARDS/README.md`, `CANARY_MATRIX.md` and `redteam/RESIDUALS.md` were not edited. Card (g)'s replacement JSON is in P5.26.<br>- No git state was changed, and nothing was committed |

### P5.19 Headline findings

1. **F70 is CLOSED** (in software, on a CPU, under TA-BUSY).
   - R04 PASSes at `245ffbc` (exit 0), and every scoring command refuses its poison.
   - The legacy exemption needs the exact bundle. This audit re-derived the six `(prereg, raw.npz file, results, public key)` tuples from the committed `runs_t4` tarballs. All 24 values equal `cli.LEGACY_FITTED_FLOOR` (`cli.py:1306-1331`), and `_legacy_exact` also needs a signature that verifies.
   - Refused here: run 8's `raw.npz` re-packed with identical arrays; run 8's pre-registration on run 3's data under a foreign key; R04's poison re-signed by a foreign key; an unsigned run 8 `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]`.
2. **F76 is CLOSED** for what it named: a signed trial folder edited after signing.
   - One check, `cli._bundle` (raw part `evidence.raw_npz_check`), sits on `verify` (it reports), on `reanalyze` and `dcbus-analyze` (through `_load_run`), on `criteria`, `drift` and `pool` (signed trials only; a `--results` file is re-derived), and on `kit.py busy-idle` (which runs `closure verify` first). `physics` warns and reads.
   - On the re-audit's own edit (a fresh smoke trial, seed 13, `aud_B := max(aud_B - aud_hs, 0)`): `verify`, `reanalyze`, `dcbus-analyze`, `criteria` and `drift` exit 1; `pool` and `kit.py busy-idle` exit 2; `physics` exits 0 with a warning. The untouched trial still re-reads, with sum(`ub_busy_floor_s`) 178.5 s `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]` (`[SIMULATED_ONLY]` data).
3. **B1 (F83) is PARTIAL, and its fix has a sibling gap: a new finding, F89, FAIL.**
   - R05 PASSes. A chain without `raw_npz_sha256` is refused by `verify`, `reanalyze`, `criteria` and `pool`.
   - But the check asks whether the key is present, not whether it holds a hash. With `"raw_npz_sha256": null`, `aud_hid` edited and the chain re-signed with the trial's own key, the folder passes `verify` (exit 0, `raw_digest_ok` true) and is scored by `reanalyze`, `criteria` and `pool` (exit 0). An empty string is refused.
   - The arrays it leaves unbound do move re-derived readings. With the null hash, `aud_hs` x 3 turns `reanalyze`'s H1.4 from "holds (100.0% of 34)" to "fails (14.7% of 34)" `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]` (`[SIMULATED_ONLY]` data). The signed `results.json`, which `criteria` reads, does not change.
   - Reach: it needs a re-signed chain. For a new trial anyone can already re-sign with a fresh key (a recomputed file hash re-signed with a foreign key is accepted too), so it adds no capability beyond the unpinned-key residual. It does contradict "required" (PREREGISTRATION_v3 V3.2 and the `092398d` message).
4. **The test change at `092398d` is not a weakening** (F83). In two existing tests the attacker now also forges a matching file hash. Every assertion is unchanged, and the old, weaker attacker is still refused, now by two checks (run here).
5. **The red-team check (F84) is PARTIAL.**
   - Every row this audit re-ran agrees with it, and so does its correction that an unsigned legacy folder is refused, not warned.
   - Its process is better than F82's: the read log was written as it went, its scratch folder and worktree are gone, and no identifier found only in the code appears in its scripts or README.
   - But isolation is still by instruction (A8, C-RT2). And it under-measured B1's impact: it read H1.3 and H1.4 from `criteria`, which reads the signed `results.json` (K43).
6. **A7 is CLOSED for v3 (F85).** All 11 hashes of `FREEZE_v3.json` match at `0d610fe`, at HEAD and in the working tree, and `kit.py` checks `FREEZE_v3.json`. The frozen `cli.py` and `evidence.py` contain F89, so fixing it needs a v4 and a `FREEZE_v4.json` before any GPU data. K38 stands: the refusal of a tampered file is listed, but on this GPU-less host the process exits 3, not 6 (F87).
7. **The logs are VERIFIED (F88).** At `092398d`: Windows 503 passed + 24 skipped, WSL 527 passed. The WSL snapshot hash equals this audit's `git archive` of `092398d`, the killed WSL run is logged, and `run_all` gives R01-R05 5/5 PASS at `f1b3101`. K37 still applies to R01's "fresh build" label.
8. **The builder notes at `245ffbc` are PARTIAL (F90).** They are append-only and right on counts and SHAs. But they say B1 is "fixed" (F89 is open) and that "every read path" checks the bundle (`physics` only warns).

### P5.20 Status by item

| Item | Status | Reason |
|---|---|---|
| **F70 / A6** | **CLOSED** | - R04 PASS at `245ffbc`.<br>- The legacy exemption is bound to the exact `(prereg, raw.npz file, results, key)` of runs 3-8 plus a verifying signature, re-derived here from `runs_t4` (24 of 24 values).<br>- Non-legacy downgrades stay refused (`test_busy_floor_prereg.py`: 5 passed).<br>- `verify` and `criteria` print the floor and its basis, and `criteria` applies the gate.<br>Software only: the anchor still rests on TA-BUSY, and the six legacy runs are still read with the fitted floor, on their exact signed bytes |
| **F76** | **CLOSED** | Every scoring read path refuses a signed folder edited after signing (P5.21). Residuals: F89; the unsigned non-legacy warn path; unpinned new-trial keys; `physics` warns; re-reads after the check (A12, code reading only) |
| **B1 / R05 (F83)** | **PARTIAL** | - The exact B1 bypass is closed: R05 PASSes, and the strip case is refused on every path.<br>- The test change is not a weakening.<br>- But the requirement checks key presence only, and a null value passes (F89). R05 asserts `verify` only |
| **Red-team check `ec463ee` (F84)** | **PARTIAL** | Content confirmed where re-run. Isolation improved but is by instruction only (A8). B1's impact under-measured (K43). Two wording errors (K44) |
| **A7 / FREEZE_v3 (F85)** | **CLOSED** | 11 of 11 hashes match at `0d610fe`, at HEAD and in the working tree; `FREEZE_FILE = "FREEZE_v3.json"`; the dry run and the real-run preflight report a match. Limits: no process exit 6 observed (K38); the frozen code contains F89 |

### P5.21 Figure and claim table (F70 and F76 final, F83-F90)

Paths without a prefix are under `evidence/`. "SHA verified" has the meaning given in section 3. Line numbers in `cli.py` are at `245ffbc`.

| # | Claim | Stated at | Backing evidence (re-derived) | SHA verified | Tag after audit | Verdict and note |
|---|---|---|---|---|---|---|
| F70 (final) | - "The legacy floor exemption needs the exact bundle of T4 runs 3-8 (prereg, raw.npz file, results, pinned key)".<br>- "R04 FAIL -> PASS".<br>- RESIDUALS: "F70 / A6 (update)" | `redteam/phase4/f76_fix/README.md:56-76, 99-100`; `track4_hw/PREREGISTRATION_v3.md:70-77`; `redteam/RESIDUALS.md:87`; merge `d6b58f8` | **Re-derived** for runs 3-8 from `runs_t4/*/tier0_bundle.tar.gz` (the tarball SHA-256 prefixes equal `runs_t4/README.md`):<br>- the canonical SHA-256 (sorted, compact JSON) of `prereg.json` and of `results.json`;<br>- the SHA-256 of the `raw.npz` member's bytes;<br>- `signature.json`'s `public_key`.<br>All 24 values equal `LEGACY_FITTED_FLOOR` (`cli.py:1306-1331`) and the table at `f76_fix/README.md:60-67`. Each prereg and results hash also occurs in its own chain. No legacy chain carries `raw_npz_sha256`; all six carry `ref_digest` and `audit_digest`; no legacy pre-registration carries `busy_idle_floor`.<br>**Code:** `_legacy_exact` (`cli.py:1340-1347`) needs all four values plus `signature_ok`.<br>**Run here:**<br>- R04: exit 0.<br>- The six untouched legacy bundles: `verify` exit 0, `busy_idle_floor` "omitted", `raw_digest_ok` true.<br>- `verify` exit 1 on: run 8 re-packed with identical arrays (`raw_digest_ok` and `busy_idle_floor_ok` false); run 8's pre-registration on run 3's `raw.npz`, digests rebound, under a foreign key (with a file hash, only `busy_idle_floor_ok` false; without one, both false); R04's poison re-signed by a foreign key (with or without a file hash).<br>- Unsigned run 8: `reanalyze` and `criteria` exit 1.<br>- R04's poison: `verify`, `reanalyze`, `dcbus-analyze`, `criteria` and `drift` exit 1; `pool` and `kit.py busy-idle` exit 2; `physics` exits 0 with a warning.<br>**The F70 leftovers (K35):** `verify` prints `busy_idle_floor` and `busy_idle_floor_basis`. `criteria` refuses a failing folder and prints "busy floor: busy_idle_floor = 0.0 (the a-priori anchor link.IDLE_FLOOR['busy'] = 0.0)".<br>`test_busy_floor_prereg.py`: 5 passed; `test_runs_on_record.py`: 21 passed | y. The pilot tree `4923b630` is the same from `092398d` to `245ffbc` | `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]`; trial data `[SIMULATED_ONLY]`, or committed T4 data edited synthetically | **CLOSED** (VERIFIED as a fix). Not closed by it:<br>- the six legacy runs are still read with the fitted floor, on their exact signed bytes. They are historical, and nothing can change them without failing `verify`;<br>- values equal to 0.0 (`0`, `false`, `-0.0`) are accepted and score as 0.0 (K36, now restated in V3.2);<br>- the anchor rests on TA-BUSY;<br>- no OS-isolated red team has attacked it (A8) |
| F76 (final) | - "Every path that re-reads a finished trial checks it against its signed chain" (`25aa8d1` message).<br>- The per-command table.<br>- PREREGISTRATION_v3 V3.2, "Who applies it" | `redteam/phase4/f76_fix/README.md:19-50`; `track4_hw/PREREGISTRATION_v3.md:41-69`; `redteam/RESIDUALS.md:88` | **Code:**<br>- `_bundle` (`cli.py:118-171`) checks the chain, the signature, the commitments, `calibration_head`, the prereg and results hashes, the busy-floor gate and the probe. Its raw part, `raw_npz_check` (`evidence.py:58-118`), recomputes each signed per-array digest from bytes read once; it refuses a missing digest, a missing, extra or duplicate array, or a pickled file; it compares the file hash when that is not null.<br>- `_require_bundle` (`cli.py:200-219`) exits unless the only failure is an absent `signature.json` and `signed` is false.<br>- Callers: `cmd_drift` (696), `cmd_criteria` (706), `_load_run` (1428; `reanalyze`, `dcbus-analyze`) and `cmd_pool` (808, `signed=True`). `cmd_physics` (721) warns. `kit.py busy-idle` runs `closure verify` first (`kit.py:282-288`).<br>**Run here** (fresh smoke trial, seed 13):<br>- untouched, every command exits 0. `dcbus-analyze` passes the check and then refuses the auditor's dummy CSV (exit 2);<br>- with `aud_B := max(aud_B - aud_hs, 0)`: as in P5.19 item 2. `verify` names "raw.npz is not the signed file" and "aud_B does not match its signed digest".<br>**`pool --results`:** an untouched `reanalyze` reading gives exit 0. The same reading with `closure_gap_fraction` + 0.01 gives exit 2 ("is not what `closure reanalyze --analysis link` gives from this trial's verified raw data"). A file without `reanalysis` gives exit 2 ("nothing binds it").<br>**Unsigned fresh trial:** `verify` exit 1; `reanalyze` and `criteria` exit 0 with "WARNING ... is UNSIGNED"; `pool` and `kit.py busy-idle` exit 2. Unsigned and edited: `reanalyze` exit 1.<br>**A trial written by the `a9a7043` code:** at HEAD, `verify` exits 1 ("the chain records no raw_npz_sha256") and `reanalyze` exits 1. The `a9a7043` code's own `verify` exits 0.<br>`test_bundle_integrity.py`: 32 passed, including `reanalyze`, `dcbus-analyze` and `pool` on an edited fresh trial (A10).<br>**Not covered:** `slack-left --run`, which reads no raw data.<br>**Code reading only, not executed (A12).** After the check:<br>- `drift` re-opens `raw.npz` from disk (`drift.py:39`);<br>- `criteria` re-reads `results.json` and `prereg.json`;<br>- `_load_cfg` and `_load_run` re-read `prereg.json` and `schedule_reveal.json`;<br>- `kit.py busy-idle` loads `raw.npz` after a separate `verify` process | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]`; trial data `[SIMULATED_ONLY]` | **CLOSED** (VERIFIED as a fix) for a signed folder edited after signing, on every scoring path.<br>- Integrity is relative to the key in the folder's own `signature.json`. For a new trial that key is not pinned (V3.4), so the binding to a hardware session is the kit's `MANIFEST.sha256`, the published bundle hash and the OpenTimestamps proof, all outside the folder.<br>- Open: F89, A12, the unsigned warn path, and `physics` warns.<br>- The auditor's reading of `PLAN_A_COVERAGE.md` GI-WS-13 and GI-OP.5 (file not edited): they now cover raw data on re-read, relative to that key |
| F83 | B1 / R05 and its fix, `092398d`:<br>- "require the signed raw_npz_sha256 for every non-legacy trial";<br>- "Tests: two new ... Two existing splice tests ... their forged bundle now also carries a matching file hash (stronger attacker), assertions unchanged. R04 and R05 PASS" | commit message of `092398d`; `track4_hw/PREREGISTRATION_v3.md:54-56` (`aaedf1a`) | **Diff:** one condition added in `_bundle` (`cli.py:148-151`), and `_legacy_exact` (`cli.py:1340-1347`). New tests: `test_a_chain_without_the_signed_file_hash_is_refused[False, True]` and `test_the_exact_legacy_bundles_need_no_signed_file_hash[run3, run8]`. That is two functions and 4 items: collected items went 28 -> 32, Windows 499 -> 503 passed, WSL 523 -> 527. (The request described "3 new test cases". The commit says two new tests, and the count is 4 items.)<br>**Run here:**<br>- R05: exit 0.<br>- `raw_npz_sha256` stripped, `aud_hid` edited, re-signed with the trial's own key: `verify` exit 1 ("the chain records no raw_npz_sha256"); `reanalyze` and `criteria` exit 1; `pool` exit 2.<br>- Legacy runs 3-8, untouched: `verify` exit 0. The new tests cover runs 3 and 8; runs 4-7 were checked here and by `test_runs_on_record.py`.<br>**The setup change.** In `test_a_legacy_pre_registration_on_foreign_raw_data_is_not_exempt` and `test_r04_re_signed_by_a_foreign_key_is_refused`, only the `_rechain(...)` line changed, to `_rebind_raw(recs, run, add_file_hash=True)`. The helper's new argument defaults to False, so its other callers are unchanged. No assertion line changed.<br>**F89:** a null value passes | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]`; trial data `[SIMULATED_ONLY]` | **PARTIAL.**<br>**Closed:** the exact B1 bypass, on every path.<br>**The test change is not a weakening.**<br>- Before `092398d`, both tests forged a legacy bundle whose chain had no file hash, and asserted that every check except the busy-floor gate passes (`raw_digest_ok` true), so that the gate alone refuses. After `092398d` that precondition is false by design, so unchanged tests would fail for a reason that has nothing to do with the gate.<br>- A matching file hash is one more forged field, so the attacker is strictly stronger. The assertions are the same: exit 1, `busy_idle_floor_ok` false, and "signing key" in the basis for the R04 test.<br>- The tests still discriminate the legacy binding. If the exemption stopped checking the file hash, the results hash or the key, they would fail; under the old setup the new check would have masked that.<br>- The weaker old attacker is still refused, now by two checks. This audit ran both setups: without the file hash, `raw_digest_ok` and `busy_idle_floor_ok` are false; with it, only `busy_idle_floor_ok` is.<br>- What is lost: no test now asserts the old-setup case. This audit's probe is its only record.<br>**Process:** the code fix and the test edit are by the same orchestrator, in one commit. The change is disclosed in the message, and no one independent reviewed it before this audit.<br>**Open:**<br>- the requirement checks key presence only (F89);<br>- R05 asserts `verify` only;<br>- the 4 new items were not logged failing on the unfixed tree. R05's FAIL at `e72b2c7` (red team) and PASS here show the discrimination for `verify` only |
| F84 | The red-team check of the fix:<br>- "The fix HOLDS against all eight must-try attack families";<br>- "One BYPASS" (B1);<br>- "Measured impact is limited ... changed **no** scored quantity";<br>- the out-of-scope statements graded: unpinned keys ACCURATE, unsigned read-with-warning INACCURATE as a blanket statement, `physics` ACCURATE;<br>- isolation: `READ_LOG.txt` "append-only, written as I went"; forbidden paths not opened; scratch deleted | `redteam/phase4/f76_check/README.md:19-75, 96-123`; `READ_LOG.txt`; the R05 docstring | **Re-run here**, at `245ffbc`, whose pilot tree differs from `e72b2c7` only by the B1 condition:<br>- row 1 (R04 poison): every command refuses;<br>- row 3a (re-pack): `verify` exit 1;<br>- a 5a-type splice (run 8's pre-registration on run 3's data) and a 5c-type re-sign by a foreign key: refused;<br>- row 6b (unsigned clean run 8): refused, so the correction stands;<br>- row 6c (unsigned clean fresh trial): read with a warning;<br>- row 7a (`pool --results`, an edited reading): exit 2;<br>- row 8a (`results.json` deleted): `reanalyze` refuses cleanly, but `verify` exits 1 through an uncaught `FileNotFoundError` traceback (K44);<br>- `physics` warns.<br>B1 itself was not re-run at `e72b2c7`. R05 FAILs there per the red team, and PASSes here.<br>**B1's impact:** `logs/a09_wholesha_gap.json` takes outcome, H1.3, H1.4 and closure gap from `criteria` (which reads the chain-bound `results.json`), and only the floor sum from `reanalyze`. This audit's `reanalyze` readings do change (F89, K43).<br>**Isolation:**<br>- `READ_LOG.txt` lines 2-50 run from 16:54:13Z to 17:30:49Z with monotonic timestamps. They interleave with the 311 `runs.jsonl` records that carry `e72b2c7` (16:55:41Z-17:27:29Z): for example, line 40 (`a08_structural`, 17:14:53Z) precedes the `failed_runs.jsonl` record at 17:15:09Z. So the log was written as it went, unlike F82's.<br>- No path outside its worktree is listed.<br>- `LEGACY_FITTED_FLOOR`, `_require_bundle`, `raw_npz_check`, `_legacy_exact`, `busy_floor_problem`, `_load_run`, `verify_checks` and `RAW_SIGNED` occur nowhere in its `attacks/` or README. They occur only in CLI output it logged: `verify`'s basis text, and one traceback.<br>- `%TEMP%\cvf-rt-f76` and the worktree `.claude/worktrees/agent-adb2eddcebc276e7f` no longer exist.<br>- The worktree was a full checkout: it contained `f76_fix/**`, the pilot tests and `cli.py` | y (`e72b2c7`; pilot tree `8da3a7f3`) | Its runs `[MEASURED_CPU:Intel64 Family 6 Model 186:e72b2c7]`; the re-runs here `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]`; trial data `[SIMULATED_ONLY]` | **PARTIAL.**<br>- Content: confirmed on every row re-run, and B1 is real.<br>- Process: F82's three defects are not repeated (retrospective log lines, reads outside the worktree, scratch left in the shared scratchpad).<br>- Still by instruction: a full checkout and a self-kept log (A8 OPEN; C-RT2).<br>- B1's impact was under-measured (K43). Wording: K44 |
| F85 | `FREEZE_v3.json` pins 11 files at `0d610fe`; the kit "checks this file; a real run refuses (exit 6) when any differs" | `track4_hw/FREEZE_v3.json`; commit `c1208c9`; `scripts/sidechannel/kit.py:33` | - `frozen_at_commit` `0d610fee4af5e4f815494840cb11a3ec4cb0c273` resolves. The file (SHA-256 `daeb818e85dac86d5ba5b6feb86a2307f16675b2b4b118344554f38bfabf4cc4`) was added in the next commit, `c1208c9`.<br>- All 11 hashes equal the blobs at `0d610fe`, the blobs at HEAD and the working tree (`core.autocrlf` false). Among them: `cli.py` `6b0a91b2...745b`, `evidence.py` `bf540f0a...07b3`, `trial.py` `f6e445bc...3b36`.<br>- Against v2's freeze commit `82ce559`: `cli.py`, `trial.py`, `evidence.py`, `kit.py` and `run_sidechannel_cloud.sh` changed, and `PREREGISTRATION_v3.md` is new. `link.py`, `criteria.py`, `timechannel.py`, `attackload.py` and `gemm_determinism.py` are the same.<br>- `kit.py:33`: `FREEZE_FILE = "FREEZE_v3.json"`.<br>- `kit_tests_v3/logs/dryrun.log`: "freeze: matches FREEZE_v3.json". `real.log`: `{"present": true, "frozen_at_commit": "0d610fee...", "matches": true, "mismatches": []}`, exit 3.<br>- The freeze basis (the red-team check, the B1 fix, 503 + 24 skipped and 527, R01-R05) matches the logs (F88). v1 and v2 are unchanged | y | statement; kit logs `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:c1208c9]` | **VERIFIED. A7 is CLOSED for v3.** Limits:<br>- the frozen `cli.py` and `evidence.py` contain F89 and the A12 re-reads. Any fix needs a v4 and a `FREEZE_v4.json` before any GPU data, or a disclosure;<br>- exit 6 as a process exit is still unobserved (K38, F87) |
| F86 | PREREGISTRATION_v3 describes the code it freezes (V3.1-V3.5) | `track4_hw/PREREGISTRATION_v3.md` (frozen) | - V3.1's 11 files are those of `FREEZE_v3.json`.<br>- V3.2's check list, "Who applies it", the legacy exemption, the K36 restatement (lines 78-80) and the printed floor match the code and this audit's runs (F70, F76).<br>- V3.3: `reanalyze` refuses a folder without `results.json` (run here).<br>- V3.4 is accurate: a recomputed file hash re-signed with a foreign key passes `verify` (exit 0).<br>- Discrepancies: line 6, "Frozen: Not yet" (K40); lines 54-56, "It is required" (F89, K41); lines 35 and 61-62 (K42).<br>- The `[MEASURED_HW:<gpu>:<commit>]` at line 112 is a template. No other line added since `a9a7043` carries `[MEASURED_HW`, `unsound-skip` or `sorry` | y | statement | **PARTIAL** (K40-K42). The file is frozen, so the corrections are recorded here and belong in any v4 |
| F87 | The kit checks under v3: syntax exit 0; dry run exit 0, matching v3; real run exit 3; busy-idle exit 0; unfrozen exit 0 (grep), listing exit 6; unfrozen_exit exit 3, read "honestly" | `track4_hw/kit_tests_v3/README.md` | - Every log header gives `git c1208c9...`, "nvidia-smi absent; /dev/nvidia* 0", WSL2 Ubuntu 26.04 and Python 3.14.4. The exit codes are as stated.<br>- `unfrozen_exit.log`: the tampered `link.py` (frozen `66c54849...`, now `e39939bc...`) is listed "REFUSE (exit 6)", then "# preflight process exit 3".<br>- The dry run's `git status` timed out after 60 s on `/mnt/c`.<br>- `busyidle.log`'s CC line comes from the script's own `printf` fixture.<br>- `busy-idle` refusing a failing trial: `f76_fix/kit_busy_idle_gate.log` (exit 2), and this audit (exit 2 on an edited, an R04-poisoned and an unsigned trial) | y (`c1208c9`; the `scripts` tree is as at HEAD) | `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:c1208c9]`; busy-idle numbers `[SIMULATED_ONLY]` | **PARTIAL** (honestly reported). K38 stands: no process was seen to exit 6, because preflight exits on its first reason, which on a GPU-less host is exit 3. The CC line is a fixture |
| F88 | - Pilot pytest at `092398d`: Windows 503 passed + 24 skipped; WSL 527 passed.<br>- A killed WSL run, logged.<br>- `run_all` R01-R05 5/5 PASS at `f1b3101`; R01-R04 4/4 at `d6b58f8` (first output lost) | `f76_fix/pytest_pilot_windows_092398d.log`, `pytest_pilot_wsl_092398d.log`, `pytest_pilot_wsl_092398d_killed.log`, `run_all_main_R01-R05.log`, `run_all_main.log`; `redteam/phase4/failed_runs.jsonl` (last line); the FREEZE_v3 basis | - **Windows:** the header gives `commit: 092398d19fcc...` and the command `python -B -m pytest -q -p no:cacheprovider`; "503 passed, 24 skipped in 1972.27s", `EXIT=0` (17:36:59Z-18:09:55Z). The working-tree state is not recorded, but the pilot tree is the same from `092398d` to HEAD.<br>- **WSL:** snapshot SHA-256 `f8f509cfc32dc25c02f0340562cb436ae9677e1911d705e1eff88886687713b4`, equal to this audit's `git archive --format=tar 092398d`; "527 passed in 1087.84s", `EXIT=0`. The header does not give the command.<br>- 503 + 24 = 527, and both counts are 4 above the `db42cb2` runs (499 + 24; 523, whose archive `b79b605a...` was re-derived here), matching the 4 new items.<br>- **Killed run:** 31 passed before the stop; logged in `failed_runs.jsonl`.<br>- **`run_all`:** at `f1b3101`, 5 PASS, 0 FAIL, exit 0. At `d6b58f8`, 4 PASS, exit 0, with the lost first invocation noted.<br>- R01's binary in both logs is `18f43d60...047c`, re-hashed here; last written 2026-12-05T08:11:23Z | y | Windows `[MEASURED_CPU:Intel64 Family 6 Model 186:092398d]`; WSL `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:092398d]`; `run_all` `[MEASURED_CPU:Intel64 Family 6 Model 186:f1b3101]`, R03 `[SIMULATED_ONLY]` | **VERIFIED.** K37 applies unchanged: both `run_all` logs print "fresh `lake build cvf-lookup`" for a binary that lake found current |
| F89 (new) | - "It is **required**: a chain whose results record lacks it fails `raw_digest_ok`".<br>- "require the signed raw_npz_sha256 for every non-legacy trial".<br>- Builder notes: "B1 found, then fixed" | `track4_hw/PREREGISTRATION_v3.md:54-56`; commit message of `092398d`; the `245ffbc` notes | **Code:** `_bundle` tests `"raw_npz_sha256" in r` (`cli.py:148`), which is key presence. `raw_npz_check` compares the file only `if file_sha is not None` (`evidence.py:97`).<br>**Run here** (fresh smoke trial, seed 13; chain rebuilt and re-signed with the trial's own `signing_key.bin`):<br>- `raw_npz_sha256: null` and `aud_hid` + 7.0: `verify` exit 0 (`raw_digest_ok` true, "every signed array of raw.npz matches"); `reanalyze`, `criteria` and `pool` exit 0;<br>- null without an edit: the same;<br>- `""` with the edit: `verify` exit 1.<br>**Re-derived readings with the null hash** (`reanalyze --analysis link`; untouched, H1.4 "holds (100.0% of 34)"):<br>- `aud_hs` x 3: "fails (14.7% of 34)";<br>- `aud_hs := 0`: H1.4 falls back to the hidden-energy bound;<br>- `aud_hid := 0`: the H1.3 classes become "0/0 not decided", and the closure gap n/a.<br>**Controls:** the hash recomputed after the edit and re-signed, with the own key or a foreign key: `verify` exit 0 | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]`; trial data `[SIMULATED_ONLY]` | **FAIL (new).** The claim is contradicted for a null value.<br>- Reach is low: the edit needs a rebuilt and re-signed chain, and for a new trial a fresh key already does more (controls). Legacy runs are not affected (exact file hash).<br>- Fix (blue side): require a 64-hex `raw_npz_sha256` in every non-legacy results record; add the null case to a test and a regression (A11); re-freeze (v4) |
| F90 | The builder notes at `245ffbc` | `redteam/RESIDUALS.md:87-88`; `CLAIM_CARDS/README.md:612, 684`; `CANARY_MATRIX.md:221, 238` | - Append-only: `RESIDUALS.md` at `2b70201` is a byte prefix of its `245ffbc` version (the diff's one "deletion" is the missing final newline). The other two files gain inserted lines only.<br>- The counts, SHAs and run results match F85 and F88.<br>- The residuals listed match this audit's runs: the unsigned warn path, `physics` warns, pre-fix non-legacy trials refused, keys unpinned | y | as cited | **PARTIAL** (K45):<br>- "B1 found, then fixed": the exact B1 is fixed; its null sibling is open (F89);<br>- "every read path checks the bundle": `physics` reads a failing folder with a warning, and `slack-left --run` reads no raw data;<br>- one tag covers the WSL count with a Windows tag;<br>- "Isolated red-team check": isolated by instruction, as the same note says (A8) |

### P5.22 Count by verdict after the final sign-off (F43-F90, 48 findings)

| Verdict | Count | Findings |
|---|---|---|
| VERIFIED | 28 | F43, F45-F51, F53, F55-F62, F64, F67-F69, F71, F73, F78; F70 and F76 (as fixes, at `245ffbc`); F85, F88 |
| PARTIAL | 19 | F44, F52, F54, F63, F65, F66, F72, F74, F75, F77, F79, F80, F81, F82; F83, F84, F86, F87, F90 |
| UNBACKED | 0 | - |
| FAIL | 1 | F89 |

F70 and F76 leave FAIL because their defects are fixed and re-checked by execution here. P5.12 stays as the record at `02b9a8f`. No other earlier finding was re-graded.

### P5.23 Corrections (K40-K46), and the P5.13 list

These follow section 6's rule: each corrected line stays where it is, and this table gives the reading to use.

| # | File:line (as of `245ffbc`) | Original | Correction |
|---|---|---|---|
| K40 | `track4_hw/PREREGISTRATION_v3.md:6` (frozen) | "Frozen: **Not yet.** `evidence/track4_hw/FREEZE_v3.json` does not exist when this file is written" | Frozen at `0d610fe` by `FREEZE_v3.json` (committed at `c1208c9`). The line describes the file as written at `6d5f45a`, and it cannot change without breaking the freeze |
| K41 | `PREREGISTRATION_v3.md:54-56`; commit message of `092398d` | "It is **required**: a chain whose results record lacks it fails `raw_digest_ok`"; "require the signed raw_npz_sha256 for every non-legacy trial" | Read: the key must be present. A null value passes (F89) |
| K42 | `PREREGISTRATION_v3.md:35, 61-62`; `redteam/phase4/f76_fix/README.md:46-50` | "`drift.py` and `physics.py` are called only after `cli.py`'s check"; "An unsigned folder ... is read with a warning" | `physics` runs on a folder that fails the check (with a warning), and `drift` re-opens `raw.npz` from disk after the check (A12). The warning applies to non-legacy folders only: an unsigned legacy folder is refused (the red team's correction, confirmed here) |
| K43 | `redteam/phase4/f76_check/README.md:36-39, 147-149`; `redteam/regressions/R05_f76_missing_whole_npz_digest.py:17-19` | "mutating those arrays (even zeroing `aud_hid`/`aud_hs`) changed **no** scored quantity" | True of `criteria`, which reads the chain-bound `results.json`, and of the floor sum. Not true of `reanalyze`'s re-derived readings: with the file hash null, `aud_hs` x 3 turns H1.4 from 100.0% to 14.7% of 34, and `aud_hid := 0` leaves H1.3 undecided (F89) `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]` (`[SIMULATED_ONLY]` data) |
| K44 | `f76_check/README.md:67` (row 8a) and `:117` | "refuse (not a complete trial folder)" for `verify`; "NOT opened: `packages/pilot/src/cli.py`, `evidence.py`, `trial.py`" | `verify` exits 1 through an uncaught `FileNotFoundError` traceback (fail-closed), and `reanalyze` gives the clean refusal. The paths are `packages/pilot/src/closure/{cli,evidence,trial}.py` |
| K45 | `redteam/RESIDUALS.md:88`; `CLAIM_CARDS/README.md:612, 684`; `CANARY_MATRIX.md:221, 238` (the `245ffbc` notes) | "B1 found, then fixed"; "every read path checks the bundle"; `[MEASURED_CPU:Intel64 Family 6 Model 186:092398d]` for both pytest counts; "Isolated red-team check" | The exact B1 is fixed, and its null sibling is open (F89). `physics` warns, and `slack-left --run` reads no raw data. The WSL count is `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:092398d]`. Isolated by instruction (A8) |
| K46 | `redteam/phase4/f76_fix/README.md:91-93, 130` | "Trials written before `25aa8d1` ... carry no `raw_npz_sha256` ... or not at all (any other pre-fix trial)"; residual "Pre-fix, non-legacy trials have unbound `hid` / `hs` / `warm_*` arrays" | Superseded at `092398d`: such trials are now refused. Shown here with a trial written by the `a9a7043` code (`verify` exit 1). The README's update stops at `d6b58f8` |

**The P5.13 items after this pass:**
- **K34** (`RESIDUALS.md:86`, and this file's builder note): resolved. The `245ffbc` row (line 87) says that the earlier status was wrong, and F70 is now CLOSED (P5.20).
- **K35** (`f70_fix/README.md:15`): resolved in substance by the fix. `reanalyze` and `dcbus-analyze` check everything, `criteria` applies the gate, and `verify` prints the value. The line itself is unchanged; read it with F70 (final).
- **K36:** resolved. PREREGISTRATION_v3 V3.2 restates the reading (lines 78-80).
- **K37:** open. Both new `run_all` logs print the same label for the same 2026-12-05 binary.
- **K38:** open, and now reported honestly (`kit_tests_v3`, `unfrozen_exit`).
- **K39:** unchanged, as a reading of `f70_check/README.md`. The `f76_check` README states the binding correctly.
- **The superseded lines in `CLAIM_CARDS/README.md` (614, 639, 649, 651 as of `02b9a8f`) and `CANARY_MATRIX.md` (214, 232-233):** annotated by the `245ffbc` notes, which insert lines and edit none. Card (g)'s JSON block itself is still `card_version` 1 at `3ab2ea5`: neither the P5.16 replacement nor the P5.26 one has been written into it.
- **The `SUBMISSION_DOSSIER.md` and `APPLY_FOR_COMPUTE.md` lines:** the sign-off sections appended in this pass say which reading to use.

### P5.24 Gaps A2 and A6-A12 after the final sign-off

| ID | Status | Note |
|---|---|---|
| A2 oracle coverage | OPEN | `.claude/` is unchanged since `a9a7043`, and the oracle runs no regression. `run_all.py` gives 5 of 5 PASS at `f1b3101`, but nothing gates on it |
| **A6 / F70** | **CLOSED** | P5.20 |
| A7 the kit's freeze and the scoring code | **CLOSED for v3** (F85) | A fix to F89 changes frozen files, so it needs v4 |
| A8 red-team isolation | OPEN | F84: a better process, but still isolated by instruction |
| A9 regression binary provenance | CLOSED | Unchanged. Wording: K37 |
| A10 a regression for F76 outside the allow-list | **CLOSED by tests** | `test_reanalyze_refuses_a_tampered_raw_npz[fresh]`, `test_dcbus_analyze_refuses_a_tampered_raw_npz[fresh]` and `test_pool_refuses_a_tampered_raw_npz[fresh]` pass here. `run_all` has no such regression: R04 uses a legacy run, and R05 asserts `verify` only |
| **A11 (new)** | OPEN | No test or regression covers a null (or non-string) `raw_npz_sha256` (F89) |
| **A12 (new)** | OPEN (low; code reading only) | Files are re-read after the check: `drift` re-opens `raw.npz`; `criteria`, `_load_cfg` and `_load_run` re-read `prereg.json`, `results.json` and `schedule_reveal.json`; `kit.py busy-idle` loads `raw.npz` after a separate `verify` process. A swap between the check and the read is not refused. It needs write access to the folder while the command runs. Not demonstrated |

### P5.25 Residual register after the final sign-off (no row upgraded beyond its evidence)

| ID | Status | Note |
|---|---|---|
| F70 / A6 | **CLOSED** | P5.21 |
| F76: raw data not checked on re-read | **CLOSED** | P5.21 |
| B1 / R05 (F83) | PARTIAL | The exact B1 is closed; F89 is open |
| F89: null `raw_npz_sha256` accepted | OPEN (FAIL) | Low reach; needs re-signing |
| R04 | PASS at `245ffbc` (this audit), and at `d6b58f8` and `f1b3101` (logs) | FAIL at `02b9a8f` stays on record |
| R05 | PASS at `245ffbc` (this audit) and at `f1b3101` (log) | FAIL at `e72b2c7` (red team) stays on record |
| R01, R02, R03 | PASS at `f1b3101` (log); not re-run here | K37 for R01's label; R03 `[SIMULATED_ONLY]` |
| New-trial signing keys | OPEN (stated in V3.4) | `verify` shows consistency with the key in the folder, not whose key it is. A recomputed hash re-signed with a foreign key passes. The binding is out of band (`MANIFEST.sha256`, the published bundle hash, OpenTimestamps) |
| Unsigned non-legacy folders | OPEN (by design) | `reanalyze`, `criteria`, `drift` and `dcbus-analyze` read them with a WARNING (exit 0); `verify` fails them; `pool` and `kit.py busy-idle` refuse them. Someone without any key can rebuild the chain and drop the signature to get a warned read |
| `physics` | OPEN (by design) | Warns and reads; decides nothing |
| Non-legacy trials written before `25aa8d1` | Now refused | E.g. any earlier simulated trial: `verify` exit 1 (shown with an `a9a7043` trial) |
| The six legacy T4 runs | Accepted with the fitted floor, exact bytes only | Historical; they cannot be changed after signing without failing `verify` |
| `verify` on an incomplete folder | Traceback, exit 1 (fail-closed) | K44 |
| `slack-left --run` | Not covered | Reads no raw data |
| A12 re-reads after the check | OPEN (low) | Code reading only |
| TA-BUSY | OPEN | Never measured; nothing ran on a GPU |
| TC-POISON-SLOPE, TC-POISON-ENERGY, `mimic_overlap` at locked clocks | OPEN | Unchanged, `[SIMULATED_ONLY]` |
| Exit 6 as a process exit | Unobserved | K38 |
| A2, A8, A11 | OPEN | P5.24 |
| Every other row of P5.6 and P5.15 | Unchanged | - |

### P5.26 Claim Card petals and Canary / Plan A mapping

**Claim Card petals.** Only card (g) is touched by new evidence, and no rating changes.

| Card | Integrity | Confidentiality | Fidelity | Formally verified | Trust assumptions | Change |
|---|---|---|---|---|---|---|
| (g) time-channel R03 fix | Partly met | Not met | Unverified | Not met | Partly met | **No rating changed; the basis changed.**<br>- Caps: C-SHA met (`092398d`, `0d610fe`, `245ffbc`). C-COLD met: the R03 seeds were fixed before the fix, and every run is logged, the killed ones included. C-RT2 applies (`f76_check`, black-box, isolated by instruction), so the maximum is Mostly met. C-FAIL no longer applies: F70 and F76 are fixed and re-checked by execution (R04 PASS here). F89 is FAIL but does not contradict card (g)'s relation, because it needs a re-signed chain.<br>- Integrity stays Partly met, not raised. The conformal flag still reads 0.000 under R03, so the pass rests on the floor alone. Slope poisoning (idle_gated) still defeats H1.4 in 5/5 seeds in both regimes `[SIMULATED_ONLY]`. And an accepted new trial shows only consistency with its own unpinned key (V3.4), with F89 open.<br>- Trust assumptions stays Partly met. The pre-registration's integrity and the signer key are now stated (V3.3-V3.4), and the six legacy keys are pinned. But TA-BUSY is unmeasured, new-trial keys are not pinned, and the energy floor needs a trusted DC meter |
| (a)-(f), (h) | as in P5.16 | | | | | No change: no new evidence |

Card (g)'s `claim/1` block needs `card_version` 2. It was not written here. When it is written:
- set `upstream.commit` to the full SHA of the commit that adds this section, so that the `AUDIT_REPORT` sources for F89 and A12 resolve;
- point every `sources` entry at that commit (every file cited exists there unchanged), with `assumptions` at `evidence/track4_hw/PREREGISTRATION_v3.md`, `binding` at `packages/pilot/src/closure/cli.py` and `residual` at `evidence/AUDIT_REPORT.md`;
- leave the other fields as they are.

This supersedes the P5.16 proposal, which was never written into the card. Replacement values (parsed as JSON here):

```json
{
  "card_version": 2,
  "assumptions": [
    "TA-BUSY (unmeasured; on an H100/H200 it needs attested firmware and driver measurements or a verifier-run sampler)",
    "the pre-registration carries busy_idle_floor = 0.0; every read path refuses a folder whose value is missing, null or not equal to 0.0, except the exact signed bundles of the six legacy T4 runs 3-8 (AUDIT_REPORT F70, closed at the final sign-off)",
    "the synthetic H100-class trace model stands in for a real GPU (never compared)",
    "a new trial's signing key is not pinned: verify shows consistency with the key in the folder's own signature.json, and the binding to a hardware session is out of band (PREREGISTRATION_v3 V3.4)"
  ],
  "binding": {"statement": "busy_idle_floor is recorded in the signed pre-registration (TrialConfig). cli._bundle checks a finished trial before it is read: the hash chain, the signature, the commitments, the prereg and results hashes, raw.npz against the signed per-array digests and the signed file hash, and the busy-floor anchor. verify reports it; reanalyze, dcbus-analyze, criteria and drift refuse a failing folder (an unsigned non-legacy folder is read with a warning); pool refuses unless signed; kit.py busy-idle runs verify first; physics warns. The six legacy T4 pre-registrations without the field are accepted only with their exact prereg, raw.npz file, results and pinned key (cli.LEGACY_FITTED_FLOOR), and are scored with the fitted floor."},
  "residual": [
    "a non-legacy results record whose raw_npz_sha256 is null is accepted after re-signing, which leaves hid, hs and warm_* unbound and moves re-derived H1.3/H1.4 readings (AUDIT_REPORT F89) [SIMULATED_ONLY]",
    "TC-POISON-SLOPE OPEN: idle_gated defeats H1.4 in 5/5 seeds in both regimes, before and after the fix [SIMULATED_ONLY]",
    "TC-POISON-ENERGY OPEN: the reported-only energy floor is still fitted",
    "the conformal flag is blind to a load that is also in the reference blocks (0.000 under R03)",
    "new-trial signing keys are not pinned; an unsigned non-legacy folder is read with a warning; physics only warns; files are re-read after the check (AUDIT_REPORT A12)",
    "TA-BUSY never measured; nothing ran on a GPU",
    "red-team checks isolated by instruction only (AUDIT_REPORT A8)"
  ],
  "reviewed_by": [
    {"handle": "epistemic-auditor", "organisation": "compute-verification-frontier Phase 4 Step 5 audit (agent)", "date": "2026-12-09", "card_version": 1},
    {"handle": "epistemic-auditor", "organisation": "compute-verification-frontier Step 5 final sign-off (agent)", "date": "2026-12-10", "card_version": 2}
  ]
}
```

**Canary and Plan A mapping.** The Canary catalogue is still not vendored (K33). `PLAN_A_COVERAGE.md` is unchanged.

| Item | Canary | Workspace status | Plan A rows | Note |
|---|---|---|---|---|
| F70 and F76 fixed (`25aa8d1`, `092398d`); R04, R05; F83, F89; A12 | P019 (C03) | **Blocked** on hardware (unchanged). CPU and simulation only | GI-WS-13 (implemented), GI-OP.5 (implemented), VP-3.10 (partial), VP-IO.6c (hardware-gated) | The auditor's reading: GI-WS-13 and GI-OP.5 now cover raw data on re-read, relative to the folder's own key; F89 and the unpinned key are the limits. P018 (read-path integrity) is unchanged: this protects stored evidence after signing, not the sensor read path |
| The red-team check `ec463ee` (F84) | P019 (C03) | Blocked (unchanged) | VP-3.10 (partial), GI-WS-10 (implemented) | Isolation by instruction (A8) |
| A7: v3, `FREEZE_v3.json` and the kit checks (F85-F87) | P019 and P018 (C03); Area C10 (step 4, unchanged) | Blocked (unchanged) | VP-IO.6c, GI-WS-06, GI-WS-17 (all hardware-gated) | The kit refuses without a GPU (exit 3), and nothing has run on one |
| The logs and the builder notes (F88, F90) | none: provenance only | - | - | - |

None is Done. Nothing moves to Failed: F89 is a defect of this repository's own verifier, shown on a CPU, not a hardware test of a Canary problem. P018, P019 and P022 stay Blocked.

### P5.27 What blocks a push and outreach, and the actions in order

**`git push`.** Nothing in the evidence blocks committing and pushing `245ffbc` plus this sign-off, but:
- `git remote -v` is empty. There is no remote, and the Claim Cards' `upstream.repo` is `local/compute-verification-frontier`.
- No tracked path matches `signing_key`, `.pem`, `.key`, `.env` or `credentials` (`git ls-files`). This audit's scratch, which held simulated-trial signing keys, is deleted.
- This sign-off (three files) is uncommitted.

**Outreach (Side Channel Cloud first).** These block it, or must be disclosed:
1. **F89.** Disclose it, or fix it. A fix requires a 64-hex `raw_npz_sha256` in every non-legacy results record, adds the null case to `test_bundle_integrity.py` and to a regression (A11), and then needs PREREGISTRATION_v4 and `FREEZE_v4.json` before any GPU data, because it changes the frozen `cli.py` and `evidence.py`.
2. **The placeholders** in the drafts (`<name>`, `<affiliation or "independent">`, `<contact>`), and a public repository at a pinned commit.
3. **Disclose:** new-trial keys are not pinned; red-team isolation is by instruction (A8); TA-BUSY is unmeasured; exit 6 was never seen as a process exit (K38); nothing ran on a GPU.
4. **Not blocking:** put `run_all.py` in the oracle (A2); read each file once in `_bundle` and pass the checked contents on (A12); re-attack with an OS-isolated red team (A8).

### P5.28 What this sign-off could not verify

- **Full suites:** the pilot suite (Windows and WSL) and `run_all.py` were not re-run here. Their counts are read from logs whose pins were re-derived (F88). R01, R02 and R03 were not re-run.
- **B1 before its fix:** R05's FAIL at `e72b2c7` is the red team's run. The 4 new test items were not run on the unfixed tree.
- **Red-team isolation:** the read log is self-kept. Its timestamps and contents are consistent with the isolation claim, but cannot prove it.
- **The kit:** not re-run in WSL. Exit 6 as a process exit is unobserved.
- **A12** is from code reading. No race was attempted.
- **Hardware:** nothing ran on a GPU. How much F89, or any re-signed forgery, could hide on real hardware is not measured.
- **The Canary catalogue** is still not vendored (K33).

## Phase 6 audit (2026-12-10)

This section was appended by an independent audit of the commits made after the Step 5 final sign-off (`fd82bfc`), up to `65199ed`. Everything above stays as written (append-only). Where a line below disagrees with an earlier one, the earlier line stays in place, and P6.5 says which reading to use. The builder notes at `7797ad3` (`redteam/phase4/f70_fix/README.md`, `redteam/regressions/README.md`) and the builder's transcription `redteam/phase6/FINDINGS.md` are builder statements, not audit verdicts. This section is the audit verdict on them.

| Field | Value |
|---|---|
| Audited commit | `65199edb01939da4d292542e41c92bd098ae6e39` (`main`; working tree clean at start and at end; no git remote is configured) |
| Commits audited | Every SHA resolves:<br>- **F89 fix and freeze:** fix, tests and R06 `53740f261831fa4eaf873bd0b499f7bd3457870a`; PREREGISTRATION_v4 plus the kit and run-script pointer `46ae31740f890bcc9a8eaff3922faa81c3a34ec8`; logs `e14247c67f75153e3d10e8a17163064afc14dc70`; `FREEZE_v4.json` `bcbf8edce573b352daff5bc0e5ca620dcaf77fbc`; kit checks v4 and the builder note `7797ad3d98fac7c34cf6c27cf0de6771d1636ce3`.<br>- **Benchmarks:** `8238cc165d713eb35422eb29f9ccaf080f4634f3`, `c813c7cdb0075fce83907a012d3260ba955b5c4c`, `55b6f95c90d0f2e3c44e68a3953438254e95b607`, `2a5f8c68f4fcb10502a823eb03f08207bb698297`, `ff32f79089cba5049c9a903b925c9f11077de819`.<br>- **Phase 6 red team:** `8f0083fba27c53b4c8a9607060f0e744c0ed5e17` (parent `2a5f8c6`; reachable from no branch, tag or `main` reflog entry).<br>- **The fix and its logs:** `49d3f93cfd39cf72bced2f9df096b9eec1e6137b`, `3cf6e56d9e9456359be7802104a8ad13e5284c15`, `65199edb01939da4d292542e41c92bd098ae6e39` |
| Code trees | - `packages/pilot`: `f4664d1c` from `53740f2` to HEAD (`4923b630` at `fd82bfc`).<br>- `scripts`: `2aae7ec8` from `46ae317` to HEAD (`34f63fcc` before).<br>- `evidence/redteam/regressions`: `38231e7c` from `53740f2` to HEAD.<br>- `packages/contracts` (`fd1cf252`), `packages/zk-research` (`b4ca2cc6`), `packages/silicon` (`674f0cd2`) and `.claude` (`46f2e9f7`, the oracle included) are unchanged since `fd82bfc`.<br>- `7797ad3..65199ed` changes nothing outside `evidence/` and `benchmarks/` |
| Auditor | The `epistemic-auditor` agent, Phase 6 pass. This is not a human review. It built, fixed and red-teamed nothing in the commits audited |
| Scope | - Everything under `evidence/` that the audited commits add or change; `packages/*/README.md`; `packages/pilot/docs/PLAN_A_COVERAGE.md` (unchanged).<br>- `benchmarks/README.md`, `benchmarks/*/README.md`, the `cvf-gpt2` README, `PROTOCOL_BREAKS.md`, and the `cvf-gpt2` configuration (`claim.yaml`, `system.yaml`, `inputs.lock`).<br>- **Wider than the agent's "evidence, READMEs and logs" scope** (read, not edited), as in the earlier Step 5 passes:<br>  - the diffs of the two benchmark test files that lost lines (`2a5f8c6`, `49d3f93`);<br>  - `git diff --numstat` of `packages/pilot/tests` (+49/-0);<br>  - a `Grep` of the 64-hex checks in `benchmarks/**/*.py`.<br>- Regression and reproducer sources under `evidence/` were read in full |
| Method | - Commits resolved, and trees compared across commits.<br>- The 11 files of `FREEZE_v4.json` re-hashed (SHA-256) as git blobs at `e14247c`, `bcbf8ed`, `7797ad3`, `49d3f93` and HEAD, and in the working tree (`core.autocrlf` false).<br>- `git archive --format=tar 46ae317` re-hashed.<br>- Every log and JSON cited was read in full, and each figure was re-derived from it.<br>- Blob identity of the reproducers at `8f0083f` and HEAD |
| Checks run by this audit | All at `65199ed` (clean), native Windows, Python 3.12.10, no GPU, one process at a time. `TEMP` pointed at the session scratchpad, which held simulated-trial signing keys and was deleted at the end. Results `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`; trial data `[SIMULATED_ONLY]`.<br>1. `python -I -B` R04, R05, R06 (23:37:29Z-23:37:40Z): **exit 0, PASS** each. R06: "exits verify=1 reanalyze=1 pool=2 dcbus-analyze=1".<br>2. `python -I -B` RP6a (23:37:53Z): **SKIP**, exit 0 ("honest low-storage answers were not rejected on the deadline; cannot discriminate"). RP6b (23:37:55Z): **PASS**, exit 0.<br>3. In `packages/pilot`, `python -B -m pytest -q -p no:cacheprovider -rA tests/test_bundle_integrity.py` (23:42:32Z-23:42:47Z): **42 passed**.<br>4. `python -B -m pytest -q -p no:cacheprovider -rA` on `benchmarks/verifier_challenge/tests` (**34 passed**), `benchmarks/verification_arena/tests` (**29 passed**) and `benchmarks/inference_proofs/systems/cvf-gpt2/tests` (**5 passed**), 23:41:58Z-23:42:26Z.<br>5. **Auditor probe 1** (23:38:10Z-23:38:25Z): RP6a's question under the fixed protocol (P6.3, F100).<br>6. **Auditor probe 2** (23:38:43Z-23:40:30Z): RP6a's own attacker, `keep_every = n`, under the fixed protocol (F100).<br>7. **Auditor probe 3** (23:40:57Z-23:41:04Z): the amnesiac prover (F99; source in P6.3).<br>8. **Auditor probe 4** (23:43:02Z-23:43:12Z): eight F89-class values that R06 does not try, through R06's own helpers (F91).<br>**Not run:**<br>- the full pilot suite (Windows or WSL) and `run_all.py` (R01 builds with lake, R02 with cargo; R03);<br>- the verifier-challenge eval, `pruning_cost.py` and `iproofs validate`;<br>- the kit in WSL, and the oracle;<br>- anything on a GPU |
| Constraint | - No GPU exists on this host, so nothing here is `[MEASURED_HW]`.<br>- Files written: this section; new `benchmarks/BENCHMARK_READINESS.md` and `SAIF_PILOT_BRIEF.md`; one section appended to each of `SUBMISSION_DOSSIER.md` and `APPLY_FOR_COMPUTE.md`. All UTF-8, LF. The files other than this one and the readiness grades are outside the agent definition's write list ("`AUDIT_REPORT.md` and Claim Cards"); they were written at the caller's request, as in the earlier passes.<br>- Not edited: `CLAIM_CARDS/README.md`, `CANARY_MATRIX.md`, `redteam/RESIDUALS.md`, and all code.<br>- No git state was changed, and nothing was committed |

### P6.1 Headline findings

1. **F89 is CLOSED (in software, on a CPU), and `FREEZE_v4` and R06 are signed off (P6.2).**
   - R06 went FAIL -> PASS. It PASSes at `46ae317` and `49d3f93` (logs) and at `65199ed` (this audit).
   - Ten new test items pass here (42 in `test_bundle_integrity.py`).
   - Eight further F89-class values were refused by `closure verify` here, among them a trailing newline, a list and a `0x` prefix.
   - All 11 freeze hashes match at five commits and in the working tree (66 of 66).
2. **New FAIL, F99: the arena's time deadline enforces no storage at n = 1024.**
   - A prover that keeps none of its labels between commit and reveal, and rebuilds them after the reveal, was accepted in 10 of 10 sessions at n = 1024 (median 0.0186 s against a deadline of about 0.0507 s) `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`.
   - At n = 4096 it misses the deadline by about 9%. A prover keeping half the labels passes at both sizes, as the builder reports.
   - "Storing a quarter of the labels or fewer is rejected every time" is true only of the coded pruner.
3. **RP6b is fixed. RP6a's specific break is closed, but its reproducer SKIPs, and a SKIP is graded as no evidence, not as a PASS (F100).**
   - Probe 1 shows that forging the old `recompute_hashes` field changes no verdict.
   - What RP6a was meant to protect, that a low-storage prover is rejected, fails at n = 1024 (F99).
4. **The verifier-challenge figures re-derive exactly, but run 3 is an in-sample recalibration (F97, K49).**
   - The corpus is deterministic: runs 1 and 2 give identical Part B numbers.
   - The I6 threshold was changed after runs 1-2 and re-scored on the same seeds. "Fixed" is not shown; "reduced in-sample" is.
   - Two `PROTOCOL_BREAKS.md` lines overstate (K48, K49).
5. **`cvf-gpt2` is honestly labelled a draft, and its logs re-derive (F103).**
   - Its card names a GitHub repository and says "available", but no remote exists (K51).
   - Its only "no weights" check is a file-open trace of a verifier that checks nothing.
6. **The Phase 6 red team found two real breaks, but its provenance is weaker than `f76_check`'s (F102).**
   - The findings are a builder transcription.
   - There is no read log or run record.
   - The red team's commit `8f0083f` is referenced by nothing and can be pruned by `git gc` (A14).
   - Its "attacked and not broken" rows are statements, not evidence (K52).
7. **Zero GPU runs in this phase.** The only `[MEASURED_HW` text added since `fd82bfc` is a template or a "not run" note: `PREREGISTRATION_v4.md:52`, `run_h200_arena.sh` and a `workload.py` field note.

### P6.2 Sign-off on F89, FREEZE_v4 and R06

| Item | Verdict | Basis | Limits |
|---|---|---|---|
| **F89** (null or malformed `raw_npz_sha256`) | **SIGNED OFF: CLOSED** in software | F91 (fix at `53740f2`, pilot tree unchanged to HEAD); R06 FAIL at `fd82bfc` and PASS after; 42/42 tests here; probe 4 | New-trial keys are still not pinned: a recomputed hash re-signed with a foreign key passes, by design (V3.4). No GPU |
| **FREEZE_v4.json** | **SIGNED OFF: VERIFIED; A7 CLOSED for v4** | F93: 66/66 hashes; file SHA-256 `31320537e1183b7f39521fff73fa37765953c225feab1045ff3a28c8f0903410`; `frozen_at_commit` `e14247c` resolves; `git diff e14247c..65199ed` and `git diff 7797ad3..65199ed` on the 11 files are empty | K38 stands (exit 6 never seen as a process exit). The frozen code keeps the residuals of V3.4 and A12 |
| **R06** | **SIGNED OFF: VERIFIED** as a discriminating regression | F94: FAIL on the unfixed archive, PASS after, with the harness correction disclosed; PASS at `46ae317`, `49d3f93` and `65199ed` | It asserts `verify`, `reanalyze`, `pool` and `dcbus-analyze`. `criteria` and `drift` are covered by `test_a_null_signed_file_hash_is_refused_on_every_scoring_path` only |
| PREREGISTRATION_v4 | **PARTIAL** (wording only) | F92 | K47 |
| Kit checks under v4 | **PARTIAL** (honestly reported) | F94 | K38 |

The `FREEZE_v4.json` field `"freeze_basis": "... Builder freeze, pending the combined final audit after Phase 6"` is answered by this table. **The freeze stands.**

### P6.3 Figure and claim table (F91-F106)

Paths without a prefix are under `evidence/`. "SHA verified" has the meaning given in section 3.

| # | Claim | Stated at | Backing evidence (re-derived) | SHA verified | Tag after audit | Verdict and note |
|---|---|---|---|---|---|---|
| F91 | F89 fix: "a signed raw_npz_sha256 must be a real SHA-256 equal to raw.npz's; null/malformed refused"; "10 new [tests]; the two null cases fail on the unfixed tree" | commit `53740f2`; `redteam/phase4/f70_fix/README.md` (the `7797ad3` note); `track4_hw/PREREGISTRATION_v4.md:36-47` | - `r06_before_after.log`: R06 FAIL on `git archive fd82bfc` (verify=0, reanalyze=0, pool=0), PASS after; 2 of the new items fail on the unfixed tree.<br>- Here: R06 exit 0, and `test_bundle_integrity.py` 42 passed. The new items are `test_a_malformed_signed_file_hash_is_refused` with 8 parameters (None, 0, "", value3, UPPER, short, nonhex, other-file), `..._null_..._on_every_scoring_path` and `test_a_correct_re_signed_file_hash_still_verifies`; 32 + 10 = 42.<br>- **Probe 4**, through R06's helpers, with the trial's own key and no raw edit: the hash with a trailing newline, a leading newline, spaces around it, as a list, as `{"sha256": ...}`, with a `0x` prefix, with a `sha256:` prefix, and `true`: `verify` exit 1 with `raw_digest_ok` false, each time. Control (the correct hash re-signed): exit 0.<br>- The test diff is +49/-0, and `test_torch_cpu.py` is unchanged | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`; the logs `[MEASURED_CPU:Intel64 Family 6 Model 186:46ae317]`; data `[SIMULATED_ONLY]` | **VERIFIED. F89 is CLOSED.** A11 is CLOSED. Residual: the unpinned key (a foreign re-sign of a recomputed hash passes) |
| F92 | PREREGISTRATION_v4: V4.1 lists the 11 frozen files; V4.2 describes the change; "No run was made under v3, v2 or v1"; "Frozen: ... after the full pilot pytest runs ... and `run_all.py` (R01-R06) pass at the fix commit" | `track4_hw/PREREGISTRATION_v4.md:6-7, 16-47` | - V4.1 equals the `FREEZE_v4.json` file list.<br>- V4.2 matches F91.<br>- `track4_hw/runs/` holds one folder, `20261209T202503Z-DESKTOP-7KRFGJH`. The v4 kit's real-mode check wrote its run folder outside the repository.<br>- The full runs were at `46ae317`, not at the fix commit `53740f2`; the pilot tree is the same (`f4664d1c`).<br>- V4.2's "`criteria`, `drift` ... refuse" is backed by a unit test, not by R06 | y | statement | **PARTIAL** (K47). The substance is accurate. K36 (a `false` floor scores as 0.0) is carried over from v3 unchanged |
| F93 | `FREEZE_v4.json` pins 11 files at `e14247c`; "a real run refuses (exit 6) when any differs"; the freeze basis (513 + 24 skipped, WSL 537, R01-R06 6/6) | `track4_hw/FREEZE_v4.json`; `bcbf8ed` | - 66 of 66 blob and working-tree hashes match.<br>- **Windows:** run 1 FAIL, 1 failed (`test_torch_cpu` wall-clock fit r2 0.891 < 0.9), 512 passed, 24 skipped; logged and in `failed_runs.jsonl`. Isolated re-run: 8/8. Run 2: 513 passed, 24 skipped, EXIT=0, header commit `46ae317`.<br>- **WSL:** snapshot SHA-256 `7da1aeec0b739a0da3991070534d7dc6e5ab5215132a6f3c0ee4a86bcf144b9c`, equal to this audit's `git archive --format=tar 46ae317`; 537 passed. 513 + 24 = 537, which is 10 above the `092398d` counts (503 + 24; 527), matching the 10 new items.<br>- `run_all_R01-R06.log`: `git_head` `46ae317`, 6 PASS | y | Windows `[MEASURED_CPU:Intel64 Family 6 Model 186:46ae317]`; WSL `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:46ae317]` | **VERIFIED.** Re-running after one unrelated timing failure is not cherry-picking here: both runs are logged, and the failing test is untouched and does not reach `cli.py` or `evidence.py`. Note that `test_torch_cpu`'s wall-clock fit is flaky on this host. K37 still applies to R01's "fresh build" label: binary `18f43d60...047c`, last written 2026-12-05T08:11:23Z |
| F94 | R06 and the kit checks under v4: dry run "freeze: matches FREEZE_v4.json"; real run exit 3 with freeze `matches: true`; tampered `link.py` "REFUSE (exit 6)" | `redteam/regressions/README.md` (the `7797ad3` addition); `track4_hw/kit_tests_v4/README.md` and `logs/` | - R06's harness correction (its first draft judged `verify` by a message `verify` never prints) is disclosed in the log.<br>- Every kit log header gives `git bcbf8ed`, "nvidia-smi absent; /dev/nvidia* 0". `unfrozen_exit.log` lists exit 6 for `link.py` (frozen `66c54849...`, now `e39939bc...`), then "# preflight process exit 3" | y | `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:bcbf8ed]`; busy-idle `[SIMULATED_ONLY]` | R06: **VERIFIED.** Kit: **PARTIAL**, honestly reported; K38 stands |
| F95 | The builder notes at `7797ad3` | `redteam/phase4/f70_fix/README.md`; `redteam/regressions/README.md` | - Lines are added only. Counts and SHAs match F91 and F93.<br>- "no isolated red team has attacked the F89 fix" was true at `7797ad3`. The Phase 6 red team later probed F89 at `2a5f8c6` (`FINDINGS.md:57`), but that row has no log (F102) | y | as cited | **VERIFIED** |
| F96 | `run_all` R01-R06 6/6 PASS at `49d3f93` | `redteam/phase6/run_all_R01-R06_49d3f93.log` | - Header: commit `49d3f93`, "clean tree apart from new logs under evidence/". 6 PASS, EXIT=0.<br>- R01's binary is the same `18f43d60...047c` (K37) | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]`; R03 `[SIMULATED_ONLY]` | **VERIFIED** (not re-run here). `run_all` contains no arena regression (A13), so "6/6" says nothing about RP6a or RP6b |
| F97 | Verifier-challenge eval runs 1-3: Part A FP 0/16, TP 15/15, foreign no-pin 0/1; Part B FP 0/200, 3/200, 2/200 and the detection table; Part C 10/10 and the traffic counts; "`2a5f8c6` replaced the threshold ... chosen on principle. It was not tuned to these numbers" | `benchmarks/verifier_challenge/README.md:12-115`; `benchmarks/README.md:10` | **Every count re-derived** from `eval_run*.log` and the JSONs: `commit` `8238cc1` / `55b6f95` / `2a5f8c6`, `working_tree_dirty` false, 268.2 / 382.3 / 398.2 s. The Wilson upper bounds 1.9%, 4.3% and 3.6% were recomputed.<br>**In-sample.** Runs 1 and 2 are identical in Part A's I6 rows and in all of Part B, so the corpus is deterministic. Run 2 started 22:27:43Z and took 382.3 s. The threshold change `2a5f8c6` was committed at 22:34:23Z, about 18 s after run 2 ended. Run 3 re-scored the same seeds. Detection fell with the new threshold (for example `mimic_overlap@0.25` at sd 0: 49/50 -> 28/50; `constant@0.05`: 30 -> 23).<br>**Gaps:** no held-out run; one golden draw per sd (disclosed); no pytest log for `c813c7c`; the `eval_run*.log` files carry no header (the JSONs do); not re-run after `49d3f93` (disclosed) | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:<run commit>]`; data `[SIMULATED_ONLY]` except the 6 committed T4 bundles | **PARTIAL** (K49, K54). The numbers are exact. Calibration at alpha 0.01 is shown only on the corpus that motivated the change. "Not tuned to these numbers" cannot be checked |
| F98 | `PROTOCOL_BREAKS.md`: the breaks table and "Measured detection (run 3)" | `benchmarks/verifier_challenge/PROTOCOL_BREAKS.md:17-59` | - Rows R01-R06, the F89 values, K36, foreign re-sign, `mimic_overlap`, slope poisoning and 90/10 agree with the evidence.<br>- 15/15, 0/16, 0/1, the sd 0.02 cells, the false positives and the traffic counts match run 3.<br>- Line 49: at sd 0.05 the 8.6% and 9.7% shares are caught 35/50 and 34/50; 50/50 holds only at 16.2% and 18.2%.<br>- Lines 51-52: "fixed" | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`; data `[SIMULATED_ONLY]` | **PARTIAL** (K48, K49) |
| F99 (new) | "**Half the labels is enough to pass** ... Storing a quarter of the labels or fewer is rejected every time, on this CPU, in Python"; "A wall-clock deadline separates a pruner ... only when the pruner's recomputation is large next to the allowance" | `benchmarks/verification_arena/README.md:39-42` (the evidence README); `benchmarks/verification_arena/README.md:55-58`; `redteam/phase6/FINDINGS.md:50-51` | **Run 2 re-derived** (`pruning_cost.run2_49d3f93.json`, commit `49d3f93`, 158.3 s). Every cell of the README table matches. The deadline was 0.05066-0.05118 s; honest answers took at most 0.0011 s; `keep_every` 2 was rejected 0/20 at both n; 4, 8 and 16 were rejected 20/20.<br>**But the pruner is naive.** It recomputes each challenge with a fresh memo (3,720 to 93,665 recomputations per session). The run-1 README said these were "upper bounds on this strategy's cost, not lower bounds on what an adversary must pay"; that caveat was deleted at `3cf6e56` (F105).<br>**Probe 3, the amnesiac prover (public interface only).** It commits with `HonestProver(start, seed32=S)`, keeps only the 32-byte seed `S` (the prover object is dropped and garbage-collected), and after `v.reveal()` builds `HonestProver(start, seed32=S)` again and answers with it.<br>Results, 10 sessions each, 32 challenges, default verifier, fresh nonce:<br>- n = 1024: **accepted 10/10**; verifier-clock elapsed median 0.0186 s, max 0.0278 s; deadline 0.0507-0.0513 s;<br>- n = 4096: rejected 10/10; median 0.0552 s, max 0.0678 s; deadline 0.0507-0.0512 s;<br>- n = 16384: rejected 10/10; median 0.2263 s | y (`49d3f93`; probe at `65199ed`; `benchmarks/` unchanged in between) | `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]` (probe); `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]` (run 2) | **FAIL (new)** against the quoted sentence and the README's implied guarantee.<br>- At n = 1024 a prover that keeps **no** labels passes every session.<br>- At n = 4096 the zero-storage prover misses by about 9%, in Python, against the verifier's own Python speed. The deadline assumes no prover evaluates labels faster than the verifier, which is not stated.<br>- This is a defect of this repository's CPU reference, not of the arena.<br>- Fix (blue side): derive the allowance and the label budget from n and from a lower bound on the fastest prover's label time; add amnesiac and half-storage attackers to the tests at the n proposed; or state the n below which the deadline enforces nothing |
| F100 | RP6a fixed: "The verifier now times the answer on its own clock ... No field of the answers is read for the deadline"; "RP6a SKIPs and does not PASS ... asserted instead by two new tests" | `redteam/phase6/FINDINGS.md:19, 24-51`; `redteam/phase6/reproducers_after_fix_49d3f93.log` | - RP6a FAIL at `8f0083f` (log: `forged_accept=True`); SKIP at `49d3f93` (log) and here.<br>- The two new tests pass here, in the 29.<br>- **Probe 1** (fresh nonce, answers after the reveal, `recompute_hashes` forced to 0 on every item; n = 1024, 10 sessions per row): `keep_every` 1, 2, 4 and 8 were accepted 10/10, 10/10, 0/10 and 0/10, both with and without the forged field.<br>- **Probe 2** (RP6a's own attacker, `keep_every = n`, 1 label stored): n = 1024, 31,360-43,607 recomputations, accepted 0/10 (forged 0/10), median 1.0579 s; n = 4096, 133,544-199,942 recomputations, 0/10 (0/10), median 4.1362 s | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]` | **PARTIAL.**<br>- The specific break (a prover-reported field decides the deadline) is **CLOSED**, shown by the blue tests and probe 1.<br>- **The reproducer's SKIP is graded as no evidence**, never as a PASS. RP6a fixes its nonce through the private `_nonce` hook and replays precomputed answers, so after the fix it cannot discriminate.<br>- What RP6a's docstring asserts ("a prover storing << n labels must be REJECTED") fails at n = 1024 (F99).<br>- No red team re-attacked `49d3f93`.<br>- Action: retire RP6a with its record kept, or rewrite it to discriminate (fresh nonce; pruner and amnesiac attackers at the deployed n); register it in `run_all.py` (A13) |
| F101 | RP6b fixed: "Every 64-hex check in `benchmarks/` uses `fullmatch`" | `redteam/phase6/FINDINGS.md:20, 30-32` | - RP6b FAIL at `8f0083f` (log: `full_protocol_accept=True`); PASS at `49d3f93` (log) and here.<br>- New test parameters cover `state_sha256` and `root` with a trailing `\n`, and the triage test `test_a_trailing_newline_does_not_make_a_64_hex_evidence_pin` passes here.<br>- `Grep`: every in-code check uses `fullmatch` (`protocol.py:179`, `auditor_triage.py:90`, `edge_envelope.py:156, 187`, `inspector.py:368`).<br>- **Low note (N1; `Grep` only, not executed):** `edge_envelope.py:65, 70` exports `^[0-9a-f]{64}$` as the JSON-Schema `pattern` of `cvf-edge-envelope/1`. A third party validating with a Python JSON-Schema library (which searches with `re`, where `$` matches before a final newline) would accept `<64 hex>\n`. The inspector itself refuses it | y | `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]` | **VERIFIED.** N1: add `minLength`/`maxLength` 64 to the exported schema (A18) |
| F102 | Phase 6 red team: "isolated worktree, effort max ... public interfaces only"; "The builder did not change either reproducer"; the "Attacked and not broken" table | `redteam/phase6/FINDINGS.md:3-13, 53-66` | - The reproducers' blobs are identical at `8f0083f` and HEAD (`28f871ea...`, `4f398ee6...`), and `8f0083f`'s parent is `2a5f8c6`.<br>- `8f0083f` is on no branch and in no `main` reflog entry. The worktree is gone (`git worktree list`).<br>- There is no red-team read log, `runs.jsonl` or scratch record. The findings text is the builder's transcription of a report that was not kept verbatim.<br>- The "before" log (23:28:56Z, "in the red-team worktree") was written after the fix commit (23:28:01Z). It is a re-run of the red team's reproducers, not the red team's own log.<br>- No row of "Attacked and not broken" has a log. That includes the `cvf-gpt2` `strace` row, which is a CLAUDE.md rule 5 claim | y (`8f0083f`) | the breaks `[MEASURED_CPU:Intel64 Family 6 Model 186:8f0083f]`; the other rows: statement only | **PARTIAL** (K52, A8, A14). The two breaks are real and reproduced. The provenance is weaker than `f76_check`'s (F84), and isolation is by instruction only |
| F103 | `cvf-gpt2`: "`iproofs validate` ... gives exactly one failure, `'image' is a required property`"; "with a placeholder image block ... 0 failures"; 5 tests pass; "One of them traces every file `verify` opens ... and finds no weight file"; the card's `upstream.repo`, `availability: "available"` and `url` | `benchmarks/inference_proofs/README.md:32-44`; `evidence/benchmarks/inference_proofs/README.md`; `cvf-gpt2/claim.yaml:7, 29, 40`; `system.yaml:9` | - The six logs re-read: EXIT=1 `'image'` (run 1 and run 2); 11 x INV-CLAIM-3 then 0 failures (placeholder); 5 passed x 3. Here: 5 passed, with the test names.<br>- The run-2 logs ran on "8238cc1 plus the uncommitted pin", with no hash of the tree. `cvf-gpt2` is unchanged from `c813c7c` to HEAD.<br>- Validation stops at loading the config, so "the only failure" is shown by the placeholder run, not by one run.<br>- `git remote -v` is empty. | y (`8238cc1`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]`; `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]` (tests here) | **PARTIAL** (K51).<br>- The draft is honestly described.<br>- `availability: "available"` and the GitHub URL are unbacked.<br>- Rule 5 is not met for a real verifier: there is no GPU-visibility check, and the verifier checks nothing.<br>- Open question: Merkle last-node duplication (`BENCHMARK_READINESS.md` section 1) |
| F104 | The builder's "not done" list: Lean BF16 RMSNorm and softmax not attempted; no GPT-2 proving, harness run or controls; nothing in `benchmarks/` on a GPU; `run_h200_arena.sh` never ran; I6 misses `mimic_overlap` at 2% spread or more; a half-label prover passes the deadline on CPU | the builder's known-gaps list given to this audit; `benchmarks/*/README.md`; the evidence READMEs | - `packages/zk-research` (`b4ca2cc6`) is unchanged.<br>- No `iproofs run` or controls log exists.<br>- No `h200_*` folder exists under `evidence/benchmarks/verification_arena/`.<br>- No `[MEASURED_HW` reading was added.<br>- `mimic_overlap`: 2/50, 4/50, 3/50 (sd 0.02) and 0/50, 1/50, 0/50 (sd 0.05).<br>- `keep_every` 2: 0/20 rejected at both n | y | as in F97 and F99 | **VERIFIED.** Each statement holds. F99 adds the amnesiac prover to the last one |
| F105 | "Every run is kept" | `evidence/benchmarks/verification_arena/README.md:3` | - At `3cf6e56` this evidence README was rewritten in place (40 lines added, 30 deleted). The run-1 table and the caveats "The costs are as coded ... upper bounds on this strategy's cost, not lower bounds on what an adversary must pay" and "The count is self-reported" were removed.<br>- `pruning_cost.json` is kept and labelled void, and the old text is at `55b6f95` | y | statement | **PARTIAL.** No data was lost, but the evidence text was not append-only, and the deleted caveat still applies to run 2 (K50) |
| F106 | The benchmark test changes are not weakenings | diffs `2a5f8c6` (`test_verifier_challenge.py` +16/-3) and `49d3f93` (`test_arena_cpu.py` +47/-10) | - `2a5f8c6`: the old threshold test was replaced for the new golden schema. The new one asserts a superset: growth with spread, growth with fewer devices, the t-table values, and refusal of the old schema.<br>- `49d3f93`: `test_space_pruning_pays_recomputation_beyond_the_deadline` (n = 256, keep 1 in 16, asserted on the self-reported count) was replaced by a wall-clock test at n = 4096. The honest test no longer asserts `recompute_hashes == 0` (the field is gone) | y | statement | **PARTIAL.**<br>- Neither change weakens a property that held: the old arena assertion tested the mechanism RP6a voided.<br>- But the arena test moved to n = 4096 with the naive pruner, so no test covers n <= 1024 or an amnesiac prover (F99). The reason for the size change is not stated in the test or the commit |

### P6.4 Count by verdict (F91-F106, 16 findings)

| Verdict | Count | Findings |
|---|---|---|
| VERIFIED | 7 | F91, F93, F94 (R06; its kit part is PARTIAL, as F87 was), F95, F96, F101, F104 |
| PARTIAL | 8 | F92, F97, F98, F100, F102, F103, F105, F106 |
| UNBACKED | 0 | - (the unbacked sub-claims are listed in F102 and F103) |
| FAIL | 1 | F99 |

F89 leaves FAIL: its defect is fixed and re-checked by execution here (F91). P5.22 stays as the record at `245ffbc`.

### P6.5 Corrections (K47-K54)

These follow section 6's rule: each corrected line stays where it is, and this table gives the reading to use.

| # | File:line (as of `65199ed`) | Original | Correction |
|---|---|---|---|
| K47 | `track4_hw/PREREGISTRATION_v4.md:6` (frozen) | "after the full pilot pytest runs ... and `run_all.py` (R01-R06) pass at the fix commit" | They passed at `46ae317` (the fix `53740f2` plus PREREGISTRATION_v4 and the kit pointer; the same pilot tree). The files are frozen at `e14247c` |
| K48 | `benchmarks/verifier_challenge/PROTOCOL_BREAKS.md:49` | "with a 5% spread, only hidden shares of 8.6% or more are caught reliably" | At sd 0.05: idle_gated at 8.6% is caught 35/50, and naive_constant at 9.7% 34/50. 50/50 holds only at 16.2% and 18.2%. `mimic_overlap` is caught 0/50 to 1/50 up to 7.6%, and was not tested above that `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]` (`[SIMULATED_ONLY]` data) |
| K49 | `PROTOCOL_BREAKS.md:51-52`; `evidence/benchmarks/verifier_challenge/README.md:27-28` | "a miscalibrated threshold (9/200 at sd 0.02), which was fixed in `2a5f8c6`"; "chosen on principle. It was not tuned to these numbers" | Reduced in-sample, on the same deterministic corpus: 9/200 -> 3/200 at sd 0.02, and 6/200 -> 2/200 at sd 0.05, at a nominal alpha of 0.01, with one golden draw per sd. Calibration on held-out seeds is not shown, and the "not tuned" statement cannot be checked (F97) |
| K50 | `evidence/benchmarks/verification_arena/README.md:41-42`; `benchmarks/verification_arena/README.md:55-57` | "Storing a quarter of the labels or fewer is rejected every time, on this CPU, in Python" | True of the coded `SpacePruner` (fresh memo per challenge). A prover that keeps no labels and rebuilds them after the reveal is accepted 10/10 at n = 1024 `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]` (F99). Restore the deleted run-1 caveat: these are upper bounds on this strategy's cost, not lower bounds on an adversary's |
| K51 | `benchmarks/inference_proofs/systems/cvf-gpt2/claim.yaml:7, 29`; `system.yaml:9` | `upstream: {repo: "AnonRish/compute-verification-frontier", ...}`; `availability: "available"`; `url: "https://github.com/AnonRish/compute-verification-frontier"` | No git remote is configured, and no public repository at `8238cc1` is evidenced. Read "not available" until it is published at that commit. The other cards use `local/compute-verification-frontier` for this reason (`CLAIM_CARDS/README.md:22`) |
| K52 | `redteam/phase6/FINDINGS.md:53-66` ("Attacked and not broken") | Rows such as "**zero** weight or `/models` files opened"; "**always `no_verdict`**"; "**all refused**" | Statements of the red team, transcribed by the builder, with no log. They back no petal and no rule-5 claim. The F89 row is independently confirmed here (probe 4 and R06) |
| K53 | `redteam/phase6/FINDINGS.md:19`; the `3cf6e56` commit message; `run_all_R01-R06_49d3f93.log` | RP6a "After the fix: SKIP"; "R01-R06 6/6 PASS" | A SKIP is no evidence. RP6a's break is closed by the blue tests and probe 1, not by its reproducer (F100). `run_all` does not include RP6a or RP6b, so 6/6 is about the closure pilot and the zk regressions only (A13) |
| K54 | `benchmarks/README.md:10` | "**Working**, with TPR/FPR measured on a labelled corpus" | Measured on a synthetic labelled corpus (`[SIMULATED_ONLY]`, plus 6 committed T4 bundles in Part A), on a CPU, with I6's false-positive rate shown in-sample only (K49). The challenge's rules were not read |

### P6.6 Gaps after Phase 6

| ID | Status | Note |
|---|---|---|
| A2 oracle coverage | OPEN | `.claude/` is unchanged. Nothing gates on `run_all.py` or on the benchmark tests |
| A7 the kit's freeze | **CLOSED for v4** | F93 |
| A8 red-team isolation | OPEN, and weaker in Phase 6 | No read log at all (F102) |
| A11 a null `raw_npz_sha256` | **CLOSED** | R06 and 10 test items (F91) |
| A12 re-reads after the check | OPEN (low; code reading only) | Unchanged: the frozen `cli.py` changed only in `_bundle`'s hash condition |
| **A13 (new)** | OPEN | RP6a and RP6b are not in `run_all.py`, and RP6a cannot discriminate (F100) |
| **A14 (new)** | OPEN | `8f0083f` is reachable from no ref and can be pruned by `git gc`. Keep it with a tag or a branch |
| **A15 (new)** | OPEN | Verifier challenge: a held-out eval (fresh seeds, several golden draws per sd) at the current commit (F97) |
| **A16 (new)** | OPEN (FAIL) | Arena deadline: derive it from n and from the fastest prover's label time; test amnesiac and half-storage provers (F99) |
| **A17 (new)** | OPEN | `cvf-gpt2` card: repository, availability and `reviewed_by` (K51) |
| **A18 (new)** | OPEN (low) | The envelope's exported JSON-Schema 64-hex pattern (N1, F101) |

### P6.7 Residual register changes (no row upgraded beyond its evidence)

| ID | Status | Note |
|---|---|---|
| F89: null `raw_npz_sha256` accepted | **CLOSED** | F91 |
| R06 | PASS at `46ae317`, `49d3f93` (logs) and `65199ed` (this audit) | FAIL on the `fd82bfc` archive stays on record |
| RP6a (arena: self-reported recomputation) | Break **CLOSED**; reproducer SKIP (no evidence) | FAIL at `8f0083f` stays on record (F100) |
| RP6b (arena: 64-hex check accepts a trailing newline) | **CLOSED** | FAIL at `8f0083f` stays on record (F101) |
| Arena: amnesiac prover at n = 1024 (F99) | **OPEN (FAIL)** | `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]` |
| Arena: half-storage prover (`keep_every` 2) | OPEN | 0/20 rejected at n = 1024 and at n = 4096 `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]` |
| I6 vs `mimic_overlap` at 2% spread or more | OPEN | At most 4/50 detected `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]` (`[SIMULATED_ONLY]` data) |
| Foreign re-sign without a pinned key (inspector and `closure verify`) | OPEN (by design; V3.4) | 0/1 caught without `--pin-key` |
| rl_masked | OPEN | 0/80 flagged (`[SIMULATED_ONLY]`) |
| New-trial signing keys; unsigned non-legacy folders warned; `physics` warns; A12; TA-BUSY; TC-POISON-SLOPE; TC-POISON-ENERGY; locked-clock `mimic_overlap` | Unchanged (P5.25) | No GPU |

### P6.8 Claim Card petals and Canary / Plan A mapping

**Existing cards (a)-(h).** No rating changes. For card (g), F89 is now closed. The P5.26 replacement JSON is still not written into the card. When `card_version` 2 is written:
- drop its first `residual` entry (the null `raw_npz_sha256`);
- cite `track4_hw/PREREGISTRATION_v4.md` as `assumptions`;
- set `upstream.commit` to the commit that adds this section.

Integrity stays Partly met: slope poisoning, the conformal flag's blindness and the unpinned key are unchanged.

**The three benchmarks** are graded in `benchmarks/BENCHMARK_READINESS.md`:

| Benchmark | Readiness | Integrity | Confidentiality | Fidelity | Formally verified | Trust assumptions |
|---|---|---|---|---|---|---|
| Inference Proofs (`cvf-gpt2`) | not submittable | Not met | Not met | Not met | Not met | Partly met |
| Verifier Challenge | draft only | Partly met | Not met | Partly met | Not met | Partly met |
| VerificationArena (blue) | draft only | Not met | Not met | Not met | Not met | Partly met |

**Canary and Plan A** (auditor's mapping; the catalogue is still not vendored, K33; `PLAN_A_COVERAGE.md` is unchanged):

| Item | Canary | Workspace status | Plan A rows |
|---|---|---|---|
| F89 fix, FREEZE_v4, R06 (F91-F96) | P019 (C03) | **Blocked** on hardware (unchanged) | GI-WS-13, GI-OP.5 (implemented); VP-IO.6c, GI-WS-17 (hardware-gated) |
| `cvf-gpt2` (F103) | Area C11, Area level only | Started (Area level; unchanged; no proof added) | VP-IO.8b, GI-OP.3 (partial; not advanced) |
| Verifier challenge (F97, F98) | P019 (C03); no P018 contribution | Blocked (unchanged) | GI-WS-13, GI-OP.5, VP-2.10 (implemented); VP-IO.6c, GI-WS-17 (hardware-gated); GI-T3 (partial) |
| Arena blue and red (F99-F101) | none of the supplied IDs | unmapped | VP-IO.8a, GI-WS-15 (hardware-gated); VP-3.10, VP-3.8, GI-T3 (partial); GI-WS-10 (implemented) |

None is Done. Nothing moves to Failed: F99 is a defect of this repository's own CPU reference, not a hardware test of a Canary problem.

### P6.9 Actions, in order

1. **Builder:**
   - keep `8f0083f` with a ref (A14);
   - correct, append-only, the lines in K47-K54, and restore the arena caveat (K50);
   - set the `cvf-gpt2` card's repository and availability honestly (K51).
2. **Arena (F99, A16):** derive the deadline from n and from a prover-speed bound, and test amnesiac and half-storage provers at the n proposed. Rewrite or retire RP6a, and register the arena reproducers in `run_all.py` (A13).
3. **Verifier challenge (A15):** run a held-out eval at the current commit before quoting I6's false-positive rate; then fix N1 (A18).
4. **Red team:** an OS-isolated re-attack of `49d3f93` and of the F89 fix, with its own logs kept verbatim (A8). Include the `cvf-gpt2` Merkle question.
5. **Not blocking:** A2 and A12, as before.

### P6.10 What this audit could not verify

- **Full suites:** the pilot suite (Windows and WSL) and `run_all.py` were not re-run here. Their counts are read from logs whose pins were re-derived (F93, F96). R01-R03 were not re-run.
- **The verifier-challenge eval, `pruning_cost.py` and `iproofs validate`** were not re-run. Their outputs were re-derived from the committed files only.
- **The red team's own report and process:** only the builder's transcription exists. No read log or run record could be checked.
- **The run-2 `cvf-gpt2` logs:** their tree was uncommitted and unhashed.
- **The kit:** not re-run in WSL; exit 6 as a process exit is unobserved (K38).
- **Hardware:** nothing ran on a GPU. Whether any arena deadline separates provers on an H200, whether I6 works on real chips, and whether TA-BUSY holds are all unmeasured.
- **The Canary catalogue** is still not vendored (K33).

## Stage A polish sign-off (2026-12-10)

Appended by the `epistemic-auditor` agent: a quick spot-check of the three Stage A polish updates, `77fbc4c..8643a1f`. Everything above stays as written (append-only). Where a line below disagrees with an earlier one, SA.3 gives the reading to use. No code under `benchmarks/` was read, and nothing was re-run.

| Field | Value |
|---|---|
| Range | 7 commits, each an ancestor of `8643a1f` (UTC, 2026-12-11): `72cc12b` 02:00:11 (overlay graph, n = 2^16, rebuilders, R07, `run_all`); `fa6a1d6` 02:01:24 (I6 preregistration and `heldout_i6.py`); `79cda04` 02:12:06 (SpacePruner fix; it also adds `trace_import.py`, which its message does not name); `3262f58` 02:15:37 (adapter fixes and test; H100 runs 1-2); `79a4184` 02:15:53 (held-out I6 results); `b4c762c` 02:17:50 (verifier-challenge README; H100 run 3); `8643a1f` 02:23:56 (arena run 5). `packages/`, `CLAIM_CARDS/`, `CANARY_MATRIX.md`, `track4_hw/` and `PLAN_A_COVERAGE.md` are unchanged in the range |
| Working tree | `main` at `8643a1f`; one untracked file, `redteam/regressions/run_all.8643a1f.log` |
| Read | The two evidence READMEs and every JSON and log they cite in the range; `R07_f99_zero_storage_deadline.py`, `R07_before_after.log`, `run_all.8643a1f.log`; the `72cc12b` diff of `run_all.py` and `redteam/regressions/README.md`; git metadata. Outside `evidence/`, read only: `nvsmi.csv` and `workload_labels.jsonl` of the git-ignored dataset `external_bench/verifier-challenge-traces` |
| Checks run | Native Windows, Python 3.12.10, no GPU. Ancestry, per-file `git log` and `git diff --stat`. Recomputed: the Binomial(1000, 0.01) tail, the Wilson intervals, the run-5 and whitelist ratios. An auditor-written 20-line CSV reader (`python -I`, session scratchpad) counted samples and intervals in two `nvsmi.csv` files. **Not run:** any test, `pruning_cost.py`, `heldout_i6.py`, `trace_import.py`, `run_all.py`, or any code from `external_bench/` |
| Files written | This section, and appended "Stage A update" sentences in `benchmarks/BENCHMARK_READINESS.md` (written at the caller's request, as in Phase 6; nothing deleted, no grade changed). UTF-8, LF. Nothing committed; no git state changed |

### SA.1 Verdicts

| Update | Verdict | Findings | Notes |
|---|---|---|---|
| 1. F99 / arena overlay (run 5, R07, `run_all`) | **SIGNED WITH NOTES** | F107 (VERIFIED), F108 (PARTIAL); K60; A13 closed; A16 narrowed; A19 | Figures exact, wording narrow. R07's PASS leg in `R07_before_after.log` ran on an uncommitted tree, and the pinned PASS is in an untracked log with no header. R07 is builder-written: no red-team check |
| 2. Held-out I6 | **SIGNED WITH NOTES** | F109 (VERIFIED); K56; A15 closed | The preregistration precedes the run, and seeds, design and rule match. One sentence overstates agreement with run 3 |
| 3. Real H100 trace adapter | **SIGNED WITH NOTES** | F110 (VERIFIED); K55, K57, K58, K59; A20, A21 | Figures exact; 912/929 and 1.508 s re-derived from the raw CSV. Run 1 is described as if clean; the tamper counts include 2 envelopes that fail untampered; the `[MEASURED_HW` tag has no pin; one unmeasured attribution; no pytest log for the new test |

The wording checks asked for hold:
- F99 is "closed only for these two rebuilders, on this CPU, at n = 2^16" (`evidence/benchmarks/verification_arena/README.md:92`).
- The held-out run is tagged `[MEASURED_CPU:...:79cda04]` over `[SIMULATED_ONLY]` (`evidence/benchmarks/verifier_challenge/README.md:41`).
- The H100 section detects 0 of the 6 label lies and calls its 2 honest FAILs false positives (`:92-93`). The 6 lies (3 per host: op type, model, training phase) were confirmed in both hosts' `workload_labels.jsonl`.
- Superseded runs are kept and labelled: arena runs 3 (`CONTAMINATED_concurrent_load`) and 4 (`PRUNER_DICT_COPY_ARTIFACT`); H100 runs 1 (`HARNESS_BUG`) and 2 (`DIRTY_superseded`).

### SA.2 Figure and claim table (F107-F110)

| # | Claim | Stated at | Backing evidence (re-derived) | SHA verified | Tag after audit | Verdict and note |
|---|---|---|---|---|---|---|
| F107 | Run 5: the table; label time 4.8 us and raw SHA-256 0.67 us; "about 12x"; "n = 2^14 is not enough"; "F99 is closed only for these two rebuilders, on this CPU, at n = 2^16"; "Half storage still passes" | `evidence/benchmarks/verification_arena/README.md:15, 66-96` | `pruning_cost.run5_79a4184.json` (commit `79a4184`, 336.0 s, 10 sessions per row): every cell matches. 49,151 = 16,384 + 32,767 and 196,607 = 65,536 + 131,071. n = 16384: rebuilders rejected 10/10 (`keep_every` 0, median 0.122 s) and 0/10 (`keep_every` -1, median 0.0429 s, 0.85 of the deadline). n = 65536: 10/10 and 10/10 (medians 1.826 s and 0.597 s; 0.597 / 0.0503 = 11.9). Keep 1 in 2: 0/10 rejected at both n.<br>Notes: (a) the JSON names the rebuilders only by `keep_every` 0 and -1; the README's Rebuilder / FastRebuilder reading agrees with their speeds and with R07's plain / fast, but no file states it. (b) Schema `cvf-arena-pruning/2` records no tree state and no start time, so "run alone" cannot be checked from the artifact. The commit times allow it: the 483 s from `79a4184` to `8643a1f` hold run 5 (336 s), H100 run 3 (43.1 s, before `b4c762c`) and the arena pytest at `b4c762c` (34.9 s) only one after another, and no second run 5 fits. (c) Run 3 (`72cc12b`) also predates the pruner fix, so its m = 2 rows carry the dict-copy artifact as well as the load (it is already "not evidence"). (d) "Matches `Graph::DrsBrg`", and whether the crate's 1.81x carries over to this Python graph, were not checked (code) | y (`79a4184`; arena code last changed at `79cda04`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]` | **VERIFIED.** F99 is **CLOSED (narrow)**: for these two Python rebuilders, on this CPU, at n = 2^16. Still open (A16): half storage is accepted 10/10 at both n; a prover under about 0.25 us per label hash (0.05 s / 196,607; arithmetic, not measured) is not bounded; the deadline is not derived from a prover-speed bound |
| F108 | R07 "FAIL at `77fbc4c`, PASS now"; `run_all` now runs R07 and RP6b, 8/8 PASS | `evidence/benchmarks/verification_arena/README.md:93`; `redteam/regressions/README.md` (added at `72cc12b`); `redteam/regressions/run_all.8643a1f.log` | `R07_before_after.log`: FAIL on `77fbc4c`'s `protocol.py` (default n = 2^10; plain rejected 0/10; exit 1). PASS (n = 2^16; honest 3/3; plain 10/10, fast 10/10; exit 0) on "77fbc4c ... plus the uncommitted overlay / n = 2^16 change", which is not pinned.<br>`run_all.8643a1f.log`: 8 PASS, 0 FAIL, 0 SKIP, R07 and RP6b among them. Its only commit is inside R01's detail ("checkout HEAD 8643a1f"). Unlike `phase6/run_all_R01-R06_49d3f93.log` it has no header (commit, tree state, UTC, command), and it is untracked.<br>R07 source: public interface, default `Verifier()`, fresh nonce per session. But its "fast" attacker is the blue module's own `FastRebuilder` and is dropped silently if the class is absent, and `run_all.py` drops RP6b silently if its file is missing (`if p.is_file()`) | partly: FAIL leg `77fbc4c`; PASS leg only in an untracked log | `[MEASURED_CPU:Intel64 Family 6 Model 186:8643a1f]` (untracked log); R07's printed tag has no commit | **PARTIAL.** The before/after discriminates, and RP6b's registration closes A13. Cap C-RT0: a builder-written regression; no red team has attacked `72cc12b`. Commit the log with a header (A19) |
| F109 | Held-out I6: "committed at `fa6a1d6` before the run"; 15 `os.urandom` seeds, none used in runs 1-3; 5 golden draws per sd, 200 honest and 20 per attack cell per draw; alpha 0.01; FAIL at 16 or more of 1000 (P = 0.048); PRIMARY PASS; 0, 9 and 10 per 1000 with Wilson intervals; per-draw counts; the detection table; "This confirms run 3 on fresh seeds" | `evidence/benchmarks/verifier_challenge/README.md:29-62` | Order: `fa6a1d6` (02:01:24Z; the file's `written_utc` is the same second) is an ancestor of `79cda04`; the run started at 02:12:17Z on `79cda04` with `working_tree_dirty` false; results committed at `79a4184`. Only one 199.3 s run fits between `79cda04` and `79a4184`.<br>The prereg file has a single commit, and the `prereg` block inside the results is identical (seeds, design, rule, `critical_count` 16; calibration seeds 7, 27, 57 excluded). `heldout_i6.py` has a single commit (`fa6a1d6`), and `fa6a1d6..79cda04` changes only `protocol.py` and `trace_import.py`.<br>For Bin(1000, 0.01), P(X >= 16) = 0.0479 and P(X >= 15) = 0.0824. Wilson 95%: 0-0.38%, 0.47-1.70%, 0.54-1.83%. Every per-draw count, golden sd and detection count matches the JSON and the log | y (`fa6a1d6`, `79cda04`, `79a4184`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:79cda04]` over `[SIMULATED_ONLY]` data | **VERIFIED.** A15 is CLOSED, in simulation only. Notes: (a) K56. (b) The preregistration is self-attested by local git times (no remote, no external timestamp). Seed trials before `fa6a1d6` cannot be excluded, though the seeds come from `os.urandom` and the result is fixed by them and by the code at that commit. (c) The rule catches only gross miscalibration (a pooled 1.6% or more). Conditional on one golden draw the rate reached 9/200 = 4.5% at sd 0.02 (disclosed at `:51`). (d) "The I6 code is unchanged since `2a5f8c6`": `inspector.py` changed at `49d3f93` (the `fullmatch` change, `:19`); not checked by diff. (e) H100 runs 1-2 ran on a dirty tree at `79cda04` while this run was in progress (`79cda04` was HEAD only from 02:12:06Z to 02:15:37Z). `3262f58` changes only the adapter, its test and two JSONs |
| F110 | H100: source, pin and read-only use; 28 envelopes; 26/28 PASS_WITH_LIMITS and 2/28 FAIL as false positives; I6 UNDECIDABLE on 28; the tamper rows; whitelist 17011 vs 16707 (+1.8%) and 17165 vs 16706 (+2.7%); "912 samples where the window implies 929 (98.2%)"; "one interval of 1.508 s"; "0 of the 6 label lies"; runs 1-2 | `evidence/benchmarks/verifier_challenge/README.md:64-96` | `h100_traces_score.run3.json`: commit `79a4184`, `working_tree_dirty` false, `dataset_commit` `0f53155`, 43.1 s. 26 PASS_WITH_LIMITS and 2 FAIL (host 1 `adv_train_as_infer`, GPU 0 and GPU 1, both on E2). I6 UNDECIDABLE on all 28. Tamper: 28, 28, 28, 28, 2 and 2 of 28. Whitelist: +1.82% and +2.75% (the second with the "> 2%" problem), verified share 0 on both.<br>From the dataset's own text files: host 1's phase window is 929.30 s, with 912 samples per GPU and a largest interval of 1.508 s (the only one over 1.5 s). Host 2's same phase has 920 samples in 921.50 s, largest interval 1.225 s. No check reads labels | y (`79a4184`; dataset `0f53155`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]` (the dataset authors' capture) | **VERIFIED**, with K55, K57, K58 and K59. Also: E2's false-FAIL rate on this real capture is 2/28 (Wilson 95% 2.0-22.6%) (A20). No pytest log covers `benchmarks/verifier_challenge/tests` after `49d3f93`, so the `3262f58` test's pass is not logged (A21). The dataset card's power-classifier statement (`:93`) was not checked |

### SA.3 Corrections (K55-K60)

Each corrected line stays where it is. This table gives the reading to use.

| # | File:line (as of `8643a1f`) | Original | Correction |
|---|---|---|---|
| K55 | `evidence/benchmarks/verifier_challenge/README.md:96` | "run 1 at `79cda04` scored ... (a harness bug, 2/28). Run 2 was dirty, counted samples as 1 s each and declared the idle phase as a job" | Runs 1 and 2 were both dirty (`working_tree_dirty: true` in both JSONs), and their whitelist figures are identical (16,647.0 / 17,611.3 and 16,680.0 / 17,764.8 GPU-s). Both had the sample-count meter and the idle-phase job; run 1 also had the stale-hash bug |
| K56 | `evidence/benchmarks/verifier_challenge/README.md:61` | "This confirms run 3 on fresh seeds." | It confirms run 3's two conclusions. Single cells differ both ways on fresh golden draws: lower for idle_gated@0.05 at sd 0.05 (34/100 against 35/50), idle_gated@0.02 at sd 0.02 (59/100 against 39/50) and work_prop@0.05 at sd 0.02 (29/100 against 26/50); higher for naive_constant@0.05 at sd 0.05 (43/100 against 34/50) `[MEASURED_CPU:Intel64 Family 6 Model 186:79cda04]`, `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`, `[SIMULATED_ONLY]` data |
| K57 | `evidence/benchmarks/verifier_challenge/README.md:70`; the `tag` of `h100_traces_score.run3.json` | `[MEASURED_HW:NVIDIA H100 80GB HBM3]` | `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. Rule 1 asks for a pin, and the capture is the dataset authors', not this repository's |
| K58 | `evidence/benchmarks/verifier_challenge/README.md:82-85` | "28/28 FAIL (caught)" | 26/26 of the envelopes that pass untampered, plus the 2 that already FAIL untampered |
| K59 | `evidence/benchmarks/verifier_challenge/README.md:95` | "The declared-vs-metered gap mostly reflects the meter ... not over-declaration" | A hypothesis. The share of the gap due to model load and start-up was not measured, and the data hold no independent meter |
| K60 | `evidence/benchmarks/verification_arena/README.md:93` | "FAIL at `77fbc4c`, PASS now (`R07_before_after.log`)" | That log's PASS ran on `77fbc4c` plus uncommitted changes. The pinned PASS is `redteam/regressions/run_all.8643a1f.log` (HEAD `8643a1f`), untracked at this audit |

### SA.4 Gaps and residuals

| ID | Status | Note |
|---|---|---|
| A13 | **CLOSED** | RP6b and R07 run in `run_all.py` (PASS in `run_all.8643a1f.log`). RP6a is retired from `run_all` with its record kept, and R07 asserts its property (builder-written; F108) |
| A15 | **CLOSED** | F109, in simulation only |
| A16 | OPEN (narrowed) | F107 |
| **A19 (new)** | OPEN | Commit `run_all.8643a1f.log` with a header (commit, tree state, UTC, command) |
| **A20 (new)** | OPEN | E2 on real 1 Hz nvidia-smi data: 2/28 false FAILs (98.2% of samples; one 1.508 s interval). Any change to the 99% floor or the 1.5-period limit must be checked on data other than these 28 envelopes |
| **A21 (new)** | OPEN (low) | No pytest log for `benchmarks/verifier_challenge/tests` after `49d3f93`. `cvf-arena-pruning/2` rows do not name their prover, and the schema records no tree state or start time |

| Residual | Status | Note |
|---|---|---|
| Arena: zero-storage prover (F99) | **CLOSED (narrow)** | At the default n = 2^16 both Python rebuilders are rejected 10/10; at n = 2^14 the faster one is accepted 10/10 `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]`. OPEN for native or GPU rebuilders |
| Arena: half storage (`keep_every` 2) | OPEN | 0/10 rejected at n = 16384 and 65536 `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]` |
| I6 false-positive rate | held-out, pooled | 0/1000, 9/1000 and 10/1000 at sd 0, 0.02 and 0.05; up to 9/200 conditional on one golden draw `[MEASURED_CPU:Intel64 Family 6 Model 186:79cda04]` over `[SIMULATED_ONLY]` |
| I6 vs `mimic_overlap` at 2% spread or more | OPEN | 3-4/100 at sd 0.02 and 0-3/100 at sd 0.05 (held-out) |
| Label lies in real H100 telemetry | OPEN | 0/6 detected; no check reads labels (F110) |
| E2 on real telemetry | OPEN | 2/28 false FAILs (A20) |

### SA.5 Claim Card petals and Canary / Plan A mapping

**No grade changes.** Caps for the three updates:
- C-SHA: met (for run 5, with F107 note (b)).
- C-COLD: met. The superseded runs are kept and labelled, only one run fits each commit window, and the I6 preregistration precedes its run.
- **C-RT0 for all three.** R07 is builder-written, and no red team has attacked the overlay protocol, the held-out harness or the trace adapter. No petal below can exceed `Partly met`.

| Benchmark | Integrity | Confidentiality | Fidelity | Formally verified | Trust assumptions | What changed in the reasons |
|---|---|---|---|---|---|---|
| Verifier Challenge | Partly met | Not met | Partly met | Not met | Partly met | I6's calibration is now held-out, in simulation. Fidelity now includes one third-party H100 capture: tamper checks 26/26 on the envelopes that pass untampered, 2/28 false FAILs, 0/6 label lies, I6 undecidable |
| VerificationArena (blue) | Not met | Not met | Not met | Not met | Partly met | Integrity: half storage is accepted 10/10 at both n, and the zero-storage bound holds only against these Python rebuilders. Fidelity: overlay graph now, still a CPU Python reference with no vLLM or H200 run. Trust: the prover-speed assumption is now stated, but not bounded |

Inference Proofs (`cvf-gpt2`) is untouched in the range; its grades are unchanged.

**Canary and Plan A** (auditor's mapping; the catalogue is still not vendored, K33; `PLAN_A_COVERAGE.md` is unchanged):

| Artifact | Canary | Workspace status | Plan A rows |
|---|---|---|---|
| `benchmarks/verification_arena/pruning_cost.run{3,4,5}_*.json`, `logs/pytest.run3_b4c762c.log`, README "Run 5" | none of the supplied IDs | unmapped | VP-IO.8a, GI-WS-15 (hardware-gated; not advanced); VP-3.10 (partial) |
| `redteam/regressions/R07_*`, `run_all.8643a1f.log` | none of the supplied IDs | unmapped | GI-WS-10 (implemented) |
| `benchmarks/verifier_challenge/heldout_i6_prereg.json`, `heldout_i6_results.{json,log}` | P019 (C03) | Blocked (unchanged; simulation only) | VP-IO.6c, GI-WS-17 (hardware-gated; not advanced) |
| `benchmarks/verifier_challenge/h100_traces_score.run{1,2,3}*.json` | P019 (C03). P018: no contribution (the envelope is unsigned). P022: not advanced (the capture holds 1 Hz power for training phases, but no signature was analysed) | Blocked (unchanged): a third-party capture read on a CPU is not this repository's hardware run | GI-WS-13, VP-2.10 (implemented; first input from real H100 telemetry); GI-T3 (partial) |

None is Done. Nothing moves to Failed.

### SA.6 What this sign-off could not verify

- **Code:** the overlay graph's equivalence to `Graph::DrsBrg`, the I6 threshold's identity since `2a5f8c6`, the adapter's E2 and tamper logic, and whether `heldout_i6.py` imports the adapter.
- **Re-runs:** no test, benchmark script or regression was executed here. The 8/8 is read from an untracked log.
- **Run 5's conditions:** whether it ran alone and on a clean tree. No field records either.
- **The dataset:** its card's statements, and the LFS objects (not fetched).
- **Hardware:** nothing ran on a GPU.
