# F76 fix (and F70 / R04): a finished trial is read only as the signed bundle it is

This is a builder (blue-side) fix of the Step 5 re-audit's F76 and F70 (R04). It is not an audit verdict. An
independent re-audit and an OS-isolated red-team pass are still open (A8). Code commit `25aa8d1`, pre-registration v3
and kit commit `6d5f45a`, on branch `worktree-agent-ad379120bcc975c4f` from `main` @ `a9a7043`.

Tags: CLI and test behaviour on this host is `[MEASURED_CPU:Intel64 Family 6 Model 186:6d5f45a]` (WSL rows:
`[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:6d5f45a]`); every trial's data are `[SIMULATED_ONLY]`
(sim-trial) or the committed T4 bundles edited synthetically (R04's poison). Nothing ran on a GPU.

## The findings (evidence/AUDIT_REPORT.md P5.10-P5.15)
- **F76.** The chain signs per-array digests of `raw.npz` (`ref_digest`, `audit_digest`), and no command recomputed
  them. `verify` never opened `raw.npz`; `reanalyze` and `dcbus-analyze` checked nothing (not even the signature);
  `pool` checked the chain but read any `--results` file.
- **F70 / R04.** The omitted-floor exemption was keyed on the canonical hash of `prereg.json` alone, so a legacy
  pre-registration with poisoned reference data passed `verify` and was scored with the poisoned fitted floor.
- Leftovers: `verify` printed `busy_idle_floor_ok`, not the value; `criteria` applied no gate (K35).

## The fix
- **One shared check, `cli._bundle`** (raw part in `evidence.raw_npz_check`). It returns the checks and the arrays,
  read from the very bytes that were hashed. Checked:
  - the hash chain and the Ed25519 signature over its head;
  - schedule and order commitments; for a sequentially calibrated trial, `calibration_head` (new `calibration_head_ok`);
  - prereg and results hashes;
  - `raw.npz` against the chain's `ref_digest` / `audit_digest` (recomputed `array_digest`); refused on a mismatch, a
    digest missing from the chain, a signed array missing from the file, an array name `trial.py` never writes
    (`{ref,aud,warm}_{X,E,B,t0,hid,lev,hs}` only), a duplicate name, or a file that cannot be read without pickles
    (new `raw_digest_ok`, with the reason in `raw_digest`);
  - for trials written from `25aa8d1` on, the SHA-256 of the `raw.npz` file, now signed in the results record
    (`raw_npz_sha256`, `trial.py`). It binds what the per-array digests leave out: warm-up windows, `hid`, `hs` (the
    counted hidden seconds H1.4 is scored against) and `lev` when no analysis reads it;
  - the busy-floor anchor (below), and the probe as before.
- **Who uses it (`cli._require_bundle`, SystemExit "refusing: ... fails `closure verify` (...)")**:

  | command | behaviour on a folder that fails |
  |---|---|
  | `verify` | reports every check plus `raw_digest`, `busy_idle_floor` (the value, or `"omitted"`) and `busy_idle_floor_basis`; exit 1 |
  | `reanalyze`, `dcbus-analyze` | refuse (exit 1) via `_load_run`, before any data are read |
  | `criteria` | refuses (exit 1); applies the busy-floor gate and prints the floor value and basis |
  | `drift` | refuses (exit 1) |
  | `pool` | refuses (exit 2); every trial must also be signed |
  | `physics` | warns on stderr and reads (a diagnostic; `tests/test_physics.py` reads an edited folder with it, and existing tests are not changed) |
  | `kit.py busy-idle` (step 1b) | runs `closure verify` first and refuses (exit 2) |
  | not covered | `slack-left --run` (reads `probe.json` and `results.json` only, no raw data); `tier0` reads its own fresh trial and runs `verify` as a step |

- **Unsigned folders.** A folder with no `signature.json` (what `run_trial(..., signer=None)` writes) is read by
  `reanalyze`, `dcbus-analyze`, `criteria` and `drift` with a warning, because existing tests
  (`test_link.py::test_reanalyze_reproduces...`, `test_trial_design.py::test_criteria_command_reads_a_trial_folder`)
  do so on unsigned simulated trials. Every other check still applies, so an unsigned folder's `raw.npz` must still
  match its chain. A `signature.json` that is present must verify. `pool` and `verify` need a signature.
- **`pool --results`: bound, not trusted.** `results.json` is bound by the chain's results hash. Any other file must
  be a `closure reanalyze` reading (it names its analysis in `reanalysis.analysis`). `pool` re-derives that reading from
  the verified raw data and refuses the file unless it is exactly equal; it then pools the re-derived reading. A file
  that does not claim to be a reading is refused ("nothing binds it"). A reading written by another version or
  machine is refused too (re-run `reanalyze` locally).
- **Legacy exemption (F70).** `LEGACY_FITTED_FLOOR` now maps each T4 run 3-8 to its exact bundle, and the exemption
  also needs a signature that verifies. Re-derived from the committed bundles (`tier0.unpack` with the SHA-256 that
  `test_runs_on_record.py` pins) by `tests/test_bundle_integrity.py::test_the_legacy_table_is_the_committed_bundles`:

  | run | prereg_sha256 (canonical JSON) | raw_npz_sha256 (file bytes) | results_sha256 (canonical JSON) | public key (Ed25519) |
  |---|---|---|---|---|
  | 3 | `f133a5de282fb059e5433376031d2475bf00ba0b924b3a6cc111c53e01570ea4` | `4d9ee834f1a8ddb01bce077966112df093c532b8756774280cbf26d1c98108d2` | `29978602e6bc7aa4e12f4ed86628a585789c739d676ed83bb55f9e71628a5154` | `83e152d0...61f622` |
  | 4 | `29c02c34484d7cac5adb7cfc5e19da4f760b741f47ec53074452c52d5353b713` | `f2c7141fccb87b0ebb17471b884306adeaafa89cef35a0b74f84b3926199a1c1` | `0ce481625acd32cf65a361e5ab9b32c8307bce69ea634ce20512dab0d964252c` | `7a09471f...320e20` |
  | 5 | `92c97cd36d546db29f98458f5486715da073c95b66b77193396deb865ab541d1` | `e2ce7a8697bf4718463c8601119d9970c6d6c48da836c3ae3930c890f858953e` | `f29faece75f9cc604d48079126f1af12a97e545bbca3b2c151afb40fffe02eda` | `840e04d3...4d701d` |
  | 6 | `7772909d5e4afd7dcb4674bd894e2c1700c783ad0dc9fe5775cbae565e610752` | `7efbd8d1261c94b0c25693ab038d95cb9ea62ef3945a5057a57b3b375bca07f7` | `af5a69ad8421f0cb5ba7faacd0180ebb04bc20c5c38e697d896a81ca74776d5f` | `4e0343f2...376e03` |
  | 7 | `d1530857559cf7a7ea2e1b34c9d4a73afaa0031646d10029d84369de3ad42a2b` | `70c249d2e0eaa4ca9706a3052d5145700985a7ea0af41be61881a1b08f8dbfd5` | `f0125f206360fd07865f3813cab05d069fa59c1356d6ddfb2beb93e1a14be2b2` | `f21adcc2...3a864b` |
  | 8 | `2d4d20895ecb7ab357d5e2188fc376fc01b4b176ef2ac53d2270106cde623cdd` | `8bea16810b4ecbcbf7d4a15f59897fe388929dc4f784592f98bb83c7d050cf4c` | `3ea5aa8ce602198c8effc6c2bce95fcf83b2cf309473d3e380baa8e76103539e` | `3b44d795...94e2c9` |

  - Hash forms: `prereg_sha256` and `results_sha256` are SHA-256 of `evidence.canonical` (compact, sorted-key JSON),
    the form the chain's own `prereg` and `results` records sign (the prereg column equals the six hashes of the
    previous allow-list). `raw_npz_sha256` is SHA-256 of the file bytes as unpacked from the bundle (`raw.npz` has no
    canonical form; the bundles are byte-exact). Full keys are in `cli.py`.
  - **No legacy run predates the chain's raw digests.** All six chains carry `ref_digest` and `audit_digest`
    (runs 3-4: 8 digests, X/E/B/t0 of ref and aud; runs 5-8: 12, `ref_digest` signed twice), and every digest matches
    the untouched `raw.npz` (re-derived here, `[MEASURED_CPU:Intel64 Family 6 Model 186:a9a7043]`). So no run needs
    the triple to pass the raw-data step; the triple only licenses the omitted floor.

