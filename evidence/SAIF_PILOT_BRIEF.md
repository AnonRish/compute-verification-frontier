# Pilot discussion brief for Secure AI Futures (SAIF): checking compute-allocation reports against measurements

**Status: a draft for discussion. It has not been sent.**

It was written from `evidence/` at `65199edb01939da4d292542e41c92bd098ae6e39` (Phase 6 audit, 2026-12-10). Read it with `AUDIT_REPORT.md` (section "Phase 6 audit") and `benchmarks/BENCHMARK_READINESS.md`.

**How the numbers are labelled.** Every measured or simulated number carries its epistemic tag. The dates in section 1 are statements about a bill, as two secondary sources describe it. They are not measurements. **No number in this brief comes from a GPU run of this phase's work.**

## 1. Context: California SB 27 (not enacted; secondary sources only)

**Status of the bill.** SB 27, the "Keeping Human Control of AI Act", was introduced around 7-8 December 2026. It is not enacted, and the draft has blanks. The official bill page returned HTTP 403 and was not read. The dates below are copied from `APPLY_FOR_COMPUTE.md` (Phase 4 update and later sign-offs), which cites the two sources.

**The provisions those sources describe:**
- **April 1, 2027:** a cap on the share of a very large frontier developer's compute used for covered R&D, plus a deployment lag.
- **May 5, 2027:** monthly compute-allocation reports ("frontier visibility reports"). Each covers total compute used for serving customers, for covered safety and security work, for covered R&D and for other activities, including third parties. Each developer chooses and discloses its own methodology.
- **October 1, 2028:** independent verification. Until then the reports are self-reported.

Neither source mentions hardware-based verification. This brief claims no policy impact, and it is not a legal reading of the bill.

## 2. The question a pilot would test

Can a monthly allocation report be checked against measurements that the reporting party does not control? Three parts of this repository bear on that. All of them are early-stage.

| Part | What it does | Where |
|---|---|---|
| GPU workload accounting | Attributes a GPU's energy and busy time to the work it declares, and bounds the remainder. A one-command H100/H200 kit, pre-registered and frozen by hash (v4, 11 files) | `packages/pilot`; `scripts/run_sidechannel_cloud.sh`; `track4_hw/PREREGISTRATION_v4.md`, `FREEZE_v4.json` |
| Report-level triage | Of the **independently metered** GPU-seconds, the share that ran whitelisted weights under an accepted verification with pinned evidence. It reports the unverified residual in GPU-seconds and as an upper bound on FLOPs | `benchmarks/verifier_challenge/auditor_triage.py` |
| Telemetry envelope and inspector | A vendor-neutral JSON wrapper in which every stream carries its SHA-256. Also a second, independent implementation of the trial-integrity checks | `benchmarks/verifier_challenge/edge_envelope.py`, `inspector.py` |

## 3. What the evidence shows today: CPU and simulation only

| Result | Tag |
|---|---|
| **No hardware pass.** None of the historical Tesla T4 shakedowns (runs 1-8) passed: runs 3-5 were underpowered, and runs 6-8 failed | `[MEASURED_HW:Tesla T4 (NVML only, spoofable):aeb765c/1437be4/8735b11]` |
| **Trial-folder integrity.** 15/15 binding attacks refused and 0/16 honest folders flagged, by the inspector | `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`, on `[SIMULATED_ONLY]` trials plus 6 committed T4 bundles |
| **Regressions.** R01-R06: 6/6 PASS. The last gap in the signed raw-data binding (a null file hash, F89) is closed | `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]`; R03 `[SIMULATED_ONLY]` |
| **Report triage.** 10/10 synthetic ledgers get their expected status. Rollouts disguised as chat traffic are missed (0/80) | `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`, `[SIMULATED_ONLY]` |
| **Hidden work co-run with declared work** (`mimic_overlap`) is detected at most 4/50 once chips differ in speed by 2%. The rate check's false-positive rate is shown only on its own corpus | `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`, `[SIMULATED_ONLY]` |
| **Locked clocks.** With locked clocks, co-running evades the busy-time bound: coverage 74.7% against the 95% required | `[SIMULATED_ONLY]` |
| **Memory-challenge reference** (an arena entry; open defect F99). At n = 1024 a prover that keeps no labels between commit and reveal passes the time deadline 10/10 | `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]` |

## 4. Disclosures that must accompany any discussion

1. **New-trial signing keys are not pinned: the foreign re-sign residual.**
   - `closure verify` shows that a trial folder is consistent with the public key in its own `signature.json`, not whose key that is. Anyone can recompute the file hash, rebuild the chain and re-sign a new trial with a fresh key, and it verifies.
   - Measured: a foreign re-sign is caught 0/1 without a pinned key, and 1/1 with `inspector.py --pin-key` `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]` (`[SIMULATED_ONLY]` trial).
   - Only a key known from elsewhere closes it: a registry, or the key in the pre-registration. Until then the binding to a hardware session is out of band (`MANIFEST.sha256`, a published bundle hash, a timestamp).
2. **Red-team isolation is by instruction only (AUDIT_REPORT A8).**
   - Red teams worked in a git worktree under written rules. The OS did not enforce them.
   - The Phase 6 red team's results exist only as the builder's transcription, with no red-team read log or run record. Its two confirmed breaks have committed reproducers; its "not broken" rows are statements, not evidence.
3. **TA-BUSY is unmeasured on any GPU.**
   - The busy-floor fix assumes that the GPU's busy counter reads 0 when no kernel runs, and that this reading can be attested.
   - The kit registers that reading as a step, but it has never run.
4. **Zero GPU runs of this phase's work.** Nothing from Phase 6 has run on a GPU: the F89 fix, the v4 freeze and the three benchmark adapters. The kit refuses to run without one (exit 3) `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:bcbf8ed]`.
5. **Also open:**
   - slope poisoning of the busy-time bound `[SIMULATED_ONLY]`;
   - the arena deadline (F99);
   - no public repository yet.

   The Canary problems this work targets (P018, P019, P022) remain **Blocked** on hardware.

## 5. A pilot we could run with a partner (a proposal; nothing is agreed)

1. **Hardware accounting.** Run the frozen v4 kit on an H100 and an H200, bare metal with root, with a DC-coupled power meter that is independent of the GPU. This would give the first hardware reading of energy and busy-time closure, the TA-BUSY readings (descriptive) and GEMM determinism. Every result is published whatever it shows, failures included.
2. **Pin the key before the run.** Register the kit's signing public key with the partner before any data exist. That closes the foreign re-sign residual for the pilot's own trials.
3. **Report triage on partner data.** Take an anonymised ledger excerpt and an independent meter export for the same period. Run the whitelist triage, and compare its verified share and unverified residual with what a self-reported allocation would say.
4. **An OS-isolated red team** re-attacks steps 1-3, and its logs are kept verbatim.

**What we would need:**
- hardware access with an independent meter;
- a reviewer outside this project;
- a named contact.

**What we commit to:**
- pre-register each step before access;
- keep every run, including failures;
- publish the bundles and the analysis whatever they show.

## 6. What this brief does not claim

- Any GPU result, or that TA-BUSY holds on any GPU.
- That any method here can verify an SB 27 report today, or will by the dates in section 1.
- That a new trial's signer is authenticated: keys are not pinned.
- That the red teams were isolated at OS level.
- Any policy impact, or any reading of the bill beyond the two secondary sources.

Contact: `<name>`, `<affiliation or "independent">`, `<contact>`. Fill these in, and link a public repository at a pinned commit, before sending.
