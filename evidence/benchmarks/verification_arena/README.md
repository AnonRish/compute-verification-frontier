# evidence/benchmarks/verification_arena

Code: `benchmarks/verification_arena/` at `8238cc165d713eb35422eb29f9ccaf080f4634f3`. Native Windows, Python 3.12.10,
no GPU.

## Files

| File | What | Tag |
|---|---|---|
| `logs/pytest.run1_8238cc1.log` | `python -B -m pytest -q -p no:cacheprovider benchmarks/verification_arena/tests`: **25 passed**, EXIT=0 (`verification_arena/` is unchanged in `c813c7c`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]` |
| `pruning_cost.json` | `python -I benchmarks/verification_arena/pruning_cost.py --out ...`: recomputation paid by a space-pruning prover, 20 sessions per row, 110.4 s | `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]` |

## Pruning cost

Label hash evaluations per session: 32 challenges, each with its parents.

| n | keep every m-th label | mean | min | max | rejected at a deadline of 64 |
|---|---|---|---|---|---|
| 1024 | 1 (honest) | 0 | 0 | 0 | 0/20 |
| 1024 | 2 | 117.1 | 84 | 192 | 20/20 |
| 1024 | 4 | 3,748 | 1,677 | 5,642 | 20/20 |
| 1024 | 8 | 14,916 | 10,324 | 19,491 | 20/20 |
| 1024 | 16 | 22,690 | 17,683 | 27,707 | 20/20 |
| 4096 | 1 (honest) | 0 | 0 | 0 | 0/20 |
| 4096 | 2 | 115.7 | 82 | 160 | 20/20 |
| 4096 | 4 | 12,415 | 5,202 | 20,455 | 20/20 |
| 4096 | 8 | 63,818 | 48,722 | 76,012 | 20/20 |
| 4096 | 16 | 93,190 | 77,065 | 109,693 | 20/20 |

**How to read it:**
- **The costs are as coded.** The pruner recomputes each requested label from its kept ancestors with a fresh memo,
  and does not cache across the 32 challenges. A pruner that caches pays less, so these are upper bounds on this
  strategy's cost, not lower bounds on what an adversary must pay.
- **The count is self-reported** (`recompute_hashes`). A deployed verifier would measure time, as the arena's timing
  rules do.
- **No GPU time is claimed.** What one hash evaluation costs on an H200, and so whether any of this beats the
  arena's chase, is not measured.
- **Nothing ran on an H200.** `run_h200_arena.sh` has not been run, so no overhead (against the arena's 0.9x) and no
  covert-training ratio (against its 36x and 100x) is claimed.
