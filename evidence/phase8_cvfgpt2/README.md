# evidence/phase8_cvfgpt2: why `cvf-gpt2-q`'s greedy reply leaves FP32 GPT-2's (Phase 8)

Phase 4 measured `cvf-gpt2` on the Inference Proofs GPT-2 rung (512 + 512 tokens). Its greedy reply matched an FP32
GPT-2's for 6 tokens on prompt 0 and for 0 tokens on prompt 1 (`evidence/phase4_cvfgpt2/README.md`,
`[MEASURED_CPU:f88f08e]`). This folder finds where that comes from. **The cause is quantization, and the int8 tied
output head carries most of it. No defect was found in the adapter's code, so the code is unchanged.**

Every run reads the same GPT-2 revision and the two measured prompts as Phase 4. It asserts that the prompt offsets
equal `measure-f88f08e/measure.json`'s. It runs `cvfgpt2.model.Forward`, the prover's and verifier's arithmetic,
against `measure_cpu.py`'s own FP32 torch GPT-2. That reference is not the level's llama.cpp F32 reference. All runs
are on native Windows (Intel64 Family 6 Model 186, Python 3.12.10, no GPU), from a working tree on top of `d86f789`
with the Phase 8 scripts not yet committed. Each JSON records its script's SHA-256. Tag:
`[MEASURED_CPU:Intel64 Family 6 Model 186:d86f789]` (dirty).

**Teacher-forced agreement here is not Phase 4's.** These scripts feed both models the prompt and the FP32 greedy
reply, and count the positions where their top-1 tokens agree. Phase 4 fed FP32 the prompt and `cvf-gpt2-q`'s own
reply (`measure_cpu.py` `teacher_forced_top1`). So the counts differ: 500 and 500 of 512 here, 506 and 477 there.

## 1. By approximation (`drift_ablation.py`, `runs/ablation.log`, 2,150 s)

Each of the four approximations is switched off, or kept alone:
- `wq`: int8 weights;
- `aq`: 12-bit inputs to every weight product;
- `attn`: fixed-point attention;
- `ln`: fixed-point layer-norm sums.

