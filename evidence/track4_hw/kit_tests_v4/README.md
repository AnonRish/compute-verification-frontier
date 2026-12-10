# Kit checks under PREREGISTRATION_v4 / FREEZE_v4.json (F89 fix)

These are CPU-side checks of the kit in WSL2 Ubuntu 26.04, which has no NVIDIA GPU. They ran at `main` @ `bcbf8ed`, where `FREEZE_v4.json` was committed; the files were frozen at `e14247c`. The untracked `kit_tests_v4/` folder (this script and its logs) was present. The script is `wsl_kit_v4.sh` (v3's, renamed), run with one mode per call, one after another. All results are `[MEASURED_CPU:Intel64 Family 6 Model 186:bcbf8ed]`. Nothing ran on a GPU.

| mode | exit | what it shows | log |
|---|---|---|---|
| syntax | 0 | `bash -n` finds no syntax error in `run_sidechannel_cloud.sh` | `logs/syntax.log` |
| dryrun | 0 | Preflight reports "freeze: matches FREEZE_v4.json". A real run would refuse (no GPU) | `logs/dryrun.log` |
| real | 3 | The real run refuses: no NVIDIA GPU. The `freeze` section of `preflight.json` is `matches: true`, `frozen_at_commit` e14247c, no mismatches | `logs/real.log` |
| busyidle | 0 | `kit.py busy-idle` (it runs `closure verify` first) accepts a fresh CPU-simulated smoke trial. Plumbing only, `[SIMULATED_ONLY]` | `logs/busyidle.log` |
| unfrozen | 0 (grep) | In a `git archive` copy with one line appended to `link.py`, a dry-run preflight lists "REFUSE (exit 6)", naming `link.py` with its frozen and current SHA-256 | `logs/unfrozen.log` |
| unfrozen_exit | 3 | The same tampered copy, real preflight: it refuses and lists the exit-6 freeze reason, but the process exits 3 | `logs/unfrozen_exit.log` |

As under v3: the preflight exits with its first refusal reason, which on a host with no GPU is always exit 3, so exit 6 as a process exit stays unobserved (AUDIT_REPORT K38). The dry run's "git state unknown" (60 s `git status` timeout over `/mnt/c`), the pynvml exit-7 line and the real run's clean-tree refusal naming `kit_tests_v4/` are the same host artefacts as under v3.
