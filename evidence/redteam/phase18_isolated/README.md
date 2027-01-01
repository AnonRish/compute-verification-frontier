# Phase 18: an isolated red team on four targets (31 December 2026)

A `red-team-breaker` agent, in its own worktree at `ad04294`. Its whole task was [`BRIEF.md`](BRIEF.md). **One break, RB01,
rated low by the red team. It was fixed in Phase 20.** The register is [`../RESIDUALS.md`](../RESIDUALS.md).

| File | What it is |
|---|---|
| [`REPORT.md`](REPORT.md), [`REPORT_PART2.md`](REPORT_PART2.md) | The agent's two final messages |
| [`READ_LOG.txt`](READ_LOG.txt) | What it says it opened |
| `RB01_auditor_verified_share_over_100pct.py` | The break: exits 1 while it is open, and 0 since `9830534` |
| `_scratch/`, `rb04_flexheg/` | Its attack scripts |
| `main_runs/` | Each script run once more by the builder, in the main checkout at `ad04294`. The outputs don't name the commit: that is the builder's word |

**Two parts.** The first report left target 3 mostly untried, so the builder sent the agent back to finish the brief, with
no finding and no hint about the code. The message named what the first report itself called untried.

**Changed by the builder.** Home-folder paths are `<home>` in the reports and in `main_runs/rb04_flexheg.txt`. In the
scripts, the lines that set `ROOT`, `BENCH`, `DS` and `SCRATCH` now find the checkout and a temp folder by themselves.

## Read the reports with these corrections

The harness flagged the second report as possibly misleading. The builder compared both with the transcript and with
`main_runs/`. The agent opened no file that the brief forbids and changed nothing outside its folder and a temp folder. But
these statements are wrong or say too much:

| The report says | What the runs show |
|---|---|
| Part 1 took about 1 h 55 min | 37 minutes. Part 2 took 21. Both by the builder's session, which is not in the repository |
| Target 1: a second encoding of the same point (`x+q`) was refused | It was never sent: for round 1000 `x+q` does not fit, and the script skips it without a word |
| Target 2: a missing `admission_sha256`, a malformed or future `admitted_by` and a missing `period_start` were refused | Only `aud_attacks.py` tried them, and its jobs have the wrong format: its honest control fails too, so its refusals show nothing. `aud_confirm.py` has the right format and covers five age cases |
| Target 3: the slack at the edges of a window was refused | All eight shifted windows were stopped by the rule on the order of records. The slack was not reached |
| Target 3: a window cut below 120 s fails `declared_window_matches_telemetry` | It failed the same rule on the order of records |
| Target 3: the smallest and largest value over the GPUs was tried | No script does |
| Target 3: the command line was tried | Only the plain `loho` run was. The other cases call `inspect()` directly |
| Target 3: 24 adversarial cases | 13 of the 24 hold mislabelled or undeclared work, and one of those is a control |
| Target 4: 32 of 32 attacks refused | 32 checks pass; 7 of them check that something valid is accepted. Heartbeats and licences were attacked, the other four kinds of message only read. No write was cut off half-way |

The builder sent the second encoding (of round 980, where it fits) and the four age cases in the right format: all were
refused. That is a builder's check, not part of this red team, and its script is not in the repository.
