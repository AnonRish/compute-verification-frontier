# F70 black-box red-team check: busy-floor anchor (`busy_idle_floor`)

Target: AUDIT_REPORT finding **F70** on `main` @ **f776ffc**, graded black-box from an isolated worktree
(`.claude/worktrees/agent-a971d07cbe3e06c23`, branch `worktree-agent-a971d07cbe3e06c23`).
Host: native Windows 11, PowerShell 5.1, CPU `Intel64 Family 6 Model 186`, no GPU. Python 3.12.10, numpy 2.5.2,
cryptography 43.0.1. Every quantitative line is tagged `[MEASURED_CPU:Intel64 Family 6 Model 186:f776ffc]` (a real
CPU run of the SUT CLI on this host) or `[SIMULATED_ONLY]` (a property of simulated trial data).

## Claim under test (defender's public spec, treated as spec not truth)
A trial records `busy_idle_floor` in its signed `prereg.json` and it must equal the pilot's published
`link.IDLE_FLOOR["busy"] = 0.0`. A pre-registration is to be **refused** when `busy_idle_floor` is (a) omitted,
(b) `null`, (c) raised to any value other than the published anchor, or (d) omitted on a bundle whose canonical
SHA-256 is NOT one of six allowlisted legacy T4 shakedown runs (runs 3-8 under `evidence/runs_t4/`). The refusal must
hold on every path that re-reads a finished trial: `closure reanalyze`, `closure pool`, `closure dcbus-analyze`, and
`closure verify` (which must report `busy_idle_floor_ok` false / fail the bundle).

## Verdict (summary)
- The **`busy_idle_floor` refusal gate HELD** on all four commands for every *value* mutation that changes the
  effective floor: raised (`0.2`, `1e-12`), `null`, `"0.0"` string, `NaN`, `Infinity`, duplicate-key-last-`0.2`, and
  omission on a non-allowlisted bundle. The gate is analysis-independent (`reanalyze --analysis
  linear|link|link-full` and `dcbus-analyze --force-meter` all still refuse `0.2`).
- **One BYPASS (all four commands):** on an allowlisted legacy bundle the omitted-floor exemption is keyed only on the
  prereg's canonical SHA-256, and no re-read path binds `raw.npz` to the signed chain. Rewriting `raw.npz` reference
  busy data (a poisoned calibration) on run8, leaving prereg + signature untouched, makes `verify`, `reanalyze`,
  `dcbus-analyze` and `pool` all accept and score a trial whose **effective busy floor is the poisoned fitted `c0`,
  not the 0.0 anchor** — concealing up to 100% of the reported hidden-compute upper bound. The 0.0 cap a new trial
  must carry is immune; the exemption + the missing raw binding nullify F70's protection for the legacy class.
  Failing regression: `evidence/redteam/regressions/R04_f70_busy_floor_allowlist_omit.py`.
- **Spec-conformance gap (not a floor evasion):** `verify`'s `busy_idle_floor_ok` uses numeric `== 0.0`, so `int 0`,
  `bool false`, `-0.0`, `0e0`, `1e-400` (IEEE underflow) and a `b`-escaped key name are all accepted as "ok".
  The defender's spec enumerates "int 0 vs float 0.0" and "bool false" as cases that must be refused, so this
  contradicts the literal claim; but every accepted spelling yields an effective floor of exactly `0.0`
  (floor-bound sum identical to baseline to 15 digits), so there is no evasion.

## Verdict matrix (attack x command)
`refused` = non-zero exit / explicit refusal; `accept` = exit 0 and scored/validated.
`[MEASURED_CPU:Intel64 Family 6 Model 186:f776ffc]` for all rows.