| Variant | Prompt 0: agree of 512, max and mean abs logit error | Prompt 1 | Greedy matched prefix (0, 1) |
|---|---|---|---|
| all on (as committed) | 500, 106.3, 3.46 | 500, 239.0, 3.70 | **6, 0** (Phase 4's figures) |
| **all off** | **512, 0.003, 0.0001** | **512, 0.006, 0.0001** | **512, 512** |
| int8 weights off | 511, 27.0, 0.60 | 508, 16.5, 0.43 | - |
| int8 weights only | 498, 106.8, 3.55 | 504, 231.5, 3.67 | - |
| 12-bit inputs only | 511, 16.5, 0.44 | 508, 8.3, 0.29 | 16, 29 |
| 12-bit inputs off | 498, 106.3, 3.54 | 504, 232.7, 3.67 | 4, 0 |
| fixed-point attention only | 512, 1.8, 0.04 | 512, 3.4, 0.03 | - |
| fixed-point layer norm only | 512, 0.02, 0.0005 | 512, 0.01, 0.0004 | - |

What the table shows:
- **The adapter computes GPT-2.** With every approximation off, the CPU model matches FP32 GPT-2 to float rounding,
  and its greedy reply equals FP32's on all 512 tokens of both prompts. The prompts, tokens, weights and wiring are
  therefore right.
- **The int8 weights carry the error.** Fixed-point attention and layer norm add almost none.
- **The first token of prompt 1.** FP32's top two tokens are 13 and 26, 0.7456 logits apart. Any variant with int8
  weights picks 26.
- **Greedy decoding amplifies every difference.** The 12-bit inputs alone still leave FP32's reply after 16 and 29
  tokens.

The crest factor `max|x| / rms(x)` sets how many of the 2,047 activation levels a typical entry keeps. For the logits
input it has a median of 16.4 and a maximum of 26.5. For the MLP down-projection (`mproj`) the median is 14.3 and the
maximum 48.0 (`crest_factor_all_on`).

## 2. By weight group (`drift_groups.py`, `runs/groups.log`, 1,086 s)

Each run applies the committed int8 weights to one group only. Every other approximation is off: activations,
attention and layer norm are float.

| Group | Prompt 0: agree of 512, mean abs centred logit error | Prompt 1 |
|---|---|---|
| attention in-projection (`attn`) | 509, 0.045 | 511, 0.050 |
| attention out-projection (`proj`) | 512, 0.020 | 512, 0.020 |
| MLP up (`fc`) | 511, 0.034 | 512, 0.028 |
| MLP down (`mproj`) | 511, 0.055 | 512, 0.049 |
| `wte` as the embedding | 512, 0.008 | 512, 0.007 |
| **`wte` as the output head** | **501, 0.344** | **504, 0.347** |
| `wpe` | 512, 0.009 | 512, 0.007 |
| none | 512, 0 | 512, 0 |
| all | 498, 0.356 | 504, 0.361 |

**The tied output head carries most of the logit error.** GPT-2 reads `wte` a second time as its logits matrix,
which is int8 per row here. Its error is 6 to 7 times that of any other group, and nearly all of the total.

Two more observations:
- **Prompt 1's first token.** It becomes 26, as in Phase 4, with the head alone in int8. With no group in int8 it is
  13.
- **The worst other group.** Layer 11's down-projection is the largest of the other groups. Its input's RMS varies
  69.6-fold across channels, and its top 1% of channels carry 48% of the injected error power (`groups_d86f789`
  `mechanism`).

## 3. By output-head width (`drift_head.py`, `runs/head.log`)

Everything is as committed except the output head's weights. The variants:
- **int8:** the committed head, asserted equal to the committed head and scales;
- **int10:** W_B = 511, the widest the BabyBear field allows at d = 768 with 12-bit activations;
- **float32.**

The run took 11,021 s. The field bound is
768 · 2047 · 511 = 803,341,056 < (p - 1) / 2 = 1,006,632,960, while 768 · 2047 · 1023 = 1,608,254,208 is not
(`field_bound` in the JSON, computed by the run).

| Head | Prompt 0: agree of 512, mean abs centred logit error, greedy matched prefix | Prompt 1 |
|---|---|---|
| int8 (committed) | 500, 0.365, **6** | 500, 0.370, **0** |
| int10 | 507, 0.145, 2 | 509, 0.147, 26 |
| float32 | 509, 0.115, 5 | 509, 0.116, 29 |

- **A wider head removes most of the logit error, but not the drift.** int10 cuts the mean error by 60% and fixes
  prompt 1's first token: the reply starts 13, 628, 198, as FP32's does. But greedy decoding still leaves FP32's
  reply within 2 to 29 tokens.
- **A float32 head does no better on the greedy prefix (5 and 29).** The remaining int8 matrices and the 12-bit
  inputs are enough to move a near-tie. The matched prefix counts only up to the first different token, and after
  it the two replies condition on different text.
- **The level's controls were not measured.** Its honest controls (llama.cpp Q8_0, Q4_K_M) are approximations too,
  and the level compares matched prefixes against theirs. Whether int8 or int10 falls within that range was not
  measured here.

**Correction.** The docstring of `drift_head.py` gives the bound as 803,345,664 and 1,608,264,192. Those are
arithmetic slips; the run computes 803,341,056 and 1,608,254,208, and the comparison holds either way. The script is
left as it ran, because `drift_head.json` pins its SHA-256 (`6a878021...`).

## What this means for the level, and for the H200 run

- **The CPU token match, exactly.** Against this repository's FP32 GPT-2, the committed `cvf-gpt2-q`:
  - matches the greedy reply for 6 tokens on prompt 0 and 0 on prompt 1;
  - agrees on 500 of 512 teacher-forced positions on each prompt.
- **No defect was found.** What remains is the format's precision, and the tied int8 output head is its largest
  part. An int10 head fits the field and would cut the logit error by 60%, but it changes the commitment, the
  circuit's range checks and the Claim Card. It also does not make the greedy reply follow FP32's (section 3). Phase
  8 does not change the format.
- **Phase 18:** the check described next was replaced in December 2026 by one that counts agreement token by token, which a
  reply that drifts early can pass. An estimate of it is in
  [`phase4_cvfgpt2/`](../phase4_cvfgpt2/README.md#fidelity).
- **The level's own fidelity check has not run** (`[GPU_REQUIRED_UNRUN]`). It is a paired sign-flip test of
  `matched_prefix` against llama.cpp's F32 reference, with honest and damaged controls, in the benchmark's fidelity
  job, which is priced on `h200`.
- **H200 readiness.** Nothing here needs a GPU to prove or verify. Submitting still needs an image built by the
  benchmark's workflow (RFC-0014 B7), and the committed system still fails `iproofs validate`'s `image` rule (see the
  harness run below). The adapter is a draft and is not submittable (`evidence/benchmarks/BENCHMARK_READINESS.md`).

## The benchmark's own checks, re-run

The Phase 4 harness (`evidence/phase4_cvfgpt2/harness_ci/wsl_harness.sh`, unchanged) ran once at the clean commit
`803571a`, inside WSL2 Ubuntu (`wsl -d Ubuntu`), from a `git archive` of that commit and the benchmark export
`25769c4`. Its own log is `harness_803571a/wsl_harness.log`, and it reports 0 failing steps
`[MEASURED_CPU:Intel64 Family 6 Model 186:803571a]`. It ran on the CI twin workload `cvf-tiny-ci`, not on GPT-2 at 512 + 512.
- **`uv run --no-sync iproofs validate`:**
  - the committed `systems/cvf-gpt2` fails only `'image' is a required property` (no image is built);
  - with a placeholder image in the scratch tree only, the whole tree validates with 0 failures;
  - the twin and its workload validate;
  - the positive control (a corrupted `availability` in `claim.yaml`) is caught.
- **`pytest systems/cvf-gpt2/tests`:** 22 passed.
- **Controls.** `iproofs run --in-process` passes, and so do the perturbed commitment and `iproofs controls`:
  - C1-C6 and C8 are `rejected`;
  - P1 is `prover_failed` (`weights-not-committed`);
  - C7 (batch size 1) and P2 (one precision) are `not_applicable`;
  - 8 passed, 0 accepted.
- **Verify without weights** (`trace_verify.json`). The traced verifier (`opentrace` and `strace`) accepts. It opens
  no file under the model folder and no GPU device. The traced prover, the positive control, opens `config.json` and
  `model.safetensors`.
- **Two launch failures before this run, kept.** In `harness_803571a/` and `g9/`:
  - attempt 1: Git Bash rewrote the `/mnt/c` arguments of `wsl.exe` into Windows paths, so nothing started in WSL;
  - attempt 2: `MSYS_NO_PATHCONV=1` was also applied to `git archive`, which then could not write the tar.

**Gate G9** (RFC-0013: SEC-1 to SEC-11), with the benchmark's own scanner `iproofs.validate.tree.scan_text`
(`g9_scan.py`, run in the harness's environment) over every tracked file:
- **At `803571a`: FAIL** (`g9/g9_scan_803571a.FAIL_4_hits.json`). There were 4 SEC-5 hits in Phase 8 files: clause
  numbers 6.2.1, clauses 2 and 3, of the Sovereignty Certificate specification, and RFC 9162's procedure for
  verifying an inclusion proof, each written as a dotted four-part number, which the scanner reads as an IPv4
  address.
- **At `99f47ad`: PASS** (`g9/g9_scan_99f47ad.json`), after rewording the citations, with 0 hits in the 76 files
  changed since `d86f789`. The 2,087 hits in older files are listed apart, since history is not rewritten
  (`OPSEC_NOTES.md`).
- **At `fe1cd0d`, the commit that added the harness's logs: FAIL** (`g9/g9_scan_fe1cd0d.FAIL_4_hits.json`). There
  were 4 hits in those raw logs and none is an address: the WSL kernel version `uname` printed (SEC-5, twice) and
  gcc's source locations in a compiler warning (SEC-6, twice).
- **The benchmark's own redactor was then applied** to the two logs (`iproofs.log.redact.Redactor`, patterns only,
  the redaction its observability spec prescribes for logs). It changed only those strings and one more gcc
  location, each to `<redacted:ip>`. The kernel is the WSL2 kernel of the environment step; the warning is about
  `opentrace.c`'s `snprintf` truncation, and the trace step passed.
- **At `757aff4`, after that redaction: PASS** (`g9/g9_scan_757aff4.json`), with 0 hits in the 126 files changed
  since `d86f789`.
- The JSON files were passed through `cvf_contracts.redact` before they were committed: file names under
  `evidence/track4_hw/runs/` carry a machine name.

The order of every post-commit run is in `post_commit_sequence.txt`.

    python -I evidence/phase8_cvfgpt2/drift_ablation.py DATA_CACHE evidence/phase4_cvfgpt2/runs/measure-f88f08e/measure.json OUT.json
    python -I evidence/phase8_cvfgpt2/drift_groups.py   DATA_CACHE evidence/phase4_cvfgpt2/runs/measure-f88f08e/measure.json OUT.json
    python -I evidence/phase8_cvfgpt2/drift_head.py     DATA_CACHE evidence/phase4_cvfgpt2/runs/measure-f88f08e/measure.json OUT.json
