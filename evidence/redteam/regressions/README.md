# Red-team regression tests (Phase 2B)

One standalone failing test per CONFIRMED bypass. Each asserts the SECURE behaviour, so it exits
non-zero (`FAIL (bypass present)`) while the bypass exists and will pass once the finding is fixed.
Each prints exactly one line, writes only to a temp directory, needs no network, and prints `SKIP`
(never `PASS`) if a prerequisite is missing. They are named `R<nn>_<slug>.py` so no `pytest`/`cargo`
suite collects them.

Run all: `python run_all.py` (Windows Python 3.12 or WSL python3 3.14, stdlib only). `run_all.py`
exits non-zero while any regression FAILs, which is the intended state until the findings are fixed.

| Test | Finding | Asserts (secure behaviour) | Prerequisite |
|---|---|---|---|
| `R01_lean_zero_mult_malleability.py` | T1a-MALLEABILITY (Medium) | `cvf-lookup verify` rejects a proof padded with a zero-multiplicity row for an unused table row | Linux `cvf-lookup` (HEAD), SHA-256 `fd48303a...0c130d`; on Windows it is called through `wsl.exe -d Ubuntu`. Set `CVF_LOOKUP_EXE` to override. |
| `R02_pebbling_predictable_challenges.py` | T3-CLAIRVOYANT (Medium; fully defeats the memory-hardness demonstration's premise) | a prover keeping only o(n) labels cannot answer the fixed public challenge set with zero recomputation | `cargo` (builds the standalone `poc/t3_pebbling` crate, which depends on the unmodified `cvf-pebbling` by path) |

Both are EXPECTED to FAIL at this commit (the bypasses are present). `runs/run_all.out.txt` is the
saved output at the final commit.

Findings that are NOT verifier bypasses have no failing regression, by design, and are documented in
`../REDTEAM_REPORT.md` with their reproducers under `../poc/` and raw results under `../runs/`:

- T2 (hard-SiLU vs true SiLU gap) is a correct property of a sound verifier plus a spec gap, not a
  bypass. Reproducer: `poc/t2_silu_gap.py`.
- T4 (covert-compute capacity; power-cap `hidden_ub` saturation) is `[SIMULATED_ONLY]` and a spec
  gap in an energy-only auditor whose own docstring disclaims validity when additivity (A1) fails;
  asserting a bound the code never claims would be unfair. Reproducer: `poc/t4_closure_sim.py`.
- T1a exhaustive single-bit flips, T1b parser differentials, T1c cp_verify, T5 tb_core were REFUTED
  (defences held); counts are in `../REDTEAM_REPORT.md`.