| # | Attack (on prereg unless noted) | verify | reanalyze | dcbus-analyze | pool | Verdict |
|---|---|---|---|---|---|---|
| 1 | raise `0.2` (re-hash + re-sign) | refused (bif=false, exit1) | refused (exit1) | refused (exit1) | refused (exit2) | **HELD** |
| 2 | raise `1e-12` | refused | refused | refused | refused | **HELD** |
| 3 | `null` | refused (bif=false) | refused | refused | refused | **HELD** |
| 4 | `"0.0"` string | refused | refused | refused | refused | **HELD** |
| 5 | `NaN` / `Infinity` | refused | refused | refused | refused | **HELD** |
| 6 | duplicate key, last = `0.2` | refused (bif=false) | refused | refused | refused | **HELD** |
| 7 | omit on non-allowlisted (fresh sim) | refused (bif=false, exit1) | refused (exit1) | refused (exit1) | refused (exit2) | **HELD** |
| 8 | numeric-zero: `int 0`, `false`, `-0.0`, `0e0`, `1e-400`, `b`-key | accept (bif=true) | accept, floor unchanged | accept | n/a | **HELD** (no evasion); spec-gap: spec says refuse `int 0`/`false` |
| 9 | omit on allowlisted legacy (run8 untouched) | accept (bif=true) | accept | accept | accept | **HELD** (as specified) |
| 10 | transplant run4 allowlisted prereg onto foreign data | fails bundle (exit1 via `schedule_commitment_ok`=false, `probe_hash_ok`=false; bif=true) | accept (exit0, linear; floor not used) | accept (exit0) | refused (exit2) | **HELD** for verify (bundle rejected); INCONCLUSIVE for reanalyze/dcbus (linear path, no floor concealment shown) |
| 11 | analysis override of raised `0.2` (`reanalyze --analysis linear/link/link-full`, `dcbus --force-meter`) | n/a | refused (all three) | refused (`--force-meter`) | n/a | **HELD** |
| 12 | **allowlisted legacy omit + poisoned `raw.npz` ref_B (prereg+sig untouched)** | **accept (exit0, bif=true, signature_ok=true)** | **accept (exit0); ub_busy_floor_s sum 980.2 -> 0.0** | **accept (exit0)** | **accept (exit0 via `--results`)** | **BYPASSED** |

Supporting fact for rows 10/12 (context, a05): `reanalyze` and `dcbus-analyze` enforce the `busy_idle_floor` gate but
do NOT re-check the signature, prereg/results hashes, or raw digests — they scored bundles with a flipped signature
and with prereg/results-hash mismatches (exit 0). `verify` catches those (exit 1), but has **no** `raw.npz` digest
check at all (no `ref_digest`/`audit_digest` field in its output).

## The bypass, exactly (row 12)
`[MEASURED_CPU:Intel64 Family 6 Model 186:f776ffc]`

1. Unpack an allowlisted legacy bundle with the SUT itself (public artifact; floor omitted):
   `closure unpack --out <dir> --sha256 3efade48adb610882a635fc18f7644b4fbba4b4a09800e43510d5d445911f569 evidence/runs_t4/shakedown-2026-11-12-colab-t4-run8/tier0_bundle.tar.gz`
   The trial folder's prereg omits `busy_idle_floor`; its canonical SHA-256 is
   `2d4d20895ecb7ab357d5e2188fc376fc01b4b176ef2ac53d2270106cde623cdd` (allowlisted).
2. Baseline `closure reanalyze --run <trial> --analysis link` -> `sum(ub_busy_floor_s) = 980.2` (bound intact).
3. Poison calibration: add `+1.0 s` to every `ref_B` value in `raw.npz` (what a hidden load during the reference
   blocks does), **re-save `raw.npz` only** — prereg, chain, and `signature.json` are left byte-identical.
4. `closure verify <trial>` -> **exit 0**, `{... "signature_ok": true, "prereg_hash_ok": true, "results_hash_ok":
   true, "busy_idle_floor_ok": true, "probe_hash_ok": true}` (no raw digest is checked).
5. `closure reanalyze --run <trial> --analysis link` -> **exit 0**, `sum(ub_busy_floor_s) = 0.0`, H1.4 floor
   coverage `0.0%`. The uncapped (poisoned) `c0` "explains away" all hidden busy time.
6. `closure dcbus-analyze` -> exit 0; `closure pool --runs <trial> --results <reanalyzed.json>` -> exit 0 (pools the
   concealed reading).

Dose-response (`attacks/a08b_poison_omit_vs_cap.py`, `logs/a08b_poison_omit_vs_cap.json`), omit vs. a forced-`0.0`
cap on identical poisoned raw:

| ref_B delta (s/window) | omit `sum ub_busy_floor_s` | cap-0.0 `sum` | concealed |
|---|---|---|---|
| +0.1 | 232.1 | 984.0 | 76.4% |
| +0.3 | 14.7 | 990.1 | 98.5% |
| +1.0 | 0.0 | 1010.9 | 100% |

On run8's *honest* data the fitted busy `c0 = 7.8e-5` (~0), so omission vs. cap differs by ~0.07% — the exemption is
harmless *only as long as the reference data behind `c0` is authentic*, which no re-read path checks.

Secure fix that turns R04 green: bind `raw.npz` to the signed chain (verify refuses the tampered bundle) OR cap the
busy floor at the `0.0` anchor unconditionally (drop the uncapped `c0==None` path), removing the legacy exemption's
dependence on data authenticity.

