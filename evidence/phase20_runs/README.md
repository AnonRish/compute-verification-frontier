# The small runs of Phase 20 (31 December 2026)

No GPU ran. Each log's first line names the commit, unless the table says otherwise. Some clocks are in UTC, where the new year had begun.

| Files | What they show |
|---|---|
| `proof.log` (`9830534`), `proof.run2_063e966.log` | The chip's three proofs pass `[SBY_PROVED]`, and Phase 19's RB12 to RB14 no longer get a changed design past them |
| `top_changes.py`, `top_changes.log`, `top_changes.9d5063f.log` | The four changes of Phase 20's RB07 against the block's own proof and the whole chip's, today and before the fix. Before, the block's passed with all four and the whole chip's with three. Today the block's passes with none, and the whole chip's with `busy`, which changes nothing in the chip. Run 1 (`..._FAILED.log`) stopped at an import, before any proof |
| `rb01.log`, `rb01.run2_75e7c13.log` | The script on the whitelist check (Phase 18). The first log has no commit in it; the second has |
| `large_faults.py`, `setting_faults.py` | Planted faults in the GPU code, in an emulator `[SIMULATED_ONLY]`. Their output ends [the logs of the emulator's runs 2 and 3](../benchmarks/verification_arena/logs/) |
| `gateway_wsl.log` | The gateway's tests with the numpy that Ubuntu ships |
| `canary_files.json` | The size and SHA-256 of Canary's two files, and how our map compares with them |
| `windows_builds.py` and its four logs | Two Windows builds of the same source, see below |
| `lookup_trace.sh`, `lookup_trace/` | `cvf-lookup` built twice in WSL from `git archive` of `6736122`, and each program traced while it verifies: both builds are the same file, `96e63bef...`, each trace names it, and no weight file and no GPU is opened `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:6736122]` |
| `ci_cpu_063e966_FAILED.log`, `ci_cpu_6736122.log` | GitHub's CPU checks. On `063e966` two tests of the assumption map failed: the code they cite by line had moved. `53d7609` corrects the line numbers, not the tests. The second log is a pass |
| `SECOND_READER.md` | An agent's reading of eleven functions and of the rows of the table of gaps that no audit had checked, unedited |

## Windows builds

The linker writes the time into every file, and the Rust program also holds the path of its folder. Two settings keep both out:
`SOURCE_DATE_EPOCH=0` for the Lean programs, and `-Clink-arg=/Brepro` with `--remap-path-prefix` for the Rust one. With them, two folders with
different names give the same `cvf-lookup.exe`, `cvf-bf16.exe` and `pebble_bench.exe`; without them each differs.

- Run 1 failed: a flag was split at the spaces in a folder's name. Run 2's comparison held, but one control did not rebuild the program. Runs 3 and 4 pass.
  Run 4's log names the script by its SHA-256; in runs 1 to 3 the script was not yet the one in the commit that they name.
- It is one machine with one version of each compiler. An ordinary `lake build` or `cargo build` still writes the time.

## What no audit has read

The auditor may read only `evidence/` and the packages' front pages. The builder compared the numbers on the ten other pages that Phases 18 to 20
changed with the files they come from, and found one out of date: the arena has 144 tests, not 139. That is a check by the one who wrote the pages.
