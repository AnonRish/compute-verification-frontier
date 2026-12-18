# Phase 7 release checks (2026-12-18)

These checks re-run what is already committed, from fresh clones, on this machine's CPU. No GPU was used, and no
result here is a new measurement of the system. Logs are redacted with `packages/contracts/cvf_contracts/redact.py`:
`<HOME>`, `<HOST>` and `<REPO_ROOT>` stand for local values. Everything that failed is kept.

| Folder | What ran | Where |
|---|---|---|
| [`windows_clone_f9f5f7f/`](windows_clone_f9f5f7f/) | A clean clone at `f9f5f7f`: FREEZE, the five test suites of `cpu-checks.yml`, `run_all.py`, the core Lean build and axiom audit, the gate | Windows 11, Git Bash, Python 3.12.10, Lean 4.36.0, Rust 1.100.0 |
| [`windows_gate_hook/`](windows_gate_hook/) | A failing run of the gate (`verify_oracle.py`) by the Stop hook, and three re-runs | Windows 11 |
| [`wsl_make_78a172a/`](wsl_make_78a172a/), [`wsl_make_5267a8f/`](wsl_make_5267a8f/) | The Makefile's targets, one at a time, from a fresh clone | WSL2 Ubuntu 26.04, Python 3.14.4, GNU Make 4.4.1 |
| [`wsl_env/`](wsl_env/) | The WSL venv's jsonschema upgrade, and actionlint 1.7.12 with shellcheck 0.11.0 over the five workflows | WSL2 Ubuntu 26.04 |
| [`tools/`](tools/) | The scripts that ran these checks | - |

The script copies in `tools/` take the repository and the output folder as arguments. The copies that ran had
those paths written in.

## 1. Clean clone on Windows at `f9f5f7f`

`git clone -c core.autocrlf=false` of the local repository, then `git checkout f9f5f7f`. The tree was clean before
and after (`status_after.txt` is empty). `[MEASURED_CPU:Intel64 Family 6 Model 186:f9f5f7f]`

