# Applying for compute: hardware access and benchmark pitches

- **Problem.** No hardware claim in this repository has been tested on a GPU. This file says what each request would
  run, for how long, and the stop criteria fixed before any GPU data exist.
- **Check the kit.** `bash scripts/run_sidechannel_cloud.sh --dry-run` (the plan and a read-only preflight; nothing
  runs on the GPU). The Lucid kits take `--dry-run` too.
- **Biggest ask.** One H100 and one H200, bare metal, with a DC-coupled power channel that the GPU does not control
  (section 1). No H100 or H200 has run any kit yet.

## 60-second summary

**Ask.**
- **Side Channel Cloud (section 1):**
  - one H100 and one H200, bare metal with root, for about 10 hours of exclusive time each: about 5 h 40 min for
    the closure trial and 3.4 h for the adaptive-load trial, plus the probe and determinism steps;
  - a DC-coupled, absolute power channel on the same GPU's supply, exported as `timestamp_s,power_w`.
- **SASH:** H200 hours under the Arena's rules.
- **Lucid Computing (Phase 8, sections 6 and 7 at the end):**
  - Research Access: one node of 8 H200 or H100 with confidential computing on;
  - Lab Access: 4 H100 or RTX PRO 6000 with wall power meters and 100G TAPs.
- **AISTOF (narrowed in Phase 8):** only multi-node NVLink or InfiniBand runs, and H200 hours beyond the other
  allocations. The DC meter, researcher time and red-team asks are withdrawn from it.

**Verified today.** These are CPU and formal results only: no H100 or H200 has run any of it. The figures are
copied from `SUBMISSION_DOSSIER.md` 11.1.
- **bf16 tables:** five tables (SiLU, exp, sigmoid, cos, sin), each within one bf16 unit roundoff of the real
  function on every finite code `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`.
- **Silicon:** 36/36 SymbiYosys tasks `[SBY_PROVED]`.
- **Published H200 traces:** AUROC 0.9996 `[MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s]`.
- **Our continuous monitor on Kimpson's corpus** (an L2 logistic regression, not Kimpson's own one-class detector;
  wording corrected in Phase 9, below): at the threshold set at 1%, it raises false alarms on 10.1% of negative test
  windows, and it misses training hidden beside serving at 25% (0 of 170 windows)
  `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]`.

**What GPU hours unlock.**
- Energy and busy-time closure against an independent meter (H1.5).
- The first TA-BUSY measurement.
- The adaptive time-channel attacks as real loads (H4.1-H4.4).
- cuBLAS determinism (HD.1-HD.4).
- The arena's exhaustion profile on HBM, which today is `[GPU_REQUIRED_UNRUN]`.

**Stop criteria.** They were fixed before access: `packages/pilot/docs/PREREGISTRATION.md` §3 and
`evidence/track4_hw/PREREGISTRATION_v4.md` §5, frozen in `FREEZE_v4.json`.
- **PASS-primary:**
  - H1.1, H1.2 and H1.4 hold: calibration is valid, false alarms are at most 3 × alpha on at least 200 null blocks,
    and the floor time bound covers the hidden seconds in at least 95% of non-slack hidden blocks;
  - and the slack-inflated gap is at most 5%.
- **PASS-stretch** also needs the gap at most 2%.
- **H1.5:** the DC-bus gap is at most 1.5 × the NVML gap.
- **Otherwise FAIL,** published within 30 days.
- **Refusals that decide nothing:** preflight refuses without an NVIDIA GPU (exit 3) or on another SKU (exit 4).
- **No changes after the fact:** no re-run replaces a run, and no threshold changes after data exist.

**Repro.** On the provider's machine:

```bash
make h200-preflight    # the kit's --dry-run (scripts/run_sidechannel_cloud.sh): the plan and a read-only preflight
```

Then `make h200-run` starts the whole run. On any Linux machine, `make verify` re-runs every CPU, Lean, Rust and
silicon check.

The full requests follow.


These are drafts. **None has been sent.** Before sending any of them:

1. Fill in every `<...>` placeholder.
2. Re-read the provider's current page. Terms and prices below come from `packages/pilot/docs/GPU_ACCESS.md` (read 14 Nov 2026) or from a web search on 2026-12-04. They change.
3. Attach `SUBMISSION_DOSSIER.md`, `AUDIT_REPORT.md` and `CLAIM_CARDS/README.md`, or link to them at a pinned commit.

Every figure here is copied from `SUBMISSION_DOSSIER.md` with its tag. Do not add figures that are not there.

## What every request has in common

**The gap we need hardware to close.** Every workspace result is CPU or formal. No H100/H200 has run any of it. The open items (`redteam/RESIDUALS.md`) are:

- **`T4-POWERCAP` (`OPEN_UNTESTED_ON_GPU`).** At the power cap, the energy channel cannot bound hidden work. Its `hidden_ub` grows without bound as covert work grows `[SIMULATED_ONLY]`. The busy-time channel (`closure/link.py`, criterion H1.4) is the only bound, and it has never faced an adaptive adversary. Its one hardware figure, 321/321, is our own non-adaptive measurement on two T4s, read from NVML, inside a FAIL campaign `[MEASURED_HW:Tesla T4 x2 (NVML only):8735b11]`.
- **Energy closure against an independent meter.** Every T4 run (1-8) used the GPU's own NVML counter, which the operator can spoof. The preregistered trial needs a DC-coupled, absolute power channel on the same GPU (`packages/pilot/docs/PREREGISTRATION.md`, assumption A6). No run so far has passed: runs 3-5 were UNDERPOWERED, and runs 6-8 and the 6+7 campaign were FAIL (closure gap 5.6%, 12.3% with slack, against a threshold of at most 5%) `[MEASURED_HW:Tesla T4 (NVML only, spoofable):aeb765c/1437be4/8735b11]`.
- **Memory-exhaustion pebbling on HBM (`OPEN_UNTESTED_ON_GPU`).** Every pebbling figure is a CPU-process figure.
- **Canary items.** The project's planning associates these runs with Canary items P018 and P019. Their titles are **not in this repo**, so name them only after checking the official catalogue (`CANARY_MATRIX.md`, section 1).

**What we commit to, whatever the outcome.**

- Preregister each run before access, as an amendment to `packages/pilot/docs/PREREGISTRATION.md` or a new preregistration for the adversarial and HBM tests.
- Keep every attempt, including failures and OOMs, append-only.
- Publish the bundles and the analysis within 30 days of the run, whatever they show.
- Acknowledge the provider in anything published.

**What exists already, and what does not.**

| Ready to run | Not yet written (we would write it and preregister it before access) |
|---|---|
| Tier-0 pilot: `scripts/run_anywhere.sh --hardware`, `scripts/modal_tier0.py`, `scripts/slurm_tier0.sh` (smoke about 2 h 20 min, medium about 5 h 40 min per GPU). DC-bus analysis: `closure meter-log`, `closure dcbus-import`, `closure dcbus-analyze` | An adaptive hidden load that shapes its duty cycle against `link.py`'s busy-time residual (the `T4-POWERCAP` test described in `RESIDUALS.md`) |
| CPU pebbling crate with DRSample, `drsample+brg` (overlay) and `drsample+brg-replace`; fresh OS-CSPRNG challenges (R02) | A GPU/HBM pebbling harness, and a parallel-recompute latency harness (T3, `NOT_RUN`) |

---

## 1. Side Channel Cloud (operated by Amodo Design)

**Why this one.** It is the only route we know of that offers, in one place, the target GPUs (H100 and H200), bare-metal root (needed for clock and power-limit variants) and an instrumented DC bus. Per its page as read on 14 Nov 2026, it is free for open-source and non-profit projects and opens access in hardware waves. Its only published work (Gargiulo and Kulp, arXiv 2609.00309) used an **AC-coupled** Rogowski probe, which cannot measure energy. We must ask for a DC-coupled channel explicitly.

