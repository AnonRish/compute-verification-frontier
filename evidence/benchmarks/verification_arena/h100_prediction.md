# What an H100 NVL should measure, written down before the run

Made by `benchmarks/verification_arena/sim/predict.py` from a count of the compiled code and a simulator, both without a GPU. Every number here is a prediction `[SIMULATED_ONLY]`. After a run, `predict.py --compare` sets the measurements beside it. This page isn't changed afterwards, also where it turns out wrong.

| What | Prediction | Range | Unit | From |
|---|---|---|---|---|
| hash part of a round | 4,710 | 4,616 to 4,804 | core cycles | machine code; the T4's count was within half a percent |
| read of one label | 801 | 400 to 1,201 | core cycles | simulator, times 0.79 (its error for the T4) |
| honest round | 5,511 | 5,016 to 6,005 | core cycles | the two above |
| bulk read of the GPU's own memory | 2,702 | 2,027 to 3,900 | GB/s | simulator, times 0.80 (its error for the T4) |
| bulk check's walk | 2,702 | 1,351 to 3,900 | GB/s | taken as the bulk read's rate. It reads random 4 KiB pieces, and address translation may slow that down |
| bulk check's walk on a T4 | 253 | 126 to 320 | GB/s | the same guess, from the T4's measured bulk read; a free Colab run can test it |

What should follow:

- **The chained check should set no deadline.** An honest round needs at least 2.8 us at 1785 MHz. One processor core that answers a round faster than that is enough for a cheater, and a core of the T4's machine needed 0.79 us.
- **The bulk check should show that at most about 14% of the memory is missing**, or 11% to 26% over the range above. That takes BULK.md's guesses for the link, the host's 16 cores and hashing; the run measures those too.

Sources: `evidence/benchmarks/verification_arena/cycles.run1.json`, `evidence/benchmarks/verification_arena/sim.run1.json` (commit `9e2251c`), `evidence/benchmarks/verification_arena/rehearsal_redteam_20261225T072109Z/device.json`.
