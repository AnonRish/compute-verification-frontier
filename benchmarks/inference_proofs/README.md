# Inference Proofs (`OpenLabAIVerification/inference-proofs`): readiness

The benchmark was read again on 2026-12-30, at `b7b2a0522f90a28b626e1e46987c6027e3e5be03` (22 December). Its first
reading here was at `25769c4a10ae4e14681c886da0f64ef64e1d4db6`, under its earlier name,
`ai-verification-observatory/inference-proofs`. Since then `STANDARD.md` has replaced the RFCs as the rules, and three
of them changed what this adapter must do: a stricter command log, two more files for a row, and another fidelity score.

## What the benchmark asks of a system

- **The adapter contract** (`systems/README.md`): the five subcommands, run inside a hardened container. The verifier
  runs with no GPU, no `/models` mount and a memory limit.
- **Image rules** (`systems/README.md` §6): images are built by the benchmark's own `images` workflow, and a counted run
  needs a clean build.
- **Level 1** (`STANDARD.md`, `levels/L1.yaml`): a system starts with an issue that names the repository, the commit and
  the model. Only the benchmark operator runs counted sessions. A row also needs `properties.yaml` (what the publisher
  states, quoted) and `plan.yaml` (the sessions, planned from a trial run).
- **One machine:** every prover row runs on one H200, whatever hardware its publisher measures on (`STANDARD.md` §4.6).
  `cvf-gpt2` proves on a CPU, so its row would hold that GPU without using it.
- **The GPT-2 rung** (`workloads/l1-gpt2-p512-o512.yaml`): every reply token must be checked.
- **Fidelity** (`STANDARD.md` §7): at each fresh position of a proved reply, is its token the original model's choice?
  The replies must score above those of the best damaged copy of GPT-2. On this rung that is llama.cpp's Q3_K_S file.

## What this repository has, and what it lacks

| Needed for a GPT-2 prover | In this repository | Status |
|---|---|---|
| A weight commitment | `systems/cvf-gpt2/cvfgpt2/pcs.py`: each int8 matrix's rows Reed–Solomon encoded over BabyBear (rate 1/4), a SHA-256 Merkle root over its columns; deterministic, no salts | **Done** (GPT-2, CPU) |
| A matmul argument over committed weights | five Freivalds checks per weight product, each a linear query answered by the commitment (`cvfgpt2/proof.py`) | **Done**; soundness analytic, not machine-checked |
| Attention, causal mask, KV cache | recomputed by the verifier from the proof's activations, in fixed point (`cvfgpt2/model.py`) | **Done**, in the clear |
| LayerNorm, softmax, GELU | recomputed by the verifier, with the deterministic `exp_det` (`cvfgpt2/model.py`) | **Done**, in the clear |
| Lean-checked BF16 tables | SiLU, exp, sigmoid, cos and sin over all 65,536 codes (`packages/zk-research/`); `cvf-bf16`'s byte verifier for all five (cos and sin since Phase 18) | proved; **not used by cvf-gpt2** |
| ZK masking | none | missing: `zero_knowledge: {claimed: false}` |
| A transcript binding every reply token to the prompt and the committed weights | Fiat–Shamir over the commitment id, `vk.json`, the prompt, the reply and `acts.bin`, then over the commitment's answers | **Done** |

## Delivered here

- **`systems/cvf-gpt2/`, a transparent prover and verifier for the GPT-2 rung** (from f88f08e). It is **not
  zero-knowledge**: a proof reveals every activation, and a few proofs reveal the weights. The proved model is the
  quantized cvf-gpt2-q, not FP32 GPT-2. Its README has the statement and the soundness argument.
- **Measured** (`evidence/phase4_cvfgpt2/`):
  - on the real GPT-2 at 512 + 512 tokens, both proofs accepted and C1 and C6 rejected, with costs and
    fidelity against an FP32 reference `[MEASURED_CPU:f88f08e]`;
  - the benchmark's own `validate`, `level check`, `run --in-process`, `controls` and a traced verify-without-weights
    on a tiny test twin, in WSL2 (`harness_ci/`; which run used which version of the benchmark is in that folder's table);
  - forged proofs with positive controls (`track2_fuzz/`).
- **Not run:**
  - **The level's fidelity check.** It runs in the benchmark's GPU job: `[GPU_REQUIRED_UNRUN]`. `level_fidelity.py`
    is a CPU estimate of it, with the benchmark's stored controls and scoring code (`evidence/phase4_cvfgpt2/`).
  - **Building the image.** The benchmark builds it, so `iproofs validate` of the committed system fails its `image` rule.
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
