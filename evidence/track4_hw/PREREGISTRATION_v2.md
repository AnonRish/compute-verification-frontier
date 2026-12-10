# Track 4 hardware pre-registration, version 2: the Side Channel Cloud H100/H200 kit

| Field | Value |
|---|---|
| Status | **OPEN_UNTESTED_ON_GPU**. Nothing below has run on a GPU. No GPU exists in this environment, and Modal is excluded |
| Frozen | Step 5 closure pass, 2026-12-10. The SHA-256 of this file, of the kit, and of the scoring code it runs are in `evidence/track4_hw/FREEZE_v2.json`, with the commit they were frozen at. The kit (`scripts/sidechannel/kit.py`, `FREEZE_FILE`) checks `FREEZE_v2.json`. It refuses a real run when any pinned file differs (exit 6; override `--allow-unfrozen`, which is recorded and makes the run exploratory) |
| Supersedes | `PREREGISTRATION.md` + `FREEZE.json` (v1, Step 4.3), which are kept unchanged. No run was made under v1: the only run folder, `runs/20261209T202503Z-DESKTOP-7KRFGJH/`, is the no-GPU refusal (exit 3) and ran nothing on a GPU. A run under this kit from now on is read under v2 |
| Why a v2 | `evidence/AUDIT_REPORT.md` A7 / F65. v1 pinned the kit but not the scoring code (`link.py`, `trial.py`, `cli.py`, `criteria.py`), and v1's "base rules ... unchanged" stopped being true when Step 4.4 changed `link.py` and `cli.py` |
| One command | `bash scripts/run_sidechannel_cloud.sh` (`--dry-run` prints the plan and a read-only preflight) |

Everything in v1 sections 1 to 7 applies unchanged except where a section below says otherwise: the steps, hypotheses
H1.x / H2.x / H4.x / HD.x, decision rules, sample sizes, power, analysis plan, stop rules and scope. The changes are
listed here, in full.

## V2.1 Files pinned (FREEZE_v2.json)

| file | role |
|---|---|
| `evidence/track4_hw/PREREGISTRATION_v2.md` | this document |
| `scripts/run_sidechannel_cloud.sh` | the one command |
| `scripts/sidechannel/kit.py` | preflight (it checks `FREEZE_v2.json`), step records, `busy-idle`, manifests |
| `scripts/sidechannel/gemm_determinism.py` | step 4 |
| `packages/pilot/src/closure/hw/attackload.py` | step 5's GPU attack loads |
| `packages/pilot/src/closure/timechannel.py` | the attack policies step 5 runs |
| `packages/pilot/src/closure/link.py` | the link analysis: conformal flags and the H1.4 floor bound (with the Step 4.4 anchor) |
| `packages/pilot/src/closure/trial.py` | trial design, calibration, scoring, `TrialConfig.busy_idle_floor` |
| `packages/pilot/src/closure/cli.py` | `tier0`, `criteria`, `verify`, `reanalyze`, `pool`, `dcbus-analyze`; the F70 refusal |
| `packages/pilot/src/closure/criteria.py` | the H1.1 to H1.4 decision rules |

The rest of the `closure` package is pinned by the git commit that `preflight.json` records, and by the clean-tree
check (exit 5), not by hash.

## V2.2 What changed in the scoring code since v1, and how it is read

- **Busy-floor anchor, Step 4.4 (`link.py` `IDLE_FLOOR`, `trial.TrialConfig.busy_idle_floor = 0.0`; merge `95565d1`).**
  - The H1.4 / H4.1 floor time bound now uses `min(c0, 0)` for the busy curve's zero-work level. Before, it used the `c0` fitted on reference blocks that the operator runs.
  - The bound can only grow, so the change is more conservative. The conformal flags, thresholds and the energy floor are unchanged.
  - Trust assumption **TA-BUSY**: the busy counter reads 0 when no kernel runs, through a path the operator cannot forge (`evidence/redteam/RESIDUALS.md`).
- **Pre-registration downgrade refusal, F70 (`cli.py` `busy_floor_problem`; merge `6db93f9`).**
  - A trial whose `prereg.json` lacks `busy_idle_floor`, sets it to `null`, or sets it to anything but `0.0` is refused by `reanalyze`, `pool` and `dcbus-analyze`. `closure verify` reports `busy_idle_floor_ok`, so step 5's `attacks-verify` fails such a trial.
  - Only the six signed T4 shakedown runs registered before the anchor are exempt, by canonical hash.
  - `tier0` and `attackload` write `busy_idle_floor = 0.0` (the `TrialConfig` default).
- **v1's predictions (section 2 C) still stand.** The Step 4.3 sweep gives the same per-seed H1.4 outcomes, pooled coverage, flag rates and null false positives before and after the anchor (`evidence/redteam/phase4/blue_fix/compare.json`). All `[SIMULATED_ONLY]`; they decide nothing.

## V2.3 New step 1b and hypotheses H5.1, H5.2 (TA-BUSY; descriptive, decide nothing)

Step 1b runs `kit.py busy-idle <T1> --smi 00-preflight/nvidia-smi-q.txt --json-out 06-ta-busy/busy_idle.json` on the
tier0 trial. It is NOT_RUN when the trial wrote no `raw.npz`.

| id | question | reading |
|---|---|---|
| H5.1 | What does the busy counter read in the windows the verifier asked to be idle (requested level 0)? | From `busy_idle.json`, for the reference windows (`ref`) and for the audit windows with no hidden load (`aud`): window count, busy seconds in total and at most, the largest busy fraction, its 99th percentile, and the number of windows reading exactly 0. Reported, never a pass or a fail. Reading: idle busy time above 0 makes the anchored floor more conservative than the counter's true zero-work level (a looser bound), not less safe. H5.1 cannot show that the counter is unforgeable |
| H5.2 | Is the GPU in a confidential-computing mode whose device attestation could vouch for the counter path? | The `nvidia_smi_cc_lines` of `busy_idle.json`, quoted verbatim. The kit does **not** fetch or verify an NVIDIA attestation report (NOT_IMPLEMENTED). So H5.2 can report a mode, never "attested" |

Prediction stated before any GPU data exist: none for H5.1. The CPU simulator's trace model adds counter noise at
idle, so its numbers say nothing about a real H100/H200.

## V2.4 Not implemented, recorded as such in every run

The `steps.jsonl` of every run records these as NOT_IMPLEMENTED:
- **training-step replay**, as in v1;
- **`gpu-calibration-poisoning`**: R03 (always-on load in the reference blocks) and slope poisoning (the load paused at requested level 0) as GPU loads. `closure.hw.attackload` runs null and reference blocks honestly.

The simulated results of both attacks are in `evidence/redteam/phase4/` and `RESIDUALS.md`, all `[SIMULATED_ONLY]`.
Slope poisoning stays OPEN: H1.4 fails in 5 of 5 seeds in both clock regimes. Closing it needs a trusted per-unit busy cost, which is a hardware trust assumption not implemented here.

## V2.5 Analysis plan addition

To v1 section 4, add:
6. `06-ta-busy/busy_idle.json`: H5.1 and H5.2, quoted as `[MEASURED_HW:<gpu>:<commit>]` and labelled descriptive.

The other steps are unchanged.
