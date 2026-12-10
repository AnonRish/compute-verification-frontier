# Track 4 hardware pre-registration, version 3: the Side Channel Cloud H100/H200 kit

| Field | Value |
|---|---|
| Status | **OPEN_UNTESTED_ON_GPU**. Nothing below has run on a GPU. No GPU exists in this environment, and Modal is excluded |
| Frozen | **Not yet.** `evidence/track4_hw/FREEZE_v3.json` does not exist when this file is written. The orchestrator writes it after an independent red-team check of the F70/F76 fix, with the SHA-256 of every file listed in V3.1 and the commit they are frozen at. The kit (`scripts/sidechannel/kit.py`, `FREEZE_FILE`) already points at `FREEZE_v3.json`, so until that file exists its preflight finds "FREEZE_v3.json missing" and refuses a real run (exit 6; override `--allow-unfrozen`, recorded: exploratory) |
| Supersedes | `PREREGISTRATION_v2.md` + `FREEZE_v2.json` (v2, Step 5 closure), and through them v1. All are kept unchanged. No run was made under v2 or v1: the only run folder, `runs/20261209T202503Z-DESKTOP-7KRFGJH/`, is v1's no-GPU refusal (exit 3) and ran nothing on a GPU. A run under this kit from the freeze on is read under v3 |
| Why a v3 | `evidence/AUDIT_REPORT.md`, Step 5 re-audit: F70 (R04 FAIL through the legacy allow-list), F76 (no re-read path checked `raw.npz` against the signed chain), K36 / F79 (wording of v2's V2.2), A7 (any fix to F70 or F76 changes the frozen `cli.py`, so it needs v3 and `FREEZE_v3.json` before any GPU data) |
| One command | `bash scripts/run_sidechannel_cloud.sh` (`--dry-run` prints the plan and a read-only preflight) |

Everything in v2 (and, through v2, v1 sections 1 to 7) applies unchanged except where a section below says otherwise:
the steps, hypotheses H1.x / H2.x / H4.x / HD.x / H5.x, decision rules, thresholds (`COVER_MIN` 95%, 3 x alpha, the
95% detection rules, `FPR_TIMES_ALPHA`), sample sizes, power, analysis plan, stop rules and scope. No hypothesis,
threshold or criterion changes. The changes are listed here, in full.

## V3.1 Files to pin (FREEZE_v3.json, to be written by the orchestrator)

v2's ten files, with this document in place of `PREREGISTRATION_v2.md`, plus the module the integrity check lives in.
Eleven files:

| file | role |
|---|---|
| `evidence/track4_hw/PREREGISTRATION_v3.md` | this document (replaces `PREREGISTRATION_v2.md`) |
| `scripts/run_sidechannel_cloud.sh` | the one command (comments and help now name v3) |
| `scripts/sidechannel/kit.py` | preflight (it checks `FREEZE_v3.json`), step records, `busy-idle` (now runs `closure verify` first), manifests |
| `scripts/sidechannel/gemm_determinism.py` | step 4 (unchanged since v2) |
| `packages/pilot/src/closure/hw/attackload.py` | step 5's GPU attack loads (unchanged since v2) |
| `packages/pilot/src/closure/timechannel.py` | the attack policies step 5 runs (unchanged since v2) |
| `packages/pilot/src/closure/link.py` | the link analysis: conformal flags and the H1.4 floor bound with the Step 4.4 anchor (unchanged since v2) |
| `packages/pilot/src/closure/trial.py` | trial design, calibration, scoring, `TrialConfig.busy_idle_floor`; the results record now also signs `raw_npz_sha256` |
| `packages/pilot/src/closure/cli.py` | `tier0`, `criteria`, `verify`, `reanalyze`, `pool`, `dcbus-analyze`, `drift`, `physics`; the shared integrity check `_bundle` / `_require_bundle`; `busy_floor_problem` and `LEGACY_FITTED_FLOOR` |
| `packages/pilot/src/closure/criteria.py` | the H1.1 to H1.4 decision rules (unchanged since v2) |
| `packages/pilot/src/closure/evidence.py` | **new in the freeze**: `raw_npz_check` (raw.npz against the chain's signed digests), `array_digest`, `Chain`, `Signer`, `verify_sig` |

No other module is on the read path that changed: `drift.py` and `physics.py` are called only after `cli.py`'s check
(and are unchanged). The rest of the `closure` package is pinned by the git commit that `preflight.json` records and by
the clean-tree check (exit 5), not by hash, as in v2.

## V3.2 What changed in the scoring code since v2, and how it is read

- **Bundle integrity on every read path (AUDIT_REPORT F76).** One function in `cli.py`, `_bundle`, checks a finished
  trial folder; `evidence.raw_npz_check` does the raw-data part. It checks:
  - the hash chain, and the Ed25519 signature over its head;
  - the schedule (and order) commitments; for a trial calibrated first, that `prereg.json`'s `calibration_head` is
    the chain's calibration record (new: `calibration_head_ok`);
  - the prereg and results hashes the chain records;
  - `raw.npz` against the per-array digests the chain signs (`ref_digest`, `audit_digest`: X, E, B, t0, and lev when
    an analysis reads it), recomputed from the file; a signed array that is missing, a digest the chain lacks, a
    digest that does not match, an array name `trial.py` never writes, a duplicate name, or a file that cannot be
    read without pickles, each fails it (new: `raw_digest_ok`, and `raw_digest` says why);
  - for trials written from this version on, the SHA-256 of the `raw.npz` file, which `trial.py` now signs in the
    results record (`raw_npz_sha256`). It binds the arrays the per-array digests leave out: warm-up windows, `hid`,
    `hs` (the counted hidden seconds that H1.4 and H4.1 are scored against) and `lev` when no analysis reads it.
    It is **required**: a chain whose results record lacks it fails `raw_digest_ok`, except the exact legacy bundles
    of T4 runs 3 to 8, whose file hash `LEGACY_FITTED_FLOOR` pins instead (added at `092398d` after the red-team
    check `evidence/redteam/phase4/f76_check/` found a chain without it accepted: B1, regression R05);
  - the busy-floor anchor (below) and the probe's seal and hash, as before.
- **Who applies it.**
  - `verify` reports every check and fails (exit 1) on any of them.
  - `reanalyze`, `dcbus-analyze`, `criteria` and `drift` refuse (exit 1, "refusing: ... fails `closure verify` (...)")
    before reading any data. An unsigned folder (no `signature.json`, as `run_trial(..., signer=None)` writes) is read
    with a warning; a `signature.json` that is present must verify. A tier0 or kit trial is always signed.
  - `pool` refuses (exit 2) any trial that fails, unsigned ones included. Its `--results` file is bound: the signed
    `results.json` is bound by the results hash; any other file must be a `closure reanalyze` reading, which `pool`
    re-derives from the verified raw data and refuses unless the file is exactly that reading. A hand-made file is
    refused.
  - `physics` is a diagnostic that decides nothing; it reads a failing folder with a warning (an existing test reads
    an edited folder with it).
  - `kit.py busy-idle` (step 1b) runs `closure verify` on the trial first and refuses (exit 2) if it fails.
- **Legacy exemption tightened (AUDIT_REPORT F70, R04).** A `prereg.json` without `busy_idle_floor` is accepted only
  with the exact bundle of one of the six signed T4 runs 3 to 8 (`cli.LEGACY_FITTED_FLOOR`): the canonical SHA-256 of
  its `prereg.json` and of its `results.json` (compact sorted JSON, the form the chain signs), the SHA-256 of its
  `raw.npz` file bytes, and its Ed25519 public key, all as in the committed bundles under `evidence/runs_t4/`, and a
  signature that verifies. A legacy pre-registration on any other raw data, results or key is refused. Before this,
  the exemption was keyed on `prereg.json` alone (v2 V2.2, "by canonical hash"), and R04 scored poisoned reference
  data with the fitted floor. All six legacy chains carry `ref_digest` and `audit_digest`, and all match their
  `raw.npz`, so no legacy run needs any other path through the raw-data check.
- **Reading of v2's V2.2 (K36 / F79), restated.** A value is accepted when it compares equal to `0.0` in Python
  (`0`, `false`, `-0.0`, `0e0` and `1e-400` are accepted, and score exactly as 0.0, so there is no evasion). Anything
  else, a missing field or `null` is refused, except for the six exact legacy bundles above.
- **The floor value is reported.** `verify` prints `busy_idle_floor` (the value, or `"omitted"` for a legacy bundle)
  and `busy_idle_floor_basis`; `criteria` applies the gate (it refuses a folder that fails it) and prints both.
- **What this changes in a run's reading: nothing, for an honest run.** The signed T4 runs 3 to 8 re-read as signed
  (`tests/test_runs_on_record.py`), and a fresh trial passes. The checks only refuse folders whose data are not the
  signed data.

## V3.3 Stop rule added (no threshold changes)

To v1 section 5, add: a trial folder that fails `closure verify` is not scored. `criteria`, `reanalyze`,
`dcbus-analyze` and `kit.py busy-idle` refuse it (the step is RAN with a non-zero exit, and the log says why), and the
hypotheses it would decide are **not decided**. This is a consequence of the integrity check, not a new decision rule:
before v3 such a folder could be scored without any check (F76).

A trial whose analysis stopped before `results.json` was written is also refused by `reanalyze` now (there is no
signed results record to check). Its `raw.npz`, chain and schedule reveal stay in the run folder; it is reported and
decides nothing, as v1 section 5 says of an interrupted trial.

## V3.4 Trust assumptions, stated

- **The signer's key.** A fresh trial's key is generated in the run folder (`signing_key.bin`, moved out by `kit.py
  keys`). No registry pins it, so `verify` shows that a folder is internally consistent and signed by the key in its
  own `signature.json`, not by whom. Someone able to rewrite a folder can rebuild its chain over edited data and sign
  it with a new key; nothing in the repository refuses that for a new trial. What binds a kit run to the hardware
  session is outside the folder: the run's `MANIFEST.sha256` and the published bundle hash, and the OpenTimestamps
  proof of `prereg.json` when one is made. Only the six legacy keys are pinned (in `LEGACY_FITTED_FLOOR`).
- **The operator.** The integrity check protects stored evidence after signing. It does not limit what an operator
  who controls the measurement can do before signing (the R03 family, TA-BUSY), as in v2.

## V3.5 Analysis plan

Unchanged from v2 (V2.5). Every hypothesis is read only from folders that pass `closure verify`; the verify output
(with `raw_digest_ok` and `busy_idle_floor`) is quoted with the reading as `[MEASURED_HW:<gpu>:<commit>]`.
