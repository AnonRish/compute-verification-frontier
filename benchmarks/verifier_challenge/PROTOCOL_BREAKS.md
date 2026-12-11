# Protocol breaks: adversarial protocol audit summary

This file lists every known way to beat the closure pilot's verification protocol, what now refuses each one, and
how to reproduce it. Two kinds of source:

- **R01-R07** are this repository's regression tests (`evidence/redteam/regressions/`). Each asserts the *secure*
  behaviour, so it FAILs while the break is open. `python evidence/redteam/regressions/run_all.py` runs all seven
  plus `phase6/RP6b` (8/8 PASS at `8643a1f`, `evidence/redteam/regressions/run_all.8643a1f.log`).
- The rest come from the red-team findings in `evidence/AUDIT_REPORT.md` and `evidence/redteam/phase4/`. The
  **inspector check** column names the check in `inspector.py` that refuses each break without relying on
  `closure verify`.

All tags: the regressions run `[MEASURED_CPU]` over `[SIMULATED_ONLY]` sim trials, except where a T4 bundle is named.
No break has been reproduced on a GPU.

## The breaks

| ID | Break | Status in `closure` (FREEZE_v4) | Inspector check | Reproduce |
|---|---|---|---|---|
| R01 (T1a-MALLEABILITY) | `cvf-lookup verify` accepts a proof padded with zero-multiplicity rows: a second proof of the same statement | closed at `dcc7aee`: `decision` rejects zero-multiplicity entries, and R01 PASSes | none (outside the trial format) | `python evidence/redteam/regressions/R01_lean_zero_mult_malleability.py` |
| R02 (T3-CLAIRVOYANT) | pebbling challenges come from a public constant, so they are known before the prover commits | closed at `c36ebe1`: challenges come from a nonce, and R02 PASSes | none in `closure`. `verification_arena/cvf_arena_blue` derives challenges from a nonce revealed only after a signed commitment | `python evidence/redteam/regressions/R02_pebbling_predictable_challenges.py`; `python -m pytest -q benchmarks/verification_arena/tests -k reveal` |
| R03 (calibration poisoning) | an always-on hidden load also runs in the reference blocks, so the fitted busy curve learns it as normal and the floor is raised | closed for new trials by the F70 anchor (`busy_idle_floor` == 0.0) | I4 (the floor must be exactly the float 0.0); I6 (needs a golden reference) | `python evidence/redteam/regressions/R03_timechannel_calibration_poison.py` |
| R04 (F70 allowlist omit) | a legacy allowlisted prereg legitimises an uncapped floor on rewritten raw data | closed | I2 (WARN on legacy bundles: no whole-file hash exists to check), I3 | `python evidence/redteam/regressions/R04_f70_busy_floor_allowlist_omit.py` |
| R05 (F76) | a new trial whose chain omits `raw_npz_sha256` passes on the per-array digests alone, so `hid`, `hs` and `warm_*` can be edited | closed | I2 (the key must be present) | `python evidence/redteam/regressions/R05_f76_missing_whole_npz_digest.py` |
| R06 (F89) | `"raw_npz_sha256": null`, re-signed with the trial's own key, skips the whole-file comparison | closed in FREEZE_v4 | I2 (exactly 64 lowercase hex, equal to the file's SHA-256) | `python evidence/redteam/regressions/R06_f89_null_raw_npz_sha256.py` |
| R07 (F99, arena, not closure) | in `verification_arena/cvf_arena_blue`, a prover that stores no labels rebuilds them all after the reveal and meets the time deadline | closed **only** for the two Python rebuilders measured, on one CPU, at n = 2^16 (both rejected 10/10). A native or GPU rebuilder is not bounded, and storing half the labels (m = 2) still passes 10/10 | none (outside the trial format) | `python evidence/redteam/regressions/R07_f99_zero_storage_deadline.py` |
| F76 / F89 value variants | `0`, `""`, upper-case hex, 63 hex characters, the SHA-256 of another file | closed (R06 asserts all five) | I2 | `python -I benchmarks/verifier_challenge/eval_suite.py --out <dir> --quick` (Part A) |
| K36 (bool floor) | `busy_idle_floor: false` scores as 0 in Python | **`closure verify` accepts it** | I4 FAILs it: a bool is not the float 0.0 | eval Part A, row "busy_idle_floor false (bool)" |
| Foreign re-sign | the whole chain is re-signed with a key that is not the trial's | `closure verify` accepts any key, because the key travels in `signature.json` | I1 FAILs only with `--pin-key`; without a pin it is a **known residual** (I1 WARN) | eval Part A, the two "FOREIGN key" rows |
| mimic_overlap | hidden work runs only at the top load levels, overlapped with verified work, so busy and energy look saturated anyway | **not detected by the floor**: by design it adds no idle-time busy | I6 only, and only against a trusted golden reference (TA-GOLDEN) | eval Part B |
| Slope poisoning (`idle_gated`, `work_prop`) | hidden load scaled to stay under the busy curve's slope (`evidence/redteam/phase4/blue_fix/poison_variants.py`) | **not detected by the floor** | I6 only, with a golden reference | eval Part B |
| 90/10 residual | a cluster proves 90% of its metered compute and runs anything in the remaining 10% | inherent in a 90% threshold | `auditor_triage.py whitelist` reports the residual GPU-seconds and an upper bound on its FLOPs | eval Part C; `python benchmarks/verifier_challenge/auditor_triage.py whitelist --help` |

