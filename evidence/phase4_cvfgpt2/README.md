# Phase 4.2: cvf-gpt2 on the real GPT-2, and the benchmark's own checks

`cvf-gpt2` is a transparent prover and verifier for the Inference Proofs Level 1 GPT-2 rung (`l1-gpt2-p512-o512`:
a 512-token prompt and a 512-token greedy reply, every reply token checked). It lives at
`benchmarks/inference_proofs/systems/cvf-gpt2/`. That folder's README gives the statement, the soundness argument and
what a proof reveals. This folder holds what was run.

Before the numbers, what this is not:

- **It is not zero-knowledge.** A proof reveals every activation, and the weights can be solved from a few proofs.
  `claim.yaml`: `zero_knowledge: {claimed: false, status: neither}`.
- **The proved model is cvf-gpt2-q**, GPT-2 with int8 weights, 12-bit activations and fixed-point attention. It is
  not FP32 GPT-2, and §Fidelity measures how far apart the two are.
- **The soundness level is analytic.** No proof assistant checks this verifier: it is Python and numpy.
- **Nothing here ran on a GPU.** The level's fidelity check runs in the benchmark's GPU job and was not run
  (`[GPU_REQUIRED_UNRUN]`). Phase 18 estimates it on a CPU (§Fidelity).

## The field

The commitment works over BabyBear, p = 15 · 2^27 + 1 = 2,013,265,921, a 31-bit prime. One Freivalds check of a wrong
product therefore passes with probability up to 2/p, about 2^-30. That is why each product gets five checks, with
challenges drawn after `acts.bin` is hashed: (2/p)^5 < 2^-149 per Fiat–Shamir attempt (analytic).

The range check is what makes equality mod p mean equality over the integers. Every product lies in
[−p/2, p/2]: |x_q W_q| ≤ 3072 · 2047 · 127 < p/2.

## The CPU measurement (`runs/measure-f88f08e/`)

`measure_cpu.py` ran on Windows 11 from a clean tree at f88f08e (`measure.log`: `dirty_lines=0` at start and end).
The machine had an Intel CPU with 16 logical processors, 31.6 GiB of RAM, Python 3.12.10 and numpy 2.5.2.

- **Model:** `openai-community/gpt2` at revision 607a30d.
- **Prompts:** two 512-token windows of `gutenberg-1342` at offsets 16,834 and 96,092 (`random.Random(1342)`). These are
  not the level's `beacon-window/1` prompts: that stream needs a drand round the level had not fixed then.

All values below are `[MEASURED_CPU:f88f08e]`.

