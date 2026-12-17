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
| A weight commitment | `systems/cvf-gpt2/cvfgpt2/pcs.py`: each int8 matrix's rows Reed–Solomon encoded over BabyBear (rate 1/4), a SHA-256 Merkle root over its columns; deterministic, no salts | **Done** (GPT-2, CPU) |
| A matmul argument over committed weights | five Freivalds checks per weight product, each a linear query answered by the commitment (`cvfgpt2/proof.py`) | **Done**; soundness analytic, not machine-checked |
| Attention, causal mask, KV cache | recomputed by the verifier from the proof's activations, in fixed point (`cvfgpt2/model.py`) | **Done**, in the clear |
| LayerNorm, softmax, GELU | recomputed by the verifier, with the deterministic `exp_det` (`cvfgpt2/model.py`) | **Done**, in the clear |
| Lean-checked BF16 tables | SiLU, exp, sigmoid, cos and sin over all 65,536 codes (`packages/zk-research/`); `cvf-bf16`'s byte verifier for SiLU, exp and sigmoid | proved; **not used by cvf-gpt2** |
| ZK masking | none | missing: `zero_knowledge: {claimed: false}` |
| A transcript binding every reply token to the prompt and the committed weights | Fiat–Shamir over the commitment id, `vk.json`, the prompt, the reply and `acts.bin`, then over the commitment's answers | **Done** |

## Delivered here

- **`systems/cvf-gpt2/`, a transparent prover and verifier for the GPT-2 rung** (from f88f08e). It is **not
  zero-knowledge**: a proof reveals every activation, and a few proofs reveal the weights. The proved model is the
  quantized cvf-gpt2-q, not FP32 GPT-2. Its README has the statement and the soundness argument.
- **Measured** (`evidence/phase4_cvfgpt2/`):
  - on the real GPT-2 at 512 + 512 tokens, both proofs accepted and C1 and C6 rejected, with costs and
    fidelity against an FP32 reference `[MEASURED_CPU:f88f08e]`;
  - the benchmark's own `validate`, `run --in-process`, `controls` and a traced verify-without-weights on a tiny
    test twin, in WSL2 (`harness_ci/`, run 3 at 36e04ef: 0 failing steps);
  - forged proofs with positive controls (`track2_fuzz/`).
- **Not run:**
  - **The level's fidelity check.** It runs in the benchmark's GPU job: `[GPU_REQUIRED_UNRUN]`.
  - **Building the image** (RFC-0014 B7). So `iproofs validate` of the committed system fails only its `image` rule.
  - **Counted sessions.** Only the benchmark operator runs them.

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
