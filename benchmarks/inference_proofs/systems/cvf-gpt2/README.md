# cvf-gpt2: DRAFT adapter for the Inference Proofs Level 1 GPT-2 rung

**Status: not submittable.** `prove` is not implemented, because compute-verification-frontier has no GPT-2 circuit:
no argument for matmul, attention, LayerNorm, softmax or GELU over committed weights. This folder implements the
adapter contract (`adapter/1`, RFC-0005) around what does exist: a real, hiding and binding weight commitment. It
claims nothing about inference. `verify` never returns `accept`. A harness run would record an adapter failure at
`prove`, which is the true state.

## The seven RFC-0005 README items

1. **Upstream tools and arguments.** No subprocess is launched, so `/io/commands.jsonl` stays empty. Each
   subcommand is standard-library Python in `entrypoint`:
   - `info` reports identity, workloads, profile and the build record.
   - `setup` reports `ready: false`, with the reason.
   - `commit` hashes every tensor of every `*.safetensors` file under `model_dir`.
   - `prove` refuses: it exits 3 and releases no proof.
   - `verify` returns `no_verdict`.
2. **Verdict mapping.**

   | Signal | Verdict |
   |---|---|
   | any call of `verify` | `no_verdict` (`raw_exit_code` 2, `raw_last_line` "cvf-gpt2 has no GPT-2 verifier; no verdict") |

   No path returns `accept` or `reject`.
3. **commitment_id, verifier_files and prover_files.**
   - `commitment_id` is `cvf-gpt2-` followed by the first 32 hex characters of the Merkle root.
   - `verifier_files` is `/io/state/vk.json`: the root, plus the public tensor layout (names, dtypes and shapes, which
     are GPT-2's published architecture). It holds no tensor bytes.
   - `prover_files` is `/io/state/pk.json`: the 32-byte salts and the leaves.
4. **`proofs` values.** `granularity: request` and `tokens_covered: prompt_plus_output` are what a GPT-2 prover
   would need for the rung (AD-1). `incremental_proofs: false` with `steady_boundary: not_observable`
   (INV-ADAPTER-10), because nothing is released.
5. **Toolchain.** Python 3.12 (the base image is the same `python:3.12-slim` digest that the benchmark's
   `systems/fake` pins). No other toolchain.
6. **CPU binding.** None stated. `commit` is single-threaded, sequential reads.
7. **Known deviations.** Everything on the rung beyond the commitment is missing. In addition:
   - no image has been built or pushed, so `system.yaml` has no `image` block;
   - `iproofs validate` reports exactly one failure, `'image' is a required property`;
   - with a placeholder image block added in a scratch copy only, it reports 0 failures
     (`evidence/benchmarks/inference_proofs/`).

## The commitment, as claimed in `claim.yaml`

For each tensor *i*, in file-then-name order:

    leaf_i = SHA-256("cvf-gpt2 leaf v1" || salt_i || len(meta_i) || meta_i || bytes_i)

Here `salt_i` is a fresh 32-byte `os.urandom` value, and `meta_i` is the canonical JSON of the tensor's name, dtype
and shape. The root is a domain-separated SHA-256 Merkle tree over the leaves (the last node is duplicated on odd
levels).

**The root alone does not bind the number of leaves (the CVE-2012-2459 pattern; Phase 6 audit question).**
- **The collision.** With the last node duplicated, the leaf lists [.., c] and [.., c, c] have the same root, if the
  two copies of c also share a salt.
- **What already prevents it here.** `commit` draws a fresh salt per leaf. A repeated tensor name across shards would
  also show up in the layout.
- **What binds the count.** The verifier file's `layout` lists every tensor, so the count is bound by the vk, not by
  the root.
- **What future openings must do.** Any opening check added later must check an index against that layout's length,
  or the commitment must hash the leaf count into the root. Neither exists yet: there are no openings, because
  `prove` is not implemented.

**Repository and availability.** `upstream.repo` and `upstream.url` name the repository where this is meant to be
published. It is **not published yet** (this checkout has no remote), so the claim card says
`availability: "preview"`, not `"available"`.

| Property | Rests on |
|---|---|
| Binding | SHA-256 collision resistance |
| Hiding | SHA-256 as a random oracle with secret salts |

Not hidden: the layout (tensor names, dtypes and shapes), and the number of tensors.

## Zero knowledge

None is claimed (`zero_knowledge.claimed: false`). There is no proof, so there is nothing to be zero-knowledge.

## Tests

`python -m pytest -q benchmarks/inference_proofs/systems/cvf-gpt2/tests` runs on CPU with no network. The tests:
- check the subcommand outputs;
- check the commitment's binding, its hiding, and that it reproduces from the same salts;
- check that a malformed header is refused;
- check that `prove` refuses;
- trace every file `verify` opens (a `sys.addaudithook` trace) and assert that none is under the model folder or is a
  `.safetensors` file. This is a Tier 1 "no weights in the verifier" check, of a verifier that checks nothing.
