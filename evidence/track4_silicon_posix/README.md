# Phase 4, Step 4.2: packages/silicon formal + eBPF + pilot POSIX tests in WSL2

| Field | Value |
|---|---|
| Code under test | `main` at `68e1c8d`, as a `git archive` tar (SHA-256 `41f4c2c8...4a78`, `wsl_out/snapshot.sha256`), unpacked in WSL at `/var/tmp/cvf-p4/src` (native ext4, LF line endings). Nothing ran on `/mnt/c` |
| Host | WSL2 Ubuntu 26.04 LTS, kernel 6.18.33.2-microsoft-standard-WSL2, 16 vCPU, Intel64 Family 6 Model 186. No GPU |
| Tools | oss-cad-suite Yosys 0.71+205, SBY v0.71-7, Z3 4.15.5 (pinned to the binaries via `HWGOV_YOSYS/SBY/SMTBMC/WITNESS`); clang 21.1.8; Rust 1.100.0 (installed here, same version as the Windows host); Python 3.14.4 venv `~/cvf-wsl-venv` with the package's pins `pyslang==12.1.0`, `z3-solver==5.3.2.0`, plus mypy 2.4.1, ruff 0.17.6, networkx 3.7, torch 2.13.0+cpu; Lean v4.33.1 (the pin in `packages/silicon/formal/contracts/lean-toolchain`) through elan at `/var/tmp/cvf-elan` |
| Driver | `scripts/wsl_run.sh` (every section writes a log with command, commit, tools, UTC, wall time, exit code; logs are never overwritten after S42-F1). Setup: `scripts/wsl_setup.sh`, `wsl_setup_torch.sh`, `wsl_setup_lean.sh` (logs in `setup_logs/`) |
| Source changes | **None.** No file under `packages/` was edited. The only fixes were tooling: install the pinned toolchains, `cargo fetch` before the gate's own `--offline` builds, and set the module's own `HWGOV_LAKE` override |

## Results

| Check | Result | Tag | Log |
|---|---|---|---|
| SymbiYosys, all 36 tasks of gate 2 (18 `prove`, 17 `cover`, 1 `prove_rate`; 18 RTL jobs from `awic_*` to `gov_compose`) | **36/36 PASS** in both gate-2 runs | `[SBY_PROVED]` (code `68e1c8d`, SBY v0.71-7, Yosys 0.71+205) | `wsl_out/gate2.run2.log`; per task `wsl_out/gate2_reports.run2/logs/gate2_sby_*.log` |
| Gate-level RTL vs netlist equivalence + 4 planted netlist edits | PASS: all pairs proven (e.g. cycle_auth_gate 11097/11097), 4/4 edits rejected | tool-verified by Yosys `equiv_induct` (not an SBY run; no `[SBY_PROVED]` tag claimed for it) | `wsl_out/gate2_reports.run2/gate_level.md` |
| Lean contracts (`formal/contracts`) | PASS: 20 root theorems, standard axioms only (run 2) | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` per `#print axioms` in the log (Lean 4.33.1) | `wsl_out/gate2_reports.run2/logs/gate2_lean_contracts.log` |
| SMT contracts (z3) | 21/21 as expected | tool-verified (z3 4.15.5 / z3-solver 5.3.2.0) | `gate2_reports.run2/logs/gate2_smt_contracts.log` |
| Adversarial matrix (34 checklist items: tests + proofs) | run 1 33/34 (item 21 lacked `lean_contracts:build`); **run 2 34/34** | as its parts | `gate2_reports.run2/logs/gate2_adversarial_1_34.log` |
| silicon pytest (663 items) | **657 passed, 6 FAILED**, 0 errors, 0 skipped (both runs). All 6 are `tests/m2_flexheg/test_cad.py`: openscad x3, kicad-cli x3 not on PATH | `[MEASURED_CPU:Intel64 Family 6 Model 186:68e1c8d]` | `gate2_reports.run2/pytest-junit.xml` |
| cargo tests: firmware / gatesim / zk_vcad | 34 / 5 / 21 passed, 0 failed | `[MEASURED_CPU:...:68e1c8d]` | `wsl_out/cargo_test_flexheg.log`, gate-2 logs |
| native `tb_core` self-test (gcc) | 29/29 | `[MEASURED_CPU:...:68e1c8d]` | gate-2 logs |
| power calibration (Extension F) | PASS; held-out median 0.37 % (max 1.76 %) | `[SIMULATED_ONLY]` (calibrated gate-level energy model; no silicon) | `gate2_reports.run2/power_calibration.md` |
| zk_vcad bench | quota 24,864 B, prove 58 ms, verify 37 ms; lag 126,720 B, prove 241 ms, verify 137 ms | `[MEASURED_CPU:...:68e1c8d]`; the package itself labels it `[PROTOTYPE_CRYPTO_REQUIRES_AUDIT]` | `gate2_reports.run2/zk_vcad_bench.md` |
| Gate 1 (19 checks) | **17 PASS, 2 ERROR** (`openscad`, `kicad_erc`: tools absent). Passing: slang 39 tops 0/0; yosys generic 34 and xilinx 7 tops clean; ruff; mypy 188 files; all cargo build/clippy/fmt; `msvc_c` | `[MEASURED_CPU:...:68e1c8d]` | `wsl_out/gate1.log`, `gate1_reports/` |
| eBPF `netgw/pod_limiter.bpf.c` | compiles with `clang -O2 -g -target bpf -Wall -Werror`, exit 0; `elf64-bpf`, section `tc` 0x5d0 bytes; object SHA-256 `80c37b5f...beec` | `[MEASURED_CPU:...:68e1c8d]` (compile only) | `wsl_out/ebpf_clang.log`, `ebpf_object.txt` |
| pilot POSIX-only tests (the 20 `POSIX_ONLY` node ids of `packages/pilot/tests/conftest.py`) | **23 passed** (20 ids, 23 items with parametrization), 0 failed, 0 skipped, 528.8 s | `[MEASURED_CPU:Intel64 Family 6 Model 186:68e1c8d]` | `wsl_out/pilot_posix.log`, `pilot_posix_junit.xml` |

