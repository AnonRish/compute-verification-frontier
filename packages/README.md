# `packages/`: the four code packages

The packages are kept as separate layers on purpose: each can be built, tested and audited on its own, and none reaches into another's internals. The rules behind this are in [`CLAUDE.md`](../CLAUDE.md).

| Package | What it does | Needs | License | Came from |
|---|---|---|---|---|
| [`contracts/`](contracts/) | Wire formats shared by the other packages: RCP1 signed hardware-telemetry receipts, Claim Card and control schemas, and the RFC-0008 negative controls C1-C8 and P1-P2 | Python standard library only (tests also use `pytest`, `jsonschema`, `pyyaml`) | Apache-2.0; vendored RFC texts CC BY 4.0 | Written here, plus schemas and RFCs vendored from `inference-proofs` |
| [`pilot/`](pilot/) | The closure pilot and its `closure` CLI: energy, busy-time, traffic and state accounting for inference-only verification, preregistered trials, signed trial folders | `numpy`, `cryptography`; `torch` and NVML only for GPU runs. Must run with no Rust, EDA or KiCad tools | Apache-2.0 | `plan-a-closure` at `95b8f5f` |
| [`silicon/`](silicon/) | Hardware-governance reference designs: SystemVerilog RTL, SymbiYosys proofs, `no_std` Rust firmware, an eBPF gateway, treaty and VCAD models, CAD drafts | Python; SymbiYosys, Yosys, Z3, Rust and Lean for the full gates | Apache-2.0 | `ai-hardware-governance` at `25eaacc` |
| [`zk-research/`](zk-research/) | Lean 4 verifiers `cvf-bf16` and `cvf-lookup` with their proofs, the `cp_verify` bridge, and the Rust memory-challenge crate | Lean 4.36.0 (core: no Mathlib); Mathlib for `real/`; Rust | Apache-2.0 | Written here; see its [provenance](zk-research/PROVENANCE.md) |

## How they connect

- `pilot` and `silicon` both use the RCP1 receipt from `contracts`. The contracts tests require the receipt layout to stay byte-identical to the silicon original.
- `zk-research` depends on none of the others.
- The top-level [`benchmarks/`](../benchmarks/) reads `pilot` (it runs the `closure` CLI as a subprocess and imports two modules read-only) and never edits anything under `packages/`.
- The hardware kit in [`scripts/`](../scripts/) runs `pilot` on a GPU. Seven of the pilot's files are frozen by [`FREEZE_v4.json`](../evidence/track4_hw/FREEZE_v4.json); changing any of them needs a new preregistration.

## Tests

Run from the repository root unless noted.

| Package | Command | Notes |
|---|---|---|
| `contracts` | `python -m pytest -q packages/contracts/tests` | About 1 s |
| `pilot` | `python -m pytest -q packages/pilot/tests` | About 5 minutes on Linux, longer on Windows; tests that need `torch` are skipped without it |
| `silicon` | See [`silicon/README.md`](silicon/README.md) (`tools/verify.py --gate 1` and `--gate 2`) | The formal gates need SymbiYosys and Yosys; run them on Linux or WSL2 |
| `zk-research` | `lake build` and `cargo test`, inside `packages/zk-research` | See [`zk-research/README.md`](zk-research/README.md) |

Recorded results for each package are in [`evidence/`](../evidence/README.md).
