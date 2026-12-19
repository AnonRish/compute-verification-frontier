# Compute Verification Frontier Workspace

Federates `plan-a-closure` (empirical runtime closure & GPU pilot) + `ai-hardware-governance` (RTL, SymbiYosys, Rust `no_std` FlexHEG firmware, eBPF, treaty/VCAD compilers) targeting Canary Open Problems (`P001-P127`), `Inference Proofs`, `FlashProve-Next`, and `VerificationArena`.

## Architecture (DO NOT collapse layers)
1. `packages/contracts/` — Zero-heavy-dep schemas, wire formats, `vcad_hw_telemetry` signed receipts, Claim Card JSON specs (`RFC-0004/0007`), negative-control harnesses (`C1-C8, P1-P2`).
2. `packages/pilot/` (`closure`) — Minimal Python/PyTorch/NVML/PowerSensor3/PCAP runtime. MUST run with ZERO Rust/EDA/KiCad tools.
3. `packages/silicon/` (`hwgov`) — SystemVerilog RTL, SymbiYosys, Rust `no_std` firmware, `netgw` eBPF/C, OpenSCAD/KiCad drafts. Gated independently via `verify.py --gate 1/2`.
4. `packages/zk-research/` — Lean-4-checked prover optimizations (`Inference Proofs /autoresearch`, `FlashProve`, `FlashProve-Next`, `zk-inference-prover`) and HBM Memory+Link Exhaustion (`verification-arena`, `poc-memory-exhaustion`).
5. `evidence/` — Append-only preregistered bundles, pinned SHAs, failed runs, Claim Cards.
6. `benchmarks/` — Adapters to external benchmarks (Inference Proofs, Verifier Challenge, VerificationArena, public H200 traces, Lucid TPoW-v1); `scripts/` — GPU kits. Never edit the 11 files pinned by `evidence/track4_hw/FREEZE_v4.json`.

## Windows / Linux Runtime Rules
- On native Windows: use `python` or Git Bash for scripts; NEVER embed POSIX `export` in Windows PowerShell calls.
- Linux-only components (`FlashProve` `g++ 13+` verifier, `eBPF netgw`, H100/H200 CUDA runs) MUST execute via WSL2, Modal, or remote Linux—NEVER fake or stub Linux-only checks as passing on Windows.
- WSL: only `wsl -d Ubuntu`. Heavy jobs (`lake`, `cargo`, `pytest`, `yosys`/`sby`, downloads) run ONE at a time, never beside another (a laptop froze in Phase 8). From Git Bash, set `MSYS_NO_PATHCONV=1` on the `wsl` command alone, or `/mnt/c/...` arguments are rewritten.

## Hard Epistemic Rules (ABSOLUTE)
1. Every quantitative claim MUST carry `[MEASURED_HW:<gpu>:<commit>]`, `[MEASURED_CPU:<cpu>:<commit>]`, `[MEASURED_CPU_OVER_PUBLIC_HW:<dataset>]`, `[LEAN_PROVED:<axioms>]`, `[SBY_PROVED]` or `[SIMULATED_ONLY]`; unrun GPU work is `[GPU_REQUIRED_UNRUN]` or `[UNCOMPILED_NO_NVCC]`, never a number.
2. Log ALL runs (including failures/OOMs). `--unsound-skip-*` flags are banned.
3. Never weaken tests to pass code. Failures stay `FAIL` in `evidence/`.
4. Lean 4 proofs MUST build with zero `sorry` and ONLY `{propext, Classical.choice, Quot.sound}` on the actual verifier code. The oracle (`.claude/hooks/verify_oracle.py`) rejects the bare words `sorry` and `admit` anywhere under `packages/zk-research/{src,lean}`, comments included.
5. "Verify without weights" tests MUST prove no GPU visibility and zero opened weight files.
6. Blue/Red isolation: `.claude/agents/red-team-breaker.md` MUST grade defenses in an isolated worktree reading only public interfaces.

## Effort Routing
- `medium`/`high`: merge, schemas, Python plumbing, log parsing.
- `xhigh`/`max`: Lean 4 proofs, CUDA/Rust kernels, RTL formal invariants, isolated Red-Team exploits.
- Anti-bloat: Keep changes minimal and strictly scoped. Never invent extra test labs or rewrite working code outside the active phase.
