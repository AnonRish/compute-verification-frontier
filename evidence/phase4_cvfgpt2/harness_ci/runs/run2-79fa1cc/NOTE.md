# Run 2 (harness kit at 79fa1cc)

`wsl_harness.log` is the harness's own log: 0 failing steps. The harness's copy of the run's small files failed
silently: its `find -size -1M` matches only empty files, because GNU find rounds sizes up to whole MiB. `run/` was
copied out of the WSL work folder by hand afterwards, before run 3 deleted that folder. It uses the same `find`
with `-size -1024k`, and the copy is unchanged apart from `cvf_contracts.redact`. The harness from run 3 on has the fix.

In `run/controls.json`, C1, C2, C4, C5, C6 (5 trials) and C8 are `rejected`, as expected.
- C3 and P1 are `not_applicable`: no perturbed commitment was prepared. Run 3 prepares one.
- C7 is `not_applicable`: batch size 1.
- P2 is `not_applicable`: the workload declares one precision.
