# BLOCKER — Phase 1 federation (what could not be run here, and why)

Source of every tool fact below: `evidence/ENVIRONMENT.json` (captured 2026-12-03T20:38:13Z by the Phase 0 probe).
Nothing listed here was stubbed, faked or reported as passing. A check that did not run is recorded as NOT RUN.

## 1. Missing tools

Native Windows 11 (10.0.26300, Python 3.12.10):

| Tool | State |
|---|---|
| `sby` (SymbiYosys) | missing |
| `yosys` | missing |
| `nvidia-smi` | missing |
| `nvcc` | missing |
| `modal` | missing |
| `gcc` | missing |
| `g++` | missing |
| `lean` 4.36.0, `lake` 5.0.0, `elan` 4.2.4 | present |
| `cargo` / `rustc` 1.100.0 | present |
| `uv` 0.12.5 | present |
| `wsl` | present |
| `git` 2.55.0.windows.3 | present |
| Python: PyNaCl (`nacl`) | not importable (pytest 8.1.1, torch 2.13.0+cpu, numpy 2.5.2, jsonschema 4.26.0, pydantic 2.13.4, cryptography 43.0.1, pyyaml 6.0.3, pynvml importable) |

WSL2 (both distros stopped at probe time):

| Distro | Found | Missing |
|---|---|---|
| `Ubuntu` (default, Ubuntu 26.04 LTS) | `g++` 15.2.0, `gcc`, `python3` 3.14.4 | `nvidia-smi`, `nvcc`, `sby`, `yosys`, `cargo`, `lean`, `lake`, `pytest`, `modal`, `clang`, `bpftool` |
| `Ubuntu-24.04` (24.04.5 LTS) | `python3` 3.12.3 | `nvidia-smi`, `nvcc`, `sby`, `yosys`, `g++`, `gcc`, `cargo`, `lean`, `lake`, `pytest`, `modal`, `clang`, `bpftool` |

Checked again during Phase 1: WSL `Ubuntu`'s `python3` has no `pip`, no `ensurepip` and no `numpy`, so neither
pilot's nor silicon's Python suites can be run there without installing packages through `apt` (needs `sudo`).

GPU: none visible anywhere. `nvidia-smi` absent on Windows and in both WSL distros; `torch.cuda.is_available()` is
`False` (torch 2.13.0+cpu); `modal` CLI not installed; no H100/H200 access observed.

## 2. Session issues

- **MSYS fork failure** (`MSYS_FORK_FAIL`): Git Bash (`bash.exe`) and `git submodule` (MSYS `sh`) fail with
  `dofork: child -1 - forked process died unexpectedly, exit code 0xC0000142, errno 11`. All Phase 1 work used
  PowerShell 5.1, native `git.exe`, `python.exe`. No `git submodule` command was run.
- **inference-proofs working tree empty**: `external_bench/inference-proofs` @ `25769c4a10ae4e14681c886da0f64ef64e1d4db6`
  has an empty working tree (sparse checkout never materialized). Everything vendored from it into
  `packages/contracts` was read with `git show HEAD:<path>`; see `packages/contracts/checks/PROVENANCE.json`.

## 3. Gates and checks NOT RUN

| Check | Why not run |
|---|---|
| Silicon Gate 1 (`python packages/silicon/tools/verify.py --gate 1`) | needs `yosys` (synthesis/lint) and the EDA extra; `sby`/`yosys` missing on Windows and in WSL |
| Silicon Gate 2 formal (`formal/*.sby`, e.g. `formal/vcad_meter.sby`) | `sby`/`yosys` missing everywhere |
| eBPF `netgw` (`packages/silicon/netgw/*.bpf.c`) build/load | Linux-only; `clang`/`bpftool` missing in WSL, no root eBPF environment |
| FlashProve `g++` 13+ verifier | Phase 2 scope (`packages/zk-research` empty); Linux-only; WSL `Ubuntu` has `g++` 15.2.0 but nothing was built |
| H100/H200 runs (Track 1 closure, cross-GPU bit-exactness) | no GPU, no `nvidia-smi`/`nvcc`, no `modal` |
| Lean `lake build` (`packages/zk-research`) | no `.lean` files yet (Phase 2) |

No RTL, `.sby` or other formal-check content was modified (`packages/silicon` is a byte-exact copy of
`ai-hardware-governance@25eaacc97f63fac384e4609dbd857375e1b44d41`, minus one >10 MiB PDF recorded in
`evidence/runs_t4/EXCLUDED_LARGE_FILES.json`).

## 4. Test results and skips (native Windows, CPU only; logs in `evidence/phase1_logs/`)

| Suite | Result |
|---|---|
| `python -m pytest -q packages/pilot/tests`, run 1 (before the skips below) | `24 failed, 443 passed, 1 skipped in 1802.04s` (`pilot_pytest_run1.log`) |
| same, run 2 (final) | `444 passed, 24 skipped in 885.02s` (`pilot_pytest_run2.log`) |
| `packages/silicon` (`python -m pytest` from that dir) | `64 failed, 416 passed, 183 errors in 222.31s` (`silicon_pytest_run1.log`, `silicon_pytest_run1_junit.xml`) — left FAILING |
| `python -m pytest -q packages/contracts/tests` | `144 passed` (`contracts_pytest.log`) |

