# cvf-gpt2: a transparent proof of GPT-2's greedy reply, verified without the weights

`cvf-gpt2` is an Inference Proofs adapter (contract `adapter/1`) for the Level 1 GPT-2 rung,
`l1-gpt2-p512-o512`. That rung is GPT-2 124M with a 512-token prompt and a 512-token greedy reply, and every reply
token is checked. The proof system is the `cvfgpt2/` package in this directory: Python and numpy, about 1,000 lines.

- The prover runs on CPU.
- The verifier runs on CPU without the weights. It reads only the two verifier files and the proof. Anyone with the two verifier files and a proof can check it.

**What it does not do: it is not zero-knowledge.** A proof reveals the activations of the computation, and the
weights can be solved from a few proofs (§What a proof reveals). Confidential proving is not implemented. It needs
the non-linear layers proved in zero knowledge, and nothing here does that (§Open problems).

Tags follow the repository's rules:

- `[MEASURED_CPU:<commit>]` marks a run on this machine's CPU of the code at that commit.
- An analytic bound is labelled *analytic*. No proof assistant checks this verifier.

## The statement

Here W is the committed weights, x the prompt and y the claimed reply. The verifier accepts only if, for every
i ≤ 512, y_i is the argmax (lowest index on ties) of the logits that **cvf-gpt2-q** computes from W, x and
y_1..y_(i−1).

cvf-gpt2-q is GPT-2's architecture computed by `cvfgpt2/model.py`. Prover and verifier run the same code:

- **Weights.** Each Conv1D weight is quantized per output column to int8: `W_q = rint(W / s)`, `s = max|W column| / 127`. wte and wpe are quantized per row. The scales, biases and LayerNorm parameters stay float and are public.
- **Products.** Every input of a weight product is quantized per position to 12 bits: `x_q = rint(x / s_x)`, `s_x = max|x| / 2047`. So |x_q W_q| ≤ 3072 · 2047 · 127 < p/2.
- **Attention.** Attention uses fixed-point q, k and v (2^12) and probabilities (2^16), so every attention sum is a sum of integers below 2^53.
- **Non-linear functions.** LayerNorm's mean and variance are sums of fixed-point integers. GELU is GPT-2's tanh form. tanh and the softmax use this file's own `exp_det`, a Cody–Waite reduction with a degree-13 polynomial, never a library's exp.

Every result is therefore bit-for-bit reproducible on any IEEE-754 machine, whatever its BLAS:

- each matrix product is between integer-valued float64 arrays whose partial sums stay below 2^53, so summation order cannot change the result;
- every other sum is a sum of integers;
- everything else is elementwise +, −, ×, /, sqrt, rint and ldexp.

An intermediate that leaves this range stops both prover and verifier (`Inexact`). It is not rounded silently.

## How a proof works

`commit` builds the verifier files and the prover files.

- **Commitment.** Each of the 50 int8 matrices (48 layer matrices, wte and wpe) is committed by `cvfgpt2/pcs.py`. Its rows are Reed–Solomon encoded over the BabyBear field (p = 15·2^27 + 1, rate 1/4), and the commitment is the SHA-256 Merkle root over its columns.
- **Verifier file.** `vk.json` holds the shapes, the 50 roots and the digests of the model files. `vk_params.bin` holds the public float parameters. `commitment_id` = `cvf-gpt2-` + sha256(`vk.json`).

A proof of one request has two parts.

- **`acts.bin`** holds every value the verifier cannot compute without the weights:
  - the int8 embedding rows E (wte at each token) and P (wpe at each position);
  - the int32 result of each of the 48 weight products at all 1,023 positions;
  - the logits product at the 512 reply positions.
- **`pcs.bin`** holds the commitment's answers to the verifier's checks: combined row polynomials, 309 opened columns per matrix, and their Merkle paths.

The verifier (`cvfgpt2.proof.verify`) does the following.

