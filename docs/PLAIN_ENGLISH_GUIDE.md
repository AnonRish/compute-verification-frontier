# A plain-English guide to this repository

This page is for readers who are not specialists in GPUs, proofs or chips. It explains what the project is trying to
do, what it has shown, and what it has not. The [README](../README.md) has the details and links to the evidence.

## The question

Some proposals for international AI agreements need an outside inspector to check that a datacenter does only the
work it declares. For example, it may be allowed to serve existing AI models but not to secretly train new ones.
The inspector should not need to see the model's weights, and should not have to take the operator's word.

This repository builds and tests pieces of such a check. Each piece answers a narrower question:

| Piece | The question in plain words |
|---|---|
| Energy and busy-time accounting | Does the electricity a GPU used, and the time it was busy, match the work it says it did? Any gap could hide other work. |
| Telemetry audit | Do the GPU's own logs look like the workload the operator claims (for example inference, not training)? |
| Power-trace detection | Can the shape of a GPU's power draw tell training from inference? |
| Proof-checked verifiers | Can a small, mathematically checked program confirm that one step of a model was computed correctly? |
| Memory challenges | Is the GPU's memory really full of the inspector's data, leaving no room for hidden work? |
| Chip designs | Could rules such as "inference only" be built into the chip itself? |

## What the labels mean

Every number in this repository carries a label saying where it comes from. A number with no label should not be
trusted.

| Label | Meaning |
|---|---|
| `LEAN_PROVED` | A mathematical proof, checked by a computer (the Lean proof assistant). It is about the program or model as written, not about the hardware it runs on. |
| `SBY_PROVED` | A chip design property proved by a formal tool (SymbiYosys). It is about the design, not a manufactured chip. |
| `MEASURED_HW` | Measured on a real GPU. |
| `MEASURED_CPU` | Measured on an ordinary computer, without a GPU. |
| `MEASURED_CPU_OVER_PUBLIC_HW` | Our analysis, run on a computer, of GPU recordings that others published. |
| `SIMULATED_ONLY` | A simulation or a model. It shows how an idea behaves, not what real hardware does. |
| `GPU_REQUIRED_UNRUN`, `UNCOMPILED_NO_NVCC` | Work that needs a GPU, or a GPU compiler, and has not been run. These never carry a number. |

## What has been shown

The headline results, in plain words:

- **No GPU run has passed as a whole.** The accounting check ran eight times on small Tesla T4 GPUs, and none
  passed: six missed the pre-registered 5% rule, and two gave no result. The memory check ran twice on a T4. It computed
  the right bytes, and in the second run its GPU tests passed, but its timing rule refuses there, as it should. No run
  has been made on the H100 or H200 GPUs the question is about.
- **Proofs.** Small verifiers for five maths functions used inside AI models are proved correct (`LEAN_PROVED`), as
  far as the proofs reach: one operation at a time, not a whole model.
- **Logs.** On a published dataset from two GPU servers, our audit flagged every phase whose label lied about the
  workload, and no honest phase. But in that dataset the lies change only the label. In a simulation where training
  is disguised to look like inference, the audit is fooled (`SIMULATED_ONLY`).
- **Power traces.** On published H200 recordings, training and inference separate well offline. Our own simple
  monitor raises too many false alarms when moved to new sessions. The researchers who published the data report
  much better results with their own methods, which we have not re-run.
- **FlashProve.** Phase 9 maps the limits that the FlashProve proof system documents about itself, and models three
  of them in Lean ([gap map](../packages/zk-research/FLASHPROVE_V2_GAP_MAP.md)). It found nothing that FlashProve does
  not already state.

## What has not been shown

- Nothing here has been tested on the target GPUs, or against an independent power meter.
- Every log-based check reads data that the operator's own machine writes. An operator in full control of the
  machine could write convincing false logs.
- The proofs are about programs and models, not about the compiled code, the operating system or the hardware.
- The audits and red teams so far are AI agents. No independent human has reviewed this work.

## How to check something yourself

The README section ["Run the checks yourself"](../README.md#run-the-checks-yourself) lists one command per piece.
Most run on an ordinary laptop. If a result does not hold, please
[report it](https://github.com/AnonRish/compute-verification-frontier/issues/new/choose).
[`CONTRIBUTING.md`](../CONTRIBUTING.md) explains how.

## Words used often

- **Closure:** the accounting check that energy and busy time are fully explained by the declared work.
- **Commitment:** a short fingerprint (a hash) of something, such as a model's weights, that fixes it without
  revealing it.
- **Pre-registration:** writing down the test and its pass rule before seeing any data, so the rule cannot be bent
  to fit the result.
- **Red team:** people (here, AI agents) who try to break a check.
- **Zero-knowledge proof:** a proof that a computation was done correctly, which reveals nothing else.
