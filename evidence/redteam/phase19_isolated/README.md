# Phase 19: an isolated red team on four targets (31 December 2026)

A `red-team-breaker` agent, in its own worktree at `264501c`. Its whole task was [`BRIEF.md`](BRIEF.md). **14 breaks, RB01 to
RB14. Eight were fixed at once, all in code that Phase 19 added. In Phase 20 five more were closed, and RB14 in part.** The register is [`../RESIDUALS.md`](../RESIDUALS.md).

| Target | Breaks | Status |
|---|---|---|
| 1. `token_choice_ceiling_bits` | RB01, RB02, RB03 | Fixed |
| 2. `sim/run_sim.py` | RB07 to RB11 | Fixed for these five faults. Since Phase 20 three of the five kernels also run at 94 GB; in the other two a fault that shows only at larger sizes can still pass |
| 3. The sentences about `Compose.lean` | RB04, RB05, RB06 | The theorems stood; the sentences said more. Corrected in Phase 20, with two new theorems |
| 4. The proof of `awic_weight_auth.sv` | RB12, RB13, RB14 | The design was right in all three places, and the proof passed with each change. Since Phase 20 it does not: UNKNOWN for the three changes of RB12, FAIL for those of RB13 and RB14. Open in RB14: one flipped bit turns LOCKED into READY, and nothing notices that |

| File | What it is |
|---|---|
| [`REPORT.md`](REPORT.md) | The agent's final message |
| [`READ_LOG.txt`](READ_LOG.txt) | What it says it opened |
| `RB01_*.py` to `RB14_*.py` | One script for each break: exit 1 while it is open. RB07 to RB14 need WSL |
| `driver_*.py`, `probe_*`, `t2_faults_lib.py`, `t4_lib.py` | Its other attacks and helpers |
| `run_log_*.txt`, `run_*.json`, `runs_*.jsonl` | Its own runs |
| `main_runs/` | Each script run by the builder on the code of `264501c`: RB01 to RB14 all exit 1 |
| `main_runs/after_fix/` | RB01, RB02, RB03 and RB07 to RB11 with the fix, just before it was committed as `9637f3e` (the files say "Phase 19, E", not the commit): exit 0. And `run_sim_real_kernels.*`: the fixed tool still finds the real kernels equal |

**Changed by the builder.** Home-folder paths are `<home>` in the report, the read log and `main_runs/`. In `driver_t2_faults.py`,
`driver_t4_mutations.py` and `probe_t2_stale.sh`, the line that named the agent's worktree now finds the checkout by itself.

**Two void runs.** The builder's first runs of `driver_t2_faults.py` and `probe_t2_stale.sh` (`main_runs/*.void.txt`) show nothing: the
agent's result files were still in WSL's `~/rt19`, `run_sim.py` refused to overwrite them, and the scripts printed the old
ones. Both were run again with that folder moved away, in a copy of `264501c`.

**What "before any fix" means.** When RB07 to RB11 ran, `run_sim.py` and the kernels were those of `264501c`; `traffic.py`, which they
don't use, was already being fixed.

## Read the report with these notes

- The agent opened no file that the brief forbids, by its read log, and changed nothing outside its folder and temp folders.
- It rates RB12 to RB14 by what an edit of the design could do. Nobody made such an edit: they are gaps in the proof.
- "Compared with an mpmath Gibbs sender show no shortfall": one of the four rows is 3.4e-15 bits low. It shows no shortfall either: that sender uses more than the budget (`feasible=False`).
- RB04 to RB06 hold their own copy of the sentence and the definitions. They stay at exit 1 whatever the pages say.