1. It checks the verifier files against `commitment_id` and the parts' exact lengths.
2. It checks every value's range: |E|, |P| ≤ 127 and |acc| ≤ d_in · 2047 · 127. It uses min and max, not abs, because abs(−2^31) overflows int32.
3. **Without the weights**, it recomputes the whole forward pass from `acts.bin`: embeddings with the public scales, LayerNorm, the quantization of every product input, attention and softmax, GELU and the residuals. It then checks that every reply token is the argmax at its position.
4. It hashes the commitment id, `vk.json`, the prompt, the reply and `acts.bin` into the Fiat–Shamir seed, and only then draws the challenges.
5. For every weight product A = X W, where X is what step 3 computed and A comes from `acts.bin`, it runs 5 Freivalds checks: ρᵀ A r = (Xᵀρ)ᵀ W r. Each check is a linear query to the committed W. The embedding rows get the same treatment as a query weighted per position: Σ_t ρ_t ⟨E_t, r⟩ = rᵀ wteᵀ b, where b_v sums ρ_t over the positions holding token v.
6. It checks the commitment's answers at 309 columns, drawn after the answers are fixed, against the Merkle roots.

### Why it is sound (analytic, not machine-checked)

- **Equality mod p is equality over the integers.** Both A and X·W lie in [−p/2, p/2]: the range check bounds A, and the 12-bit and int8 quantization bounds X·W. So the only way to pass a check with a wrong A is a check that is wrong mod p.
- **Freivalds.** If A ≠ X W, one Freivalds check passes with probability at most 2/p, so all five pass with probability at most (2/p)^5 < 2^-149. The challenges are drawn after `acts.bin` is hashed, so they cannot be anticipated.
- **The first wrong product is caught.** Take the products in the order the forward pass uses them. Every X is computed by the verifier from values that came before it. The first wrong product is therefore checked against the honest X and fails as above.
- **Commitment answers.** A commitment answer that is not the true row combination is a different polynomial of degree < k. It agrees with the true one on fewer than k of the 4k evaluation points, so 309 distinct random columns all agree with probability below 4^-309. The columns are drawn after every answer is fixed. The code-test rows (10 per matrix, as in Ligero) extend this to a commitment not produced by `commit`.
- **Overall.** One Fiat–Shamir attempt succeeds with probability at most 2^-149. Any classical prover that makes Q hash queries succeeds with probability at most Q · 2^-149 + Q² · 2^-256, with SHA-256 taken as a random oracle; the second term is a collision. The bound is for one proof of one request.

The forged-proof tests in `../../track2_fuzz/` show the three defenses this argument rests on. Each forgery is
accepted by a verifier with exactly one defense removed and rejected by the real one:

- the range check (an accumulator moved by p);
- the hashing of `acts.bin` before the challenges (a lattice attack);
- the per-position weighting of the embedding check (a row swap).

### What a proof reveals

Nothing is hidden. `acts.bin` contains every weight product's result A = X W, and the verifier computes X itself.
That leaks the weights:

- With the 1,023 positions of one proof, X is 1,023 × 768 for the attention and MLP input matrices, so those W are solved from a single proof.
- The 3,072-row MLP output matrix needs a few proofs.
- The opened columns reveal 309 linear combinations of each matrix per proof.

GPT-2's weights are public, so for this rung the leak costs nothing. It does mean the construction cannot serve a
model whose weights are secret. `claim.yaml` says `zero_knowledge: {claimed: false, status: neither}`.

## The adapter (the items of the benchmark's `systems/README.md` §9, at b7b2a05)

1. **Upstream tools and arguments.** There is no upstream binary: each subcommand calls the `cvfgpt2` package in process. Each call is logged to `/io/commands.jsonl` as `cvfgpt2.proof.<commit|prove|verify>` with its paths, and what it said is kept in `/io/raw/`.
   - `commit`: `proof.commit(model_dir, /io/state)`.
   - `prove`: loads `proof.Prover(model_dir, state)`, then runs `generate(prompt, output_tokens)` for every request between the generation marks, then `prove(commitment_id, prompt, reply, /io/proofs/.tmp-<id>)`. Each proof directory is renamed to `req-<i>` when done.
   - `verify`: `proof.verify(vk.json, vk_params.bin, commitment_id, request, claimed_output, proof_dir)`.
   - `perturb`: moves one weight of `h.0.attn.c_attn.weight` by exactly one int8 code. It picks the first element in row-major order with |code| ≤ 120 that is not its column's maximum. The column scale and every other code are unchanged, which is checked. The FP32 value is written in place.