| Step | Result | Wall |
|---|---|---|
| FREEZE (`FREEZE_v4.json`) | 11/11 frozen files match | 1 s |
| `packages/contracts/tests` | 210 passed | 6 s |
| `packages/pilot/tests` | 595 passed, 24 skipped | 19 min |
| `benchmarks/verifier_challenge/tests` | 109 passed, 1 xfailed (the known break kept as a strict xfail) | 81 s |
| `benchmarks/inference_proofs/systems/cvf-gpt2/tests` | 20 passed, 1 skipped | 17 s |
| `benchmarks/verification_arena/tests` (pinned cheater) | **1 failed**, 84 passed, 16 skipped (no host C++ compiler on PATH), 2 deselected (GPU) | 83 s |
| `run_all.py` | 9 regressions: 0 FAIL, 9 PASS, 0 SKIP (R01 built `cvf-lookup` with `lake`, R02 the crate with `cargo`) | 179 s |
| `lake build` (core) | Build completed successfully (67 jobs) | 5 s, after R01's build |
| Axiom audit (core and `MainBf16`) | 249 declarations listed, 249 answered; 0 use an axiom outside `propext`, `Classical.choice`, `Quot.sound`; 0 use `sorryAx` `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | 4 s |
| `verify_oracle.py` | exit 0 | 21 s |

**The arena failure.** `test_an_honest_answer_has_exactly_the_bytes_of_the_capacity_formula` saw an honest
answer at k = 8 with 16 challenges rejected (`arena.log`). The verifier's reason was not captured. What was checked:
- **The same suite, three more times,** in the same clone with a logging plugin (`tools/arena_diag_plugin.py`):
  85 passed each time (`arena_rerun1.log` to `arena_rerun3.log`). The plugin does not change behaviour; it would
  have printed the verifier's reasons if this test had been rejected again.
- **5,000 honest sessions at the test's settings** (`tools/arena_sessions.py`, `arena_sessions_5000.log`):
  0 rejected. The slowest answer took 1.9 ms against the deadline of 50.1 ms.

Each session draws a fresh graph seed and nonce. So a rejection that depended on the seed would be rare at the
1-in-5,000 level, but it is not excluded. The one rejection that depends on time is the deadline. The most likely
cause is a pause of more than 50 ms on this Windows host during the first run, but that is not shown. The test is
unchanged, and this run stays a FAIL. CI runs this suite on every push (`cpu-checks.yml`).

**Not run in the clone:** the `real/` Lean package (Mathlib), and the pebbling crate's own `cargo fmt`, `clippy` and
`test` (R02 builds the crate, and the gate runs `cargo test`). CI's `lean-proofs.yml` runs both on every push.

## 2. The gate's failure under load

The Stop hook ran `verify_oracle.py` while the WSL2 VM was running the Makefile check (pytest and cargo). This broke
the rule that WSL, cargo and pytest run one at a time; the run was not meant to overlap. In that run the pebbling
crate's `memory_probe_reports` failed: `assertion failed: peak >= now && now > 0` (`stop_hook_failure.txt`). That
test reads the process's peak and current working set from Windows' `K32GetProcessMemoryInfo`. With nothing else
running, `cargo test` passed three times in a row (`cargo_test_reruns.log`), and the gate passed again before the
next commit. That the counters disagree only under memory pressure is a hypothesis; it was not measured. The test is
unchanged.

## 3. The Makefile in WSL2

`tools/wsl_make.sh` clones the repository, checks out the commit and runs one target at a time.
`[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:5267a8f]`
- **Tools present:** `make`, `cargo`, `clang`, CPU torch, and oss-cad-suite's `yosys` and `sby`.
- **Tools absent:** `lake`, `bpftool`, `openscad` and `kicad-cli`.

| Target | `78a172a` | `5267a8f` |
|---|---|---|
| `help`, `make -n verify`, `freeze` | exit 0 (11/11) | exit 0 (11/11) |
| `cpu` | **exit 2**: the contracts suite failed 2 of 210, so make stopped before the other suites | exit 0: contracts 210; pilot 619 passed; Verifier Challenge 109 passed, 1 xfailed; Inference Proofs 20 passed, 1 skipped; arena 98 passed, 3 skipped, 2 deselected |
| `rust` | exit 0 | exit 0 |
| `ebpf` | exit 0: compiled with `clang -Werror`, not loaded (`bpftool` and root are needed) | exit 0 |
| `lean-core` | **exit 2**: `lake: command not found` | **exit 2**, the same |
| `regressions` | **exit 2**: 8 PASS, 1 SKIP (R01, no `lake`). The target requires 0 SKIP | **exit 2**, the same |
| `oracle` | **exit 2**: the same 2 contracts failures | exit 0 |
| `figures` | exit 0; the tree stays clean, so the SVGs are byte-identical on Linux | exit 0, the same |
| `h200-preflight` | exit 0: the kit's dry run reports that a real run would refuse with exit 3 (no NVIDIA GPU) | exit 0, the same |

**The two contracts failures at `78a172a`:**
- **`test_issue_times_are_compared_as_times_and_impossible_ones_are_refused`.** This was a bug in the Phase 6 SAIN
  code. Python 3.14's `datetime.fromisoformat` reads `2027-01-01T24:00:00` as the next day's midnight, while
  Python 3.12 refuses it, so on 3.14 `check_receipt` accepted an hour that RFC 3339 does not allow. Fixed in
  `5267a8f`: `sain.issued()` now refuses hour 24 explicitly. The test did not change.
- **`test_invalid_examples_fail[controls-part/empty-subset.json]`.** The venv had jsonschema 4.19.2, whose message
  for an empty list is "is too short". The test expects "should be non-empty", which is the wording from 4.21.0 on
  (4.20.0 still says "is too short"; each version was installed and checked). The venv was upgraded to 4.26.0
  (`wsl_env/venv_jsonschema_upgrade.log`), and the README and Dockerfile now ask for `jsonschema>=4.21`. The test
  did not change.

**Not run here:**
- `make silicon`: Phase 6 ran both gates in WSL2 and on Windows, and CI runs them whole on every push;
- `make lean-real` and `make lean-core`: no `lake` in this WSL;
- `make ebpf-load`: needs root;
- `make h200-run` and `make h200-arena`: need an H100/H200;
- `make docker-build` and `make docker-verify`: the anti-OOM rule keeps Docker builds off this machine.
  `.github/workflows/docker-image.yml` builds the image on GitHub.

## 4. CI

A commit cannot hold the results of CI on itself, so the runs on the Phase 7 commits are not recorded here. GitHub's
Actions page lists them for each commit. The last `main` before this phase is the Phase 6 merge, `70943fa`. All four
of its workflows passed:
- CPU checks, run 50203369630;
- Lean proofs, run 50203369672;
- Silicon formal, run 50203369620;
- Repository hygiene, run 50203369616.
