# FlashProve gap map, v1 (FlashProve 0.16.0, Nov 2026 — historical)

> **Archived on 2026-12-21.** This is the Phase 8 map of FlashProve 0.16.0 (`9e2bdd8`), kept as it was. The
> current map, of FlashProve 0.20.0 (`cb71ef0`) and FlashProve-Next v2.0.0, is
> [`FLASHPROVE_V2_GAP_MAP.md`](FLASHPROVE_V2_GAP_MAP.md). The `[MEASURED_CPU:...:d86f789]` runs below were made on an
> uncommitted tree. Both were re-run on clean commits with the same verdicts: the corrupted tables at `7d37ac9`
> ([log](../../evidence/phase8_flashprove/rerun_7d37ac9/run.log)) and the four example scale files at `1dbbd04`
> ([log](../../evidence/phase8_flashprove/rerun_1dbbd04/run.log)).

Originally titled "FlashProve gap map (Phase 8)".

- **Problem.** FlashProve's verifier leaves some checks to its caller: whether a scale file switches the model's
  blocks off, and the caller's four duties at entry. Separately, `cvf-bf16`'s verifier must stay bound to its pinned
  table commitment. This map proves each in Lean, measures it on CPU, or marks it out of reach.
- **Check it.** `cd packages/zk-research && lake build && lake env lean scripts/AxiomAudit.lean` (core Lean 4.36.0,
  no Mathlib, no network).
- **Biggest limitation.** The theorems are about the Lean model of the checks. No theorem ties FlashProve's CUDA and
  C++ binaries to that model, and BLAKE2b as a random oracle is a heuristic (section 4).
- **Version.** This map describes FlashProve 0.16.0: commit `9e2bdd8` (30 October 2026), tagged `v0.16.0`, whose
  message reads "Initial public release (FlashProve 0.16.0-rc.26)". That is no longer upstream's latest. Upstream
  committed FlashProve 2, version 0.20.0, as `cb71ef0` (18 December 2026, 00:04 UTC) and merged it into `main` as
  `c0b9013` (16:02 UTC, the same tree). The following was read from GitHub on 2026-12-19, and the new code is
  otherwise unexamined. In 0.20.0, `lean/THEOREM.md` and `lean/Cm/Rel2Idle.lean`, which this map cites, are absent,
  and `lean/GAPS.md` (41 lines) no longer mentions scale files. Nothing below has been checked against 0.20.0.

What this repository adds about three gaps that FlashProve itself names, at FlashProve commit `9e2bdd8`
(`external_bench/FlashProve`, the clone that `evidence/track2_zk/README.md` builds from; its HEAD equalled upstream's
until 18 December 2026). FlashProve's sources: `lean/THEOREM.md` ("Look first at four
things"), `lean/GAPS.md` 54 (e), `lean/Cm/Rel2Idle.lean` (`wIdle`, `sIdle`), `guide/known-limits.md` ("The provider
chooses the model"). Every statement below carries one tag:
- `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]`: core Lean 4.36.0, no Mathlib, no `native_decide`; axiom
  audit `evidence/phase8_flashprove/axiom_audit_core.json` (354 declarations, 106 of them in the three new files,
  all within the three axioms; each theorem's own set is in `logs/axiom_audit_core.log`);
- `[MEASURED_CPU:Intel64 Family 6 Model 186:d86f789]` (dirty: Phase 8 code uncommitted): a run on this machine, no
  GPU;
- **out of reach**: no proof is possible with these tools, or the statement is not mathematical.

## 1. Scale files that switch blocks off (FlashProve GAPS 54 (e))

FlashProve: "scale files in scope can switch off any of the model's blocks, up to all of them (worked out by hand,
not proved)".

Added 2026-12-21: FlashProve says that a proof of this kind exists elsewhere. The header of its
`lean/Cm/Rel2Idle.lean` (at `9e2bdd8`) says of its own by-hand argument: "The library from which the model's files are
copied proves a statement of this kind, in a file that is not copied." We have not seen that file, so
`normed_dot_zero` below is not claimed as the first proof.