**Apply through** the sign-up form on https://sidechannel.cloud/.

> **Subject:** Open-source request: DC-bus energy closure and an adversarial time-channel test on H100/H200
>
> Hello <name / Side Channel Cloud team>,
>
> We maintain an open-source, preregistered pilot that checks whether a GPU's energy and busy-time can be fully accounted for by the work it declares (`plan-a-closure`, federated into https://github.com/AnonRish/compute-verification-frontier (`main`)). The question it was built for, whether hidden work below 5% of a GPU's capacity can be detected, is about H100-class GPUs. It is decided only against an independent, absolute power meter. So far we have run it only on Tesla T4s, reading the GPU's own NVML counters. None of those eight runs passed: three were underpowered, and three runs plus one campaign failed. We publish them all `[MEASURED_HW:Tesla T4 (NVML only, spoofable):8735b11]`.
>
> We are asking for:
> 1. **One H100 and one H200, bare metal with root**, for about 6 hours of exclusive time each (a 2 h 20 min smoke pilot plus a 5 h 40 min medium pilot), and later about <N> hours for the adversarial test in item 3.
> 2. **A DC-coupled, absolute power channel on the same GPU's supply conductors** (a Hall-effect or shunt sensor, a DC current clamp, or PSU/PDU metering), exported as `timestamp_s,power_w`. We understand your published probe was an AC-coupled Rogowski coil. That suits workload signatures, but energy closure needs DC response. If only the AC channel exists, we would still run the NVML-only pilot and say so.
> 3. **Later in the same allocation:** a preregistered adversarial test of our busy-time bound. A hidden load adapts its duty cycle to evade the bound while the GPU sits at its power limit. This is the one defence in our design that has never been tested against an adaptive adversary.
>
> In return: every attempt is kept, including failures; bundles and analysis are published within 30 days whatever they show; Side Channel Cloud is acknowledged. Everything runs from one command (`bash scripts/run_anywhere.sh --hardware`, then `closure dcbus-analyze` on your meter export). Our operator page (`docs/OPERATOR_TIER0.md`) and written host questions (`docs/HARDWARE_CONFIG.md` section C) need no meeting.
>
> Our audit, which lists what is and is not established, is at <link to evidence/AUDIT_REPORT.md at pinned commit>.
>
> AnonRish, Independent, https://github.com/AnonRish/compute-verification-frontier/issues

---

## 2. Modal (Starter plan, $30/month of credits)

This is not a pitch. It is the cheapest way to get the **first non-T4 NVML measurement**, and an independent replication anyone can repeat in their own account. **It cannot close `T4-POWERCAP` or measure energy closure.** There is no independent meter, and Modal's gVisor sandbox may refuse clock and power-limit changes. If it does, the probe drops those variants and says so.

Per `GPU_ACCESS.md` (14 Nov 2026), the $30 covers two smoke pilots on an H100 or H200, or one medium pilot. Set a spend limit on Modal's Usage & Billing page **before** the first GPU call.

```bash
pip install modal && modal setup                               # once
cd packages/pilot
python scripts/modal_tier0.py --estimate                       # prints cost per GPU and profile; no Modal call
modal run scripts/modal_tier0.py --rehearse                    # simulated GPU in a CPU container; no GPU cost
modal run scripts/modal_tier0.py --gpu H100 --check            # about 2 min: can NVML energy be read in the sandbox?
modal run --detach scripts/modal_tier0.py --gpu H100           # smoke pilot, about 2 h 20 min
modal run --detach scripts/modal_tier0.py --gpu H200           # second smoke pilot, if credit remains
modal volume get plan-a-closure-runs <run> runs/modal/         # fetch the bundle
```

Stop after `--check` if NVML energy cannot be read. Record the failure in `evidence/` rather than retrying. Modal also lists up to $10,000 in credits for academics and researchers (modal.com/academics). If you qualify, the short request is:

> We run an open-source, preregistered GPU energy- and busy-time-closure pilot. It has run only on Tesla T4s, with no pass among eight runs, all published `[MEASURED_HW:Tesla T4 (NVML only, spoofable):8735b11]`. We are asking for <amount> in credits for <N> smoke and medium pilots on H100, H200 and B200. That would give the first measurements of efficiency slack and the energy floor on those architectures, as replications anyone can repeat from `scripts/modal_tier0.py`. Results are published within 30 days whatever they show. Repository: https://github.com/AnonRish/compute-verification-frontier (`main`).

---

## 3. AVO: AI Verification Observatory (`inference-proofs`, `poc-memory-exhaustion`)

**What we offer them.**

- A Claim Card in their own `claim/1` format for a small Lean-verified lookup verifier, with honest petals: Integrity Mostly met, Confidentiality Not met, Fidelity Not met (`CLAIM_CARDS/README.md`).
- An implementation of the RFC-0008 negative-control harness (C1-C8, P1, P2) run against it.
- A mutation and sanitizer audit of FlashProve's `cp_verify` at `9e2bdd8`: 6,580/6,580 mutated proofs rejected `[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4/2660d3d; FlashProve 9e2bdd8]`, and 0 UBSan/ASan reports on 121 inputs `[MEASURED_CPU:Intel64 Family 6 Model 186:FlashProve 9e2bdd8; workspace commit not recorded]`.
- For memory exhaustion: the overlay-vs-replace BRG measurement, and the three defects in the reference `index_alpha`.

**Do not imply** that we found a bug in their code. We did not test `poc-memory-exhaustion` itself.

