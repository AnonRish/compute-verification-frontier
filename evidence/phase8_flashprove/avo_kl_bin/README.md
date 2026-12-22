# avo_kl_bin: the block check on a published AVO proof's scale file (2026-12-21)

`packages/zk-research/harness/scale_activity.py` run on the `KL.bin` of one FlashProve proof that the AI Verification
Observatory (AVO) published with Inference Proofs Level 1, release v1.0. CPU only, no GPU, no proof verified here.

**Result.** `"allBlocksActive": true`: 48 of 48 layers pass, 24 of them mixture layers, and no layer fails
`[MEASURED_CPU:Intel64 Family 6 Model 186:86d28e8]`.

**Update (2026-12-21).** AVO's live FlashProve page now shows FlashProve 2 (0.20.0, `c0b9013`) and lists this run among its archived 0.16.0 sessions. This check does not cover FlashProve 2.

**Input** (not copied here; the dataset's licence is listed as "other")
- Hugging Face dataset `ai-verification-observatory/proofs` at revision `933edf21068e7b0ccc6f467c4dff1219d0516213`.
- Run `2026-11-12-flashprove-l1-maverick-p512-o512-prover-h200-hosted-1`, under `runs/20261112T191220Z-l1-fp-s2/flashprove/`.
- `verifier/KL.bin`, 2,784 bytes, SHA-256 `df29bd823d62431945c3124138ed52e1f677db9224c4196505a91663ac48ab1a`.
- `verifier/policy.txt`, 2,629 bytes, SHA-256 `91803480b032dc993722b50d552703024f2e78a991c7a239852855177772ee0d`. Its
  policy is exact match: C, theta, cap = 256, 256, 0.
- Both hashes were checked again on 2026-12-21 against the files served at that revision.

**Run**
- Commit `86d28e8`, clean tree (`working_tree_dirty: false`), 150 s, exit 0.
- Lean cross-check: 3,004 of 3,004 layers agree with `#eval` of `ScaleFile.lean`, 0 mismatches, Lean exit 0. These
  are the reference and idle words and 3,000 random layers, not the layers of this `KL.bin`.
- Control: a 48-layer `wIdle` file passes at 0 layers (`layers_active: 0`, `allBlocksActive: false`).
- The script's exit code covers the table values, the Lean cross-check and the control. It does not depend on the
  `KL.bin` verdict, which is read from `examples` in the JSON.

| File | What it is |
|---|---|
| `scale_activity_avo.json` | the full record, SHA-256 `c3f2f9ce653b781966eddd2f9170684c86c3f64e0894b0250d98d7fd43f5ee51` |
| `scale_activity_avo.stdout.txt` | what the script printed; stderr was empty |

**What it does not show.** The check rules out scale words that switch a block off exactly. It does not show that the
blocks behave well on real prompts, that the scale file suits the model's weights, or that the proof is valid. The
remaining gaps are in section 1 of [`FLASHPROVE_V1_GAP_MAP.md`](../../../packages/zk-research/FLASHPROVE_V1_GAP_MAP.md).

To repeat it, put the two files in `<dir>/examples/avo-v1.0-l1-maverick-s2/config/`, then from the repository root:

    python -I packages/zk-research/harness/scale_activity.py <dir> <out.json>
