# Inference Proofs (`ai-verification-observatory/inference-proofs`): readiness

The benchmark was read at `25769c4a10ae4e14681c886da0f64ef64e1d4db6`, from git objects. The local checkout under
`external_bench/` has every file staged as deleted (a failed Windows checkout). It was read with `git archive`, with
`core.autocrlf=false` and `core.protectNTFS=false`, into a scratch folder. Its index was not touched.

## What the benchmark asks of a system

- **The adapter contract** (`systems/README.md`, RFC-0005): the five subcommands, run inside a hardened container.
  The verifier runs with no GPU, no `/models` mount and a memory limit.
- **Image rules B1-B7** (RFC-0014): images are built by the benchmark's own `images` workflow, and a counted run
  needs a clean build.
- **Level 1** (RFC-0018, `levels/L1.yaml`): the level is frozen (2026-11-11). Only the benchmark operator runs
  counted sessions. Adding a system changes the level file, so it starts with an issue.
- **The GPT-2 rung** (`workloads/l1-gpt2-p512-o512.yaml`) lists `deepprove` (and `ref-serve`). Every reply token
  must be checked (AD-1).

## What this repository has, and what it lacks

| Needed for a GPT-2 prover | In this repository | Status |
|---|---|---|
| A weight commitment | `systems/cvf-gpt2/entrypoint` `commit`: a salted SHA-256 Merkle tree | **Done** (CPU tests) |
| A matmul argument over committed weights (sumcheck or similar) | none | missing |
| Attention, causal mask, KV cache | none | missing |
| LayerNorm / RMSNorm, softmax, GELU | `cvf-bf16`: a Lean-checked lookup verifier for one unary BF16 function (SiLU-type), with its real-analysis bound in `packages/zk-research/real/` | one unary table; no reductions |
| Lookup argument soundness | `ZkResearch.decideBytes` (Lean, `cvf-bf16`) | for that table only |
| ZK masking | none | missing |
| A transcript binding every reply token to the prompt and the committed weights | none | missing |

## Delivered here

- **`systems/cvf-gpt2/`, a DRAFT adapter.** `info`, `setup` and `commit` follow the contract. `prove` refuses
  (exit 3). `verify` returns `no_verdict` and never `accept`. The claim card claims no inference relation. Results
  are in `evidence/benchmarks/inference_proofs/`:
  - `iproofs validate` against the benchmark's own harness gives exactly one failure, `'image' is a required
    property`, because no image was built and no digest is invented;
  - with a placeholder image block added in a scratch copy only, it gives 0 failures;
  - the adapter's 5 CPU tests pass. One of them traces every file `verify` opens (`sys.addaudithook`) and finds no
    weight file.
- **Not run:**
  - **An end-to-end harness run** (`iproofs run`, `iproofs controls`). With `prove` refusing, a run can only record
    an adapter failure at `prove`.
  - **The negative controls C1-C8 and P1-P2.** They need proofs to mutate.
  - **A measurement of GPT-2 proving cost.** There is no prover to measure.

## Not attempted in this phase: Lean-proved BF16 RMSNorm and softmax verifiers

The request asked for these with error bounds matching or beating FlashProve-Next "across full domain/range specs".
They were not started. Here is why, so that nobody reads their absence as a result.

**Different kind of object.** `cvf-bf16` checks a *unary* function against a table. Its accuracy statement
(`|table - silu| <= 2^-8 |silu| + 2^-120`) needs Mathlib's real analysis in the separate `real/` package.
- Softmax and RMSNorm are *reductions over a vector*: a max, sums of exponentials or of squares, then a division or
  a reciprocal square root.
- A sound verifier for them needs:
  - an argument for the reduction (a sum check or an accumulation lookup);
  - a rounding model of the BF16 / FP32 accumulation order;
  - a real-analysis error bound composed through all of it.
- None of that exists here. A partial version would mean `sorry` or an unproved bound, which CLAUDE.md rule 4
  forbids.

**Scope and routing.** CLAUDE.md routes Lean proofs to `xhigh`/`max` effort, and the work would touch the `lake build`
target that the oracle runs under its 1500 s timeout. It belongs in its own phase, with its own pre-registered target
error bounds taken from FlashProve-Next's Lean statements at a pinned commit. Those bounds were not read for this
phase, and no comparison is claimed.