## Trust assumptions
- **Signer key: pinned only for the six legacy runs.** A new trial's key is generated in its folder; nothing pins it.
  `verify` shows that a folder is internally consistent and signed by the key in its own `signature.json`, not whose
  key that is. Anyone able to rewrite a folder can rebuild the chain over edited data and sign with a new key, and a
  new trial so re-signed passes. This is out of scope here because the repository has no key registry or
  out-of-band channel to pin against (the kit's binding is its `MANIFEST.sha256`, the published bundle hash and the
  optional OpenTimestamps proof of `prereg.json`, all outside the folder). For the same reason, letting an unsigned
  folder through `reanalyze` / `criteria` / `drift` / `dcbus-analyze` (with a warning) gives such an attacker nothing
  that re-signing would not; `verify` and `pool` still fail it. For the legacy runs the key is
  pinned, and the test `test_r04_re_signed_by_a_foreign_key_is_refused` shows R04's poison, with every digest rebound
  and the chain re-signed by a fresh key, still refused.
- **Operator before signing.** Unchanged: the check protects stored evidence after signing, not what an operator who
  controls the measurement does before it (R03 family, TA-BUSY).
- **Trials written before `25aa8d1`** (all committed T4 runs, and any earlier sim trial) carry no `raw_npz_sha256`.
  For them, `hid`, `hs`, `warm_*` and an undigested `lev` are bound only by the exact-bundle hash (legacy runs 3-8) or
  not at all (any other pre-fix trial). Those arrays feed `physics` and H1.4's ground truth, not the busy-floor bound.

