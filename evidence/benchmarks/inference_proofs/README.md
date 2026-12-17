# evidence/benchmarks/inference_proofs

> **Superseded from f88f08e.** These runs are of the draft adapter at 8238cc1. `cvf-gpt2` is now a
> prover and verifier; its evidence is in `evidence/phase4_cvfgpt2/`. This record is kept as it was.

The adapter is `benchmarks/inference_proofs/systems/cvf-gpt2/`, a **draft that is not submittable**: `prove` is not
implemented. Code commit: `8238cc165d713eb35422eb29f9ccaf080f4634f3`. The commit after it pins `upstream.commit` and
every claim-card source to `8238cc1`. Runs were on native Windows with Python 3.12.10 and no GPU, against the
benchmark harness at `25769c4a10ae4e14681c886da0f64ef64e1d4db6` (exported with `git archive`, `core.autocrlf=false`,
into a scratch folder that was not kept).

## Every run, in order

| Log | What | Result |
|---|---|---|
| `logs/pytest_cvf_gpt2.run1.log` | adapter tests at `8238cc1` | **5 passed** |
| `logs/iproofs_validate_as_committed.run1.log` | `iproofs validate systems/cvf-gpt2`, with `PENDING_COMMIT` replaced by `8238cc1` in the scratch copy | **EXIT=1**: `'image' is a required property` (the run stops at loading the config) |
| `logs/iproofs_validate_placeholder_image_scratch_only.run1_sources_not_at_upstream_commit.log` | the same, plus a placeholder image block in the scratch copy only | **EXIT=1**: 11 x INV-CLAIM-3, each source "is not at" the card's `upstream.commit` (`7797ad3`). This was a real defect of the card: its upstream commit did not contain its sources |
| — | **fix**: `upstream.commit` in `claim.yaml` and `system.yaml`, the entrypoint's default, and every source pinned to `8238cc1`, the commit that contains them | |
| `logs/iproofs_validate_as_committed.run2.log` | as committed after the fix | **EXIT=1**: `'image' is a required property`, the only failure. No image has been built, and no digest is invented |
| `logs/iproofs_validate_placeholder_image_scratch_only.run2.log` | after the fix, plus the placeholder image block in the scratch copy only | **EXIT=0**: "validate: 0 failures in 0 files" |
| `logs/pytest_cvf_gpt2.run2.log` | adapter tests after the fix (a comment and a default constant changed) | **5 passed** |
| `logs/pytest_cvf_gpt2.run3_49d3f93.log` | adapter tests at `49d3f93` | **5 passed** |
| — | **Phase 6 audit (K51)**: `availability` changed from `"available"` to `"preview"`, because the repository is not published (no remote) and `prove` is not runnable | |
| `logs/iproofs_validate_as_committed.run3.log` | after K51 | **EXIT=1**, still only `'image' is a required property` |
| `logs/iproofs_validate_placeholder_image_scratch_only.run3.log` | after K51, plus the placeholder image in the scratch copy only | **EXIT=0** |

All tags are `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]`. The run-2 logs were made on `8238cc1` plus the
uncommitted pin, which is committed next.

The baseline for comparison is the benchmark's own `systems/fake`, which validates with 0 failures in the same
scratch tree. An earlier extraction that used `core.autocrlf=true` made every YAML file CRLF, and the harness then
failed its own examples. Those outputs were discarded as an artefact of the extraction and are not counted.

## Not run, and why

- **`iproofs run` / `iproofs controls` (C1-C8, P1-P2).** `prove` refuses, so a run can only record an adapter
  failure at `prove`, and the controls have no proof to mutate.
- **Fetching GPT-2's weights; proving cost on CPU.** There is no prover. `commit` was tested on synthetic
  safetensors only.
- **Tier 1 / Tier 2 traces.** The one "no weights in the verifier" check that ran is the adapter test's
  `sys.addaudithook` trace of `verify`. It saw no file under the model folder and no `.safetensors` file. It says
  nothing about a real verifier, because this one checks nothing.
- **Lean-proved BF16 RMSNorm and softmax verifiers.** Not attempted in this phase.
  `benchmarks/inference_proofs/README.md` says why.
