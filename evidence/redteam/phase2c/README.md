# Phase 2C: hardening, reference fidelity check, sanitizer verification (CPU only)

Base: `main` at `da22735`. Work branch `phase2c-hardening`. The R01 Lean work was done by the
`zk-lean-prover` agent in an isolated worktree (branch `worktree-agent-af945427b55b1c924`, commits
`dcc7aee`, `a839901`) and merged into this branch. No GPU was used or available (`../../ENVIRONMENT.json`).

| Step | Result | Evidence |
|---|---|---|
| 1. BRG reference check | Our `drsample+brg` is an OVERLAY (indegree 3). The reference `index_alpha` (Antiparallel-DRS-BRG `d2fe11d`, `core.c:236-268`) REPLACES the long edge (indegree 2), with a hard-coded 18-bit reversal and a per-call `srand(123456)`. Ours is tagged as the overlay variant; `drsample+brg-replace` was added. Static check plus `[SIMULATED_ONLY]` transcription | `brg/`, `packages/zk-research/crates/pebbling/PROVENANCE.md` |
| 2. R01 | CLOSED. `decision` requires multiplicity >= 1. Canonicity and uniqueness are `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` (59/59 audited, 0 `sorry`). R01 FAIL -> PASS. C1-C8 rejected, P1 `prover_failed`, P2 `not_applicable`, 512/512 tamper rejected, diff_cp 20000/20000 + 1203/1203. Families 0/8083 accepted, flips 0/58,352 | `r01/README.md`, `r01/runs.jsonl` |
| 3. R02 + rebench | CLOSED. Fresh OS-CSPRNG challenges after the kept-set commit. 16/16 crate tests pass. R02 FAIL -> PASS. Clean rebench (git archive of `c36ebe1`, 2 x 1,000 challenges, n = 2^16): best-vs-best at 1/4 is overlay 1.81x [1.66-1.96] and replace 0.79x [0.70-0.87] `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` | `r02/` |
| 4. cp_verify sanitizers | RUN, one variant at a time in WSL g++ 15.2.0: UBSan 1.88 GB / 181 s, ASan 1.50 GB / 254 s, pattern 1.37 GB / 116 s, gcov 1.39 GB / 48 s peak RSS, all exit 0, no OOM. 0 sanitizer reports, 0 verdict divergences (honest + 120 mutations). `lin_frame.h:176` executed 48x | `t1d/`, `../runs/t1d/phase2c/` |
| 5. Residual honesty | `../RESIDUALS.md`. T4-POWERCAP time channel: `OPEN_UNTESTED_ON_GPU` (the Phase 2B "held in my probe" wording is corrected). hard-SiLU vs FlashProve-Next (257x bf16) OPEN. `packages/silicon` RTL/eBPF OPEN_NO_TOOLS. GPU/HBM pebbling OPEN_UNTESTED_ON_GPU | `../RESIDUALS.md`, `../REDTEAM_REPORT.md` (Phase 2C addendum) |

Logged corrections and failures in this phase:
- `r01/runs.jsonl` holds every R01 dev build, including the failed ones.
- `../runs/t1d/phase2c/phase2c_runs.jsonl` records the gcov re-run: the first gcov call ran from the
  wrong directory and produced a header-only `.gcov` file.
- The 100-challenge rebench (`r02/rebench/`) is kept, although it was too noisy to give a delta.
- Two commit attempts failed on PowerShell quoting and committed nothing.

## On `main` after the merge

Merge commit `da8fcdf` (`main`). These runs were made on that tree `[MEASURED_CPU:Intel64 Family 6 Model 186:da8fcdf]`:

| Check | Result | Log |
|---|---|---|
| `lake build` (native, Lean 4.36.0) | exit 0, 39 jobs, 0 `sorry` in the output; `cvf-lookup.exe` SHA-256 `e60a8c5c...2731` (the Windows build is not bit-reproducible) | `main_lake_build.log` |
| R01 (native build above) | **PASS**: padded proof rejected (exit 1, `NO: zero-multiplicity entry (non-canonical proof)`) | `main_run_all.out.txt` |
| R02 (`pebble_bench` built from the checkout) | **PASS**: the sweep fingerprint `(8423, 241, 527, 686)` differs from the public-constant fingerprint `(7496, 185, 540, 644)` | `main_run_all.out.txt` |
| `run_all.py` | 2 regressions: 0 FAIL, 2 PASS, 0 SKIP; exit 0 | `main_run_all.out.txt` |
| `.claude/hooks/verify_oracle.py` | exit 0, no FAIL line (contracts pytest, `lake build`, `cargo test`, forbidden-token scan, tag lint), 18 s | `main_verify_oracle.log` |
