# F70 fix: the busy-floor anchor cannot be dropped through the pre-registration

This is a builder (blue-side) fix made after the Step 5 audit. It is not an audit verdict. An independent re-audit and an OS-isolated red-team pass are still open (A8).

## The finding (evidence/AUDIT_REPORT.md F70 / A6)
- The Step 4.4 R03 fix anchors the busy floor's zero-work level at `link.IDLE_FLOOR["busy"] = 0.0`, recorded as `TrialConfig.busy_idle_floor`.
- `cli._load_cfg` read a `prereg.json` with no such field as `None`, which means the fitted level.
- It also accepted `null` or any raised value.
- The operator writes and signs `prereg.json`. So an operator could switch the R03 fix off and be scored with the fitted level that calibration poisoning inflates.

## The fix (commit 3cae191, `packages/pilot/src/closure/cli.py`)
- **New `busy_floor_problem(pre)`.** A pre-registration is accepted only when:
  - its `busy_idle_floor` equals `link.IDLE_FLOOR["busy"]`; or
  - it has no such field AND its canonical SHA-256 is one of the six signed T4 shakedown runs 3-8 registered before Step 4.4 (`LEGACY_FITTED_FLOOR`, hashes listed in the code).
- **`_load_cfg` refuses (exits)** when there is a problem. Every path that re-reads a finished trial goes through it: `reanalyze`, `pool` and `dcbus-analyze`.
- **`verify_checks` reports `busy_idle_floor_ok`**, so `closure verify` fails such a bundle.
- **`pool`'s design tuple includes the floor.**
- **Trust assumption:** unchanged from the blue fix, TA-BUSY. This change only stops the anchor from being bypassed.

## Evidence
All tagged `[MEASURED_CPU:Intel64 Family 6 Model 186:3cae191]`.

| What | Result | Log |
|---|---|---|
| Downgrade probe on unfixed `main` @ f63ad95 | missing / null / 0.2 all **LOADED** (bypass) | `probe_before_after.log` |
| Downgrade probe on the fix | all three **REFUSED** | `probe_before_after.log` |
| New tests `packages/pilot/tests/test_busy_floor_prereg.py` | 5 passed | in the logs below |
| Pilot pytest, Windows | 471 passed, 24 skipped (was 466 + 24) | `pytest_pilot_windows.log` |
| Pilot pytest, WSL Ubuntu (`git archive` of 3cae191) | 495 passed (was 490) | `pytest_pilot_wsl.log` |
| `run_all.py` regressions | R01, R02, R03 PASS | `run_all.log` |

- The signed T4 runs 6-8 still reproduce as signed: `test_runs_on_record` is in both pytest runs.
- No test, regression or threshold was changed.
- No frozen file (`evidence/track4_hw/FREEZE.json`) was touched.

## Builder status (2026-12-10): F89 and FREEZE_v4. Builder fix, pending the final Phase 6 audit

This is not an audit verdict. The Step 5 final sign-off (`evidence/AUDIT_REPORT.md`, P5.19 onwards) closed F70 and F76 and found **F89 (FAIL)**: the B1 fix (`092398d`) required the key `raw_npz_sha256` but not its value, so `"raw_npz_sha256": null`, re-signed with the trial's own key, passed `closure verify` and was scored.

- **Fix (`53740f2`).** `evidence.raw_npz_check` refuses a present value that is not 64 lower-case hex digits. `cli._bundle` requires a valid hash equal to the `raw.npz` being read for every trial except the exact legacy bundles of T4 runs 3-8 (`_legacy_exact`).
- **Tests.** 10 new in `packages/pilot/tests/test_bundle_integrity.py`; the two null cases fail on the unfixed tree. New regression `evidence/redteam/regressions/R06_f89_null_raw_npz_sha256.py`: FAIL at `fd82bfc`, PASS after. R01-R05 not edited. Log: `../f89_fix/r06_before_after.log`.
- **Runs, all `[MEASURED_CPU:Intel64 Family 6 Model 186:46ae317]`.** Pilot pytest Windows: run 1 had 1 failure, `test_torch_cpu.py::test_a_unit_longer_than_the_slot_...` (a wall-clock energy fit, r2 0.891 < 0.9; the test does not reach `cli.py` or `evidence.py`); that file alone re-ran 8/8; full run 2: 513 passed, 24 skipped. WSL: 537 passed. `run_all.py`: R01-R06 6/6 PASS. All logs in `../f89_fix/`; run 1 is also in `../failed_runs.jsonl`.
- **Freeze.** `evidence/track4_hw/PREREGISTRATION_v4.md` and `FREEZE_v4.json` (11 files at `e14247c`; `cli.py`, `evidence.py`, the kit and the run script changed since v3). The kit points at `FREEZE_v4.json`. Kit checks: `evidence/track4_hw/kit_tests_v4/` (dry run matches v4; a tampered `link.py` is refused, process exit 3 on this no-GPU host, K38).
- **Still open:** new-trial signing keys are not pinned; an unsigned non-legacy folder is read with a warning; `physics` only warns; TA-BUSY is unmeasured; red-team isolation is by instruction (A8); no isolated red team has attacked the F89 fix; nothing ran on a GPU.