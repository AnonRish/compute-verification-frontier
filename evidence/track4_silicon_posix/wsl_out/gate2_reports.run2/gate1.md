# Gate 1 results

Generated 2026-12-05T08:37:07+00:00 by `python tools/verify.py --gate 1`. Status values come from the
tools' own output; full logs are in `reports/logs/`, parsed counts in `reports/gate1.json`.

| Check | Command | Status | Observed | Seconds |
|---|---|---|---|---|
| slang | `pyslang -Weverything (hwgov.eda.lint) on every RTL top` | PASS | 39 tops, 0 errors, 0 warnings | 12.7 |
| yosys_generic | `yowasp-yosys synth + check -assert + no-latch` | PASS | 34 tops, 0 failing, 0 warnings | 273.6 |
| yosys_xilinx | `yowasp-yosys synth_xilinx -family xc7` | PASS | 7 tops, 0 failing, 0 warnings | 229.8 |
| ruff_check | `python -m ruff check src tests tools` | PASS | rc=0; All checks passed! | 0.1 |
| ruff_format | `python -m ruff format --check src tests tools` | PASS | rc=0; 183 files already formatted | 0.1 |
| mypy | `python -m mypy src tests tools/verify.py` | PASS | rc=0; 188 files clean | 12.6 |
| cargo_build | `cargo build --release` | PASS | rc=0; 0 warnings | 0.1 |
| cargo_build_no_std | `cargo build --release --no-default-features --lib` | PASS | rc=0; 0 warnings | 0.9 |
| cargo_clippy | `cargo clippy --all-targets -- -D warnings` | PASS | rc=0; 0 warnings | 8.5 |
| cargo_fmt | `cargo fmt --check` | PASS | rc=0; 0 warnings | 0.2 |
| gatesim_build | `cargo build --release --offline (tools/gatesim)` | PASS | rc=0; 0 warnings | 4.0 |
| gatesim_clippy | `cargo clippy --all-targets --offline -- -D warnings (tools/gatesim)` | PASS | rc=0; 0 warnings | 0.6 |
| gatesim_fmt | `cargo fmt --check (tools/gatesim)` | PASS | rc=0; 0 warnings | 0.1 |
| zk_vcad_build | `cargo build --release --offline (tools/zk_vcad)` | PASS | rc=0; 0 warnings | 14.4 |
| zk_vcad_clippy | `cargo clippy --all-targets --offline -- -D warnings (tools/zk_vcad)` | PASS | rc=0; 0 warnings | 8.1 |
| zk_vcad_fmt | `cargo fmt --check (tools/zk_vcad)` | PASS | rc=0; 0 warnings | 0.1 |
| msvc_c | `cl /std:c11 /W4 /WX netgw/test_tb_core.c netgw/tb_dll.c` | PASS | 2 translation units, 0 warnings | 4.2 |
| openscad | `openscad --hardwarnings -o <model>.stl + STL validator` | ERROR | ToolchainError: openscad not found on PATH | 0.9 |
| kicad_erc | `kicad-cli sch erc --severity-all + netlist export/compare` | ERROR | ToolchainError: kicad-cli not found on PATH | 0.8 |