## Evidence (all logs in this folder)

| What | Result | Log |
|---|---|---|
| R04 before (`a9a7043`) | `FAIL (bypass present) baseline floor_sum=980.2 poisoned floor_sum=0.0 ...; verify exit=0 busy_idle_floor_ok=True signature_ok=True`, exit 1 | `regressions_before_after.log` |
| R04 after (`6d5f45a`, R04 unchanged) | `PASS (reanalyze refused the raw-poisoned bundle: exit 1; baseline floor sum 980.2)`, exit 0 | `regressions_before_after.log` |
| R03 before / after | PASS / PASS, same line (`poison[ws=0.354 flag=0.000 cov=1.000] clean[ws=0.332 flag=1.000 cov=1.000]`) `[SIMULATED_ONLY]` | `regressions_before_after.log` |
| F76 probe on unfixed `a9a7043` (the auditor's edit on a fresh smoke trial, seed 13: `aud_B := max(aud_B - aud_hs, 0)`) | verify exit 0; reanalyze floor sum 178.5 s -> 100.5 s; dcbus-analyze, pool, criteria, drift all exit 0. Run 8 + R04 poison: verify exit 0, floor sum 980.2 -> 0.0 s | `probe_before_after.log` (`f76_probe.py`) |
| F76 probe on the fix | verify exit 1 (`raw_digest_ok` false); reanalyze, dcbus-analyze, criteria, drift exit 1; pool exit 2; run 8 + R04: verify exit 1 (`raw_digest_ok`, `busy_idle_floor_ok` false), reanalyze exit 1 | `probe_before_after.log` |
| New tests `tests/test_bundle_integrity.py` on the fix | 28 passed | in the pytest logs below |
| The same 28 tests on the unfixed pilot tree of `a9a7043` | 28 failed | `new_tests_on_base.log` |
| `kit.py busy-idle` gate | honest sim trial exit 0; `aud_B := 0` exit 2 ("refusing: ... fails `closure verify`") | `kit_busy_idle_gate.log` |
| Pilot pytest, Windows, full suite (`6d5f45a`) | **INCOMPLETE: killed by the harness for low host memory** at 68% (340 passed, 21 skipped, 0 failed shown up to then; 523 tests expected = 471 + 24 baseline + 28 new). No exit code. Not re-run | `pytest_pilot_windows.log` |
| Pilot pytest, Windows, targeted (pilot tree identical to `25aa8d1`/`6d5f45a`) | 11 affected files incl. `test_runs_on_record`, `test_busy_floor_prereg`, `test_link`, `test_physics`, `test_trial_design`, `test_cli`: **102 passed, 1 skipped**; `test_bundle_integrity.py`: **28 passed** | `pytest_pilot_windows_targeted.log` |
| Pilot pytest, WSL Ubuntu (`git archive` of `6d5f45a`, sha256 `c8e91e12937df5345730fec6c53b4d5400b54d63223300d8b8c6755fec5199cf`, venv Python 3.14.4, numpy 2.5.5, torch 2.13.0+cpu) | **INCOMPLETE: killed by the harness for low host memory** after 430 passed, 0 failed (about 82% of 523). No exit code. Not re-run | `pytest_pilot_wsl.log` |
| Aborted WSL attempt (system `python3`: numpy 2.3.5, no torch, not the venv f70_fix used) | killed by the builder at about 57%; one `F` was shown before the kill and was not identified | `pytest_pilot_wsl_aborted_system_python.log` |
| `run_all.py` | **NOT RUN** (R01/R02 builds not started under memory pressure); R03 and R04 were run individually above | `run_all.log` |

- So there is **no complete full-suite pass count** for this fix on either platform. The comparison with the 471 + 24
  (Windows) / 495 (WSL) baseline is open: the partial runs show no failure, and that is all they show.
- The signed T4 runs 3-8 still verify and reproduce: `test_runs_on_record.py` (21 tests) passed in the targeted
  Windows run, and `test_bundle_integrity.py` checks runs 3 and 8 directly.
- No existing test, regression or threshold was changed. `evidence/track4_hw/FREEZE*.json` were not touched, and
  `FREEZE_v3.json` was not created (`evidence/track4_hw/PREREGISTRATION_v3.md` V3.1 lists the 11 files to pin).

## Behaviour changes to know
- `reanalyze` of a trial whose analysis stopped before `results.json` was written is now refused (no signed results
  record to check). `trial.py` still keeps such a trial's data on disk; it decides nothing (PREREGISTRATION_v3 V3.3).
- `pool` refuses a `--results` reading made by another package version or machine (exact equality after re-derivation).
- Cosmetic: a refusal's detail repeats the file name (`raw.npz: raw.npz: ref_B does not match ...`).

## Residuals (not closed here)
- New-trial keys are not pinned (see Trust assumptions).
- `physics` warns instead of refusing (an existing test forbids the refusal).
- `slack-left --run` is not covered (no raw data read).
- Pre-fix, non-legacy trials have unbound `hid` / `hs` / `warm_*` arrays.
- A8: this fix has not been attacked by an isolated red team.
- Full pilot pytest (Windows and WSL) and `run_all.py` (R01, R02) must be re-run at `6d5f45a` when the host has
  memory to spare; the runs here were killed (see Evidence).

## Update (orchestrator, 2026-12-10): the full runs, re-done one at a time
The full runs above were killed for low host memory. They were re-run one after another (not in parallel). All tagged `[MEASURED_CPU:Intel64 Family 6 Model 186:db42cb2]` (pytest) and `[MEASURED_CPU:Intel64 Family 6 Model 186:d6b58f8]` (regressions).

| What | Result | Log |
|---|---|---|
| Pilot pytest, Windows, tree of `db42cb2` | 499 passed, 24 skipped, exit 0 (baseline 471 + 24, plus 28 new) | `pytest_pilot_windows_full.log` |
| Pilot pytest, WSL Ubuntu, `git archive` of `db42cb2` (sha256 `b79b605a...`) | 523 passed, exit 0 (baseline 495, plus 28 new) | `pytest_pilot_wsl_full.log` |
| `run_all.py` on merged `main` @ `d6b58f8` | R01, R02, R03, R04 PASS (4/4), exit 0 | `run_all_main.log` |

`run_all_main.log` notes that a first invocation's output was lost to a logging error and the run was repeated.