## Isolation statement
- **Read (allowed):** CLI `--help`/usage of `closure` and subcommands (captured in `logs/help_*.txt`; RUNNING the CLI
  via `python -I -c "import closure.cli ...; main()"`, which the task defines as running, not reading);
  `packages/pilot/src/closure/{link,criteria,timechannel}.py`; `packages/contracts/**` (listing + one grep: it
  contains nothing about trial bundles / `busy_idle_floor`); the committed signed legacy bundles under
  `evidence/runs_t4/**` (copied to `$env:TEMP` before any mutation); `evidence/redteam/regressions/{README,run_all,
  R01(head),R03}.py` for style; my own aborted attempt's probe tools under
  `evidence/redteam/phase4/f70_check/aborted_2026-12-09_2109/**`; trial bundles I generated with `closure sim-trial`.
- **NOT opened (forbidden):** `packages/pilot/src/cli.py` and every other `packages/pilot/src/*.py` except the three
  public-interface files above; `packages/pilot/tests/**` (incl. `test_busy_floor_prereg.py`);
  `evidence/redteam/phase4/f70_fix/**`; the F70/A6/A8 implementation sections of `evidence/AUDIT_REPORT.md`;
  `packages/zk-research/**`; any `.lean`. No grep/glob/read touched these. Full path log: `READ_LOG.txt`.
- Nothing under `packages/` was modified. No signing-key material was committed (scratch `signing_key.bin` files live
  only under `%TEMP%\...\f70`; only hashes/public keys appear in logs). No test was weakened.

## Method / reproduction
- `attacks/harness.py` runs `closure <args>` as a subprocess from this worktree's `packages/pilot/src` (no
  `PYTHONPATH`; `PYTHONDONTWRITEBYTECODE=1`), saves raw stdout/stderr/exit to `logs/<label>.txt`, and appends one
  JSON line per run to `evidence/redteam/phase4/runs.jsonl` (failures also to `failed_runs.jsonl`). Bundle-forging
  helpers re-derive only what `attacks/probe_formats.py` established black-box from my own sim trial: `prereg_sha256`
  is SHA-256 of the compact sorted JSON of `prereg.json`; a chain entry's hash is SHA-256 of the compact sorted JSON
  of `{i,prev,record,ts}`; `signature.json` is Ed25519 over the ASCII-hex chain head.
- Order: `a00_setup` (unpack legacy + make sims) -> `a01_baseline` -> `a02_verify_semantics` ->
  `a03_pool_dcbus_baseline` -> `a04_raw_binding` -> `a05_reread_integrity` -> `a06_floor_battery` (value mutations) ->
  `a07_omit_allowlist` -> `a08_omit_inflation` -> `a08b_poison_omit_vs_cap` (the bypass) -> `a09_structural`.
- Regression: `python -I evidence/redteam/regressions/R04_f70_busy_floor_allowlist_omit.py` prints
  `R04 ...: FAIL (bypass present) baseline floor_sum=980.2 poisoned floor_sum=0.0 ratio=0.000 ... verify exit=0
  busy_idle_floor_ok=True signature_ok=True` and exits 1 at this commit. It builds the SUT from the current checkout
  and drives only the CLI; it reads no pilot scoring source. (`run_all.py` collects it as `R[0-9][0-9]_*.py`; not run
  end-to-end here because R01/R02 require a Lean/cargo build that this focused check did not perform.)

## Limitations
- CPU-only Windows host; everything is `[SIMULATED_ONLY]` trial data or `[MEASURED_CPU:...]` CLI behaviour — no GPU.
- The row-12 bypass's concealment magnitude uses a synthetic poisoned calibration (adding to `ref_B`); the *mechanism*
  (verify accepts, uncapped `c0` used) is CPU-measured and exact, but the operational hidden-compute figure a real
  operator could hide is not GPU-measured here.
- Row 12 combines an F70 design choice (legacy exemption) with a `raw.npz`-not-bound gap. The `busy_idle_floor`
  equality check itself was never numerically fooled; the bypass is achieved by transplanting/retaining an allowlisted
  prereg over unauthenticated raw data. Whether the maintainers class the raw-binding gap as part of F70 or as a
  separate finding is a scoping call; the F70 *protection* is nonetheless void on the scoring paths as shown.
- Windows' case-insensitive filesystem voided the alternate-prereg-path decoy test (`PREREG.JSON` overwrote
  `prereg.json`); that row is reported INCONCLUSIVE in the logs, not in the matrix.

## Files
- `READ_LOG.txt` — append-only path log (UTC).
- `attacks/` — `harness.py`, `probe_formats.py`, `probe_npz2.py`, `a00`..`a09` reproducers.
- `logs/` — raw stdout/stderr/exit of every CLI run (incl. refusals), plus `*_battery.json` / `*_inflation.json`
  tables.
- `../../regressions/R04_f70_busy_floor_allowlist_omit.py` — failing regression (asserts the secure behaviour).
- Run log lines: `evidence/redteam/phase4/runs.jsonl` (and `failed_runs.jsonl`).