| Statement | Tag | Where |
|---|---|---|
| **Switched off.** If a norm's exponent is its shift `K ≥ 1` plus `δ`, the normed row times any weight column in -4096 .. 4096, shifted by `k ≥ 2δ + 20`, is 0, for every row (any length, any entries, any eps, at FlashProve's integer root) | `[LEAN_PROVED:{propext, Quot.sound}]` | `ScaleFile.lean` `normed_dot_zero` |
| FlashProve's `wIdle` (exponent = shift = 24, eps 1, value and up shifts 24): every value and up projection is 0 | `[LEAN_PROVED:{propext, Quot.sound}]` | `idle_value_off` |
| **`allBlocksActive`**: a check of each layer's words that names, per block (attention, dense or shared expert, routed expert), an input row in range conditions 1 and 8 and weights in 1 .. 4095 at which the block's output is not 0 and the wide values meet range conditions 2, 4, 6 and 7 | `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` | `attn_witness`, `ff_witness`, `routed_witness`, `layerActive_witness` |
| The reference words pass, given `Ts 128 = 20`, `Ts 64 = 9`, `Sig 0 = 32,768`; `wIdle` fails, at any sizes and tables | `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` | `ref_layer_active`, `idle_layer_inactive` |
| The three table values, from FlashProve's table definitions (`tables.py`, transcribed) | `[MEASURED_CPU]` | `evidence/phase8_flashprove/scale_activity.json` `tables` |
| All four stored example files (`full-size`, `full-size-clipped-gap`, `accepted-proof`, `accepted-proof-clipped-gap`) pass at every layer (48, 48, 8, 8 layers); a 48-layer `wIdle` file passes at none, and the theorem switches off its attention at all 48 | `[MEASURED_CPU]` | `scale_activity.json` `examples`, `wIdle_48_layers` |
| Added 2026-12-21: the published `KL.bin` of an AVO v1.0 FlashProve run (Llama 4 Maverick, SHA-256 `df29bd82…`) passes at all 48 layers, `allBlocksActive` true | `[MEASURED_CPU:Intel64 Family 6 Model 186:86d28e8]` (clean tree) | [`evidence/phase8_flashprove/avo_kl_bin/`](../../evidence/phase8_flashprove/avo_kl_bin/README.md) |
| The Python copy of `ScaleFile.lean` agrees with `#eval` of the Lean file on 3,004 layers (the reference and idle words and 3,000 random ones): 0 mismatches in 9 values each | `[MEASURED_CPU]` | `scale_activity.json` `lean_differential` |
| The check is sufficient, not necessary. Of the 96,672 attention words in FlashProve's ranges (eps 1, dh 128):<ul><li>77,368 pass the check;</li><li>1,634 are switched off by the theorem, all at δ ≤ 2;</li><li>17,670 are decided by neither, 304 to 2,052 at every δ from 0 to 14;</li><li>none by both.</li></ul>Whether the undecided words are live is not determined here | `[MEASURED_CPU]` | `scale_activity.json` `census_attention` |

**Gaps left here.**
- The formulas are transcribed from FlashProve's `IntegerModel/Model.lean`, not imported. That model builds with Lean
  4.29.1 and Mathlib, and this package with core Lean 4.36.0. The transcription is checked by reading and by the
  differential run against a Python copy, but no theorem ties it to FlashProve's text.
