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
