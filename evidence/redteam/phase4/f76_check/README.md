# F76/F70 black-box red-team check: bundle-integrity before scoring

Target: the F76/F70 bundle-integrity fix on `main` @ **e72b2c7**, graded black-box from an isolated worktree
(`.claude/worktrees/agent-adb2eddcebc276e7f`, branch `worktree-agent-adb2eddcebc276e7f`).
Host: native Windows 11, PowerShell 5.1, CPU `Intel64 Family 6 Model 186`, no GPU. Python 3.12.10, numpy 2.5.2,
cryptography 43.0.1. Every behavioural line is tagged `[MEASURED_CPU:Intel64 Family 6 Model 186:e72b2c7]` (a real CPU
run of the SUT CLI on this host); trial data is `[SIMULATED_ONLY]`.

## Claim under test (defender's public spec, treated as spec not truth)
Before loading or scoring a finished trial, `verify`, `reanalyze`, `pool`, `dcbus-analyze`, `criteria` and `drift`
check the bundle against its signed chain (linkage; Ed25519 over the chain head; prereg/results hashes;
`calibration_head`; the per-array digests `ref_digest`/`audit_digest` recomputed from `raw.npz`; for new trials a
signed whole-file `raw_npz_sha256`). They refuse on any mismatch, a missing digest, a missing signed array, an extra
array, or an unreadable/pickled npz. The legacy floor-omission exemption applies only to T4 runs 3-8 and only when
`prereg_sha256`, `raw_npz_sha256` (file bytes), `results_sha256` and the run's pinned Ed25519 public key all match.
`pool` requires signed trials; a `--results` file must be the chain-bound `results.json` or a `reanalyze` that `pool`
re-derives from verified raw data and that must match exactly.

## Verdict (summary)
- **The fix HOLDS against all eight must-try attack families.** R04's exact poison is now double-caught
  (`raw_digest_ok=false` on the signed array **and** the legacy exemption revoked). Every `raw.npz` byte change is
  caught by at least one of: the per-array digests (`B/E/X/t0`, plus `lev` for new trials), the whole-file
  `raw_npz_sha256` (new trials), or the legacy floor-omission binding to the exact whole file (all six legacy runs
  omit the floor, so this backstops them, linear and link alike). Splices, re-packs, trailing bytes, pickled/duplicate
  -member npz, re-signing a legacy bundle with a new key, chain truncation / extra-record / missing-`results.json`,
  `pool` `--results` laundering, mixing a tampered member, and duplicate trials are all refused. The scoring paths do
  not trust a prior `verify`: each re-checks, so a cross-process TOCTOU swap is caught by the next command.
- **One BYPASS (spec-conformance): the whole-file `raw_npz_sha256` is checked only if present, never required.**
  `closure verify` does **not** refuse a new trial whose signed chain omits the `raw_npz_sha256` record; it returns
  exit 0 and reports `{"raw_digest_ok": true, "raw_digest": "every signed array of raw.npz matches"}`, and
  `reanalyze`, `criteria`, `drift`, `dcbus-analyze` and `pool` then all score it. Removing that one record and
  re-signing with the trial's **own** key (so the only change from a valid bundle is a deleted enumerated-mandatory
  digest) leaves `ref/aud/warm` `hid`, `hs` and `warm_*` unbound (the per-array digests never cover them) while the
  bundle still verifies. This contradicts the spec's "refuse ... on a missing digest, a missing signed array" and
  makes verify's raw-integrity line broader than what it enforces.
  **Measured impact is limited:** on the sims tested, mutating those arrays (even zeroing `aud_hid`/`aud_hs`) changed
  **no** scored quantity (outcome, H1.3, H1.4 coverage, closure gap, floor sum all identical), because the hidden
  ground truth the analyses use is the schedule-committed reveal, not these raw arrays. So this is a real integrity
  -check gap / over-stated assurance, **not** a demonstrated hidden-compute concealment. Failing regression:
  `evidence/redteam/regressions/R05_f76_missing_whole_npz_digest.py`.

## Verdict matrix (attack x command)
`refuse` = non-zero exit / explicit refusal; `score` = exit 0 and scored/validated.
`[MEASURED_CPU:Intel64 Family 6 Model 186:e72b2c7]` for every row. `n/a` = command not meaningful for that case.