- The SiLU and sigmoid tables are float64 programs. FlashProve proves nothing about them either ("No theorem
  describes the five constant look-up tables"), so the three values above are hypotheses of the Lean theorem.
- No Lean function decodes `KL.bin` into the words. `harness/scale_activity.py` does that, and a slip there would
  check the wrong words (compare FlashProve gap 37).
- "Live at a witness" is not "live on real prompts". A file can pass the check and still nearly switch a block off
  at typical activations. The check rules out exact zeroing, not degradation.

## 2. A hardened entry predicate

FlashProve's four caller duties (`THEOREM.md`): check exact match, fix the public files, read the scale file, and
check the output's length.

| Statement | Tag | Where |
|---|---|---|
| `hardenedAccept` = `verify`'s verdict ∧ `exactMatch` (C, theta, cap = 256, 256, 0) ∧ `nonEmptyOutput` ∧ `allBlocksActive` ∧ `pinnedSetup` (digests = pinned); its exact characterisation | `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` | `HardenedEntry.lean` `hardenedAccept_iff` |
| An accept has a live witness for every block of every layer | `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` | `hardened_blocks_live` |
| Rejected: the empty output, a policy that is not exact match, unpinned files, any file with a `wIdle` layer | `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` | `hardened_rejects_*` |
| Accepted: the reference instance (one dense and one mixture layer, exact match, one token, pinned files) when `verify` accepts | `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` | `hardened_accepts_ref` |
| **No check is implied by the others.** For each of the four, an input where `verify` accepts, the other three hold and the predicate rejects. The policy one is FlashProve's stored `full-size-clipped-gap` policy (25,856, 512, 1) | `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` | `each_check_needed` |

**Gaps left here.**
- `verify`'s verdict is a parameter. FlashProve's soundness theorem, at exact match and fixed public files, is
  FlashProve's own and is not imported.
- `pinnedSetup` compares digests that the caller computes. No Lean code reads the files.

## 3. Committer binding at cvf's table commitment

`cvf-bf16`'s model is a 65,536-entry table file. Its commitment is the file's SHA-256, pinned. The verifier never
reads the table: `decideBytes` takes no table argument.

| Statement | Tag | Where |
|---|---|---|
| Another commitment, in `meta.bin` or on the command line, is rejected at every challenge | `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` | `TableBinding.lean` `other_commitment_rejected`, `other_commitArg_rejected` |
| **Openings agree where they are read.** Whatever table a committer opens, if the claim is that table's values and more than a 2^-128 fraction of challenges accept, the table is canonical at every requested code. No hash assumption | `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` | `opened_table_agrees`, `corrupted_hit_rejected` |
| Opening another file under the pinned commitment is a collision of the hash | `[LEAN_PROVED:{}]` (no axioms; it only names the assumption) | `other_opening_is_collision` |
| **Differential runs**, real prover (`prove_with_table`) against the real `cvf-bf16 verify` executable, tables corrupted at 1, 16 and 256 entries (each moved one code):<ul><li>each corrupted file's SHA-256 differs from the pin, and under its own commitment it is rejected;</li><li>under the pinned commitment, a request that includes the corrupted codes is rejected, and so are 1/1, 16/16 and 256/256 one-hit calls;</li><li>a 4,096-code request that misses every corrupted code is accepted, with a claim equal to the canonical table's;</li><li>the 65,536-code request is rejected;</li><li>a canonical control is accepted</li></ul> | `[MEASURED_CPU]` | `evidence/phase8_flashprove/bf16_sparse_corruption.json` |
| A uniform 4,096-code request misses all corrupted entries with probability 0.939 (k = 1), 0.368 (k = 16) and 1.09e-7 (k = 256). A miss accepts only canonical values, so it is no false accept, but it does not reveal the corruption | arithmetic, `(1 - k/65536)^4096` | same file |

**Gaps left here.** SHA-256 collision resistance is assumed. It is the only thing that makes "the committed file
is the canonical file" true. The verdict itself does not depend on it.

## 4. Out of reach

- **CUDA and C++ binaries against the Lean text.** FlashProve's GPU prover and its C++ verifier (`g++ 13+`, Linux)
  are compiled programs. No theorem ties a compiled binary to the Lean model, and none can be proved with these
  tools: it would need a verified compiler and a formal semantics of CUDA and of the GPU. The same holds for
  `cvf-bf16.exe` against `decideBytes`: the Lean compiler and the runtime are trusted.
- **BLAKE2b as a random oracle.** FlashProve's soundness is stated in the random-oracle model, at an error of about
  q/2^124 + 2^-101. That BLAKE2b, with FlashProve's counter change, behaves like a random oracle is a heuristic, not
  a theorem that could be proved. The same holds for SHA-256 in section 3.
- **The float64 tables.** Rotary, exponential, SiLU and sigmoid entries come from IEEE 754 programs with correctly
  rounded `exp`, `cos`, `sin` and `pow`. FlashProve notes that a common library can differ at θ0 = 3,675,548,936.
  Proving the entries would need a formal float64 semantics for the libm calls. This package's `real/` proves
  bounds for its own bf16 tables against the real functions, not FlashProve's.

## 5. Time box

Each hard sub-theorem had about four focused attempts. The switched-off theorem (`normed_dot_zero`, through
`normed_sumSq_le`) and every other statement above compiled on the first build; two small proof repairs followed,
one in `TableBinding.lean` (a match equation) and one simp argument. Nothing was left open with `sorry`, and no
blocker went to `WORK_PLAN.md`. Not attempted, outside the time box:
- importing FlashProve's model to prove the transcription;
- a closed form that is necessary as well as sufficient.

Commands:

    cd packages/zk-research && lake build && lake env lean scripts/AxiomAudit.lean
    python -I packages/zk-research/harness/scale_activity.py external_bench/FlashProve evidence/phase8_flashprove/scale_activity.json
    python -I packages/zk-research/harness/bf16_sparse_corruption.py <scratch dir> evidence/phase8_flashprove/bf16_sparse_corruption.json
