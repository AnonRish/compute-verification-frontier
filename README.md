<div align="center">

# Compute Verification Frontier

**Research code toward checking that AI compute is used only as declared without trusting the operator.**

[![CPU checks status](https://github.com/AnonRish/compute-verification-frontier/actions/workflows/cpu-checks.yml/badge.svg)](https://github.com/AnonRish/compute-verification-frontier/actions/workflows/cpu-checks.yml)
[![Lean proofs status](https://github.com/AnonRish/compute-verification-frontier/actions/workflows/lean-proofs.yml/badge.svg)](https://github.com/AnonRish/compute-verification-frontier/actions/workflows/lean-proofs.yml)
[![Silicon formal status](https://github.com/AnonRish/compute-verification-frontier/actions/workflows/silicon-formal.yml/badge.svg)](https://github.com/AnonRish/compute-verification-frontier/actions/workflows/silicon-formal.yml)
[![Repository hygiene status](https://github.com/AnonRish/compute-verification-frontier/actions/workflows/repo-hygiene.yml/badge.svg)](https://github.com/AnonRish/compute-verification-frontier/actions/workflows/repo-hygiene.yml)
[![Docker image status](https://github.com/AnonRish/compute-verification-frontier/actions/workflows/docker-image.yml/badge.svg)](https://github.com/AnonRish/compute-verification-frontier/actions/workflows/docker-image.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

[What is new](#what-is-uniquely-new-here) · [What this is](#what-this-is) · [Start here](#start-here) · [What is shown today](#what-is-shown-today) · [Figures](#figures) · [Policy mapping](#policy-mapping) · [Run the checks](#run-the-checks-yourself) · [Repository map](#repository-map) · [Help wanted](#help-wanted)

</div>

> [!IMPORTANT]
> **Status: research prototype. Nothing here has run on an H100 or H200 yet, and no GPU run by this project, all on small Tesla T4s, has passed as a whole.** Machine-checked proofs and CPU tests back the results below. Every result says how it was established ([tags](#how-results-are-labelled)).
>
> Five GitHub Actions workflows re-run them: **CPU checks** (the freeze hashes, the test suites, the regressions and the gate); **Lean proofs** (the core package, the Mathlib half in `real/` and the pebbling crate); **Silicon formal** (SymbiYosys gates 1 and 2, and an eBPF kernel-verifier load); **Repository hygiene** (links, the figures against their evidence, workflow lint and a leak scan); and the **Docker image**, which re-runs the checks inside the pinned image. The first four run on every push; the Docker image runs when its `Dockerfile`, `Makefile` or workflow changes.

## What is uniquely new here

Three lines of work, in the order to read them. Each result is tagged with how it was established, and none has run
on an H100 or H200 by this project.

1. **Lean 4 proofs of bf16 lookup tables, and of the checks FlashProve leaves to its caller.**
   - Five bf16 tables (SiLU, exp, sigmoid, cos, sin) are each within 2^-8 · |f(x)| + 2^-120 of the real function on
     every finite code. On raw bytes, a wrong claim is accepted on at most 2^-128 of the challenges
     `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`.
   - New in Phase 8, for three gaps FlashProve names itself
     ([v1 gap map](packages/zk-research/FLASHPROVE_V1_GAP_MAP.md), FlashProve 0.16.0, historical; 106 new declarations
     `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`):
     - a scale-file check, `allBlocksActive`, that FlashProve's idle scale file fails and its reference words pass;
     - a hardened entry predicate in which none of its four checks is implied by the others;
     - binding of the verifier to the pinned table commitment.
   - Tables corrupted at 1, 16 and 256 entries are rejected whenever a request touches a corrupted entry
     `[MEASURED_CPU:Intel64 Family 6 Model 186:7d37ac9]`. Phase 8's first run used an uncommitted tree on top of
     `d86f789`. It was re-run on the clean commit `7d37ac9`, with no change to the tree before or after the build, and
     gave the same verdicts ([log](evidence/phase8_flashprove/rerun_7d37ac9/run.log)).
   - New in Phase 9, for FlashProve 0.20.0 (`cb71ef0`) and FlashProve-Next v2.0.0
     ([v2 gap map](packages/zk-research/FLASHPROVE_V2_GAP_MAP.md)):
     - 17 gap families that FlashProve documents itself, each cited by file and line; no new flaw found;
     - Lean models of three of them (34 new declarations `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`): a
       label bound by a list, not a hash; a monotone counter that stops a disk-image rollback; and the range test
       that makes signed and unsigned bf16 advice agree;
     - CPU reproducers in [`fp2_audit/`](packages/zk-research/fp2_audit/README.md): `[SIMULATED_ONLY]` models, and
       our `cvf-bf16` rejecting ReLU, step and GELU tables wherever a request touches a code where they differ
       from SiLU `[MEASURED_CPU:Intel64 Family 6 Model 186:093e827]` ([records](evidence/track8_flashprove_v2/README.md)).
   - Not covered: FlashProve's CUDA and C++ binaries, and BLAKE2b as a random oracle.
2. **Poisoning fixes with their limits stated, and negative results on published H200 traces.**
   - R03: calibration poisoning, closed in simulation under the trust assumption TA-BUSY `[SIMULATED_ONLY]`.
   - R08: slope poisoning, closed in simulation under TA-SLOPE `[SIMULATED_ONLY]`.
   - T4-ECHO: refused values echoed into the verdict, closed in software.
   - TA-REF and A27: a signed reference bundle and a check that the telemetry covers the whole capture. These are
     closed in software for a reference changed after signing and for the capture given
     ([residuals](evidence/redteam/RESIDUALS.md)). A reference that is wrong when signed is still open, as is a phase
     folder deleted without a capture key.
   - None of these is "unpoisonable": each closure names what it trusts.
   - Negative results on the published H200 corpora ([public_h200](evidence/benchmarks/public_h200/README.md)):
     - Kimpson corpus: this repository's logistic-regression monitor alarms on 10.1% of negative windows at its 1%
       threshold. That is not Kimpson's own detector, a one-class isolation forest fitted to declared work only. For it,
       the paper reports at least 99.9% of prohibited-training windows flagged (development data), and test false
       positives of 0.6% on decode and 0.1% on idle (arXiv:2611.29982 v1, section 3.1). Phase 18 re-implements it on the
       same recordings: it flags 0.6% of declared decode and 0.1% of declared idle windows, 100.0% of windows with training beside serving at 25%, and sees 188 of 188 hidden training episodes
       `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]`. Crest and band normalisation do not rescue the cross-signal check:
       bands catch every spoof, but they also flag 119 of 300 honest traces
       `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]`.
     - Gargiulo and Kulp: diluted LoRA stays open for this repository's detectors. The paper's own second test, a
       rescue rule keyed to the optimizer update's signature (arXiv:2609.00309 v2, Appendix A.1), reports diluted-LoRA detection
       of 90-100% (genuine detector), 98-100% (unseen strategy) and 100% (unseen model), at 0.6 to 2.5 points more
       false alarms. It needs raw current, which the published tables lack, so it is not re-run here. Our degree-2 and
       three-class detectors catch no more single windows
       than the linear one. Pooling a label's 10 captures catches 15 or 16 of its 17 labels, but it also alarms on 5
       to 9 of 42 negative labels `[MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s@bcd3f8d]`.
3. **A memory-occupancy companion to Lucid Computing's TPoW-v1, with kits for physical telemetry.**
   - TPoW-v1 is restated from its specification and matches Lucid's known-answer vectors bit for bit on CPU.
   - A joint epoch adds a cvf-pebbling memory commitment to TPoW's tensor-core occupancy. It is a candidate design for
     the memory gap that `INTEGRATION.md` section 10 names; its soundness depends on a deadline not yet measured on
     HBM ([`benchmarks/lucid_studio/`](benchmarks/lucid_studio/README.md)). Since Phase 18 its verifier can
     take the public random rounds themselves and check their signatures (`joint_profile.verify_rounds`). Upstream's
     security review lists that check as open.
   - Two kits are written but not run (`[GPU_REQUIRED_UNRUN]`):
     - 8 GPUs with confidential computing on;
     - 4 GPUs with wall power meters and 100G network TAPs.
   - The memory part has no answer deadline yet. The rule that derives one was corrected in Phase 12: beside a host core
     that answers from host memory in 0.33 us a round, none of 45 simulated timings has a deadline `[SIMULATED_ONLY]`,
     and on a T4 the rule refuses too: an honest round takes 3.28 us, a host core 0.79 us `[MEASURED_HW:Tesla T4:068d993]`
     ([correction](benchmarks/verification_arena/README.md#correction-phase-12-2026-12-24-the-deadline-rule-left-out-two-costs)).

## What this is

Some proposals for international AI agreements, including AI 2040's *Plan A* and *The Feasibility of a Hardwired Pause of Frontier AI Training*, rely on an outside party being able to check that a datacenter runs only the work it declares: for example, serving existing models rather than secretly training new ones. The checks have to work without seeing model weights and without taking the operator's word for anything.

This repository builds and tests five kinds of check:

| Check | The question it asks | Where |
|---|---|---|
| Energy and busy-time accounting | Can all of a GPU's energy and busy time be explained by declared, verified work? Whatever is left over bounds the hidden work. | [`packages/pilot`](packages/pilot/) |
| Telemetry audit | Is the GPU's telemetry complete and unedited, and does each phase look like the workload it claims to be? | [`benchmarks/verifier_challenge`](benchmarks/verifier_challenge/) |
| Proof-checked verifiers | Is a claimed output of a model operation correct? The verifier's soundness is proved in Lean 4. | [`packages/zk-research`](packages/zk-research/) |
| Memory challenges | Is the device's memory really filled with the verifier's challenge data, leaving no room for hidden work? | [`packages/zk-research/crates/pebbling`](packages/zk-research/crates/pebbling/), [`benchmarks/verification_arena`](benchmarks/verification_arena/) |
| Chip-level governance designs | Can the rules be enforced inside the chip itself: inference-only accelerators, clock-cycle licences, signed telemetry receipts? | [`packages/silicon`](packages/silicon/) |

Shared wire formats and signed-receipt schemas live in [`packages/contracts`](packages/contracts/). Every result, including every failed run, is kept in [`evidence/`](evidence/).

## Start here

| You are | Start with | Then |
|---|---|---|
| Anyone, with five minutes | [What is shown today](#what-is-shown-today), or the [plain-English guide](docs/PLAIN_ENGLISH_GUIDE.md) for non-specialists | [`SUBMISSION_DOSSIER.md`](evidence/SUBMISSION_DOSSIER.md) (newest sign-off at the end); [Run the checks yourself](#run-the-checks-yourself) |
| AVO or FlashProve: the formal proofs | [`FLASHPROVE_V2_GAP_MAP.md`](packages/zk-research/FLASHPROVE_V2_GAP_MAP.md) (0.20.0; [v1](packages/zk-research/FLASHPROVE_V1_GAP_MAP.md), historical) | [`packages/zk-research/README.md`](packages/zk-research/README.md) |
| AVO `workload-detectors`, or researching H200 power traces | [`evidence/benchmarks/public_h200/README.md`](evidence/benchmarks/public_h200/README.md) | [`evidence/benchmarks/avo_workload_detectors/`](evidence/benchmarks/avo_workload_detectors/) |
| The Verifier Challenge | [`VERIFIER_CHALLENGE_BRIEF.md`](evidence/VERIFIER_CHALLENGE_BRIEF.md) | [`benchmarks/verifier_challenge/`](benchmarks/verifier_challenge/) |
| Lucid Computing: Verifiable Studio (free via VCF Research Access Program; Slurm cluster with B300 CC, H100 SXM, H100 NVL, RTX PRO 6000 CC, plus optical taps/side-channel probes), or TPoW-v1 | [`benchmarks/lucid_studio/README.md`](benchmarks/lucid_studio/README.md) | [`run_lucid_studio.sh`](scripts/run_lucid_studio.sh), [`run_lucid_lab.sh`](scripts/run_lucid_lab.sh); the [Lucid sections of `APPLY_FOR_COMPUTE.md`](evidence/APPLY_FOR_COMPUTE.md#phase-8-update-2026-12-18-lucid-computing-and-what-changed-for-the-others) |
| Side Channel Cloud, AISTOF, or another compute funder | [`APPLY_FOR_COMPUTE.md`](evidence/APPLY_FOR_COMPUTE.md) | [`scripts/run_sidechannel_cloud.sh`](scripts/run_sidechannel_cloud.sh) and the [kit's README](scripts/README.md) |
| SG AI Safety Hub: VerificationArena | [`benchmarks/verification_arena/README.md`](benchmarks/verification_arena/README.md) | |
| SAIF, or planning a verification pilot | [`SAIF_PILOT_BRIEF.md`](evidence/SAIF_PILOT_BRIEF.md) | |
| Hardware-governance or chip researcher | [`packages/silicon/README.md`](packages/silicon/README.md) | |
| Policy, input-control or agreement reader (*Plan A*, *Hardwired Pause*, SAIN, VCAD, SB 27) | [Policy mapping](#policy-mapping) | [`ASSUMPTIONS.md`](ASSUMPTIONS.md) |
| Red teamer or auditor | [`RESIDUALS.md`](evidence/redteam/RESIDUALS.md) | the [regression tests](evidence/redteam/regressions/), the [index of every evidence folder](evidence/INDEX.md), [report a break](https://github.com/AnonRish/compute-verification-frontier/issues/new/choose) |

## How the pieces fit together

```mermaid
flowchart TB
    accTitle: How the parts of this repository fit together
    accDescr: The frozen hardware kit in scripts/ would run the accounting on a real H100 or H200 but has not been run yet. On the prover's side, GPUs produce telemetry, claimed outputs and answers to memory challenges, and the governance chip designs in packages/silicon add signed receipts in the formats defined in packages/contracts. Four groups of checks read these signals: energy and busy-time accounting in packages/pilot, the telemetry audit in benchmarks/verifier_challenge, Lean-proved verifiers in packages/zk-research, and memory challenges in the pebbling crate and benchmarks/verification_arena. Every result goes to evidence/, tagged with how it was established.

    KIT["Frozen H100/H200 kit: scripts/<br/>not yet run on a GPU"]

    subgraph prover ["Prover: the datacenter"]
        GPU["GPUs<br/>telemetry, claimed outputs,<br/>challenge answers"]
        CHIP["Governance chip designs<br/>packages/silicon"]
    end

    FMT["Shared formats and signed receipts<br/>packages/contracts"]

    subgraph verifier ["Verifier: the checks in this repository"]
        ACC["Energy and busy-time<br/>accounting<br/>packages/pilot"]
        TEL["Telemetry audit<br/>benchmarks/<br/>verifier_challenge"]
        LEAN["Lean-proved verifiers<br/>packages/zk-research"]
        MEM["Memory challenges<br/>pebbling crate,<br/>verification_arena"]
    end

    EV[("evidence/<br/>every result tagged, failures kept")]

    KIT -.->|would run the accounting| GPU
    GPU --> ACC & TEL & LEAN & MEM
    CHIP -->|signed receipts| FMT --> ACC
    ACC & TEL & LEAN & MEM --> EV
```

The same structure in words is the table under [What this is](#what-this-is).

## What is shown today

Each row says what has been established, how, and the largest gap that remains. Open a row's details below the table for the exact figures, their full tags and the evidence files.

| Area | Established | How | Largest open gap |
|---|---|---|---|
| Proof-checked verifiers | Soundness, and the error bounds of five bf16 tables (SiLU, exp, sigmoid, cos, sin), are machine-checked using only Lean's standard axioms; no false accept in the CPU test battery | `LEAN_PROVED`, `MEASURED_CPU` | Covers single operations' decision functions, not file I/O, the compiler or a whole model; not zero-knowledge |
| Telemetry audit | On a published two-host H100 dataset, every label lie flagged and no honest phase flagged; dropped, cut, injected and reordered samples caught | `MEASURED_CPU` over third-party `MEASURED_HW` | The lies changed labels, not workloads: training mixed into inference passes up to a large share (Phase 18, simulated mixes of the real recordings); rewritten values pass; every check reads the prover's own telemetry |
| Power-trace workload detection | On two published H200 corpora, training and inference separate well offline (AUROC 0.9996 on one) | `MEASURED_CPU_OVER_PUBLIC_HW` | At its 1% threshold our logistic-regression monitor (not Kimpson's own detector) alarms on 10.1% of negative windows, and misses training hidden beside serving; the replay and cross-signal checks fail as checks; diluted LoRA stays open for our detectors (Phase 8: nonlinear detectors and pooling), while the paper's own rescue rule reports 90-100% |
| Energy and busy-time accounting | Signed trial records refuse every tested tampering of their raw data; the calibration-poisoning fix holds in simulation | `MEASURED_CPU`, `SIMULATED_ONLY` | No H100/H200 run, no independent power meter, no passing GPU run; co-running work beats the time bound with locked clocks (simulated) |
| Memory challenges | Challenges are unpredictable; a prover storing nothing misses the deadline against the rebuilders tested | `MEASURED_CPU` | A prover storing half the data passes; fast native or GPU rebuilders are not bounded; no HBM run |
| Chip-level designs | Every formal RTL task, Lean and SMT contract and firmware test passes; CI loads the eBPF program through the kernel's verifier | `SBY_PROVED`, `LEAN_PROVED`, `MEASURED_CPU` | Nothing physical: crypto stubbed in the proofs, no fabrication |
| Red-team regressions | Every confirmed break has a standalone test. All pass except four scripts that keep old sentences, since corrected: RB04 to RB06 of Phase 19 and RB08 of Phase 20 | `MEASURED_CPU` | The red teams are AI agents isolated by instruction only; the newest fixes have not been re-attacked |

<details>
<summary><b>Proof-checked verifiers</b>: figures, tags and evidence</summary>

**Shown**
- `cvf-bf16`'s SiLU table is within 2^-8 · |silu(x)| + 2^-120 of the real function silu(x) = x / (1 + e^-x) for every finite bf16 code, proved against Mathlib's `Real.exp`; NaN and ±Inf map to fixed outputs. The bound is nearly tight: the largest error is 0.996103 to 0.996104 of it. `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` at `1e45a37`
- The same bound, 2^-8 · |f(x)| + 2^-120 on every finite code, is proved for four more tables, each also nearly tight: exp (0.994158 to 0.994159 of the bound), sigmoid (0.996103 to 0.996104), cos (0.985801 to 0.985802) and sin (0.988298 to 0.988299). `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` at `620aa79` (exp, sigmoid) and `7065e1e` (cos, sin)
- On raw bytes, a claim that differs from the table's output is accepted on at most a 2^-128 fraction of the challenge triples (`decideBytes_sound`, `decideBytes_true_silu`). `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`
- The u32 decoders round-trip, rows must be strictly increasing, and accepted proofs are unique at the byte level with high probability (`decideBytes_unique_whp`). `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`
- The axiom audit covers 248 core, 1 `MainBf16` and 2,699 `real/` declarations, and finds only `propext`, `Classical.choice` and `Quot.sound` `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` at `7065e1e`. A scan of the 120 Lean sources, scripts and lakefiles finds no `sorry`, `admit`, `native_decide` or axiom declaration, and the build logs contain no `sorry` warning.
- CPU battery: controls C1-C8, P1 and P2 10/10 as expected; 512/512 single-position claim mutations rejected; 8,576 exhaustive bit flips and 8,207 mutation-family calls with 0 accepted. `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]`

**Not shown**
- The proofs cover the pure decision function, not file I/O, the operating system's random source or the Lean compiler.
- The verifier reads inputs and outputs in the clear: it is not zero-knowledge and not succinct, and it covers one operation, not a model. The earlier `cvf-lookup` verifier proves hard-SiLU (h-swish), not true SiLU.
- `cvf-gpt2` proves and verifies the Inference Proofs GPT-2 rung (512 + 512 tokens) on CPU: commit 298.6 s, prove 84.5 s and 77.8 s, verify 67.3 s and 67.7 s without the model folder, 513 MB per proof `[MEASURED_CPU:f88f08e]`. It is transparent, not zero-knowledge; the proved model is `cvf-gpt2-q` (GPT-2 with int8 weights, 12-bit activations and fixed-point attention), not FP32 GPT-2; its soundness level is analytic, not machine-checked; and the benchmark's own `validate` still fails its `image` rule. Phase 18 brought the entry up to the benchmark's rules of December 2026. The benchmark itself has not run its fidelity check. A CPU estimate passes, with our judge and a saved copy of one prompt text whose live version no longer matches the benchmark's pin: the token is GPT-2's own choice at 81.7% of the positions outside loops, against a bar of 66.6% `[MEASURED_CPU:WSL Ubuntu, Intel64 Family 6 Model 186:cb275dc]`.

**Evidence:** [`track4_bf16/README.md`](evidence/track4_bf16/README.md), [`phase4_expsig/`](evidence/phase4_expsig/README.md), [`phase4_trig/`](evidence/phase4_trig/README.md), [`phase4_cvfgpt2/`](evidence/phase4_cvfgpt2/README.md), Claim Cards (d) and (e) in [`CLAIM_CARDS/README.md`](evidence/CLAIM_CARDS/README.md), [`BENCHMARK_READINESS.md`](evidence/benchmarks/BENCHMARK_READINESS.md)

</details>

<details>
<summary><b>Telemetry audit</b>: figures, tags and evidence</summary>

**Shown**
- Declared-workload audit (`label_audit.py`), leave-one-host-out on the third-party Verifier Challenge Traces v0.1 (two hosts with 2 × H100 each): 6/6 label lies flagged and 0/8 honest phases flagged (Wilson 95%: 61-100% and 0-32%). `[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`
- Telemetry integrity (`inspector.py`, cadence profile `nvidia_smi_1hz`): 0/28 honest streams fail, and each of six re-hashed tampers (10% of rows dropped, a 60 s block dropped, one row dropped, the last 10 s cut, one sample injected, two rows swapped) is caught 28/28. `[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`
- `cvf_inspector_agent.py` offers these checks through the Verifier Challenge's `inspect(commitment, records)` interface and fails closed on anything it cannot evaluate. The author's own AI red-team agent broke it 11 ways (6 wrong verdicts, 5 crashes); all 11 are fixed and their reproducers pass. `[MEASURED_CPU:Intel64 Family 6 Model 186:d00a80b]` (two over the dataset, nine `[SIMULATED_ONLY]`). Its suite, with the red-team tests, gives 122 passed and 1 expected failure at `803571a`. The Phase 3 break (a tampered reference plus omitted honest jobs) is closed in software by Phase 8's signed reference and whole-capture coverage check. The remaining strict `xfail` is a phase folder deleted without a capture key ([`RESIDUALS.md`](evidence/redteam/RESIDUALS.md), Phase 8 addendum) `[SIMULATED_ONLY]`. CI re-runs it.

**Not shown**
- **Training mixed into inference passes the label audit.** The dataset's lies change labels, not workloads, so Phase 18
  mixed a host's own honest training recordings into its honest inference recording. With nothing else hidden, training
  that takes up to 7 to 44% of the time passes, depending on the host and the job. With links, memory and PCIe traffic
  hidden too, it is up to 52 to 84%. Checking two-minute windows catches one solid block above 8 to 11%, but not
  training spread evenly. These are `[SIMULATED_ONLY]` mixes, at `cb275dc`. On the recordings as they are, such windows
  flag 5 of 86 honest ones `[MEASURED_CPU:Intel64 Family 6 Model 186:cb275dc]`. Both are over
  `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]` ([results](evidence/benchmarks/verifier_challenge/README.md)).
  No real mixed run has been tested.
- Every check reads the prover's own nvidia-smi and DCGM data. A prover who controls the host can write consistent, plausible streams, and values that are rewritten and re-hashed are not detected (0/28).
- Two hosts only, and the cadence constants were chosen after measuring these 28 streams, so the 0/28 is in-sample.
- Leaving a job, or a busy GPU, out of the records is caught when the capture still holds its telemetry (Phase 8, `capture_time_coverage`). It is still missed if the prover also deletes that phase folder from the capture and no capture key binds it: the remaining A27 strict `xfail` ([`RESIDUALS.md`](evidence/redteam/RESIDUALS.md)).

**Evidence:** [`VERIFIER_CHALLENGE_BRIEF.md`](evidence/VERIFIER_CHALLENGE_BRIEF.md), [`benchmarks/verifier_challenge/README.md`](evidence/benchmarks/verifier_challenge/README.md), [`redteam/phase7_agent/REPORT.md`](evidence/redteam/phase7_agent/REPORT.md)

</details>

<details>
<summary><b>Power-trace workload detection</b>: figures, tags and evidence</summary>

**Shown**
- Gargiulo and Kulp corpus (one H200 NVL, 10 MHz): AUROC 0.9996 [0.9986, 1.0]; at the deployed 1% threshold, TPR 0.980 with a realised false-alarm rate of 8/420 = 1.9%. Our detector catches diluted LoRA training 46.5% (naive) and 61.8% (adversary-aware) of the time. For its three detectors, the paper's own optimizer-update rescue rule reports 90-100%, 98-100% and 100% (arXiv:2609.00309 v2, Appendix A.1; not re-run here). Phase 8's degree-2 and three-class detectors do no better per window, and pooling a label's 10 captures alarms on 5 to 9 of 42 negative labels ([results](evidence/benchmarks/public_h200/README.md)). `[MEASURED_CPU_OVER_PUBLIC_HW:hf:simgar/h200-power-workload-traces-10MHz_5s]`
- Kimpson corpus: our continuous monitor (an L2 logistic regression, not Kimpson's one-class detector) reaches AUROC 1.0 over 2,040 test windows and catches 192 of 192 hidden episodes (median delay 0.98 s). `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]`

**Not shown**
- At the threshold set for 1%, our monitor alarms on **10.1%** of negative test windows, and training run beside serving at 25% is flagged in **0 of 170** windows. Both figures hold at once: inside the test split the score ranks every training window above every negative window (AUROC 1.0), but the 1% threshold, set on one calibration run per condition, does not transfer to other sessions. Our logistic regression on the paper's 300-window replication set gives TPR 0.000 at 1% FPR. For Kimpson's own kind of detector on the same recordings, see the [Phase 18 table](evidence/benchmarks/public_h200/README.md).
- The NVML replay check (6/19 honest runs flagged, 1/19 replays caught) and the cross-signal check (20/100 honest flagged, 20/100 spoofed caught) fail as checks; their replays and swaps are `[SIMULATED_ONLY]`.
- Both corpora are AC-coupled current on one GPU's auxiliary conductors: no DC, so no power or energy, and this project captured none of it (`[GPU_REQUIRED_UNRUN]`).

**Evidence:** [`benchmarks/public_h200/README.md`](evidence/benchmarks/public_h200/README.md)

</details>

<details>
<summary><b>Energy and busy-time accounting</b>: figures, tags and evidence</summary>

**Shown**
- A signed trial folder is refused when its whole-file raw-data hash is missing, null or malformed, or when its data were edited after signing (regressions R04-R06 PASS). `[MEASURED_CPU:Intel64 Family 6 Model 186:8643a1f]` on `[SIMULATED_ONLY]` trials. Across binding attacks: 15/15 refused, 0/16 honest folders flagged. `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]` on `[SIMULATED_ONLY]` trials plus 6 committed T4 bundles
- The busy-time channel's fix against calibration poisoning (R03): coverage 1.000 under poisoning. `[SIMULATED_ONLY]`
- The pilot's test suite: 513 passed and 24 skipped on Windows (a first run had one timing failure, kept on record) `[MEASURED_CPU:Intel64 Family 6 Model 186:46ae317]`; 537 passed on WSL `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:46ae317]`

**Not shown**
- Any run on an H100 or H200, or against an independent DC power meter. Of the pilot's eight Tesla T4 shakedowns (Colab and Kaggle, 8-12 November 2026, the GPU's own NVML counters only, before the pilot was merged here), none passed. Six (runs 3-8) missed the registered 5% rule: closure gap plus slack of 11.7-39.8%, scored underpowered for runs 3-5 and failed for runs 6-8. Two gave no result: run 1 stopped at its self-test, and run 2's bundle was lost. `[MEASURED_HW:Tesla T4 (NVML only, spoofable):aeb765c/1437be4/8735b11]` (pre-merge commits, mapped in [`COMMIT_HISTORY.md`](packages/pilot/docs/COMMIT_HISTORY.md))
- With clocks locked, a co-running hidden load (`mimic_overlap`) beats the busy-time bound: coverage 109/146 = 74.7% against the 95% required. `[SIMULATED_ONLY]` Slope poisoning still defeats the registered `FREEZE_v4` test (H1.4); the separate `slope_anchor` check, a secondary analysis outside the pre-registration, closes it in simulation only, under TA-SLOPE `[SIMULATED_ONLY]`. The assumption that the busy counter reads 0 at idle (TA-BUSY) has never been measured.
- `closure verify` checks a new trial against the key in its own folder; it does not authenticate who signed it.

**Evidence:** [`SUBMISSION_DOSSIER.md`](evidence/SUBMISSION_DOSSIER.md), [`runs_t4/README.md`](evidence/runs_t4/README.md), [`track4_timechannel/README.md`](evidence/track4_timechannel/README.md), [`redteam/RESIDUALS.md`](evidence/redteam/RESIDUALS.md)

</details>

<details>
<summary><b>Memory challenges</b>: figures, tags and evidence</summary>

**Shown**
- Challenges come from a fresh 32-byte OS-CSPRNG nonce drawn after the prover's stored set is hashed, so a prover cannot know them in advance (regression R02 PASS). `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`
- In the Rust pebbling crate at n = 2^16 with a 1/4 storage budget, the "overlay" bit-reversal variant makes the best space-saving prover recompute 1.81× (1.66-1.96×, the minimum and maximum of 2 repeats) as many labels per challenge as with plain DRSample. The "replace" variant, which follows the reference implementation's structure, gives 0.79×, worse than plain. `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`
- In the arena reference protocol (Python, n = 2^16), a prover that stores no labels misses the deadline in 10/10 sessions, for each of the two rebuilders tested (regression R07 PASS). `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]`

**Not shown**
- A prover that stores half of the labels passes 10/10. `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]`
- A native or GPU rebuilder is not bounded, and nothing has run on HBM or any GPU.
- Everything runs in one process: there is no two-party protocol and no remote prover.

**Evidence:** [`SUBMISSION_DOSSIER.md`](evidence/SUBMISSION_DOSSIER.md) (Result B), [`verification_arena/README.md`](evidence/benchmarks/verification_arena/README.md)

</details>

<details>
<summary><b>Chip-level governance designs</b>: figures, tags and evidence</summary>

**Shown**
- 36/36 SymbiYosys tasks (18 prove, 17 cover, 1 prove_rate) `[SBY_PROVED]` at `68e1c8d`, with the crypto stubbed; 20 Lean contract theorems `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` (Lean 4.33.1); SMT contracts 21/21 and RTL-vs-netlist equivalence with 4/4 planted netlist edits rejected, both tool-verified.
- New in Phase 17: two chips of one hardwired model joined by a sealed link, the fix that *The Feasibility of a Hardwired Pause* (§4.3) names, without a design, for models that need several chips ([one page](packages/silicon/docs/SEALED_LINK.md)). Four more SymbiYosys tasks `[SBY_PROVED]`, with the cipher as an unconstrained box, and 37 tests. A toy model, not a chip.
- Tests at `68e1c8d`: pytest 657 passed and 6 failed (CAD tools absent; the failures are kept); Rust firmware 34, gatesim 5 and zk_vcad 21 passed; the eBPF program compiles under `clang -Werror`. `[MEASURED_CPU:Intel64 Family 6 Model 186:68e1c8d]`
- At `1133acf`, gates 1 and 2 pass between WSL2 (17/19 and 44/47, every failure a missing tool) and Windows (OpenSCAD 3/3 models render as valid solids, KiCad ERC 3/3 with 0 violations, 20 Lean contract theorems), and pass whole on CI, which also loads the `netgw` eBPF program through the kernel's BPF verifier. `[MEASURED_CPU:1133acf]`
- The PUF timing failure on some CI runners (|t| = 16.333 > 10) came from the test harness, not the firmware: class 0 copied its helper data from one buffer and class 1 from 64 rotating buffers, and a null control with identical content in both classes failed as often. Both classes now copy from 64 buffers in the same rotation. Since then 0 of 160 seeds cross the bound on four CI CPU models, with the bound and the positive control unchanged. `[MEASURED_CPU:70943fa]`

**Not shown**
- Anything physical (`[REQUIRES_FOUNDRY_AND_PHYSICAL_LAB]`). The proofs do not cover MAC or hash security, production widths where the files reduce them, or the telemetry observer in the composed design.
- The eBPF program is loaded only in CI's VM, not attached to traffic; the CAD drafts are rendered and rule-checked, not built. One noisy CI runner (EPYC 7763) put the `ct_eq` timing statistic over its bound in 2 of 40 diagnostic seeds; this is recorded, not acted on.

**Evidence:** [`track4_silicon_posix/README.md`](evidence/track4_silicon_posix/README.md), [`phase6_silicon/README.md`](evidence/phase6_silicon/README.md), [`packages/silicon/VERIFICATION_REPORT.md`](packages/silicon/VERIFICATION_REPORT.md), Claim Card (f) in [`CLAIM_CARDS/README.md`](evidence/CLAIM_CARDS/README.md)

</details>

<details>
<summary><b>Red-team regressions</b>: figures, tags and evidence</summary>

**Shown**
- One standalone test per confirmed break, each asserting the secure behaviour: R01-R08 and RP6b, 9/9 PASS. `[MEASURED_CPU:Intel64 Family 6 Model 186:b175a99]`

**Not shown**
- The red teams are AI agents run by the author, isolated by instruction only and not at the operating-system level, and the newest fixes have not been attacked again.

**Evidence:** [`redteam/regressions/README.md`](evidence/redteam/regressions/README.md), [`runs/run_all.b175a99.log`](evidence/redteam/regressions/runs/run_all.b175a99.log), [`redteam/RESIDUALS.md`](evidence/redteam/RESIDUALS.md)

</details>

**The largest caveats, in one place**
1. **No H100 or H200 has run any of this.** The ten GPU runs were on Tesla T4s: none of the closure pilot's eight passed, and the two of the memory kernels end with the deadline rule refusing, as designed. The hardware kit is frozen and waiting for hardware.
2. **Every telemetry check reads the prover's own counters.** None uses an independent sensor yet.
3. **The audits and red teams are AI agents**, and nothing has had independent human review yet ([how this repository is built](#how-this-repository-is-built)).
4. **The samples are small**: two hosts for the H100 audit, and some thresholds were set on the same data they are scored on.

## Figures

[`docs/assets/make_figures.py`](docs/assets/make_figures.py) draws each figure from the committed evidence files
named in its footer. It reads the Lean bounds from the theorem statements themselves. CI redraws every figure on each
push and fails if any differs from the committed SVG (`repo-hygiene.yml`). Each figure has a light and a dark version,
and GitHub shows the one that matches your theme.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/bf16_error_bounds-dark.svg">
  <img src="docs/assets/bf16_error_bounds-light.svg" width="760" alt="Dot plot: for each of the five proved bf16 tables (SiLU, exp, sigmoid, cos, sin), the worst error as a fraction of the proved bound, between 0.9858 and 0.9961, with the high-precision reference inside each proved interval.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/h200_detection-dark.svg">
  <img src="docs/assets/h200_detection-light.svg" width="760" alt="Three panels on published H200 traces: AUROC against sample rate, from 0.9996 at 9.77 MHz down to 0.9704 at 38 kHz; evasions caught at the deployed 1% threshold, naive against adversary-aware; and, on the Kimpson corpus, the share of windows that this repository's own continuous monitor flags per condition, with training beside serving flagged in none of its windows.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/calibration_poisoning-dark.svg">
  <img src="docs/assets/calibration_poisoning-light.svg" width="760" alt="Two panels, simulation only: busy-time coverage under calibration poisoning (R03) before and after the fix, and the anchored slope-poisoning check (R08) with the registered 95% coverage line.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/pebbling_ea-dark.svg">
  <img src="docs/assets/pebbling_ea-light.svg" width="760" alt="Two panels: in the pebbling crate, the fraction of memory a cheating prover reclaims against the longest chain of labels it must recompute, on a log scale; and, in the exhaustive-attestation model, the slowdown of hidden work against the memory left over, for three stolen link speeds.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/covert_overt_matrix-dark.svg">
  <img src="docs/assets/covert_overt_matrix-light.svg" width="960" alt="Matrix of the four SAIN Plan steps: for each, the covert and the overt mechanisms a receipt must carry, as encoded in packages/contracts, and the evidence status of each step in this repository.">
</picture>

## Policy mapping

The same work, placed against each programme's own terms. The mapping is policy-neutral: it does not recommend
any programme, and no programme endorses this work. The full table, with what is missing for each, is
[`SUBMISSION_DOSSIER.md` §11.2](evidence/SUBMISSION_DOSSIER.md#112-the-policy-mapping).
[`ASSUMPTIONS.md`](ASSUMPTIONS.md) separates the covert-defection and overt-defection trust boundaries.

| Programme | What this repository has for it | Status |
|---|---|---|
| **SAIN Plan** (Evitable): exhaustive attestation, Steps 1-4 | A receipt contract per step, covert and overt mechanisms kept apart; census and tit-for-tat escrow contracts; a lithography census model; exhaustive attestation as a CPU reference, with CUDA kernels run on a T4 only. Its challenges attest the labels only; the [bulk check](benchmarks/verification_arena/BULK.md), not yet run on a GPU (in an emulator its walks give the CPU path's bytes, also over 310 GB; [what it should show on the newest GPUs](evidence/benchmarks/verification_arena/gpu_estimates.md)), bounds the whole arena | Contracts `MEASURED_CPU`; no step verified on hardware; exhaustive attestation `GPU_REQUIRED_UNRUN` |
| ***Hardwired Pause*** | Of 75 requirements, 47 traced to code and tests, 11 partly, 17 outside software; 114 printed numbers re-derived (111 OK, 3 WORDING); inference-only and cycle-licence RTL | `SBY_PROVED` RTL; no chip |
| **SAIF** | A four-step verification pilot ([brief](evidence/SAIF_PILOT_BRIEF.md)) | CPU results over third-party H100 data; no partner yet |
| **VCAD** | RCP1 signed hardware-telemetry receipts, checked by `packages/contracts` | `SBY_PROVED` meter; prototype crypto |
| **AVO** (Inference Proofs) | `cvf-bf16` and `cvf-gpt2` Claim Cards; workload-detector cards with false-alarm rates | Not submitted; `cvf-gpt2` not zero-knowledge |
| **SASH** (VerificationArena) | Memory and link exhaustion, red team E1-E8, a byte-exact C++ core | CUDA kernels run on a T4 only; no H200 run |
| **Side Channel Cloud** | The frozen, preregistered H100/H200 kit: `make h200-preflight`, `make h200-run`. It reads one physical channel, a DC-coupled meter (PowerSensor3). It has no network or optical-tap step, and it does not run calibration or slope poisoning (R03, R08) as GPU loads; those are simulation-only results | `OPEN_UNTESTED_ON_GPU` |
| **Lucid Computing** (VCF Research Access, Lab Access) | TPoW-v1 bit-exact on CPU; a joint TPoW + memory-commitment epoch; kits for 8 GPUs with confidential computing and for 4 GPUs with wall meters and TAPs ([`lucid_studio`](benchmarks/lucid_studio/README.md)) | `MEASURED_CPU`; kits `OPEN_UNTESTED_ON_GPU`; applied December 2026 |
| **AISTOF** | Requests narrowed to multi-node NVLink or InfiniBand runs and extra H200 hours ([brief](evidence/APPLY_FOR_COMPUTE.md), Phase 8 update) | Not sent |

## Run the checks yourself

You need Git and Python 3.11 or newer. No GPU is needed, and the run takes about a minute. Rust (`cargo`) and Lean 4 (`elan`) are optional: without them, the two regressions that build Rust or Lean code print `SKIP`, never `PASS`.

**macOS or Linux**

```bash
git clone -c core.autocrlf=false https://github.com/AnonRish/compute-verification-frontier
cd compute-verification-frontier
python3 -m venv .venv && . .venv/bin/activate
pip install numpy cryptography pytest "jsonschema>=4.21" pyyaml py_ecc

python evidence/redteam/regressions/run_all.py            # 9 regression tests
python -m pytest -q benchmarks/verifier_challenge/tests   # telemetry audit and agent
python -m pytest -q packages/contracts/tests              # shared formats and controls
```

**Windows (PowerShell)**

```powershell
git clone -c core.autocrlf=false https://github.com/AnonRish/compute-verification-frontier
cd compute-verification-frontier
python -m venv .venv
.\.venv\Scripts\python -m pip install numpy cryptography pytest "jsonschema>=4.21" pyyaml py_ecc

.\.venv\Scripts\python evidence\redteam\regressions\run_all.py
.\.venv\Scripts\python -m pytest -q benchmarks\verifier_challenge\tests
.\.venv\Scripts\python -m pytest -q packages\contracts\tests
```

`core.autocrlf=false` keeps every file byte-identical to the commit, so the SHA-256 hashes pinned in `evidence/` also match on Windows.

jsonschema 4.21 or later is needed: one contracts test checks the error message for an empty list, which older versions word differently (4.19.2 fails that test).

**What you should see**

| Command | Expected result | Time |
|---|---|---|
| `run_all.py` | `0 FAIL`, exit code 0. With Lean and Rust: `9 PASS, 0 SKIP`. With Rust only: `8 PASS, 1 SKIP` (R01). With neither: `7 PASS, 2 SKIP` (R01, R02) | under a minute |
| Verifier Challenge tests | `123 passed, 1 xfailed` (the A27 residual above: a phase folder deleted without a capture key, kept as a strict expected failure) | about 3 minutes |
| Contracts tests | `222 passed` | about 10 s |

CI checks these on a fresh clone with Python 3.12 on every push. The Phase 7 clean-clone run is logged in [`evidence/phase7_release/`](evidence/phase7_release/README.md).

<details>
<summary><b>Going further</b>: the Lean proofs, the full pilot suite and the hardware kit</summary>

- **Lean proofs** (needs [elan](https://github.com/leanprover/elan); the first build downloads Lean 4.36.0):
  ```bash
  cd packages/zk-research
  lake build
  lake env lean scripts/AxiomAudit.lean   # every line should list only propext, Classical.choice, Quot.sound
  ```
  The real-analysis half of the bf16 theorem is in `packages/zk-research/real/` and needs Mathlib; see [`packages/zk-research/README.md`](packages/zk-research/README.md).
- **Closure pilot test suite** (about 5 minutes on Linux, longer on Windows): `python -m pytest -q packages/pilot/tests`. Without `torch`, its torch tests are skipped
- **Memory-challenge arena tests** need CPU PyTorch: `pip install torch --index-url https://download.pytorch.org/whl/cpu`, then `python -m pytest -q benchmarks/verification_arena/tests`
- **The repository's own gate**, also the check its AI agents must pass before stopping: `echo "{}" | python .claude/hooks/verify_oracle.py` (exit code 0 means pass)
- **The H100/H200 kit** (Linux with an NVIDIA GPU, about 10 hours): see [`scripts/README.md`](scripts/README.md). On a machine without a GPU it refuses to run, with exit code 3. On the GPU box, `make h200-preflight` shows the plan and runs the read-only preflight, and `make h200-run` starts the run.
- **Everything at once, on Linux:** `make verify` runs the freeze check, the CPU suites, both Lean packages with their axiom audits, the Rust crate, silicon gates 1 and 2, the eBPF compile, the regressions (requiring 0 FAIL and 0 SKIP) and the gate. It needs the tools CI installs. The [`Dockerfile`](Dockerfile) installs the same pinned versions: `make docker-build`, then `make docker-verify`. `make help` lists every target.

</details>

## Repository map

| Folder | What is inside | Start with |
|---|---|---|
| [`packages/contracts/`](packages/contracts/) | Shared wire formats, signed hardware-telemetry receipts (RCP1), Claim Card schemas, negative controls C1-C8 and P1-P2. Python standard library only | [README](packages/contracts/README.md) |
| [`packages/pilot/`](packages/pilot/) | The closure pilot (`closure` CLI): energy, busy-time, traffic and state accounting, preregistered trials, signed trial folders | [README](packages/pilot/README.md), [START_HERE](packages/pilot/START_HERE.md) |
| [`packages/silicon/`](packages/silicon/) | Hardware-governance reference designs: SystemVerilog RTL, SymbiYosys proofs, `no_std` Rust firmware, eBPF gateway, treaty and VCAD models, CAD drafts | [README](packages/silicon/README.md) |
| [`packages/zk-research/`](packages/zk-research/) | Lean 4 verifiers `cvf-bf16` and `cvf-lookup` with their proofs, the `cp_verify` bridge, and the Rust memory-challenge crate | [README](packages/zk-research/README.md) |
| [`benchmarks/`](benchmarks/) | Adapters for outside benchmarks: the Verifier Challenge, VerificationArena and Inference Proofs | [README](benchmarks/README.md) |
| [`scripts/`](scripts/) | The frozen H100/H200 hardware kit for Side Channel Cloud | [README](scripts/README.md) |
| [`evidence/`](evidence/) | Every result, log, failed run, preregistration and audit, append-only | [Guide](evidence/README.md) |
| [`.claude/`](.claude/), [`CLAUDE.md`](CLAUDE.md) | The rules and roles of the AI agents that build, red-team and audit this repository | [CLAUDE.md](CLAUDE.md) |

More detail on how the four packages relate: [`packages/README.md`](packages/README.md).

## How results are labelled

Every quantitative claim carries one of these tags:

| Tag | Meaning |
|---|---|
| `[LEAN_PROVED:<axioms>]` | Checked by the Lean 4 kernel; the axiom audit lists every axiom used, and only `propext`, `Classical.choice` and `Quot.sound` are allowed |
| `[SBY_PROVED]` | Proved by SymbiYosys for the RTL properties as written, at their stated parameters and depths |
| `[MEASURED_CPU:<cpu>:<commit>]` | Measured on that CPU, with code at that commit |
| `[MEASURED_HW:<gpu>:<commit>]` | Measured on that GPU. `dataset@<sha>` marks a third party's capture that this project only read |
| `[MEASURED_CPU_OVER_PUBLIC_HW:<dataset>]` | Computed on a CPU by this project from a published hardware capture (for example the H200 power traces); the capture is the authors', the analysis is ours |
| `[SIMULATED_ONLY]` | From a simulation or a model, not from hardware |
| `[UNCOMPILED_NO_NVCC]` | CUDA source written but never compiled: no `nvcc` was available |
| `[GPU_REQUIRED_UNRUN]` | Needs a GPU and has not run; a kit or a request exists, no result |

Status words such as `OPEN_UNTESTED_ON_GPU`, `NOT_RUN` and `NOT_IMPLEMENTED` mark what has not been done.

The working rules behind them:
- **Failures are kept.** Failed runs, out-of-memory kills and superseded results stay in `evidence/`, labelled, next to what replaced them.
- **Append-only audits.** A correction is added as a new entry with an ID; earlier text is never deleted.
- **Preregistration before data.** Hardware hypotheses, sample sizes and analysis are fixed first, and the files that decide a result are frozen by SHA-256 ([`FREEZE_v4.json`](evidence/track4_hw/FREEZE_v4.json)). Changing any of them needs a new preregistration.
- **Regressions for breaks.** Every confirmed break gets a standalone test that fails while the break exists.

## How this repository is built

- **AI agents.** Development, red-teaming and auditing are done with AI coding agents working under the rules in [`CLAUDE.md`](CLAUDE.md); their roles are in [`.claude/agents/`](.claude/agents/).
- **The audits** in `evidence/` are written by an AI auditor agent, not by a human reviewer. They re-derive figures from logs at pinned commits and correct earlier text without deleting it.
- **The red teams** are AI agents isolated from the builders by instruction only, not at the operating-system level.
- **Federated history.** `packages/pilot` and `packages/silicon` were merged in from the author's earlier repositories `plan-a-closure` and `ai-hardware-governance`; the pilot's pre-merge history is mapped in [`COMMIT_HISTORY.md`](packages/pilot/docs/COMMIT_HISTORY.md).
- **CI.** GitHub Actions re-runs on every push ([workflows](.github/workflows/)): the freeze check, the CPU test suites and the regressions (`cpu-checks.yml`); both Lean packages, including the Mathlib half in `real/`, with their axiom audits, and the pebbling crate's fmt, clippy and tests (`lean-proofs.yml`); the silicon package's gates 1 and 2 with SymbiYosys, and an eBPF compile and kernel-verifier load (`silicon-formal.yml`); links, the figures against their evidence, workflow lint, schemas, the citation file and a leak scan (`repo-hygiene.yml`); and, when the `Dockerfile`, `Makefile` or its workflow changes, the image build with the freeze check, the CPU tests, the Rust crate, the regressions, the gate and silicon gate 1 inside it (`docker-image.yml`).

Independent human review is one of the things this project is asking for.

## Help wanted

| What would help | Why | Where |
|---|---|---|
| A bare-metal H100 and H200 with root, for about 10 hours each, plus a DC-coupled power meter on the GPU's supply | Runs the frozen kit: the first hardware test of the accounting against a meter that does not depend on the GPU's own counters | [`APPLY_FOR_COMPUTE.md`](evidence/APPLY_FOR_COMPUTE.md), [`scripts/`](scripts/) |
| More telemetry: a third host, or the Verifier Challenge's v0.2 phases | Tests the audit on new hosts and on real workload shaping | [`VERIFIER_CHALLENGE_BRIEF.md`](evidence/VERIFIER_CHALLENGE_BRIEF.md) |
| A human red team or reviewer | The audits and red teams so far are AI agents | [Report a break](https://github.com/AnonRish/compute-verification-frontier/issues/new/choose) |

Contact: [open an issue](https://github.com/AnonRish/compute-verification-frontier/issues/new/choose); [`CONTRIBUTING.md`](CONTRIBUTING.md) says what makes a report useful and which checks to run. Results are published whatever they show.

## Glossary

<details>
<summary>Terms and abbreviations used in this repository</summary>

| Term | Meaning |
|---|---|
| bf16 | The 16-bit "brain floating point" format used by AI accelerators; it has 65,536 codes |
| SiLU | The activation function silu(x) = x / (1 + e^-x), used in many current models. Hard-SiLU (h-swish) is a cheaper approximation of it |
| Lookup argument | A protocol in which a prover shows that every claimed output appears in a fixed table, checked with random challenges |
| Lean 4, `sorry` | Lean is a proof assistant whose small kernel checks every proof. `sorry` is a placeholder that skips a proof; this repository's gate rejects it |
| Standard axioms | `propext`, `Classical.choice` and `Quot.sound`, the three axioms of ordinary mathematics in Lean |
| RTL, SymbiYosys (SBY) | RTL is the hardware description (here SystemVerilog) a chip is built from; SymbiYosys is an open-source formal verification tool for it |
| eBPF | A way to run small, kernel-verified programs inside Linux; used here for a network gateway's rate limiter |
| NVML, nvidia-smi, DCGM | NVIDIA's GPU management library, its command-line tool and its datacenter monitor. All report the GPU's own counters, which whoever controls the machine can falsify |
| DC-coupled power meter | A meter on the GPU's power supply that measures absolute energy, independently of the GPU's own reports |
| Closure, closure gap | The accounting idea: declared, verified work should explain all measured energy and busy time; the unexplained remainder bounds hidden work |
| H1.4, TA-BUSY | H1.4 is the preregistered criterion of the busy-time bound. TA-BUSY is its assumption that the busy counter reads 0 when no kernel runs and can be attested |
| Preregistration, FREEZE | Hypotheses, rules and analysis fixed before any data exist; a FREEZE file pins the SHA-256 of the files that decide the result |
| Leave-one-host-out | Calibrating on one host's honest data and testing on the other host |
| Wilson interval | A confidence interval for a proportion that stays sensible at small counts |
| Pebbling, DRSample, BRG | Memory-hard graph constructions: a prover that does not store the graph's labels must recompute many of them. BRG adds bit-reversal edges |
| Canary P001 to P127 | The Canary Institute's [open problems in verifying AI agreements](https://canaryinstitute.ai/research/open-problems/). This repository touches 63 of them and solves none ([list](evidence/COVERAGE_SCORECARD.md)). P018, P019 and P022 (a telemetry read path, bounding compute from power, and a training run's power signature) are Blocked here pending hardware |
| FlexHEG | Flexible Hardware-Enabled Guarantees: on-chip guarantee processors that enforce agreed rules |
| VCAD, RCP1 | Verified Compute Allocation Disclosures, and RCP1, the signed hardware-telemetry receipt shared by `packages/silicon` and `packages/contracts` |
| Claim Card, petals | The Inference Proofs format for stating what a verification system claims. Its petals rate Integrity, Confidentiality, Fidelity, Formally verified and Trust assumptions |
| IDs in `evidence/` | F: an audit finding. K: a correction. A: an open gap. R: a regression test for a confirmed break. T, RP, RA: red-team findings from Phase 2B, Phase 6 and the agent red team |

</details>

## Citing and license

To cite this work, use GitHub's **Cite this repository** button, which reads [`CITATION.cff`](CITATION.cff).

The code is licensed under the [Apache License 2.0](LICENSE). Third-party material keeps its own licence: the repositories vendored under [`packages/pilot/external/`](packages/pilot/external/) and the specification texts listed in [`packages/contracts/checks/PROVENANCE.json`](packages/contracts/checks/PROVENANCE.json) and [`packages/zk-research/PROVENANCE.md`](packages/zk-research/PROVENANCE.md). [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) lists each one with its licence status (two vendored packages have no licence file). The policy papers the designs cite are not redistributed; [`packages/silicon/docs/SOURCES.md`](packages/silicon/docs/SOURCES.md) gives their citations and SHA-256 digests.