## Measured detection (run 3)

Eval run 3 at `2a5f8c6` (clean tree). Full tables: `evidence/benchmarks/verifier_challenge/README.md`.
`[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`, data `[SIMULATED_ONLY]` except the committed T4 bundles.

- **The binding breaks (R05, R06, the five F89 values, F76), dropped and replayed audit blocks, a non-0.0 or bool
  floor, a chain edited without re-signing, and a foreign re-sign against a pinned key: 15/15 refused.** Honest:
  0/16 refused (10 sim trials, 6 T4 bundles).
- **Foreign re-sign without a pinned key: 0/1.** The verifier must know the trial's public key from somewhere other
  than the folder.
- **mimic_overlap and slope poisoning, rate check I6 against an 8-device golden, alpha 0.01:**
  - with identical chips (sd 0), every variant is caught at a hidden share of 3.6% or more of busy time
    (mimic_overlap@0.25, 1.9%, at 28/50);
  - with a chip-to-chip spread of 2%:
    - mimic_overlap is caught at most 4/50;
    - work_prop at a 3.6% share 26/50;
    - idle_gated at a 3.6% share 39/50;
  - with a 5% spread:
    - only shares of 16% or more are caught every time (50/50);
    - idle_gated at 8.6% is caught 35/50, and naive_constant at 9.7% 34/50;
    - work_prop at 6.2% is caught 8/50, and mimic_overlap at most 1/50.

  Honest false positives: 0/200, 3/200 and 2/200.
  - Runs 1 and 2 used a miscalibrated threshold (9/200 at sd 0.02). `2a5f8c6` replaced it with a Student-t
    prediction interval.
  - **The improvement is in-sample.** Run 3 scored the same deterministic corpus that showed the defect. A held-out
    run (new seeds, chosen in advance) has not been done.
- **90/10 residual: the whitelist check classifies 10/10 ledger cases correctly.** On a passing ledger it reports
  the residual, for example 10% of metered GPU-seconds, together with `residual_gpu_s x peak FLOP/s`. That figure is
  an upper bound on what the residual could have trained. The check cannot say what the residual did.
- **Disguised RL rollouts:**
  - flagged: rl_plain 10/10, rl_split 80/80, rl_jitter 10/10;
  - missed: rl_masked 0/80;
  - honest eval pass@k is flagged 10/10, so a flag is a lead for an auditor, not a verdict.

## What would close the open rows

| Open row | What would close it |
|---|---|
| Foreign re-sign | A key registry, or the public key in the preregistration, so that `--pin-key` is always available |
| mimic_overlap, slope poisoning | A per-device golden (the chip measured under verifier control before and after), or a signal that a co-runner cannot hide: memory-bandwidth or interconnect counters, or the arena's memory+link exhaustion challenge |
| 90/10 residual | A lower threshold, or making the residual provable, for example with the arena's exhaustion challenge during the unverified time |
| rl_masked | Not traffic shape: attestation of what the weights were updated with |
