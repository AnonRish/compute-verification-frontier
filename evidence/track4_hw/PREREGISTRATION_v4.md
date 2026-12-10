# Track 4 hardware pre-registration, version 4: the Side Channel Cloud H100/H200 kit

| Field | Value |
|---|---|
| Status | **OPEN_UNTESTED_ON_GPU**. Nothing below has run on a GPU. No GPU exists in this environment, and Modal is excluded |
| Frozen | In `evidence/track4_hw/FREEZE_v4.json`, written after the full pilot pytest runs (Windows, then WSL) and `run_all.py` (R01-R06) pass at the fix commit. It holds the SHA-256 of every file listed in V4.1 and the commit they are frozen at. The kit (`scripts/sidechannel/kit.py`, `FREEZE_FILE`) points at `FREEZE_v4.json`; until that file exists its preflight refuses a real run (exit 6; override `--allow-unfrozen`, recorded: exploratory) |
| Supersedes | `PREREGISTRATION_v3.md` + `FREEZE_v3.json` (v3), and through them v2 and v1. All are kept unchanged. No run was made under v3, v2 or v1 (the only run folder, `runs/20261209T202503Z-DESKTOP-7KRFGJH/`, is v1's no-GPU refusal, exit 3). A run under this kit from the freeze on is read under v4 |
| Why a v4 | `evidence/AUDIT_REPORT.md`, Step 5 final sign-off: F89 (FAIL). v3 V3.2 says the signed whole-file `raw_npz_sha256` is "required", but the frozen code only required the key: `"raw_npz_sha256": null`, re-signed with the trial's own key, passed `closure verify` and was scored. The fix changes the frozen `cli.py` and `evidence.py`, so it needs v4 and `FREEZE_v4.json` before any GPU data |
| One command | `bash scripts/run_sidechannel_cloud.sh` (`--dry-run` prints the plan and a read-only preflight) |

Everything in v3 (and, through v3, v2 and v1 sections 1 to 7) applies unchanged except where a section below says
otherwise: the steps, hypotheses H1.x / H2.x / H4.x / HD.x / H5.x, decision rules, thresholds (`COVER_MIN` 95%,
3 x alpha, the 95% detection rules, `FPR_TIMES_ALPHA`), sample sizes, power, analysis plan, stop rules (incl. v3 V3.3),
trust assumptions (v3 V3.4) and scope. No hypothesis, threshold or criterion changes. The change is listed here, in full.

## V4.1 Files to pin (FREEZE_v4.json)

v3's eleven files, with this document in place of `PREREGISTRATION_v3.md`:

| file | role |
|---|---|
| `evidence/track4_hw/PREREGISTRATION_v4.md` | this document (replaces `PREREGISTRATION_v3.md`) |
| `scripts/run_sidechannel_cloud.sh` | the one command (comments and help now name v4) |
| `scripts/sidechannel/kit.py` | preflight (it checks `FREEZE_v4.json`), step records, `busy-idle` (runs `closure verify` first), manifests |
| `scripts/sidechannel/gemm_determinism.py` | step 4 (unchanged since v2) |
| `packages/pilot/src/closure/hw/attackload.py` | step 5's GPU attack loads (unchanged since v2) |
| `packages/pilot/src/closure/timechannel.py` | the attack policies step 5 runs (unchanged since v2) |
| `packages/pilot/src/closure/link.py` | the link analysis and the H1.4 floor bound with the Step 4.4 anchor (unchanged since v2) |
| `packages/pilot/src/closure/trial.py` | trial design, calibration, scoring; signs `raw_npz_sha256` in the results record (unchanged since v3) |
| `packages/pilot/src/closure/cli.py` | the shared integrity check `_bundle` / `_require_bundle` (changed: V4.2), `busy_floor_problem`, `_legacy_exact`, `LEGACY_FITTED_FLOOR` |
| `packages/pilot/src/closure/criteria.py` | the H1.1 to H1.4 decision rules (unchanged since v2) |
| `packages/pilot/src/closure/evidence.py` | `raw_npz_check` (changed: V4.2), `array_digest`, `Chain`, `Signer`, `verify_sig` |

## V4.2 What changed in the scoring code since v3, and how it is read

- **The signed file hash must be a real hash of this file (AUDIT_REPORT F89, regression R06).** v3 V3.2's "required"
  now holds for the value, not only the key:
  - `evidence.raw_npz_check` refuses a results record whose `raw_npz_sha256` is present but is not a string of exactly
    64 lower-case hex digits (`null`, a number, an empty or short string, upper case, non-hex characters), and, as in
    v3, one that is a well-formed hash of a different file;
  - `cli._bundle` requires, for every trial except the exact legacy bundles of T4 runs 3 to 8 (`_legacy_exact`: prereg,
    raw.npz file, results and pinned key, as in v3), a signed `raw_npz_sha256` that is such a hash AND equals the
    SHA-256 of the `raw.npz` being read. Anything else fails `raw_digest_ok`, so `verify` fails (exit 1) and
    `reanalyze`, `dcbus-analyze`, `criteria`, `drift` and `pool` refuse, as v3 V3.2 describes.
- **What this changes in a run's reading: nothing, for an honest run.** `trial.py` writes the hash as
  `sha256_hex(...)`, which is 64 lower-case hex digits; the six legacy bundles carry no such key and are unaffected.
  The check only refuses folders whose signed record does not bind the file.

## V4.3 Analysis plan

Unchanged from v3 (V3.5). Every hypothesis is read only from folders that pass `closure verify`; the verify output
(with `raw_digest_ok` and `busy_idle_floor`) is quoted with the reading as `[MEASURED_HW:<gpu>:<commit>]`.
