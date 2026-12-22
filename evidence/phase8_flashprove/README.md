# evidence/phase8_flashprove: FlashProve gaps (Phase 8)

The map of what is proved, what is measured and what is out of reach is
[`packages/zk-research/FLASHPROVE_GAP_MAP.md`](../../packages/zk-research/FLASHPROVE_GAP_MAP.md). This folder holds
the runs behind it. Every run is on native Windows (Intel64 Family 6 Model 186, Python 3.12.10, Lean 4.36.0), with
no GPU. Each run used the working tree on top of `d86f789`, with the Phase 8 code not yet committed
(`working_tree_dirty: true`), and each file records its script's SHA-256.

| File | What it is | Result |
|---|---|---|
| `axiom_audit_core.json`, `logs/axiom_audit_core.log` | `#print axioms` for every declaration of the core package, `ScaleFile`, `HardenedEntry` and `TableBinding` included (`evidence/track4_bf16/axiom_audit.py`) | 354 declarations, 106 of them new. Union {propext, Classical.choice, Quot.sound}; pass |
| `scale_activity.json` | `packages/zk-research/harness/scale_activity.py` over FlashProve `9e2bdd8` (`external_bench/FlashProve`): the three table values the Lean theorem assumes, the four stored example files, a 48-layer `wIdle` file, a census of the attention words in FlashProve's ranges, and a differential run against `#eval` of `ScaleFile.lean` | see below; 177 s |
| `bf16_sparse_corruption.json` | `packages/zk-research/harness/bf16_sparse_corruption.py`: tables corrupted at 1, 16 and 256 entries, the real prover against the real `cvf-bf16 verify` (`cvf-bf16.exe`, SHA-256 `74610358…`), seed 20261218 | every case as expected; 71 s |

**Scale activity** `[MEASURED_CPU:Intel64 Family 6 Model 186:d86f789]` (dirty):
- **Tables.** The table values, transcribed from FlashProve's `tables.py`, are Ts[128] = 20, Ts[64] = 9 and
  Sig[0] = 32,768. These are the hypotheses of `ref_layer_active`.
- **Stored examples.** `allBlocksActive` holds for all four stored example files, at every layer:
  - `accepted-proof`: 8 of 8;
  - `accepted-proof-clipped-gap`: 8 of 8;
  - `full-size`: 48 of 48;
  - `full-size-clipped-gap`: 48 of 48.
- **Idle file.** A 48-layer `wIdle` file passes at 0 layers, and the theorem switches off its attention at all 48.
- **Census.** 96,672 attention words:
  - 77,368 pass the check;
  - 1,634 are switched off by the theorem, all at δ ≤ 2;
  - 17,670 are decided by neither, 304 to 2,052 at each δ;
  - none are decided by both.
- **Differential.** 3,004 layers (the reference and idle words and 3,000 random ones, seed 8) compared in 9 values
  each with `#eval` of the Lean file: 0 mismatches; Lean exit 0, 130 s.

**Sparse corruption** `[MEASURED_CPU:Intel64 Family 6 Model 186:d86f789]` (dirty):

| k corrupted | own SHA-256 differs from the pin | own commitment | pinned, request hits them | one-hit calls rejected | pinned, request misses them | all 65,536 codes |
|---|---|---|---|---|---|---|
| 1 | yes | reject | reject | 1/1 | accept, claim canonical | reject |
| 16 | yes | reject | reject | 16/16 | accept, claim canonical | reject |
| 256 | yes | reject | reject | 256/256 | accept, claim canonical | reject |

A canonical control is accepted. The "miss" requests are 4,096 codes drawn to avoid the corrupted ones. A uniform
4,096-code request would avoid all corrupted codes with probability 0.939 (k = 1), 0.368 (k = 16) and 1.09e-7
(k = 256): arithmetic, `(1 - k/65536)^4096`.

Commands (from the repository root):

    cd packages/zk-research && lake build && lake env lean scripts/AxiomAudit.lean
    python -I packages/zk-research/harness/scale_activity.py external_bench/FlashProve evidence/phase8_flashprove/scale_activity.json
    python -I packages/zk-research/harness/bf16_sparse_corruption.py <scratch dir> evidence/phase8_flashprove/bf16_sparse_corruption.json

## Clean re-run of the corrupted-table test (2026-12-21, Phase 9)

`bf16_sparse_corruption.py` was re-run on the clean commit `7d37ac9`, in [`rerun_7d37ac9/`](rerun_7d37ac9/run.log).
- The tree was clean before and after `lake build`: `git status --porcelain` printed 0 lines both times.
- The `cvf-bf16.exe` built has SHA-256 `746103585d…`, the same as in the dirty run.
- Results:
  - For k = 1, 16 and 256, the corrupted file's own commitment and a pinned-commitment request that hits the corrupted
    codes are rejected, and each corrupted code alone is rejected (1/1, 16/16, 256/256).
  - A request that misses every corrupted code is accepted, with the canonical claim.
  - All 65,536 codes at once are rejected, and the canonical control is accepted.
  - `all_as_expected: true`, exit 0, `[MEASURED_CPU:Intel64 Family 6 Model 186:7d37ac9]`.
- Against `bf16_sparse_corruption.json` above, nothing differs but the run's own fields: commit, dirty flag, tag
  and wall time.
- Scratch paths in `run.log` are written as `<scratch>`.

The Phase 8 map moved to `packages/zk-research/FLASHPROVE_V1_GAP_MAP.md`. The old path redirects, so the link at the
top still works.

## Clean re-run of the scale-file check (2026-12-21, Phase 10)

`scale_activity.py` was re-run on the clean commit `1dbbd04`, in [`rerun_1dbbd04/`](rerun_1dbbd04/run.log).
- The tree was clean before and after the run: `git status --porcelain` printed 0 lines both times.
- `external_bench/FlashProve` was at `9e2bdd8`, also clean.
- Results `[MEASURED_CPU:Intel64 Family 6 Model 186:1dbbd04]`:
  - The three table values match those the Lean theorem assumes.
  - `allBlocksActive` holds for all four stored example files, at every layer (8/8, 8/8, 48/48, 48/48).
  - The 48-layer `wIdle` file passes at 0 layers, and the theorem switches off its attention at all 48.
  - Census of 96,672 attention words: 77,368 pass, 1,634 are switched off, 17,670 are decided by neither, 0 by both.
  - Lean cross-check: 3,004 layers, 0 mismatches, Lean exit 0. The script's exit code was 0.
- Against `scale_activity.json` above, nothing differs but the run's own fields: commit, dirty flag, tag and the two
  wall times.
