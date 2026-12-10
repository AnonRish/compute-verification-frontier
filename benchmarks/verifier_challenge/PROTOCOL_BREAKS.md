# Protocol breaks: adversarial protocol audit summary

This file lists every known way to beat the closure pilot's verification protocol, what now refuses each one, and
how to reproduce it. Two kinds of source:

- **R01-R06** are this repository's regression tests (`evidence/redteam/regressions/`). Each asserts the *secure*
  behaviour, so it FAILs while the break is open. `python evidence/redteam/regressions/run_all.py` runs all six.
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
| F76 / F89 value variants | `0`, `""`, upper-case hex, 63 hex characters, the SHA-256 of another file | closed (R06 asserts all five) | I2 | `python -I benchmarks/verifier_challenge/eval_suite.py --out <dir> --quick` (Part A) |
| K36 (bool floor) | `busy_idle_floor: false` scores as 0 in Python | **`closure verify` accepts it** | I4 FAILs it: a bool is not the float 0.0 | eval Part A, row "busy_idle_floor false (bool)" |
| Foreign re-sign | the whole chain is re-signed with a key that is not the trial's | `closure verify` accepts any key, because the key travels in `signature.json` | I1 FAILs only with `--pin-key`; without a pin it is a **known residual** (I1 WARN) | eval Part A, the two "FOREIGN key" rows |
| mimic_overlap | hidden work runs only at the top load levels, overlapped with verified work, so busy and energy look saturated anyway | **not detected by the floor**: by design it adds no idle-time busy | I6 only, and only against a trusted golden reference (TA-GOLDEN) | eval Part B |
| Slope poisoning (`idle_gated`, `work_prop`) | hidden load scaled to stay under the busy curve's slope (`evidence/redteam/phase4/blue_fix/poison_variants.py`) | **not detected by the floor** | I6 only, with a golden reference | eval Part B |
| 90/10 residual | a cluster proves 90% of its metered compute and runs anything in the remaining 10% | inherent in a 90% threshold | `auditor_triage.py whitelist` reports the residual GPU-seconds and an upper bound on its FLOPs | eval Part C; `python benchmarks/verifier_challenge/auditor_triage.py whitelist --help` |

## Measured detection (run 3)

Filled in from eval run 3 in the commit after it.