## How to read these results

- **`[SBY_PROVED]` covers the RTL properties as written in `formal/*.sby` and their assertions, under their assumptions,
  at the depths/inductions those files set.** It is not a statement about fabricated silicon, analog behaviour, side
  channels, the physical tamper mesh, or the enclosure. Those stay `[REQUIRES_FOUNDRY_AND_PHYSICAL_LAB]`.
- **`msvc_c` is not MSVC here.** On Linux `hwgov.sim.toolchain.compile_c` uses `gcc -std=c11 -O2 -Wall -Wextra -Werror`.
  The MSVC `/W4 /WX` build was not run (no MSVC in WSL).
- **Gate 1 and gate 2 both exit 1.** That is the correct verdict: the CAD checks did not run, and they are
  recorded as ERROR/FAIL, not as skips. The CAD drafts (OpenSCAD enclosures, KiCad schematics) are also
  `[REQUIRES_FOUNDRY_AND_PHYSICAL_LAB]` for any physical claim. Rendering and ERC need
  `sudo apt install openscad kicad` (a password the agent does not have).
- **The eBPF kernel load and verifier were not run** (no `bpftool`, no root). Only compilation is shown.
- **Torch-gated pilot tests** ran with `torch 2.13.0+cpu` (`cuda_available False`). They use fake NVML/clock rigs. They are not
  GPU evidence.

## Effect on the Phase 3 audit (append-only; existing files unchanged)

| Audit item | Before | After this step |
|---|---|---|
| F05 silicon pytest 416/663 (225 yosys, 22 z3 tool failures on Windows) | FAIL kept | Linux: 657/663; the 6 remaining are CAD tools absent |
| F08 / K10 upstream gate reports `UPSTREAM_REPORTED_NOT_REPRODUCED` | DOWNGRADED | Gate 2 formal, equivalence, Lean contracts, SMT, cargo and adversarial 34/34 **reproduced in this workspace** at `68e1c8d`; CAD and MSVC parts still not reproduced |
| F36 T5 firmware `cargo test` UNBACKED | no log | 34 passed, logged (`cargo_test_flexheg.log`) |
| RESIDUALS "packages/silicon RTL" `OPEN_NO_TOOLS` | no `[SBY_PROVED]` possible | 36/36 SBY tasks `[SBY_PROVED]` |
| RESIDUALS "packages/silicon eBPF" `OPEN_NO_TOOLS` | `[UNEXECUTED_OFFLINE]` | compiles under clang `-Werror`; load/verify still NOT_RUN |
| A5 / K15 pilot POSIX-only items NOT RUN on Linux | NOT_RUN | 23/23 PASS on Linux |
| A2 oracle coverage of silicon | none | unchanged: the oracle still does not run silicon (out of scope for this step) |

## Failed runs

See `failed_runs.jsonl`: S42-F1 (pilot run without torch, exit 4, log overwritten, recorded by hand), S42-F2 (gate 2
run 1 without `lake`), S42-F3 (gate 1 CAD tools absent), S42-F4 (gate 2 run 2 CAD tests). Full run index: `runs.jsonl`.