2. **Verdict mapping.**

   | Verifier outcome | `verdict` | `raw_exit_code` | `raw_last_line` |
   |---|---|---|---|
   | every check passes | `accept` | 0 | `ACCEPT` |
   | `proof.Reject` (any failed check, a missing part, a wrong length) | `reject` | 1 | `REJECT: <reason>` |
   | the job names no readable `vk.json` and `vk_params.bin` | `invalid_call` | 2 | `INVALID: ...` |
   | any other exception | none: the adapter exits non-zero | | |

3. **Commitment files.**
   - `commitment_id` is `cvf-gpt2-` + sha256(`vk.json`).
   - `verifier_files` are `/io/state/vk.json` and `/io/state/vk_params.bin`.
   - `prover_files` are those two files plus `pk.json` (the vk digest and the int8 weights' digest) and `m000.tree.bin` .. `m049.tree.bin` (the Merkle trees).
   - Commitment is deterministic: there are no salts, no setup secret and no trusted key.
   - `prove` stops with `weights-not-committed` when the model folder's file digests or its int8 weights differ from the commitment's. This is `p1_refusals` in `system.yaml`.
4. **`proofs` in `system.yaml`.**
   - `granularity: request`: one proof directory per request.
   - `tokens_covered: prompt_plus_output`: all 512 prompt positions and the reply are covered.
   - `incremental_proofs: true`: replies are generated first, then proofs are released one by one.
   - `verify_reads: all`: both parts are read whole.
5. **Toolchain.** Python 3.12 (the image's `python:3.12-slim`, pinned by digest) and numpy 2.5.2 (`inputs.lock`, by checksum). The results do not depend on the numpy or BLAS version (§The statement). The measurements used Windows Python 3.12.10 and numpy 2.5.2.
6. **CPU binding.** The upstream (this package) gives no CPU binding advice. numpy's BLAS uses the CPUs the harness grants; results do not depend on the thread count.
7. **Known deviations.**
   - The proof system lives in this directory. Its upstream is this repository, so the image copies `cvfgpt2/` from the build context instead of checking out `upstream.commit`. `upstream.commit` names the commit whose `cvfgpt2/` is the image's.
   - The proved model is the quantized cvf-gpt2-q, as the workload allows ("quantized by the prover").
   - No image has been built or pushed, so `system.yaml` has no `image`.
   - The benchmark runs every prover row on one H200 and charges it for the GPU-seconds held (STANDARD.md §4.6). This prover uses only that machine's CPUs, so a row would pay for a GPU it never touches.
8. **Plan.** Not written. `plan.yaml` lists the benchmark's own paid jobs, with the image's digest and the times its first trial run (the probe) measures; neither exists yet. `system.yaml`, `claim.yaml` and `properties.yaml` are ready for the pull request that follows an accepted issue.

**What Level 1 asks of an adapter** (STANDARD.md §4.3, §6.1, §6.2):

- [x] every reply token is checked;
- [x] replies are the quantized model's own greedy reply;
- [x] generation marks;
- [x] `perturb`, the changed weight of the MODEL check;
- `mutate_reply` is not needed: the claimed reply is passed to `verify` and is not read from the proof.

**Controls** (STANDARD.md §6.2 and §6.3; `tests/test_cvf_gpt2.py`, tiny random model). A row needs C1, C2, C3 and P1; C4
to C8 are optional since b7b2a05:

| Control | Result |
|---|---|
| C1 (first or last reply token changed) | reject |
| C2 (prompt token changed) | reject |
| C3 (honest proof verified against the perturbed weights' commitment) | reject |
| C4 (proof replayed for another request) | reject |
| C5 (largest part truncated) | reject |
| C6 (one bit flipped, 5 seeds) | reject |
| C7 (proofs swapped) | reject |
| C8 (a part dropped) | reject |
| P1 (prove with W′) | `prover_failed` with `weights-not-committed` |

An audit hook records every `open()` of `verify`. No file under the model folder and no weight-like file is opened.

## Costs, fidelity and open problems

These are measured on the real GPT-2 at 512 + 512 tokens, in `evidence/phase4_cvfgpt2/README.md`.

Open problems:

- **Confidentiality.** Hiding the weights needs the activations hidden too, so the non-linear layers must be proved in zero knowledge (lookups or sum-checks over committed activations), not recomputed in the clear.
- **A machine-checked soundness proof.** The Lean bf16 work in `packages/zk-research` is the model for this.
- **Proof size.** About 0.5 GB of `acts.bin` per request.