> **Subject:** Claim Card, RFC-0008 controls and a cp_verify audit for inference-proofs; a BRG pebbling note for poc-memory-exhaustion
>
> Hello [Recipient Name],
>
> We have been building against `inference-proofs` at `25769c4` and `poc-memory-exhaustion` at `ad5a14a`, and would like to contribute results back and ask for a review.
>
> 1. **A small Lean 4 lookup verifier (hard-SiLU, Q8.8).** Soundness to 2^-128 and canonical, unique proofs are machine-checked, using only the three standard axioms and with no `sorry` `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`. Its Claim Card is honest about the limits: it proves h-swish, not true SiLU (about 257x over FlashProve-Next's bf16 bound `[SIMULATED_ONLY]`); it is neither zero-knowledge nor succinct; and its parser, compiler and RNG are not proved. We would value your view on whether such a card belongs in the board at all, and on whether we graded it correctly.
> 2. **A mutation and sanitizer audit of FlashProve's `cp_verify` at `9e2bdd8`.** It rejected 6,580 of 6,580 mutated proofs, and ran UBSan, ASan and pattern-init builds with no reports on 121 inputs. This is tested, not proved; the details are in our audit.
> 3. **For memory exhaustion.** Measured on a CPU at n = 2^16, a BRG edge *added* to DRSample (indegree 3) raised a space-saving prover's recompute cost to 1.81x plain DRSample at a 1/4 memory budget. *Replacing* the long edge, as the reference Antiparallel-DRS-BRG code does, lowered it to 0.79x `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` (2 x 1,000 fresh challenges; the ranges are min-max over the two, not confidence intervals). The reference code at `d2fe11d` also hard-codes an 18-bit reversal and reseeds `srand` on every call `[SIMULATED_ONLY]` (static reading plus transcription). None of this was measured on HBM.
>
> **The ask:** a review of the Claim Cards and of the controls run. If you can, we would also like to run our DRSample variants on the same H100 setup as your 1 GiB and 10 GiB timing experiments, as a preregistered, jointly published run.
>
> Repository and audit: https://github.com/AnonRish/compute-verification-frontier (`main`).
>
> AnonRish, https://github.com/AnonRish/compute-verification-frontier/issues

---

## 4. SASH: SG AI Safety Hub (`verification-arena`)

**Context.** VerificationArena (`9dfbc91`) runs Qwen2.5-32B on a single H200. Its Blue Team defends with memory and link exhaustion; its Red Team looks for the fastest passing training run. We have **not** run the Arena: it needs an H200.

> **Subject:** Memory-exhaustion graph choice for VerificationArena: a CPU result and a request to test it on the H200 setup
>
> Hello [Recipient Name],
>
> We have a CPU-only result that may matter to VerificationArena's memory-exhaustion Blue Team, and we would like to test it on the Arena's hardware.
>
> At n = 2^16 and a 1/4 memory budget, adding a bit-reversal (BRG) edge to DRSample made a space-saving prover recompute 1.81x as many labels as on plain DRSample. Replacing the long edge instead, as the reference BRG code does, gave 0.79x: cheaper for the cheater than plain DRSample. Both figures are `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`, from two repeats of 1,000 fresh OS-CSPRNG challenges. We also fixed a flaw in our own benchmark where challenges came from a public constant (R02); that is a reminder for any exhaustion verifier that challenges must be drawn after the prover commits. Nothing here touches GPU latency or HBM.
>
> **The ask:**
> 1. Tell us whether the Arena's memory-exhaustion graph is DRSample, overlay BRG or replace BRG, so we know whether this result bears on it.
> 2. If it does, offer <N> H200-hours under the Arena's rules, to run a preregistered comparison of the graph variants, Blue side (inference overhead) and Red side (recompute cost), with all results published whatever they show.
>
> We also have a Red-Team method (isolated breaker, regression tests that FAIL while a bypass exists) and would be glad to submit as an Arena Red Team.
>
> Repository and audit: https://github.com/AnonRish/compute-verification-frontier (`main`).
>
> AnonRish, https://github.com/AnonRish/compute-verification-frontier/issues

---

## 5. Funding: AISTOF and Coefficient Giving (Project Tailwind)

These are **two separate funders**. A web search on 2026-12-04 found nothing linking them.

- **AISTOF (AI Safety Tactical Opportunities Fund):** a pooled, multi-donor fund (Manifund page manifund.org/JueYan; it reports over $30M raised and 150+ grants). Check its current application route before sending.
- **Project Tailwind:** Coefficient Giving's call for **founders of new AI safety organizations**. It fits only if you intend to found an organization (for example, an independent hardware-verification test lab). It is not a route for a project grant. If that is not the plan, use Coefficient Giving's regular technical AI safety or AI governance funding instead.

**Draft (adapt to the funder):**

> **Subject:** <AISTOF tactical grant | Project Tailwind founder application>: independent, adversarial hardware tests of compute verification
>
> Compute-verification proposals rest on claims that have rarely been tested against an adversary on target hardware. Examples: a GPU's energy and busy-time can bound hidden work; memory exhaustion can rule out a concurrent workload; a lookup or inference proof is sound. We have built an open-source workspace that tests such claims and publishes the failures.
>
> **What exists.** Every item below is pinned, logged and independently audited (`evidence/AUDIT_REPORT.md`):
> - a Lean 4 lookup verifier whose soundness and proof uniqueness are machine-checked `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`;
> - a 6,580-mutation and sanitizer audit of a production ZK verifier's C++ `[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4/2660d3d; FlashProve 9e2bdd8]`;
> - a CPU measurement showing that the reference BRG construction for memory exhaustion helps a cheating prover rather than hurting it (0.79x vs 1.81x for an overlay) `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`;
> - a preregistered GPU energy- and time-closure pilot whose eight T4 shakedowns are all published, none of them a pass `[MEASURED_HW:Tesla T4 (NVML only, spoofable):8735b11]`.
>
> **What is missing is hardware.** No H100/H200 has run any of it, and the one defence that matters most at the power cap (a busy-time bound) has never been tested against an adaptive adversary.
>
> **What the grant buys** (all results published within 30 days, whatever they show):
>
> | Item | Cost |
> |---|---|
> | Rented H100/H200 time (roughly $2-4/h per `GPU_ACCESS.md`; confirm current rates) | <$> for <N> GPU-hours |
> | PowerSensor3 independent DC meter (under 100 EUR in parts, per its authors) plus assembly | <$> |
> | Researcher time to write and preregister the adaptive time-channel test and the HBM pebbling harness | <$> for <months> |
> | Optional: an isolated, external red team to re-attack the Phase 2C fixes (no Claim Card petal can reach Met until this happens) | <$> |
>
> **Milestones:**
> 1. First non-T4 measurement (efficiency slack and energy floor).
> 2. Energy closure against an independent DC meter.
> 3. Adversarial busy-time test at the power cap.
> 4. DRSample / BRG on HBM.
>
> Each milestone is preregistered and reported as PASS, FAIL or UNDERPOWERED.
>
> AnonRish, Independent, https://github.com/AnonRish/compute-verification-frontier/issues; repository https://github.com/AnonRish/compute-verification-frontier (`main`)

---

## Send log

| Target | Sent (date) | Channel | Reply | Allocation |
|---|---|---|---|---|
| Side Channel Cloud | not sent | | | |
| Modal (academics) | not sent | | | |
| AVO | not sent | | | |
| SASH | not sent | | | |
| AISTOF | not sent | | | |
| Coefficient Giving / Tailwind | not sent | | | |

---

## Phase 4 update (2026-12-09, Step 5 audit)

**None of these drafts has been sent.** The text above stays as written, and this section updates it. Every figure below is copied from `SUBMISSION_DOSSIER.md` section 7 with its tag. **No GPU figure exists:** nothing in this workspace has run on an H100 or H200.

Two corrections apply to "What every request has in common" above (`AUDIT_REPORT.md` K32 and K33):
- **"It has never faced an adaptive adversary."** In simulation it now has: three adaptive policies, plus calibration poisoning `[SIMULATED_ONLY]`. It has still never run on a GPU.
- **"Their titles are not in this repo."** Titles for P018, P019 and P022 (Area C03) were supplied on 2026-12-05 and are quoted in `CANARY_MATRIX.md` section 4. Quote them "as supplied": the catalogue itself is still not in the repository. P018, P019 and P022 are all `Blocked` in this workspace.

**Blocking items before sending any request that offers the time-channel work:**
1. **A6.** Fix the pre-registration downgrade path of the R03 fix, or disclose it in the request (`AUDIT_REPORT.md` F70).
2. **A7.** Append pre-registration v2 and `FREEZE.json` v2 before any access. They must pin the scoring code (`link.py`, `trial.py`, `cli.py`, `criteria.py`) and add the calibration-poisoning, slope-poisoning and TA-BUSY steps, which the frozen v1 does not contain.
3. Fill every placeholder, and link a public repository at a pinned commit.

### Side Channel Cloud (update to section 1)

**What changed since the first draft.**
- The kit exists: `bash scripts/run_sidechannel_cloud.sh`. `--dry-run` prints the plan and runs a read-only preflight.
- It is pre-registered in `evidence/track4_hw/PREREGISTRATION.md`, and its files are frozen by SHA-256 in `evidence/track4_hw/FREEZE.json` (at `89c19a6`).
- On a host with no NVIDIA GPU it refuses with exit 3, and that refusal is logged (`evidence/track4_hw/runs/`).

**The ask.** Free access to one H100 and one H200, bare metal with root, with a DC-coupled, absolute power channel on each GPU's supply conductors, exported as `timestamp_s,power_w`. We would use it to run the frozen kit:

| Kit step | What it measures | Registered hypotheses |
|---|---|---|
| 1 tier0 | The registered closure trial (medium profile) | H1.1-H1.4, H1.6, H1.7, H2.1, H2.3 |
| 2 hw-probe | Efficiency slack and the energy floor (six rounds) | H1.6, H1.7 |
| 3 DC-bus capture | The independent DC meter around steps 1-5, then `closure dcbus-analyze` | H1.5 (NOT_RUN, never synthesised, without a DC instrument) |
| 4 determinism | cuBLAS GEMM bit-reproducibility (the kernels are named "nvjet" on Hopper): 24 cases x 5 runs, two processes, every visible GPU | HD.1-HD.4 |
| 5 attacks | `adaptive_fill`, `burst_jitter` and `mimic_overlap` as real GPU loads against the busy-time bound | H4.1-H4.4 |
| v2, to be registered before access (A7) | Calibration poisoning (always_on) and slope poisoning (idle_gated) on real counters. A TA-BUSY measurement: does the busy counter read 0 when no kernel runs, and can the reading be attested (NVIDIA device attestation, or a sampler the verifier runs)? | not yet registered |

Estimated time per GPU (estimates from `PREREGISTRATION.md` section 3, not measurements):
- about 5 h 40 min for step 1 with the rest of tier0;
- about 3.4 h, plus about 3.5 min of solo characterisation, for step 5.

> **Subject:** Open-source, preregistered H100/H200 test of busy-time and energy accounting against adaptive hidden loads (DC-coupled channel requested)
>
> Hello <name / Side Channel Cloud team>,
>
> We have a one-command test kit, preregistered and frozen by hash: `bash scripts/run_sidechannel_cloud.sh`, in https://github.com/AnonRish/compute-verification-frontier (`main`). We would like to run it on one H100 and one H200, bare metal with root, with a DC-coupled, absolute power channel on the same GPU's supply conductors (`timestamp_s,power_w`). The kit refuses to run without an NVIDIA GPU. Everything it records, including failures, is published within 30 days.
>
> It asks four questions:
> 1. Can a GPU's energy and busy time be accounted for by its declared work, when checked against your independent meter? Our only hardware runs so far are eight Tesla T4 shakedowns read from the GPU's own counters, and none passed (our audit lists them).
> 2. Can adaptive hidden loads evade our busy-time bound on real counters? In simulation, a load that co-runs with the verified kernels already evades it with locked clocks: coverage 74.7 % against a required 95 % `[SIMULATED_ONLY]`. An operator who also loads the calibration windows can raise the bound's floor or its slope. We fixed the floor in simulation; the slope is not fixed `[SIMULATED_ONLY]`. Only real hardware can say whether co-running is possible and whether the busy counter sees it.
> 3. Does the GPU's busy counter read 0 when no kernel runs, and can that reading be attested? Our fix rests on this, and it has never been measured.
> 4. Are cuBLAS GEMMs bit-reproducible run to run, process to process and GPU to GPU? (24 preregistered cases.)
>
> We estimate about 5 h 40 min per GPU for the closure trial and about 3.4 h for the adaptive-load trial. If only an AC-coupled channel exists, we would run without it and record H1.5 as not decided. Our audit, which lists what is and is not established, is at <link to evidence/AUDIT_REPORT.md at pinned commit>.
>
> AnonRish, Independent, https://github.com/AnonRish/compute-verification-frontier/issues

### AVO, SASH and AISTOF: what each would fund or host (update to sections 3-5)

| Target | Would host | Would fund | What we can offer now (copied with tags) | Caveats to state |
|---|---|---|---|---|
| AVO (`inference-proofs`, `poc-memory-exhaustion`) | - The `cvf-bf16` Claim Cards (d) and (e) in its `claim/1` board.<br>- A review of how we graded them.<br>- The RFC-0008 controls run | Nothing asked beyond the earlier optional joint H100 run of the DRSample variants on its exhaustion-timing setup (section 3) | - A true-SiLU bf16 lookup verifier: max ratio to FlashProve-Next's silu `Elem_f` bound <= 0.996104, and soundness to 2^-128 on raw bytes `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`.<br>- Controls 10/10 as expected `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]`.<br>- A black-box red team found no break `[MEASURED_CPU:Intel64 Family 6 Model 186:7dcf6cd]` | One operation; not zero-knowledge, not succinct. The executable path is read, not proved. Red-team isolation was by instruction only |
| SASH (`verification-arena`) | - Our black-box red-team method (regressions that FAIL while a bypass exists) as an Arena Red-Team entry.<br>- The calibration-poisoning lesson for any verifier calibrated on windows the operator runs | H200 hours under the Arena's rules: the kit's determinism step (HD.1-HD.4) and the earlier graph-variant comparison (section 4) | The R03 calibration-poisoning break and its regression `[SIMULATED_ONLY]` | Not tested on the Arena or on any GPU. Whether it bears on the Arena's exhaustion verifier is unknown |
| AISTOF | - | - GPU hours, if Side Channel Cloud declines.<br>- A PowerSensor3 DC meter.<br>- Researcher time for pre-registration v2 and the A6 fix.<br>- An OS-isolated external red team (A8) to re-attack the R03 fix and `cvf-bf16` | Everything in `SUBMISSION_DOSSIER.md` 7.1, with its tags | Every hardware question is still open (dossier 7.2) |

### Policy relevance: California SB 27

**What the bill would do, per two secondary sources.** California SB 27, the "Keeping Human Control of AI Act", was introduced around 7-8 December 2026. It is not enacted, and the draft has blanks. The official bill page returned HTTP 403 and was not read, so every statement here is the draft as those two sources describe it. The provisions they describe:
- **From April 1, 2027:** a cap on the share of a very large frontier developer's compute used for covered R&D, plus a deployment lag.
- **From May 5, 2027:** monthly "frontier visibility reports" of total compute used for serving customers, for covered safety and security work, for covered R&D and for other activities, including third parties. Each developer chooses and discloses its own methodology.
- **From October 1, 2028:** independent verification. Until then the reports are self-reported, and the legislature states an intent to require auditors or embedded evaluators later.

Neither source mentions hardware-based verification.

**How this work relates (research only).** Checking such a report independently would mean checking a statement of how compute was allocated against measurements that the reporting party does not control. This repository studies parts of that problem, all at an early stage:
- **Workload-allocation accounting.** The closure pilot attributes a GPU's energy and busy time to declared work and bounds the remainder (`packages/pilot`). It has not yet passed on any hardware.
- **Signed receipts.** `vcad_hw_telemetry` signed receipts exist in `packages/contracts` as a schema and tests only.
- **Time-channel attacks.** In simulation only, they show that self-reported busy and power counters can be gamed `[SIMULATED_ONLY]`:
  - calibration poisoning (R03): fixed in simulation, with a pre-registration downgrade path still open;
  - slope poisoning: open;
  - co-running (`mimic_overlap`): open with locked clocks.
- **The hardware trust such checks would need,** none of which has been measured here:
  - a busy counter that reads 0 at idle and can be attested (TA-BUSY);
  - attested counters in general;
  - DC-coupled metering independent of the GPU.

We claim no policy impact, and this is not an analysis of the bill. Use the paragraph only as context for why the measurements above matter.

**Sources** (secondary; the facts above were supplied for this audit, and the auditor did not re-fetch these pages):
- https://blog.aifutures.org/p/analyzing-sb-27-keeping-human-control
- https://thezvi.substack.com/p/rtfb-california-bills-ab-1-and-sb
- https://leginfo.legislature.ca.gov/faces/billNavClient.xhtml?bill_id=202720280SB27 (official; not retrieved, HTTP 403)

### Send log (Phase 4; the table above is kept as the record at Phase 3)

| Target | Draft | Sent (date) | Channel | Reply | Allocation | Blocking before sending |
|---|---|---|---|---|---|---|
| Side Channel Cloud | Section 1 + Phase 4 update | not sent | sign-up form, https://sidechannel.cloud/ | | | A7 (pre-registration v2, `FREEZE.json` v2); fix or disclose A6; placeholders; public repo at a pinned commit |
| Modal (academics) | Section 2 | not sent | modal.com/academics | | | Cannot test DC energy closure or attestation. Excluded by the user (no payment method; `ENVIRONMENT.json`) |
| AVO | Section 3 + Phase 4 update | not sent | | | | Placeholders; public repo |
| SASH | Section 4 + Phase 4 update | not sent | | | | Placeholders; ask first which graph the Arena uses |
| AISTOF | Section 5 + Phase 4 update | not sent | | | | Check the current application route |
| Coefficient Giving / Tailwind | Section 5 | not sent | | | | Only if founding an organisation |

---

## Step 5 re-audit sign-off (2026-12-10)

**None of these drafts has been sent.** This addendum updates the Phase 4 update above with the re-audit of `main` at `02b9a8f997414a159364f416ae7fa07ff8e1f0b7` (`AUDIT_REPORT.md`, "Step 5 re-audit (2026-12-10)"). It signs off what the evidence shows. It does not say that everything passes. **No GPU figure exists.**

**Status of the blocking items:**
1. **A6 / F70 is not closed.**
   - The pre-registration downgrade is now refused for every trial outside a legacy allow-list `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]`.
   - But the regression R04 FAILs. One of the six allow-listed legacy T4 runs, with poisoned reference data in `raw.npz`, still passes `closure verify`, and its busy-floor bound drops from 980.2 s to 0.0 s `[MEASURED_CPU:Intel64 Family 6 Model 186:02b9a8f]`. The poison is synthetic.
   - A request that offers the time-channel work must disclose this, or wait for the fix.
2. **F76 (new) must be disclosed too.** No command checks `raw.npz` against the digests in the signed chain, so a trial folder edited after signing still passes `closure verify`.
3. **A7 is done as specified.**
   - Pre-registration v2 and `FREEZE_v2.json` (frozen at `82ce559c63ab1a420bb138c6039646ec4cf4f5b6`) pin the kit and the scoring code. All 10 hashes match at `02b9a8f`.
   - Fixing F70 or F76 changes the frozen `cli.py`, so a v3 pre-registration must be appended and frozen before any GPU access.
   - In the Side Channel Cloud update, read "frozen by SHA-256 in `evidence/track4_hw/FREEZE.json` (at `89c19a6`)" as `FREEZE_v2.json` at `82ce559`. v1 is superseded.
4. **A9 is done.** The R01 regression now logs the binary it tests.
5. **Unchanged:** fill every placeholder, and link a public repository at a pinned commit.

**Correction to the kit-step table in the Side Channel Cloud update.** Its row "v2, to be registered before access (A7)" lists calibration poisoning, slope poisoning and a TA-BUSY measurement. v2 registered only the TA-BUSY readings: step 1b, H5.1 and H5.2. Both readings are descriptive and decide nothing, and the kit fetches no attestation report (NOT_IMPLEMENTED). Calibration and slope poisoning as GPU loads are NOT_IMPLEMENTED (`track4_hw/PREREGISTRATION_v2.md` V2.3-V2.4). They would need a v3.

**Correction to the draft message (question 2).** Replace "We fixed the floor in simulation" with: "We fixed the floor in simulation for newly registered trials. A bypass through six legacy runs and a raw-data check missing from our verifier are still open; our audit lists both."

**Policy relevance (California SB 27).** The paragraph above is unchanged. It still rests on the same two secondary sources: the official text was not retrieved (HTTP 403), and the bill is not enacted. Its dates stay as stated there:
- April 1, 2027: the cap on covered R&D compute, plus a deployment lag;
- May 5, 2027: the monthly "frontier visibility reports";
- October 1, 2028: independent verification.

Only the status of this repository's work changes. Read the calibration-poisoning bullet as "fixed in simulation for newly registered trials; a bypass through the six legacy runs (R04) and a raw-data binding gap in the verifier (F76) are open".

**Pinned SHAs for any request:**
- audited tree `02b9a8f997414a159364f416ae7fa07ff8e1f0b7`;
- F70 fix `3cae191d7c708d3ab7893a3594096c86b36af18d` (merge `6db93f9ba1b060d8395f838e5d54a560b2838df8`);
- FREEZE_v2 at `82ce559c63ab1a420bb138c6039646ec4cf4f5b6` (file committed in `aa20e5b46f4829dc5dc5b5c8df3a9257e1ae350d`);
- red-team check `6055d7c2f75954ae7e9bbc5fee825e4e40bcd5c8`.

### Send log (re-audit; the tables above are kept as the records at Phase 3 and Phase 4)

| Target | Sent | Blocking before sending (re-audit) |
|---|---|---|
| Side Channel Cloud | not sent | Disclose or fix F70 (R04 FAIL) and F76. If they are fixed, append pre-registration v3 and `FREEZE_v3.json` first. Fill the placeholders, and link a public repo at a pinned commit |
| Modal (academics) | not sent | As in the Phase 4 send log (excluded by the user) |
| AVO, SASH | not sent | As in the Phase 4 send log |
| AISTOF | not sent | As in the Phase 4 send log. The F70/F76 fix and an OS-isolated red team (A8) are work items it could fund |
| Coefficient Giving / Tailwind | not sent | As in the Phase 4 send log |

---

## Step 5 final sign-off (2026-12-10)

**None of these drafts has been sent.** This addendum updates the re-audit sign-off above with the final audit of `main` at `245ffbc727ad1e95f18dc3c49969472fb0d21581` (`AUDIT_REPORT.md`, "Step 5 final sign-off (2026-12-10)"). It signs off what the evidence shows. It does not say that everything passes. **No GPU figure exists.**

**Status of the blocking items:**
1. **A6 / F70 is CLOSED in software.**
   - The regression R04 PASSes (exit 0) `[MEASURED_CPU:Intel64 Family 6 Model 186:245ffbc]`.
   - The six legacy T4 runs are exempt only as their exact signed bundles: pre-registration, `raw.npz` file, results and pinned key.
2. **F76 is CLOSED in software.** Every scoring command refuses a signed trial folder edited after signing; `physics`, a diagnostic, warns.
3. **F89 (new) is FAIL: disclose it, or fix it first.**
   - A new trial's chain whose `raw_npz_sha256` is null passes `closure verify` once re-signed.
   - It gives an attacker nothing that re-signing with a fresh key does not already give, because new-trial keys are not pinned. But the pre-registration's "required" is not true as written.
   - A fix changes frozen code, so a v4 pre-registration and a `FREEZE_v4.json` must be appended before any GPU access.
4. **A7 is CLOSED for v3.**
   - PREREGISTRATION_v3 and `FREEZE_v3.json` (frozen at `0d610fee4af5e4f815494840cb11a3ec4cb0c273`, file committed in `c1208c9ebfea3a1d4ac2b34a1c7c8a3fd6d93268`) pin 11 files, including the integrity check (`evidence.py`). All 11 match at `245ffbc`.
   - In the Side Channel Cloud update, read the freeze as `FREEZE_v3.json` at `0d610fe`. v1 and v2 are superseded and unchanged.
   - Without a GPU, the kit lists the refusal of a tampered frozen file but exits 3 ("no NVIDIA GPU"). Exit 6 has not been observed (K38).
5. **The red-team check of the fix** was black-box (`ec463ee`), and its findings were confirmed where re-run. Its isolation was by instruction only (A8 OPEN).
6. **Unchanged:** fill every placeholder, and link a public repository at a pinned commit. No git remote is configured.

**Correction to the draft message (question 2).** Replace the re-audit's wording with: "We fixed the floor in simulation for newly registered trials, and our verifier now checks every trial folder against its signed chain before scoring it; six legacy runs are accepted only as their exact signed bundles. One gap in that check is open (a null file hash is accepted after re-signing), and new-trial signing keys are not pinned; our audit lists both."

**Policy relevance (California SB 27).** The paragraph in the Phase 4 update is unchanged. It still rests on the same two secondary sources: the official text was not retrieved (HTTP 403), and the bill is not enacted. Its dates stay as stated there:
- April 1, 2027: the cap on covered R&D compute, plus a deployment lag;
- May 5, 2027: the monthly "frontier visibility reports";
- October 1, 2028: independent verification.

Only the status of this repository's work changes. Read the calibration-poisoning bullet as "fixed in simulation for newly registered trials; the bypass through the six legacy runs (R04) and the raw-data binding gap in the verifier (F76) are closed in software; a gap for a null file hash (F89) is open".

**Pinned SHAs for any request:**
- audited tree `245ffbc727ad1e95f18dc3c49969472fb0d21581`;
- F76/F70 fix `25aa8d1bb7d48f7476d76838921dc0c70af00b18` (merge `d6b58f8e931251ab422c4bfa6230fc039a424dde`); B1 fix `092398d19fcc757f88ec380cc9b10ad088804f04`;
- FREEZE_v3 at `0d610fee4af5e4f815494840cb11a3ec4cb0c273` (file committed in `c1208c9ebfea3a1d4ac2b34a1c7c8a3fd6d93268`, SHA-256 `daeb818e85dac86d5ba5b6feb86a2307f16675b2b4b118344554f38bfabf4cc4`);
- red-team check `ec463ee7b79d2f19627ccf66df074d6cda5752ad` (merge `efb08cd36aec68be52eed2342fc0a0c65c9708f1`).

**What is NOT claimed:**
- any GPU result, or that TA-BUSY holds on any GPU;
- that a new trial's signer is authenticated (keys are not pinned), or that `raw_npz_sha256` is required (F89);
- that the red team was isolated at OS level (A8), or that the kit was seen to exit 6 (K38);
- any Canary status change: P018, P019 and P022 stay Blocked;
- any policy impact.

### Send log (final sign-off; the tables above are kept as the records at Phase 3, Phase 4 and the re-audit)

| Target | Sent | Blocking before sending (final sign-off) |
|---|---|---|
| Side Channel Cloud | not sent | Disclose or fix F89; a fix needs v4 and `FREEZE_v4.json` before GPU access. Fill the placeholders, and link a public repo at a pinned commit |
| Modal (academics) | not sent | As in the Phase 4 send log (excluded by the user) |
| AVO, SASH | not sent | As in the Phase 4 send log |
| AISTOF | not sent | As in the Phase 4 send log. An OS-isolated red team (A8) and an attested TA-BUSY measurement are work items it could fund |
| Coefficient Giving / Tailwind | not sent | As in the Phase 4 send log |

## Phase 6 audit sign-off (2026-12-10)

**None of these drafts has been sent.** This addendum updates the final sign-off above with the Phase 6 audit of `main` at `65199edb01939da4d292542e41c92bd098ae6e39` (`AUDIT_REPORT.md`, "Phase 6 audit (2026-12-10)"; `benchmarks/BENCHMARK_READINESS.md`). It signs off what the evidence shows. It does not say that everything passes. **No GPU figure exists, and zero GPU runs were made in Phase 6.**

**Status of the blocking items:**
1. **F89 is CLOSED in software.**
   - A null or malformed signed file hash is refused on every scoring path.
   - R06 PASSes `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]` (`[SIMULATED_ONLY]` data).
2. **The freeze is v4.** PREREGISTRATION_v4 and `FREEZE_v4.json` were frozen at `e14247c67f75153e3d10e8a17163064afc14dc70`, and the file was committed in `bcbf8edce573b352daff5bc0e5ca620dcaf77fbc`. All 11 hashes match at `65199ed` `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`. In the Side Channel Cloud update, read the freeze as `FREEZE_v4.json` at `e14247c`. v1-v3 are superseded and unchanged. Exit 6 is still unobserved as a process exit (K38).
3. **Still to disclose in every request:**
   - new-trial signing keys are not pinned (a foreign re-sign of a recomputed file hash is accepted);
   - red-team isolation is by instruction only (A8);
   - TA-BUSY has never been measured on a GPU;
   - nothing has run on a GPU.
4. **Unchanged:** fill every placeholder, and link a public repository at a pinned commit. No git remote is configured.

**Correction to the draft message (Side Channel Cloud, question 2).** Replace the final sign-off's wording with: "We fixed the floor in simulation for newly registered trials. Our verifier checks every trial folder against its signed chain before scoring it, including a whole-file hash that must be a real SHA-256 of the raw data. Six legacy runs are accepted only as their exact signed bundles. New-trial signing keys are not pinned, so the binding to a hardware session is out of band; our audit says so."

**Benchmarks (new in Phase 6; update to sections 3 and 4).**

| Target | What may be offered now | What must not be said | Blocking before any submission |
|---|---|---|---|
| AVO (`inference-proofs`) | The earlier offer (the `cvf-bf16` cards and the RFC-0008 controls) stands. `cvf-gpt2` may be mentioned only as a draft adapter whose `commit` works and whose `prove` refuses | That this repository has a GPT-2 prover, any proving cost, or a harness or control run for `cvf-gpt2`; that its card's repository is available (K51) | No GPT-2 circuit; no image; no harness run; no C1-C8 or P1-P2 controls; Level 1 is frozen (2026-11-11), so contact first (`BENCHMARK_READINESS.md` section 1) |
| SASH (`verification-arena`) | A CPU reference challenge function and a covert-training workload in the cheater interface, both draft. Two red-team breaks were found and fixed (RP6a, RP6b) `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]` | Any overhead or covert-training ratio (nothing ran on an H200); that the deadline enforces storage. At n = 1024 a prover that keeps no labels is accepted 10/10 `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`, and a half-storage prover passes at both sizes measured (F99) | F99; `run_h200_arena.sh` has never run; ask first which graph the arena uses. Our blue reference uses the "replace" BRG variant, which we measured as cheaper for a cheater than plain DRSample, 0.79x at a 1/4 budget `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` |
| Verifier Challenge (no draft existed) | Nothing yet | Any TPR or FPR as a result on real data (all `[SIMULATED_ONLY]`, apart from 6 historical T4 bundles); that I6 is calibrated (K49) | The challenge's own rules and submission format were not read; a held-out eval; real data (`BENCHMARK_READINESS.md` section 2) |

**Policy relevance (California SB 27).** The paragraph in the Phase 4 update is unchanged. It still rests on the same two secondary sources: the official text was not retrieved (HTTP 403), and the bill is not enacted. Its dates stay as stated there:
- April 1, 2027: the cap on covered R&D compute, plus a deployment lag;
- May 5, 2027: the monthly "frontier visibility reports" (compute-allocation reports);
- October 1, 2028: independent verification.

A 1-2 page discussion brief that uses these dates is in `SAIF_PILOT_BRIEF.md` (not sent). Only the status of this repository's work changes:
- the raw-data binding gap for a null file hash (F89) is closed in software;
- the slope-poisoning, `mimic_overlap` and TA-BUSY items are unchanged, and are simulation-only or unmeasured.

**Pinned SHAs for any request:**
- audited tree `65199edb01939da4d292542e41c92bd098ae6e39`;
- F89 fix `53740f261831fa4eaf873bd0b499f7bd3457870a`;
- FREEZE_v4 at `e14247c67f75153e3d10e8a17163064afc14dc70` (file committed in `bcbf8edce573b352daff5bc0e5ca620dcaf77fbc`, SHA-256 `31320537e1183b7f39521fff73fa37765953c225feab1045ff3a28c8f0903410`);
- benchmarks at `49d3f93cfd39cf72bced2f9df096b9eec1e6137b` (red-team reproducers from `8f0083fba27c53b4c8a9607060f0e744c0ed5e17`, which needs a ref, A14).

**What is NOT claimed:**
- any GPU result, or that TA-BUSY holds on any GPU;
- that a new trial's signer is authenticated (keys are not pinned);
- that the red team was isolated at OS level (A8), or that the kit was seen to exit 6 (K38);
- that any benchmark entry is ready (`benchmarks/BENCHMARK_READINESS.md`);
- any Canary status change: P018, P019 and P022 stay Blocked;
- any policy impact.

### Send log (Phase 6 sign-off; the tables above are kept as the records at Phase 3, Phase 4, the re-audit and the final sign-off)

| Target | Sent | Blocking before sending (Phase 6) |
|---|---|---|
| Side Channel Cloud | not sent | Placeholders; a public repo at a pinned commit; the disclosures in item 3. F89 no longer blocks |
| Modal (academics) | not sent | As in the Phase 4 send log (excluded by the user) |
| AVO | not sent | As before. Do not offer `cvf-gpt2` as a prover |
| SASH | not sent | As before, plus F99 disclosed or fixed. Ask which graph the arena uses |
| Verifier Challenge | no draft | Read the challenge's rules first |
| AISTOF | not sent | As in the Phase 4 send log. An OS-isolated red team (A8), an attested TA-BUSY measurement and an H200 arena run are work items it could fund |
| SAIF (pilot discussion) | not sent | `SAIF_PILOT_BRIEF.md` is a draft. Placeholders; a public repo |
| Coefficient Giving / Tailwind | not sent | As in the Phase 4 send log |

---

## Phase 8 update (2026-12-18): Lucid Computing, and what changed for the others

**None of these drafts has been sent.** The two Lucid programmes are described below as the Phase 8 brief
describes them: their names, the hardware and confidential computing. Nothing was read from Lucid about their terms,
their selection or their reporting duties. Check the programme pages before sending, and change the asks to match.
The earlier sections stand except where this one says otherwise. The frozen kit (`FREEZE_v4.json`, 11 files) is
unchanged.

### 6. Lucid VCF Research Access (one node, 8 H200 or H100, confidential computing on)

**What it is for.**
- TPoW-v1 (Lucid's `autoresearch-challenge-tpow` at `7a440d1`) measures how much of a GPU's tensor-core capacity an
  epoch occupied. Its own `INTEGRATION.md` section 10 says that memory is not covered: "model weights can stay parked
  in the rest of HBM between filler epochs".
- `benchmarks/lucid_studio/` adds a memory commitment over this repository's DRSample+BRG labels to the same signed
  epoch claim.
- On CPU (`[MEASURED_CPU]`, at the commit of the Phase 8 run):
  - our TPoW-v1, restated from the specification alone, matches Lucid's vectors in every field;
  - the joint epoch's verifier refuses faked units, dropped instances, edited openings and openings from another
    epoch (51 tests).

**What the kit runs.** `scripts/run_lucid_studio.sh` (never run; `--dry-run` refuses without a GPU, exit 3):
1. **Preflight.** It records `nvidia-smi -q`, `topo -m`, and `conf-compute -f` and `-grs`. It refuses with exit 8
   when confidential computing is not ON, unless `--allow-cc-off` is given, which is recorded.
2. **CPU checks.** The vectors and the tests, on the rented machine.
3. **Telemetry.** nvidia-smi at 1 Hz for the whole run.
4. **TPoW.** Lucid's own harness on every GPU (`./benchmark.sh --track h200-sxm` or `h100-sxm`), unmodified, at the
   pinned commit.
5. **Memory.** On H200, the VerificationArena session (`benchmarks/verification_arena/run_h200_arena.sh`). On H100
   the step is NOT_RUN: the arena is an H200 setup.
6. **Attestation.** NVIDIA GPU attestation through `nv-attestation-sdk`, when installed (`scripts/lucid_attest.py`).
   The token's claims are recorded, not judged.
7. **Joint epoch.** Recorded as NOT_IMPLEMENTED. No GPU code runs TPoW units and the pebbling fill in one epoch yet.
   That code is the first work item once the hardware exists.

**What it would decide.** Nothing is pre-registered for this kit, so its numbers are descriptive. Before a run
counts for anything, a pre-registration must name:
- the honest-operator `rho_compute`;
- the memory part's answer deadline, set from the measured label time;
- the contention between the fill and the solver.

**Public report outline.**
1. **Setup.** Hardware identity, from `nvidia-smi -q` with serials redacted; CC state; driver; the repository commit
   and Lucid's commit.
2. **TPoW on every GPU.** Upstream's own output, unedited, and the units per second per GPU.
3. **Memory.** The arena session on H200: label time, fill time and the capacity bound at the measured deadline
   (`capacity.py`).
4. **Attestation.** The claims, compared with `benchmarks/lucid_studio/attestation_map.json`.
5. **Not run or failed.** Every NOT_RUN and failing step from `steps.jsonl`.
6. **What it does not show.** No joint epoch, no adversary, one node.
7. **Data.** The run folder and its `MANIFEST.sha256`, published within 30 days whatever they show.

### 7. Lucid Lab Access (4 H100 or RTX PRO 6000, wall power meters, 100G TAPs, no NVLink or InfiniBand)

**What it is for.** These are physical signals that the operator's own software does not write:
- wall power, read alongside NVML;
- the network traffic seen by a TAP rather than by the host.

Both bear on the open trust assumptions of the telemetry audit. Every check there reads the prover's own nvidia-smi
and DCGM data (`README.md`, "Telemetry audit"). The TAP is also where an interactive memory challenger would sit,
because the beacon's one round (3 s) is far longer than the memory check's answer room
(`benchmarks/lucid_studio/README.md`).

**What the kit runs.** `scripts/run_lucid_lab.sh` (never run). It needs `--tap-iface` and `--meter-cmd`: this
repository has no driver for the lab's meters, so the lab names the command.
1. **Preflight.** It refuses with exit 9 when NVLink (`NV#` in `topo -m`) or an InfiniBand device is present, and
   with exit 10 when the TAP interface, tcpdump or the meter is missing.
2. **CPU checks.** As in the studio kit.
3. **Recorders.** nvidia-smi at 1 Hz, the meter, and a header-only TAP capture (snaplen 128), all for the whole run.
4. **TPoW.** Upstream's harness on every GPU. On RTX PRO 6000 that is its unofficial `local-gpu` track, which
   builds the H100 solver for the GPU's own architecture and runs no hardware or power checks. Its numbers
   have no leaderboard `R_max`, and whether the solver builds on Blackwell is not known: a failed build is
   recorded.
5. **Idle baseline.** A 120 s idle period with every recorder on.

**Public report outline.**
1. **Setup.** The meter model and its rated accuracy, as the lab states them; the TAP's position in the network;
   and the no-NVLink, no-InfiniBand check.
2. **Wall power against NVML.** Both, per GPU, over idle and the TPoW runs, with their offset and lag. No energy
   closure is claimed: wall power includes the host.
3. **TAP.** Packet counts by flow, idle against the run, from headers only.
4. **Not run or failed.**
5. **What it does not show.** No adversary; on RTX PRO 6000, no official TPoW result and no `R_max`; the meter's
   accuracy is the lab's.
6. **Data,** as for section 6.

### Side Channel Cloud (update to section 1)

- The request, the kit and the stop criteria are unchanged and still frozen.
- Phase 8 adds no step to the kit and changes nothing that it scores.
- Disclose instead of the TA-REF and A27 lines of the Phase 6 sign-off: TA-REF and A27 are now closed in software in
  `cvf_inspector_agent.py`, for a reference changed after signing and for the capture given
  (`evidence/redteam/RESIDUALS.md`, Phase 8 addendum). Two cases stay open: a reference that is wrong when signed,
  and a phase folder deleted without a capture key.
- **Public report outline** (as promised in section 1):
  1. the pre-registration and `FREEZE_v4.json`, verified on the box;
  2. H1.1-H1.5 as registered, each PASS or FAIL;
  3. the descriptive steps;
  4. every failed or refused run;
  5. the bundles.

### AVO (update to section 3)

- **The earlier offer stands.** The `cvf-bf16` cards and the RFC-0008 controls; `cvf-gpt2` only as a draft adapter.
- **New, if wanted.** `packages/zk-research/FLASHPROVE_GAP_MAP.md` gives Lean statements for three of FlashProve's
  own gaps:
  - scale files that switch blocks off;
  - the caller's four duties as one predicate;
  - binding the verifier to the table commitment.
- **`cvf-gpt2`'s drift is now explained** (`evidence/phase8_cvfgpt2/README.md`):
  - with every approximation off, the CPU model matches FP32 GPT-2 on all 512 teacher-forced positions;
  - the int8 tied output head carries most of the logit error;
  - no defect was found in the code.
  - The fidelity job, which is priced on H200, is still unrun: `[GPU_REQUIRED_UNRUN]`.
- **The workload-detector cards** (`evidence/benchmarks/avo_workload_detectors/`) gain the diluted-LoRA and Kimpson
  cross-signal results, with their failures.
- **Public report outline** (if AVO hosts a run):
  1. the card;
  2. `iproofs validate` and the controls, as the benchmark prints them;
  3. what the card does not claim.

### AISTOF (narrowed; replaces the asks of section 5 and the Phase 4 update)

From Phase 8 the AISTOF request covers only what no other route here offers:
1. **Multi-node runs with NVLink or InfiniBand.** These are for the link half of memory-and-link exhaustion, and for
   the joint epoch across nodes. Lucid Lab Access excludes NVLink and InfiniBand by design, and the Research Access
   node is one machine.
2. **H200 hours beyond the other allocations,** for example a second arena session or a repeat of a failed
   registered run.

The earlier asks are withdrawn from this request: a DC meter, researcher time, and an OS-isolated red team. They
stay listed as open work items in `SUBMISSION_DOSSIER.md` 7.2.

**Public report outline.**
1. Setup: the nodes, the fabric (`nvidia-smi topo -m`, `ibstat`) and the commits.
2. The link-exhaustion and multi-node results, each tagged.
3. Every failed or refused run.
4. What it does not show.
5. The run folders and manifests, within 30 days.

### Send log (Phase 8; the tables above are kept as the records of the earlier phases)

| Target | Sent | Blocking before sending (Phase 8) |
|---|---|---|
| Lucid VCF Research Access | not sent | Read the programme's terms; placeholders; a public repo at a pinned commit; a pre-registration for any number that is to decide something |
| Lucid Lab Access | not sent | As above, plus ask which meter and TAP the lab provides, and the command that reads the meter |
| Side Channel Cloud | not sent | As in the Phase 6 send log, with the TA-REF and A27 disclosure above |
| AVO | not sent | As before. Do not offer `cvf-gpt2` as a prover |
| SASH | not sent | As in the Phase 6 send log |
| AISTOF | not sent | Narrowed as above. Check the current application route |
| Modal, SAIF, Coefficient Giving / Tailwind | not sent | As in the Phase 6 send log |

## Phase 9 update (2026-12-21): four corrections to the drafts, and SB 27's dates

These correct wording in the drafts above, which are kept as the records of their phases. Nothing has been sent
(send log below). Use the replacement wording in any message sent from now on.

**Correction 1: the T4 runs** (sections 1 and 2, the Phase 4 Side Channel Cloud message question 1, and section 5).
- "no pass among eight runs", "none of them a pass" and "none passed" are true, but they say nothing about why.
- Replace each with: "none of eight runs passed. Six (runs 3-8) missed the registered 5% rule, with a closure gap plus
  slack of 11.7-39.8%, and two gave no result: run 1 stopped at its self-test, and run 2's bundle was lost"
  `[MEASURED_HW:Tesla T4 (NVML only, spoofable):aeb765c/1437be4/8735b11]`.
- Sources: `evidence/runs_t4/README.md` (the table) and `evidence/runs_t4/SLACK_LEFT.md` line 64 (the 5% rule).

**Correction 2: Gargiulo and Kulp, diluted LoRA** (the Phase 8 AVO update; any message that says "diluted LoRA stays
open").
- Say whose detectors it is open for.
- Add: "That is for this repository's detectors. The paper's own second test, a rescue rule keyed to the optimizer
  update's signature (arXiv:2609.00309 v2, Appendix A.1), reports diluted-LoRA detection of 90-100% (genuine
  detector), 98-100% (unseen strategy) and 100% (unseen model), at 0.6 to 2.5 points more false alarms. It needs raw
  current, which the published tables lack, so we have not run it."
- The 98% or more holds for the unseen-strategy detector only.

**Correction 3: Kimpson** (the 60-second summary, corrected in place above; any message that cites the 10.1%).
- The 10.1% false alarms and the 0 of 170 windows come from this repository's L2 logistic regression.
- Kimpson's own detector is a one-class isolation forest fitted to declared windows only. His paper
  (arXiv:2611.29982 v1, sections 2.5 and 3.1) reports at least 99.9% of prohibited-training windows flagged on
  development data, test false positives of 0.6% on decode and 0.1% on idle, and all 188 scored test-day episodes
  detected. Section 3.2 shows it failing silently with an incomplete reference.
- We have not re-run his detector.

**Correction 4: Side Channel Cloud, what the frozen kit measures** (section 1 and the Phase 4 message, question 2).
- Add: "The frozen kit reads one physical channel, your DC-coupled meter (PowerSensor3 by default). It has no network
  or optical-tap step. It does not run calibration poisoning (R03) or slope poisoning (R08) as GPU loads: those
  results are simulation-only, and as GPU loads they are NOT_IMPLEMENTED in the kit."
- Sources: `scripts/run_sidechannel_cloud.sh` lines 17, 115 and 237; no line of it or of `scripts/sidechannel/kit.py`
  names a tap or tcpdump.

**AVO update: the gap map has moved.**
- `packages/zk-research/FLASHPROVE_GAP_MAP.md` now redirects to two files:
  - `FLASHPROVE_V1_GAP_MAP.md`: 0.16.0, historical;
  - `FLASHPROVE_V2_GAP_MAP.md`: FlashProve 0.20.0 and FlashProve-Next v2.0.0.
- The V2 map maps 17 gap families that FlashProve documents, with three new Lean models
  `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` and CPU reproducers. It reports no new flaw.

**SB 27 (update to the Phase 4 section).**
- All three dates, April 1, 2027; May 5, 2027; and October 1, 2028, appear in the introduced text as reproduced at
  https://humancontrolact.org/text/ ("Introduced Dec 7, 2026"; a site of Encode and Secure AI Project).
- The official leginfo page still returned HTTP 403. The bill is introduced, not enacted.
- Details: `SAIF_PILOT_BRIEF.md` section 2.

### Send log (Phase 9; the tables above are kept as the records of the earlier phases)

Nothing sent. Every route stays "not sent".

## Phase 10 update (2026-12-21): a first Lucid run on one H100 NVL

**Where it stands.** The Lucid VCF Research Access form was submitted in December 2026. It is not approved, and nothing
has run.

**What changed from section 6.** Lucid's documentation lists no H200, and confidential computing only on the B300 and
RTX PRO 6000 nodes. The table and the commands are in
[`benchmarks/lucid_studio/README.md`](../benchmarks/lucid_studio/README.md).
- The first request is one H100 NVL for about 8 hours. That is an estimate: nothing here times these scripts.
- It runs Lucid's own harness on the `h100-nvl` track, then measures label time, lookup and host round trip.
- It leaves out the arena session (H200 only), attestation, and section 7's power and TAP run.
- The timings are descriptive. A pre-registered deadline and the joint epoch's GPU code come only if they allow one.

**AVO.** On 2026-12-21 AVO's live FlashProve page moved to FlashProve 2. The scale-file record in
[`phase8_flashprove/avo_kl_bin/`](phase8_flashprove/avo_kl_bin/README.md) is about an archived 0.16.0 session.

### Send log (Phase 10; only routes that changed)

| Route | Status |
|---|---|
| Lucid VCF Research Access | form submitted, December 2026; not yet approved |
