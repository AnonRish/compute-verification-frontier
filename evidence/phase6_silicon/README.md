# Phase 6: silicon checks and the ct-bench PUF timing failure

## 1. The ct-bench PUF timing failure (`silicon-formal.yml`, gate 2)

**Symptom.** `test_puf_reconstruction_timing_is_noise_bounded_and_the_branchy_control_is_not`
(`packages/silicon/tests/ext_i_sidechannel/test_constant_time.py`) asserts |t| < 10 for `puf_reconstruct` and
|t| > 10 for the branchy positive control, at seeds 31 and 37. On GitHub's runners it failed twice:
- t = +13.294 on `phase4-formal` at `92596b5`;
- t = +16.333 on `main` at `0b9c042`.

The same commits passed on other runs, so whether it fails depends on the runner, not on the code.

**Why a large |t| is not noise.** dudect's classes are interleaved at random, so host noise falls on both classes
alike, and under the null hypothesis t is about N(0, 1) whatever the noise level. |t| = 13 to 16 is a systematic
difference between the classes. Up to `1133acf` the classes differed in two ways:
- **content:** class 0 reconstructs one fixed seed, class 1 random seeds. This is the secret, which the test is
  meant to measure.
- **source:** before each timed batch, class 0's helper data was copied (untimed) from one buffer, class 1's from
  64 rotating buffers. This is not secret, but it is a second difference that the test was not meant to measure.

**Diagnosis.** `1133acf` added a `diag` mode to `ct-bench` (`packages/silicon/firmware/flexheg/src/bin/ct_bench.rs`)
with three controls, and a CI job that records them on 4 runners (`ct-bench-diagnostics` in
`.github/workflows/silicon-formal.yml`; `packages/silicon/tools/ct_bench_diag.py`):

| Control | Class 0 copies from | Class 1 copies from | The classes differ in |
|---|---|---|---|
| `puf_reconstruct` (harness up to `1133acf`) | the fixed seed's one buffer | 64 random seeds | content and source |
| `puf_aa_control` | the fixed seed's one buffer | the same buffer | nothing |
| `puf_null_control` | the fixed seed's one buffer | 64 copies of the fixed seed | source only |
| `puf_symmetric_source` | 64 copies of the fixed seed | 64 random seeds | content only |

`ct-bench 32 20000 64 <seed> diag`; each cell is the runs with |t| >= 10 out of the runs, and the sd of t over seeds.
`[MEASURED_CPU:1133acf]`. The local runs used a build of the same source before it was committed.

| File | CPU | `puf_reconstruct` | A/A | null (source only) | symmetric (content only) | branchy control > 10 |
|---|---|---|---|---|---|---|
| `ct_bench_diag/wsl_quiet.json` | Intel Core 7 240H, WSL2 | 0/60 (1.64) | 0/60 (1.64) | 0/60 (1.68) | 0/60 (1.55) | 60/60 |
| `ct_bench_diag/wsl_loaded.json` (16 busy loops) | Intel Core 7 240H, WSL2 | 0/60 (1.16) | 0/60 (1.18) | 0/60 (0.92) | 0/60 (1.18) | 60/60 |
| `ct_bench_diag/ci_1133acf_shard1.json` | Intel Xeon Platinum 8370C | 0/40 (1.40) | 0/40 (1.12) | 0/40 (1.28) | 0/40 (0.90) | 40/40 |
| `ct_bench_diag/ci_1133acf_shard2.json` | AMD EPYC 9V74 | 0/40 (1.08) | 0/40 (1.07) | 0/40 (1.28) | 0/40 (1.30) | 40/40 |
| `ct_bench_diag/ci_1133acf_shard3.json` | **AMD EPYC 9V45** | **6/40 (6.49)** | 0/40 (1.15) | **7/40 (6.48)** | 0/40 (1.26) | 40/40 |
| `ct_bench_diag/ci_1133acf_shard4.json` | AMD EPYC 7763 | 0/40 (1.39) | 0/40 (1.01) | 0/40 (1.55) | 0/40 (1.52) | 40/40 |

The CI files are the `ct-bench-diag-1` to `-4` artifacts of run 50187973043 (`phase6-silicon` at `1133acf`).

**Reading.** On the one host where `puf_reconstruct` failed (AMD EPYC 9V45, 6 of 40 seeds, |t| up to 18.8):
- the **null control fails as often** (7 of 40, |t| up to 17.2), with identical content in both classes. The source
  pattern alone moves |t| past 10;
- the **symmetric control never does** (0 of 40, |t| at most 2.7). It has the same content difference with
  matched sources;
- the A/A control stays at N(0, 1), so the statistic itself is sound.