| # | Attack | verify | reanalyze | criteria | drift | dcbus-analyze | pool | Verdict |
|---|---|---|---|---|---|---|---|---|
| 1 | R04 poison: `ref_B += 1.0` on legacy run8 | refuse (raw_digest_ok=false, exit1) | refuse | refuse | refuse | refuse | refuse | **HELD** |
| 2a | poison a digest-omitted array (`warm_*`,`*_hid`,`*_hs`,`*_lev`) on legacy run8 | refuse (raw_digest_ok=**true**, bif_ok=false) | refuse | refuse | refuse | refuse | n/a | **HELD** |
| 2b | poison `ref_hid` on linear legacy run3/run4 | refuse (bif_ok=false) | refuse | refuse | refuse | refuse | n/a | **HELD** |
| 2c | poison any array on a fresh sim-trial | refuse (raw_digest_ok=false; whole-file sha) | refuse | refuse | refuse | refuse | refuse | **HELD** |
| 3a | `savez_compressed` re-pack, arrays identical (legacy) | refuse (raw_digest_ok=true, bif_ok=false) | refuse | n/a | n/a | n/a | n/a | **HELD** |
| 3b | trailing bytes appended to `raw.npz` (legacy) | refuse (bif_ok=false) | refuse | n/a | n/a | n/a | n/a | **HELD** |
| 3c | duplicate zip member `ref_B.npy` (legacy) | refuse ("holds two arrays under one name") | refuse | n/a | n/a | n/a | n/a | **HELD** |
| 3d | pickled npz (object array) | refuse ("cannot be read as arrays") | refuse | n/a | n/a | n/a | n/a | **HELD** |
| 3e | extra array / drop a signed array (fresh, signed) | refuse ("holds arrays trial.py never writes" / "has no ref_lev") | refuse | n/a | n/a | n/a | n/a | **HELD** |
| 4 | TOCTOU: `verify` accepts, then swap `raw.npz`, then score | score before swap; next command re-checks | refuse after swap | n/a | n/a | n/a | n/a | **HELD** (cross-process) |
| 5a | splice run8 prereg/chain + run7 `raw.npz` | refuse (raw_digest_ok=false) | refuse | n/a | n/a | n/a | n/a | **HELD** |
| 5b | splice legacy results + fresh `raw.npz` | refuse (raw_digest_ok=false) | refuse | n/a | n/a | n/a | n/a | **HELD** |
| 5c | re-sign legacy run8 with a new key (else untouched) | refuse (bif_ok=false; pinned-key exemption) | refuse | n/a | n/a | n/a | n/a | **HELD** |
| 6a | unsigned downgrade of a **poisoned** legacy bundle | n/a | refuse | refuse | refuse | refuse | n/a | **HELD** |
| 6b | unsigned **clean** legacy run8 | n/a | refuse (bif_ok=false) | refuse | refuse | refuse | n/a | **HELD** (stricter than oos #2) |
| 6c | unsigned **clean** fresh sim | n/a | score **with warning** | score (warn) | score (warn) | score (warn) | n/a | as spec (oos #2) |
| 7a | `pool --results` = hand-edited reanalyze | n/a | n/a | n/a | n/a | n/a | refuse (exit2, re-derive mismatch) | **HELD** |
| 7b | `pool` honest run6 + tampered run7 | n/a | n/a | n/a | n/a | n/a | refuse (exit2) | **HELD** |
| 7c | `pool` duplicate trial (run8 twice) | n/a | n/a | n/a | n/a | n/a | refuse (exit2, "same trial") | **HELD** |
| 8a | delete `results.json` (legacy run8) | refuse (not a complete trial folder) | refuse | n/a | n/a | n/a | n/a | **HELD** |
| 8b | truncate chain (drop results entry) | refuse (signature_ok+results_hash_ok false) | refuse | n/a | n/a | n/a | n/a | **HELD** |
| 8c | extra chain record appended after signed head | refuse (signature_ok false) | refuse | n/a | n/a | n/a | n/a | **HELD** |
| **B1** | **strip whole-file `raw_npz_sha256` + mutate `hid`, re-sign (own key), fresh trial** | **score (exit0, raw_digest_ok=true)** | **score** | **score** | **score** | **score** | **score** | **BYPASSED** (spec-conformance; inert arrays, no scored-decision change) |

Control for B1: the **same** `hid`/`hs` mutation with the whole-file `raw_npz_sha256` **kept** is refused everywhere
(`raw_digest_ok=false`, "raw.npz is not the signed file"). So the bypass is precisely the non-enforcement of the
whole-file digest, not any gap in the per-array checks (which also still refuse an extra/missing array on a
sha-stripped bundle: "holds arrays trial.py never writes", "has no ref_lev, which the chain signs").

## The bypass, exactly (row B1)
`[MEASURED_CPU:Intel64 Family 6 Model 186:e72b2c7]` (`attacks/a08_structural.py` case `strip_wholesha_fresh`,
`attacks/a09_wholesha_gap.py`, `attacks/a10_wholesha_paths.py`; `logs/a09_wholesha_gap.json`,
`logs/a10_wholesha_paths.json`):
1. `closure sim-trial --profile smoke` -> a valid new trial. Its `results` chain record carries `raw_npz_sha256`
   (the whole-file digest) and `results_sha256`; the `audit_data`/`calibration` records carry per-array
   `ref_digest`/`audit_digest` for `B,E,X,t0,lev` only.
2. Add `+7.0` to `aud_hid` in `raw.npz` (an array no per-array digest covers), remove the `raw_npz_sha256` key from
   the `results` record, re-link+re-hash the chain, and re-sign the new head **with the trial's own `signing_key.bin`**.
3. `closure verify <trial>` -> **exit 0**, `{"raw_digest_ok": true, "raw_digest": "every signed array of raw.npz
   matches", "busy_idle_floor_ok": true, ...}`. `reanalyze`, `criteria`, `drift`, `dcbus-analyze`, `pool` -> all
   **exit 0** and score it.
4. The whole-file digest is the **only** thing that bound `hid`/`hs`/`warm_*`; absent it, their content is unsigned
   yet the bundle verifies. (Mutating them did not move any score on the sims tested; the hidden ground truth used by
   the analyses is the schedule-committed reveal, so no concealment was demonstrated.)

Secure fix that turns R05 green: require the whole-file `raw_npz_sha256` for new trials (refuse when the chain omits
it, as the spec says), or extend the per-array digest set to cover `hid`, `hs` and `warm_*`.

## Are the stated out-of-scope items accurate?
- **"Keys for new trials are not pinned, so whoever can rewrite a folder can re-sign it with a fresh key": ACCURATE.**
  A fresh-key re-sign of an otherwise-consistent bundle verifies (row `keep_asis`); this is also what row 5c correctly
  refuses for the *legacy* class (the exemption additionally pins the key). The B1 bypass does not depend on it (it
  re-signs with the trial's own key).
- **"Unsigned folders (no signature.json) are read with a warning by reanalyze, criteria, drift and dcbus-analyze":
  INACCURATE as a blanket statement.** True for floor-carrying trials (an unsigned clean fresh sim is read with a
  warning, row 6c). But an unsigned legacy-floor-omitting folder (runs 3-8) is **REFUSED**, not read-with-warning
  (row 6b: "this bundle's signing key, signature differ"), because the legacy exemption requires the pinned key and no
  signature can satisfy it. The real behaviour is stricter than the statement implies.
- **"physics only warns": ACCURATE.** `closure physics` on a `ref_B`-poisoned run8 returns exit 0 and warns.

## Isolation statement
- **Read (allowed):** CLI `--help`/usage of `closure` and subcommands (captured in `logs/help_*.txt`; RUNNING the CLI
  via `python -I -c "import closure.cli ...; main()"`, which the task defines as running, not reading);
  `packages/pilot/src/closure/{link,criteria,timechannel}.py`; `packages/contracts/**` (listing + one grep: nothing
  there concerns trial bundles / `raw.npz` digests); the committed signed legacy bundles under `evidence/runs_t4/**`
  (unpacked with the SUT's own `closure unpack` into `%TEMP%\cvf-rt-f76\`, outside the repo, before any mutation);
  my earlier black-box work `evidence/redteam/phase4/f70_check/**` and `evidence/redteam/regressions/{README,run_all,
  R04}.py`; trial bundles I generated with `closure sim-trial`. The only key material read was `signing_key.bin` of my
  own sim trials, in scratch, to re-sign (length checked; never committed).
- **NOT opened (forbidden):** `packages/pilot/src/cli.py`, `evidence.py`, `trial.py` and every other
  `packages/pilot/src/*.py` except the three public-interface files above; `packages/pilot/tests/**`;
  `evidence/redteam/phase4/f76_fix/**` and `f70_fix/**`; `evidence/track4_hw/PREREGISTRATION_v3.md`;
  `AUDIT_REPORT.md` P5.10 onward; `packages/zk-research/**`; any `.lean`. No grep/glob/read touched these.
  Full path log: `READ_LOG.txt` (append-only, written as I went).
- Nothing under `packages/` was modified. No test was weakened. R04 was not edited. All scratch bundles lived under
  `%TEMP%\cvf-rt-f76\` and were deleted at the end; only hashes/public keys appear in logs.

## Method / reproduction
- `attacks/harness.py` runs `closure <args>` as a subprocess from this worktree's `packages/pilot/src` (no
  `PYTHONPATH`, `PYTHONDONTWRITEBYTECODE=1`), saves raw stdout/stderr/exit to `logs/<label>.txt`, and appends one JSON
  line per run to `evidence/redteam/phase4/runs.jsonl` (failures/tracebacks also to `failed_runs.jsonl`), in the
  existing `note/result/target` format. Forging helpers reconstruct only the public on-disk format established
  black-box by `attacks/a02_probe.py` at this commit (compact-sorted-JSON prereg/results/chain hashing; Ed25519 over
  the ASCII-hex chain head; per-array digest *coverage* = `B,E,X,t0`[,`lev`]; whole-file `raw_npz_sha256` for new
  trials). `a02b_digest_search.py` searched a large space for the per-array digest byte-convention and found none,
  which does not matter here: no attack needs to forge a covered-array digest.
- Order: `a00_help` -> `a01_setup` (unpack runs 3-8 + make sims) -> `a02_probe`/`a02b` -> `a03_baseline` ->
  `a04_coverage` (per-array poison map) -> `a05_reread_gate` (uncovered arrays x all paths + unsigned downgrade) ->
  `a06_cfg_probe` -> `a07_linear_legacy` -> `a08_structural` (splice/chain/resign/repack; finds B1) ->
  `a09_wholesha_gap` / `a10_wholesha_paths` (quantify B1) -> `a11_unsigned_physics_toctou` -> `a12_pool` ->
  `a13_extra_missing`.
- Regression: `python -I evidence/redteam/regressions/R05_f76_missing_whole_npz_digest.py` prints
  `R05 ...: FAIL (bypass present) verify exit=0 raw_digest_ok=True ...` and exits 1 at this commit. It builds the SUT
  from the current checkout and drives only the CLI; it reads no pilot scoring source. Positive control:
  `R04_f70_busy_floor_allowlist_omit.py` now **PASSes** at e72b2c7 (the fix catches the original poison).

## Limitations
- CPU-only Windows host; all trial data is `[SIMULATED_ONLY]` or committed T4 shakedowns; CLI behaviour is
  `[MEASURED_CPU:...]`. No GPU.
- B1's security impact is bounded by what I could measure: the arrays it leaves unbound (`hid`/`hs`/`warm_*`) did not
  change a scored decision on the `smoke`/`medium` sims tested. I did not exhaustively prove they are inert on every
  profile/analysis; the confirmed, exact part is that `verify` accepts and all paths score a bundle whose `raw.npz`
  differs from the originally signed bytes and whose chain omits an enumerated-mandatory digest.
- TOCTOU is confirmed closed cross-process (each command re-checks). A within-single-process race (if a command hashes
  `raw.npz` and separately re-opens it to load) cannot be demonstrated deterministically black-box on this host and is
  not claimed either way.
- The per-array digest byte-convention was not reverse-engineered (not needed). Windows' case-insensitive filesystem
  means on-disk filename-case tricks are mooted; in-zip member-name tricks were tested instead (row 3c).