Of the 24 pilot failures in run 1, one (`test_runs_on_record.py::test_every_bundle_is_the_file_that_came_back_and_passes_verify`)
was a federation path error (it read `docs/DEVIATIONS.md` next to the moved `results/`); its path was fixed and it
passes. The other 23 failing items (20 test functions) fail on native Windows for OS reasons and are skipped **on
win32 only** by `packages/pilot/tests/conftest.py` (`POSIX_ONLY`); they run unchanged on Linux. They were NOT run
anywhere in Phase 1 (WSL has no pip/numpy/pytest, see section 1):

| Test (packages/pilot/tests/) | Why it cannot run on native Windows |
|---|---|
| `test_hw_rehearsal.py::test_a_signal_mid_probe_unlocks_the_clock_and_restores_the_power_limit` | fake `nvidia-smi` is an extensionless `#!python` script on PATH (Windows CreateProcess: WinError 2); POSIX SIGTERM handler |
| `test_hw_rehearsal.py::test_after_a_sigkill_hw_restore_puts_the_gpu_back` | fake `nvidia-smi` not executable on Windows |
| `test_hw_rehearsal.py::test_without_root_clock_and_power_variants_are_dropped_and_the_rest_is_still_measured` | same |
| `test_hw_rehearsal.py::test_a_clock_lock_that_does_not_take_effect_is_not_counted` | same |
| `test_hw_rehearsal.py::test_tier0_rehearsal_runs_every_hardware_step_and_leaves_the_gpu_as_found` | same |
| `test_hw_rehearsal.py::test_tier0_without_root_runs_through_and_has_nothing_to_restore` | same |
| `test_hw_rehearsal.py::test_tier0_passes_a_signal_to_the_running_step_skips_the_rest_and_still_restores` | same; POSIX SIGTERM handler |
| `test_hw_rehearsal.py::test_a_trial_can_lock_sm_clocks_and_records_and_releases_the_lock` | same |
| `test_launchers.py::test_execute_keeps_every_attempt_and_never_returns_the_private_key` | runs `bash <script>`: `bash` here is `C:\WINDOWS\system32\bash.exe` (WSL), which cannot open a Windows path (exit 127); Git Bash hits the MSYS fork failure |
| `test_launchers.py::test_execute_reports_a_failed_pilot` | same |
| `test_launchers.py::test_slurm_script_is_valid_bash_and_asks_for_a_whole_h100` | same |
| `test_launchers.py::test_slurm_dry_run_prints_the_job` | same |
| `test_launchers.py::test_slurm_job_refuses_a_time_limit_shorter_than_the_profile` | same |
| `test_launchers.py::test_slurm_job_needs_a_checkout_and_a_setup` | same |
| `test_run_anywhere.py::test_it_parses_and_its_help_names_every_mode` | same (`bash`) |
| `test_run_anywhere.py::test_bad_arguments_are_refused_before_anything_is_installed` (4 parametrized cases) | same (`bash`) |
| `test_treaty_torch.py::test_the_provider_stops_the_job_within_its_budget_and_checks_its_start` | `closure.treaty.mockrun` CPU meter uses POSIX-only `resource`, `os.sysconf('SC_CLK_TCK')`, `/proc` |
| `test_treaty_torch.py::test_a_floor_that_is_not_a_floor_lets_the_job_run_past_its_budget` | same |
| `test_treaty_torch.py::test_weights_that_do_not_start_from_the_seed_are_flagged` | same |
| `test_treaty_torch.py::test_charging_from_spawn_counts_start_up_against_the_budget` | same |

Other skip: `test_probe.py:324` is skipped by its own upstream condition ("pynvml is installed here"; it tests the
no-pynvml path). **No pilot test is skipped for lack of a GPU, NVML device, PowerSensor3 or PCAP device**: the
hardware-path tests run against the fake NVML / fake `nvidia-smi` rig on CPU torch, and the new
`test_vcad_receipt.py` touches no device.

Silicon failures (all 247 non-passing items are tool-availability failures, kept as FAIL):
- 225 (`183` setup errors + `42` failures): `hwgov.sim.toolchain.ToolchainError: cannot find yosys (or yowasp-yosys);
  install the 'eda' extra` — native `yosys` missing and the `eda` extra (`yowasp-yosys`, `pyslang`, `z3-solver`, ...)
  not installed.
- 22 failures (`tests/ext_e_compose/test_contracts.py::test_smt_check_gives_the_expected_verdict[*]`):
  `FileNotFoundError: [WinError 2]` launching the `z3` executable (`hwgov.contracts.smt.run_check`). `z3` was not
  in the Phase 0 probe; its absence is observed from this run.
- Side effect observed: the silicon run rewrote 12 tracked `cad/kicad/**` files with CRLF line endings on Windows
  (`tests/m2_flexheg/test_cad.py::test_kicad_erc_clean_and_netlist_matches_design` -> `hwgov.cad.kicad.erc`
  writes each project into `cad/kicad/<design>/` with platform newlines). They were restored byte-exact from the source
  clone before commit; `packages/silicon` is blob-identical to the source index.

Oracle: `"" | python .claude/hooks/verify_oracle.py` from the workspace root exited `0` with empty stderr after
1128.8 s (`phase1_logs/oracle_run.log`). It passes its silicon branch only because this file exists (no `sby`/`yosys`):
Gate 1 was NOT run. Timing note: that is far longer than the 300 s timeout of the Stop hook in `.claude/settings.json`
that runs the same oracle, so the hook will time out on this host.