The failure was therefore an artifact of the harness, not timing that depends on the secret. The large values
take both signs from one seed to the next. That fits an effect of where the buffers sit in memory, which changes
from process to process: one 384-byte source touches a handful of cache sets, while 64 contiguous sources spread
over all of them. This mechanism is a hypothesis; it was not measured.

**Fix (this phase).** `puf_reconstruct` and `puf_branchy_control` now copy both classes from 64 buffers in the same
rotation: class 0's hold copies of the fixed seed's helper data, class 1's hold random seeds. The classes now
differ only in the secret, as dudect requires. Nothing else changed:
- the bound is still |t| < 10;
- the seeds are still 31 and 37;
- the branchy positive control must still exceed 10, now measured under the same sources.

The new default measurement is the `puf_symmetric_source` measurement above: 0 of 280 runs over the bound, on
5 CPU models, including the 9V45. `diag` keeps the old harness as `puf_single_source`, so the artifact stays
observable, and the diagnostics job keeps recording on every push. 0 of 40 on the 9V45 bounds that host's
per-seed failure rate at 7.2% (95%, exact); it does not show the rate is zero.

**After the fix** (`7c03017`, WSL2 Ubuntu, quiet, 60 seeds;
[`ct_bench_diag/wsl_quiet_after_fix.json`](ct_bench_diag/wsl_quiet_after_fix.json),
[`wsl_postfix_7c03017.log`](wsl_postfix_7c03017.log)). `[MEASURED_CPU:7c03017]`

| Measurement | Runs with \|t\| >= 10 | Mean t, sd over seeds |
|---|---|---|
| `puf_reconstruct` (rotating sources) | 0/60 | 0.15, 1.09 |
| `puf_branchy_control` (rotating sources; must exceed 10) | **60/60** (\|t\| at least 176.9) | -423.07, 114.88 |
| `puf_aa_control` | 0/60 | 0.08, 1.16 |
| `puf_null_control` (source only) | 0/60 | -1.75, 1.55 |
| `puf_single_source` (the old harness) | 0/60 | -1.54, 1.58 |
| `ct_eq` (32 bytes) | 0/60 | -0.19, 1.17 |

The two source-only controls average about -1.6 here, where the same controls averaged -0.34 in the run before the
fix (`wsl_quiet.json`). So the source effect is present on this machine at times too, far below the bound, and
`puf_reconstruct` no longer carries it. In the same log, `tests/ext_i_sidechannel` and
`tests/ext_a_cycle_auth/test_e2e_annexc.py` pass 12 of 12 (8 side-channel tests and 4 Annex C tests). One of the Annex C tests now also passes the RTL's
RCP1 receipt through `packages/contracts`' checker.

The firmware's gate 1 checks passed on that export: build, no_std build, fmt, and ruff, ruff format and mypy for
the Python. clippy failed once, on a doc comment that named a path without backticks (`doc_markdown`). It passed
after `d776c0a` fixed that comment; the re-run is at the end of the log.

**After the fix, on CI** (`70943fa`, run 50199840689, four `ubuntu-latest` shards of 40 seeds;
[`ci_70943fa_shard1.json`](ct_bench_diag/ci_70943fa_shard1.json) to
[`ci_70943fa_shard4.json`](ct_bench_diag/ci_70943fa_shard4.json)). Each shard records its own CPU model.
`[MEASURED_CPU:70943fa]` on GitHub-hosted runners.

| Measurement | Xeon 6975P-C | EPYC 9V45 | EPYC 7763 | EPYC 9V74 |
|---|---|---|---|---|
| `puf_reconstruct` (rotating sources) | 0/40 | **0/40** | 0/40 | 0/40 |
| `puf_branchy_control` (must exceed 10) | 40/40 | 40/40 | 40/40 | 40/40 |
| `puf_aa_control` | 0/40 | 0/40 | 0/40 | 0/40 |
| `puf_null_control` (sources still differ) | 0/40 | 1/40 (\|t\| 20.1) | 0/40 | 0/40 |
| `puf_single_source` (the old harness) | 0/40 | 1/40 (\|t\| 27.7) | 0/40 | 0/40 |
| `ct_eq` (32 bytes) | 0/40 | 0/40 | **2/40** (\|t\| up to 18.7) | 0/40 |
| `early_exit` (must exceed 10) | 40/40 | 40/40 | **9/40** | 40/40 |

What this adds:
- **EPYC 9V45.** This is the CPU model that failed before the fix. With rotating sources, `puf_reconstruct` stayed
  under the bound on all 40 seeds. The two measurements that still copy their classes from different sources each
  crossed it once. That is what the diagnosis predicts.
