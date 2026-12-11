# evidence/benchmarks/verification_arena

Code: `benchmarks/verification_arena/`. Native Windows, Python 3.12.10, no GPU. Every run is kept.

## Files

| File | What | Tag |
|---|---|---|
| `logs/pytest.run1_8238cc1.log` | 25 passed at `8238cc1` | `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]` |
| `pruning_cost.json` | run 1 at `8238cc1`: the deadline was a **prover-reported** hash count, the design the Phase 6 red team broke (RP6a). Kept as a record. Its "rejected" column is void as a security result | `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]` |
| `logs/pytest.run2_49d3f93.log` | 29 passed at `49d3f93`, after the RP6a / RP6b fixes | `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]` |
| `pruning_cost.run2_49d3f93.json` | run 2: the deadline is the verifier's own clock, 20 sessions per row, 158.3 s | `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]` |

Phase 6 red-team results and the reproducer logs from before and after the fix are in `evidence/redteam/phase6/`.

## Run 2: what the time deadline separates

Setup:
- 32 challenges per session;
- deadline = allowance 0.05 s + 64 x the verifier's own measured time per label evaluation (about 11 us here), so
  about 0.0507 s;
- "recomputed" is the pruner's own instrumentation, which the verifier never reads;
- "answer time" is measured by the verifier, from reveal to check.

| n | keep every m-th label | recomputed: mean (min-max) | answer time: median / max | rejected on time |
|---|---|---|---|---|
| 1024 | 1 (honest) | 0 | 0.0007 / 0.0011 s | 0/20 |
| 1024 | 2 | 127 (100-172) | 0.0058 / 0.0087 s | **0/20** |
| 1024 | 4 | 3,720 (1,884-5,554) | 0.134 / 0.193 s | 20/20 |
| 1024 | 8 | 15,077 (11,347-18,809) | 0.515 / 0.655 s | 20/20 |
| 1024 | 16 | 22,255 (18,909-26,225) | 0.784 / 0.943 s | 20/20 |
| 4096 | 1 (honest) | 0 | 0.0007 / 0.0011 s | 0/20 |
| 4096 | 2 | 122 (99-143) | 0.0070 / 0.0142 s | **0/20** |
| 4096 | 4 | 13,172 (7,458-20,818) | 0.413 / 0.624 s | 20/20 |
| 4096 | 8 | 61,070 (46,392-74,255) | 2.19 / 2.61 s | 20/20 |
| 4096 | 16 | 93,665 (76,925-106,326) | 3.27 / 4.22 s | 20/20 |

**How to read it:**
- **Half the labels is enough to pass.** A prover that stores half the labels (m = 2) is **accepted in every session**:
  about 125 recomputations take 6-14 ms, well inside the 50 ms allowance. Run 1 "rejected" it only because the prover
  reported its own count honestly.
- **This pruner, not every adversary.** Keeping 1 label in 4 or fewer is rejected in every session, but only for
  *this* pruner, which keeps every m-th label and recomputes per challenge with a fresh memo. The costs are upper
  bounds on this strategy's cost, not lower bounds on what an adversary must pay.
- **F99, Phase 6 audit: storing nothing passes at n = 1024.** A prover that keeps no labels and rebuilds all n of them
  once, after the reveal, was **accepted 10/10 at n = 1024** (median 0.0186 s against 0.0507 s). At n = 4096 it
  missed the deadline by only about 9% `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`
  (`evidence/AUDIT_REPORT.md`, Phase 6). At these sizes and this allowance the deadline bounds no storage at all.
- **Why the wall-clock test moved to n = 4096 (F106).** At `49d3f93` the wall-clock test in `test_arena_cpu.py` moved
  from n = 256 to n = 4096, so that the pruner's recomputation (about 1e5 label evaluations) is far above the 0.05 s
  allowance. The old count-based test (n = 256, m = 16) had no timing to separate, and the only n = 256 timing data
  point is a 2-session scratch smoke run of `pruning_cost.py` (m = 4 rejected in 1 of 2; not kept in evidence).
  That is too close to the deadline for a test that must not flake.
- **The allowance sets the floor.** The 0.05 s allowance covers an honest answer (at most 1.1 ms measured), so a
  verifier could tighten it to 0.005 s. The deadline would then be about 0.0057 s, close to the m = 2 median at
  n = 1024 (0.0058 s), so roughly half of those sessions would still pass. At that margin timing noise decides m = 2,
  not the protocol. These numbers are for this host. No allowance is recommended for other hardware.
- **No GPU result.** Whether any of this separates provers on an H200, against the arena's own chase, is not measured.
  `run_h200_arena.sh` has not been run, so no overhead (against the arena's 0.9x) and no covert-training ratio
  (against its 36x and 100x) is claimed.
