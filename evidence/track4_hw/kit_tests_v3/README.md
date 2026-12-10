# Kit checks under PREREGISTRATION_v3 / FREEZE_v3.json (A7 follow-up after the F70/F76 fix)

These are CPU-side checks of the kit in WSL2 Ubuntu 26.04, which has no NVIDIA GPU. They ran at `main` @ `c1208c9`, where `FREEZE_v3.json` was committed; the files were frozen at `0d610fe`. The untracked `kit_tests_v3/` folder (this script and its logs) was present. The script is `wsl_kit_v3.sh`, run with one mode per call, one after another. All results are `[MEASURED_CPU:Intel64 Family 6 Model 186:c1208c9]`. Nothing ran on a GPU.

| mode | exit | what it shows | log |
|---|---|---|---|
| syntax | 0 | `bash -n` finds no syntax error in `run_sidechannel_cloud.sh` | `logs/syntax.log` |
| dryrun | 0 | Preflight reports "freeze: matches FREEZE_v3.json". The plan runs `closure verify` on the attack trial. A real run would refuse (no GPU) | `logs/dryrun.log` |
| real | 3 | The real run refuses: no NVIDIA GPU. The `freeze` section of `preflight.json` is `matches: true`, `frozen_at_commit` 0d610fe, no mismatches | `logs/real.log` |
| busyidle | 0 | `kit.py busy-idle`, which now runs `closure verify` first, accepts a fresh CPU-simulated smoke trial and writes the idle-window summary. The numbers are plumbing only, `[SIMULATED_ONLY]` | `logs/busyidle.log` |
| unfrozen | 0 (grep) | In a `git archive` copy with one line appended to `link.py`, a dry-run preflight lists "REFUSE (exit 6)", naming `link.py` with its frozen and current SHA-256 | `logs/unfrozen.log` |
| unfrozen_exit | 3 | New in v3 (AUDIT_REPORT K38). The same tampered copy, real (not dry-run) preflight, recording the process's own exit code. It refuses and lists the exit-6 freeze reason, but the process exits 3 | `logs/unfrozen_exit.log` |

**Reading `unfrozen_exit` honestly**
- The preflight exits with its FIRST refusal reason. On a host with no GPU that is always "no NVIDIA GPU" (exit 3), so exit 6 cannot be seen as a process exit here.
- What is shown is that a tampered frozen file IS refused, with the freeze reason listed and both hashes named. That exit 6 is the process exit on a GPU host remains untested (K38 stands).

**Notes, as under v2**
- **git timed out in the dry run.** Preflight's `git status` over `/mnt/c` hit its 60 s limit, so the dry run also lists a "git state unknown" refusal. On a native Linux checkout this does not apply.
- **pynvml is absent** from this venv, which gives the exit-7 line.
- **The real run's clean-tree refusal** names the untracked `kit_tests_v3/` folder itself.
- The gate added to `kit.py busy-idle` (refusing a trial that fails `closure verify`) is shown by the fix's own log, `evidence/redteam/phase4/f76_fix/kit_busy_idle_gate.log`.
