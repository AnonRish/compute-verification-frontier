# Applying for compute: hardware access and benchmark pitches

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
> We maintain an open-source, preregistered pilot that checks whether a GPU's energy and busy-time can be fully accounted for by the work it declares (`plan-a-closure`, federated into <public repo URL> at <commit>). The question it was built for, whether hidden work below 5% of a GPU's capacity can be detected, is about H100-class GPUs. It is decided only against an independent, absolute power meter. So far we have run it only on Tesla T4s, reading the GPU's own NVML counters. None of those eight runs passed: three were underpowered, and three runs plus one campaign failed. We publish them all `[MEASURED_HW:Tesla T4 (NVML only, spoofable):8735b11]`.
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
> <name>, <affiliation or "independent">, <contact>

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

> We run an open-source, preregistered GPU energy- and busy-time-closure pilot. It has run only on Tesla T4s, with no pass among eight runs, all published `[MEASURED_HW:Tesla T4 (NVML only, spoofable):8735b11]`. We are asking for <amount> in credits for <N> smoke and medium pilots on H100, H200 and B200. That would give the first measurements of efficiency slack and the energy floor on those architectures, as replications anyone can repeat from `scripts/modal_tier0.py`. Results are published within 30 days whatever they show. Repository: <URL at commit>.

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
> Hello <name>,
>
> We have been building against `inference-proofs` at `25769c4` and `poc-memory-exhaustion` at `ad5a14a`, and would like to contribute results back and ask for a review.
>
> 1. **A small Lean 4 lookup verifier (hard-SiLU, Q8.8).** Soundness to 2^-128 and canonical, unique proofs are machine-checked, using only the three standard axioms and with no `sorry` `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`. Its Claim Card is honest about the limits: it proves h-swish, not true SiLU (about 257x over FlashProve-Next's bf16 bound `[SIMULATED_ONLY]`); it is neither zero-knowledge nor succinct; and its parser, compiler and RNG are not proved. We would value your view on whether such a card belongs in the board at all, and on whether we graded it correctly.
> 2. **A mutation and sanitizer audit of FlashProve's `cp_verify` at `9e2bdd8`.** It rejected 6,580 of 6,580 mutated proofs, and ran UBSan, ASan and pattern-init builds with no reports on 121 inputs. This is tested, not proved; the details are in our audit.
> 3. **For memory exhaustion.** Measured on a CPU at n = 2^16, a BRG edge *added* to DRSample (indegree 3) raised a space-saving prover's recompute cost to 1.81x plain DRSample at a 1/4 memory budget. *Replacing* the long edge, as the reference Antiparallel-DRS-BRG code does, lowered it to 0.79x `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` (2 x 1,000 fresh challenges; the ranges are min-max over the two, not confidence intervals). The reference code at `d2fe11d` also hard-codes an 18-bit reversal and reseeds `srand` on every call `[SIMULATED_ONLY]` (static reading plus transcription). None of this was measured on HBM.
>
> **The ask:** a review of the Claim Cards and of the controls run. If you can, we would also like to run our DRSample variants on the same H100 setup as your 1 GiB and 10 GiB timing experiments, as a preregistered, jointly published run.
>
> Repository and audit: <URL at commit>.
>
> <name>, <contact>

---

## 4. SASH: SG AI Safety Hub (`verification-arena`)

**Context.** VerificationArena (`9dfbc91`) runs Qwen2.5-32B on a single H200. Its Blue Team defends with memory and link exhaustion; its Red Team looks for the fastest passing training run. We have **not** run the Arena: it needs an H200.

> **Subject:** Memory-exhaustion graph choice for VerificationArena: a CPU result and a request to test it on the H200 setup
>
> Hello <name>,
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
> Repository and audit: <URL at commit>.
>
> <name>, <contact>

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
> <name>, <affiliation>, <contact>; repository <URL at commit>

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