| Step | Wall | Process CPU | Peak memory |
|---|---|---|---|
| commit (quantize, encode, Merkle trees) | 298.6 s | 292.3 s | 1,540 MiB |
| generate, prompt 0 / 1 (cvf-gpt2-q's greedy reply, 512 tokens) | 208.9 s / 195.4 s | 322.2 s / 282.9 s | 1,548 MiB |
| prove, prompt 0 / 1 | 84.5 s / 77.8 s | 126.8 s / 130.0 s | 3,480 MiB |
| verify, prompt 0 / 1 (child process, see below): `ACCEPT` | 67.3 s / 67.7 s | 83.3 s / 78.6 s | 1,731 MiB / 1,730 MiB |
| C1, last reply token changed: `REJECT: reply token 511 is not the greedy token` | 45.4 s | 48.6 s | 1,321 MiB |
| C6, one bit of `acts.bin` flipped (offset 34,476,833): `REJECT: h.0.attn: a column is not the committed one` | 66.4 s | 72.9 s | 1,730 MiB |

The commit, generate and prove peaks are the measuring process's peak so far; verify, C1 and C6 are the child's own.

- **Verifier conditions.** Each verify ran in a child process through the adapter's `verify`, with `IPROOFS_MODELS`
  pointing at an empty folder and `CUDA_VISIBLE_DEVICES=""`.
- **Proof size.** 512,959,936 bytes per request: `acts.bin` is 443,904,512 bytes and `pcs.bin` 69,055,424 bytes.
- **Commitment state.** 59,984,319 bytes in all:
  - `vk.json`, 7,373 bytes;
  - `vk_params.bin`, 2,044,552 bytes;
  - `pk.json`, 170 bytes;
  - the 50 Merkle trees, 57,932,224 bytes.
- **Verifier files.** The verifier reads only `vk.json` and `vk_params.bin`, about 2 MB, plus the proof.

### Fidelity

`measure_cpu.py` has its own FP32 GPT-2, written in torch. It is not cvfgpt2, not llama.cpp, and not the level's
reference. `[MEASURED_CPU:f88f08e]`:

| Prompt | Matched prefix with the FP32 greedy reply | Teacher-forced top-1 agreement |
|---|---|---|
| 0 | 6 of 512 | 506 of 512 |
| 1 | 0 of 512 | 477 of 512 |

- **Matched prefix.** The replies leave each other early: at token 6 for prompt 0, and at the very first token for
  prompt 1.
- **Teacher-forced top-1 agreement.** Given the proved prefix, the two models pick the same next token at 506 and 477
  of the 512 positions.
- **The first token** (`first_token_margin.py`, `runs/measure-f88f08e/first_token.json`).
  - For prompt 1, FP32 picks token 13 and cvf-gpt2-q picks token 26. Token 26 is FP32's 4th choice (rank 3), 0.7456
    logits below the top.
  - For prompt 0, both pick token 766. FP32's top two tokens there are 0.686 logits apart.

The level scores fidelity as `matched_prefix`. It uses a paired sign-flip test against honest controls (a rerun, Q8_0,
Q4_K_M) and damaged controls (Q3_K_S, Q2_K, every 4th block dropped, DistilGPT2). Everything is scored against
llama.cpp's F32 reference, with the engine pinned at cd959bae.
That check runs in the benchmark's fidelity job, priced on `h200`. It was not run, so whether cvf-gpt2-q passes the
level's bar is unknown: `[GPU_REQUIRED_UNRUN]`. A matched prefix of 6 and 0 tokens on two prompts suggests it is at
risk. Two prompts are too few to say more.

**Phase 18: the check has changed, and here is an estimate of it.** Since `b7b2a05` (December 2026) the level no longer
scores the matched prefix. It asks, at each position of the reply that is not part of a repeated loop, whether the token
is the original model's choice, and the 15 replies must score above those of the best damaged copy of GPT-2, llama.cpp's
Q3_K_S file. `benchmarks/inference_proofs/level_fidelity.py` runs that test on a CPU with the benchmark's prompts, its
stored replies and scores of eight copies, and its scoring code. Ours are the replies and the FP32 GPT-2 that judges them.

| | |
|---|---|
| Check of our judge: on the benchmark's stored replies it differs from the benchmark's own at | 2 of 50,688 positions (0.00%); the limit was 0.5% |
| cvf-gpt2-q agrees with GPT-2 at | 81.7% of 733 positions outside loops (95% interval 78.6 to 84.9%) |
| The bar, Q3_K_S | 66.6% |
| Result | **It would pass.** The benchmark's own test puts it above the bar (p < 0.0001), and its Fidelity step would read "Partly met" |

`[MEASURED_CPU:WSL Ubuntu, Intel64 Family 6 Model 186:cb275dc]` (`runs/level-fidelity-cb275dc/`; finished on 31 December 2026 at 07:00 UTC, by the log's file time). It is an estimate: nothing was proved in it, and the check
itself is the benchmark's to run (`[GPU_REQUIRED_UNRUN]`). Project Gutenberg changed one of the eight texts behind the
prompts, Pride and Prejudice, on 21 December 2026 (its server's Last-Modified date), and a first attempt stopped for that reason (`wsl_fidelity.attempt1.log`).
This run read a copy saved on 17 December, whose SHA-256 is the one that the benchmark pins. Anyone who repeats the run
needs that text too.

## The benchmark's own checks (`harness_ci/`)

`harness_ci/wsl_harness.sh` runs the benchmark's tooling on cvf-gpt2 inside WSL2 Ubuntu 26.04:

- the export `inference-proofs` at 25769c4 (runs 1 to 4) or b7b2a05 (run 5);
- uv 0.12.5 and the benchmark's own lockfile;
- numpy 2.5.2 from the wheel that `inputs.lock` names.

It uses a test-kind twin, `cvf-gpt2-ci` on `cvf-tiny-ci` (a tiny random model of the same architecture), because no
image is built (RFC-0014 B7). Each run is a `git archive` of the commit named.

| Run | Kit | Failing steps | What it showed |
|---|---|---|---|
| `run1-0acfc72` | 0acfc72 | 5 (FAIL) | The scratch tree was not a git checkout. `iproofs validate` and `iproofs run` stopped with an environment error (exit 3), so `controls` had no run folder. Fixed in 79fa1cc. |
| `run2-79fa1cc` | 79fa1cc | 0 | The harness's copy of the run files matched only empty files: GNU find rounds `-size -1M` up to whole MiB. `run/` was copied by hand (`NOTE.md`). C3 and P1 were `not_applicable` because no perturbed commitment was prepared. |
| `run3-36e04ef` | 36e04ef | 0 | See below. |
| `run4-9f58c4b` | 9f58c4b | 0 | The same checks once the card is pinned to 0acfc72 (40 zeros until then). The tree with a placeholder image validates with 0 failures, so every source passes INV-CLAIM-3 at the pin. Every other result is as in run 3 (`NOTE.md`). |
| `run5-cb275dc` (Phase 18) | cb275dc | 0 | The first run at the benchmark's rules of December 2026 (`b7b2a05`), with the card pinned to a95322b and a `properties.yaml`. The tree with a placeholder image validates with 0 failures, and `level check` accepts cvf-gpt2 on the GPT-2 rung (both in the scratch tree only). 22 adapter tests pass. C1, C2, C3 and P1, the controls a row needs, pass, and so do C4, C5, C6 and C8. The traced verifier opens no model file. |

Run 3 in detail:

- `iproofs validate`:
  - the committed system fails only the expected `image` rule;
  - the tree with a placeholder image, the twin and its workload validate;
  - a corrupted `availability` is caught (positive control).
- `pytest systems/cvf-gpt2/tests`: 22 passed.
- `iproofs run --in-process`: 3 of 3 proofs accepted.
- `iproofs controls`:
  - C1–C6 and C8 are `rejected`;
  - P1 is `prover_failed` (`weights-not-committed`);
  - C7 (batch size 1) and P2 (one precision) are `not_applicable`;
  - 8 passed, 0 accepted.
- `trace_verify.json`, verify without weights, traced with both `opentrace` (this kit's ptrace tracer of every open-like and exec-like call) and `strace`:
  - `verify` accepts, and opens no file under the model folder and no GPU device: 221 and 220 distinct paths, none
    under the model folder;
  - the positive control, a traced `prove`, opens `config.json` and `model.safetensors` there.

These runs are `[MEASURED_CPU:<commit>]` on the tiny twin, not on GPT-2 at 512 + 512.

## The Track 2 fuzzer

`benchmarks/inference_proofs/track2_fuzz/track2_fuzz.py` forges proofs on the tiny random model. Every forgery is a
positive control: the real verifier must reject it, and the same verifier with exactly one defense removed must accept
it. That shows the forgery is real and that the named defense is what stops it. The fuzzer adds random bit flips and
4-byte rewrites of `acts.bin` and `pcs.bin`, every one of which must be rejected.

One run at 9f58c4b (`track2_fuzz.json`, `track2_fuzz.log`: no tracked file changed, 189 s) `[MEASURED_CPU:9f58c4b]`. The
model is the tiny random GPT-2 of `tests/tinymodel.py` (seed 11: 2 layers, 2 heads, width 32, vocabulary 96), with
a 12-token prompt and a 10-token reply. The honest proof is accepted.

| Attack | Real verifier | Weakened verifier (one defense removed) |
|---|---|---|
| `range-shift`: one logits accumulator moved by +p | `reject: logits: a product is out of range` | accept |
| `fs-unbound`: one logits accumulator raised by 6,781 and 14 others changed by at most 1,058 each, so that all five Freivalds checks of the weakened transcript still balance | `reject: wte: sum check` | accept |
| `embed-swap`: the embedding rows of prompt positions 0 and 1 swapped, and the forward pass recomputed from them | `reject: wte: sum check` | accept |

The logits product is checked against `wte`, because GPT-2 ties its output matrix to the token embedding. That is
why a forged logits row fails `wte`'s check.

Random mutations (seed 20261216): 1,000 single-bit flips and 500 random 4-byte rewrites at random offsets. 765 hit
`acts.bin` and 735 hit `pcs.bin`, and all 1,500 were rejected: none accepted, and no verifier error.

## Reproduce

```
# CPU measurement (needs the GPT-2 revision and the corpus under DATA_CACHE; fetch_inputs.py verifies their SHA-256)
python -I evidence/phase4_cvfgpt2/fetch_inputs.py DATA_CACHE
python -I evidence/phase4_cvfgpt2/measure_cpu.py DATA_CACHE WORK OUT.json
python -I evidence/phase4_cvfgpt2/first_token_margin.py DATA_CACHE WORK OUT.json FIRST_TOKEN.json
# the benchmark's checks, in WSL2 (see the header of harness_ci/wsl_harness.sh)
bash evidence/phase4_cvfgpt2/harness_ci/wsl_harness.sh TAR COMMIT BENCH WHEEL WORK OUT
# the level's fidelity check, estimated in WSL2 (about an hour; see the header of harness_ci/wsl_fidelity.sh)
bash evidence/phase4_cvfgpt2/harness_ci/wsl_fidelity.sh TAR COMMIT BENCH WHEEL MODEL WORK OUT
# the fuzzer
python -I benchmarks/inference_proofs/track2_fuzz/track2_fuzz.py evidence/phase4_cvfgpt2/track2_fuzz.json --flips 1000 --rewrites 500
```
