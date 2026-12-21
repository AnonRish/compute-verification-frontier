# fp2_audit: CPU checks of gaps that FlashProve 0.20.0 documents

These scripts go with [`../FLASHPROVE_V2_GAP_MAP.md`](../FLASHPROVE_V2_GAP_MAP.md), which cites FlashProve's file and
line for each gap.

- Every script is a model of a limit that FlashProve states itself, or a run of our own `cvf-bf16`.
- None of them executes, imports or builds FlashProve code. `a1_label_binding.py` reads two of its text files.
- Any new flaw would go to FlashProve's private reporting (`SECURITY.md` line 30), not here.

| Script | Gap (map row) | Tag | Lean |
|---|---|---|---|
| `a1_label_binding.py` | label tied by a list, not a hash (3) | `[MEASURED_CPU]` (reads `labelled.txt` and `written.txt`), with the model part `[SIMULATED_ONLY]` | `ZkResearch.FP2.Label` |
| `a2_copy_counter.py` | the pad and the count; image of both disks (14) | `[SIMULATED_ONLY]` | `ZkResearch.FP2.Counter` |
| `a3_signed_advice.py` | bf16 advice read with and without a sign (11) | `[SIMULATED_ONLY]` | `ZkResearch.FP2.Advice` |
| `b1_difr_grade.py` | DiFR: early swap, short replies, filler (6) | `[SIMULATED_ONLY]` | none |
| `b2_judge.py` | over-length bit 1; judge not hashed (10) | `[SIMULATED_ONLY]` | none |
| `c1_exact_distance.py` | distance in floating point (15) | `[SIMULATED_ONLY]` (exact, on a toy matrix) | none |
| `c2_crafted_curve.py` | which curve a table follows (7) | `[MEASURED_CPU]` (our `cvf-bf16`) | `ZkResearch.TableBinding` |
| `c3_nv_counter_spec.md` | a TPM NV counter for the count and `private/revealed` (14) | a specification only | `ZkResearch.FP2.Counter` |

## Run

```
cd packages/zk-research && lake build && cd ../..           # c2 needs cvf-bf16
python -I packages/zk-research/fp2_audit/run_all.py           # writes evidence/track8_flashprove_v2/
python -m pytest -q -p no:cacheprovider packages/zk-research/fp2_audit/tests
```

- Each script runs in under about 10 s on a laptop CPU.
- `a1` looks for the clone at `external_bench/FlashProve-0.20.0` (`git clone https://github.com/anthropics/FlashProve`,
  then check out `cb71ef0`). If the clone is missing, `a1` fails rather than skips.
- `c1_exact_distance.py` uses numpy. The rest use the standard library only.

## What none of this shows

- No model here is tied to FlashProve's code by a theorem or a run.
- Where a script says a fix closes a gap, the fix closes it in the model.
- The planner and audit faults (map row 4) were not attempted.
- GPU-side gaps are `[GPU_REQUIRED_UNRUN]`.