- **EPYC 7763.** On this runner the method lost power in both directions:
  - `ct_eq` crossed the bound on 2 of 40 seeds;
  - its positive control `early_exit` crossed it on only 9 of 40, with a standard deviation of 76.8;
  - `diag` has no null control for `ct_eq`, so these 2 crossings cannot be told apart from runner noise the way the
    PUF crossings were.
- **Status.** This is an open observation. Gate 2's own `ct_eq` test passed in the same workflow
  run. The test and its bound are unchanged.

## 2. Silicon gates 1 and 2 at `1133acf`

**Linux (WSL2 Ubuntu).** `python tools/verify.py --gate 1`, then `--gate 2`, on a `git archive` export of
`packages/silicon` at `1133acf`, so the committed `packages/silicon/reports/` (Windows, 2026-12-03) stay as they
are. Toolchain: oss-cad-suite 20261204 (yosys 0.71+205, the CI pin), Rust 1.100.0, Python 3.14.4, g++ 15.2. Full
reports and every check's log: [`wsl_gates_1133acf/`](wsl_gates_1133acf/) (`gates_wsl.log` is the console;
home paths and the host name are redacted). `[MEASURED_CPU:1133acf]`, `[SBY_PROVED]` for the formal checks.

| Gate | Result | What failed, and why |
|---|---|---|
| 1 | **17/19 PASS**: slang (39 tops), yosys generic (34) and Xilinx (7), ruff, mypy (188 files), cargo build / no_std / clippy / fmt for the firmware, gatesim and zk_vcad, the C build | `openscad` and `kicad_erc`: the tools are not installed in this WSL |
| 2 | **44/47 PASS**: gate-level equivalence (cycle_auth_gate 11,097, vcad_hw_telemetry 11,449, verif_native_tile 2,294 pairs proven), cargo tests 34 + 5 + 21, zk_vcad bench, native C tests 29, power calibration, SMT contracts 21/21, all 36 SymbiYosys tasks | `pytest` 658 passed, 6 failed: the six OpenSCAD and KiCad tests (tools not installed). `lean_contracts`: no `lake` in this WSL. `adversarial_1_34` 33/34: item 21 cites the Lean build; every RTL, SMT and SymbiYosys result it also cites passed |

All four ct-bench tests passed in this run, on the harness before the fix (`pytest-junit.xml`).

**Windows, the checks WSL could not run.** Same commit, another export. Python 3.12.10, OpenSCAD 2021.01,
kicad-cli 10.0.8, Lean 4.33.1 (the version `formal/contracts/lean-toolchain` pins). Files:
[`windows_cad_lean_1133acf/`](windows_cad_lean_1133acf/).

| Check | Result |
|---|---|
| gate 1 `openscad` | PASS: 3/3 models render as valid solids |
| gate 1 `kicad_erc` | PASS: 3/3 schematics, 0 ERC violations |
| gate 2 `lean_contracts` (the gate's own `check_lean`) | PASS: 20 root theorems, axioms only among `propext`, `Classical.choice`, `Quot.sound` `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |
| `tests/m2_flexheg/test_cad.py` | 12 passed (including the six that failed in WSL) |

Between them the two machines ran every gate 1 and gate 2 check and passed it. The adversarial map (item 21) was
not re-run on one machine with every input present; CI runs both gates whole on `ubuntu-latest`, with OpenSCAD,
KiCad 9 and Lean installed. There, both gates passed at `1133acf` (run 50187973043).

The `netgw` eBPF program is compiled and loaded through the kernel verifier in CI only (job `ebpf`, passed at
`1133acf`). It needs root and a BPF-enabled kernel, so it is not run here.

## 3. SAIN Plan contracts and the coverage scorecard

- **Contracts.** `packages/contracts/cvf_contracts/sain.py`, `census.py`, `regime.py` and
  `schemas/sain/sain_receipt.schema.json`, with 45 tests in `packages/contracts/tests/test_sain_contracts.py`
  (`packages/contracts/README.md`). The counts in the tests are invented; no real inventory is claimed.
- **Measured input.** The only measured number the contracts use is the Kimpson monitor's 0 of 170 windows for
  training hidden beside serving (`evidence/benchmarks/public_h200/kimpson_monitor.json`). The tests read it as
  "no evidence that this route is caught", not as a rate.
- **Scorecard.** [`../COVERAGE_SCORECARD.md`](../COVERAGE_SCORECARD.md) and `.json`, generated by
  `../traceability/coverage_scorecard.py --silicon evidence/phase6_silicon/wsl_gates_1133acf --out evidence/COVERAGE_SCORECARD`.
  The VCAD rows read the silicon gate 2 JUnit file in `wsl_gates_1133acf/`. In that copy the redacted host name is
  escaped as `&lt;HOST&gt;`, so the file stays valid XML.
