# Phase 20: an isolated red team on five targets (31 December 2026)

A `red-team-breaker` agent, in its own worktree at `9d5063f`. Its whole task was [`BRIEF.md`](BRIEF.md). **Ten breaks, RB01 to RB10, in
four of the five targets.** All ten are fixed or corrected. The register is [`../RESIDUALS.md`](../RESIDUALS.md), where the numbers of
Phases 18 and 19 are other breaks.

| Target | Breaks | Status |
|---|---|---|
| 1. `cvf_inspector_agent.py` | RB01 to RB06 | Fixed |
| 2. The proof of `awic_weight_auth.sv` | RB07 (four changes) | The design was right. The proof did not notice the changes, and now does |
| 3. `token_choice_ceiling_bits` and `sim/run_sim.py` | none, RB10 | Fixed, with two faults of the same kind that the agent had only read about |
| 4. The sentences about `Compose.lean` | RB08 | The theorems stood; two sentences said more. Corrected |
| 5. `auditor_triage.py whitelist` | RB09 | Fixed |

| File | What it is |
|---|---|
| [`REPORT.md`](REPORT.md) | The agent's final message |
| [`READ_LOG.txt`](READ_LOG.txt), [`RUN_LOG.txt`](RUN_LOG.txt) | What it says it opened, and the output of its own runs |
| `RB01_*.py` to `RB10_*.py` | One script for each break: exit 1 while it is open. RB02, RB03, RB07 and RB10 need WSL |
| `rt_common.py`, `RB08_worth_one.lean` | Its helpers |
| `main_runs/` | Each script run by the builder on the unfixed code of `9d5063f`: all ten exit 1 |
| `main_runs/after_fix/` | The same scripts at `063e966`, with the fixes: nine exit 0. RB08 exits 1, because it holds its own copy of the two old sentences |

**Changed by the builder.** Home-folder paths are `<home>` in the report, the run log and `main_runs/`, as the repository's leak scan asks.
Nothing else is changed.

## Read the report with these notes

- **Tags.** It says that the scripts for targets 1 and 5 use the recordings unaltered. RB09's ledgers are invented, and RB01, RB02, RB03 and the second
  half of RB04 change or recombine recorded rows. The scripts say so themselves: `[SIMULATED_ONLY]`.
- **RB02.** The folder added after the signature holds the invented inference rows, not the training. The training lies in a signed folder that
  no record declares; the added folder's job covers its time.
- **RB04.** The gap of 11.9 s is hidden by two allowances of 3 s on each side (12 s), not by `EDGE_S + SLACK_S`.
- **RB05.** The report calls host A's capture signed. The script signs no capture.
- **RB06** passes no work at verdict 1, as the last section says of all six. The inspector stopped with exit code 1, and an older verdict stayed in
  the folder.
- **RB07.** The change `digest` passes the block's own proof and not the whole chip's: `awic_top.sby` uses the chip's digest, and there the proof
  fails. `order`, `reset` and `busy` passed both. In the chip no load can start while the core computes, whatever this block does (`awic_top.sv`, `load_cmd`).
- **RB10.** The empty commit in its output comes from its worktree, which git in WSL can't read. In the main folder the result named the commit
  and said "clean", which is worse. Whoever runs the tool sets its environment, so this is a way to fool oneself, not an attack by a prover.
- **RB10 after the fix.** Its second half passes only because its way in is closed: its changed kernels no longer get compiled. That the new cases
  notice such kernels is shown by [`setting_faults.py`](../../phase20_runs/setting_faults.py), whose output ends
  [the log of the full run](../../benchmarks/verification_arena/logs/sim.run3_063e966.log).
- **RB02.** Its first control ends in an unfinished inspection (`FileNotFoundError`), before and after the fix: the record names a folder that isn't there.
- **Its word only.** The matrix of 24 combinations (RB01), the 88 random cases for `token_choice_ceiling_bits` and the refused attacks have neither a
  script nor an output here.
- It read five lines of two test files, which the brief forbids, by a search that was too wide, and two memory notes on how to run the tools. It
  says so, and that it did not use them.
