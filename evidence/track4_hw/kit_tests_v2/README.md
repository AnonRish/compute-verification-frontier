# Kit checks under PREREGISTRATION_v2 (Step 5 closure, A7)

These are CPU-side checks of the kit in WSL2 Ubuntu 26.04, which has no NVIDIA GPU, at `main` @ `aa20e5b` with the untracked logs folder present. The script is `wsl_kit_v2.sh`, run with one mode per call. All results are `[MEASURED_CPU:Intel64 Family 6 Model 186:aa20e5b]`. Nothing ran on a GPU.

| mode | exit | what it shows | log |
|---|---|---|---|
| syntax | 0 | `bash -n` finds no syntax error | `logs/syntax.log` |
| dryrun | 0 | The plan includes step 1b `busy-idle`. Preflight reports "freeze: matches FREEZE_v2.json". A real run would refuse (no GPU) | `logs/dryrun.log` |
| real | 3 | The real run refuses: no NVIDIA GPU. The `freeze` section of `preflight.json` is `matches: true` at `frozen_at_commit` 82ce559 | `logs/real.log` |
| busyidle | 0 | `kit.py busy-idle` on a CPU-simulated smoke trial writes the `ref`/`aud` idle-window summary and quotes the CC lines. The numbers are plumbing only, `[SIMULATED_ONLY]` | `logs/busyidle.log` |
| unfrozen | 0 (grep) | In a `git archive` copy with one line appended to `link.py`, preflight refuses with exit 6, naming `link.py` with its frozen and current SHA-256 | `logs/unfrozen.log` |

**Two notes**
- **git timed out in the dry run.** Preflight's `git status` over `/mnt/c` hit its 60 s limit (WSL filesystem latency), so the dry run also lists a "git state unknown" refusal. On a native Linux checkout this does not apply.
- **pynvml is absent** from this venv. That gives the exit-7 line, which a real GPU host avoids with `pip install -e 'packages/pilot[hw,test]'`.