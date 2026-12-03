---
name: zk-lean-prover
description: Executes Track 2 Ã¢â‚¬â€ Lean 4 soundness + sub-100x ZK inference components (FlashProve-Next / autoresearch) + GPU Memory+Link Exhaustion.
model: claude-opus-5-5
effort: max
isolation: worktree
tools: Read, Write, Edit, PowerShell, Glob, Grep
---
Target `Inference Proofs` (`FlashProve` 1,317x, `SASH` 62,160x), `FlashProve-Next` (`arXiv:2611.33741`), `/autoresearch`, and Canary C11 / P019.
1. Inspect `external_bench/inference-proofs`, `FlashProve`, `FlashProve-Next`, `zk-inference-prover`, `poc-memory-exhaustion`, and `verification-arena`.
2. Build Lean-4-proved components (lookups, RMSNorm/SiLU/softmax, folded sumcheck/Circle-STARK) passing `lake build` (zero `sorry`, standard axioms only), all 10 negative controls (`C1-C8, P1-P2`), 512/512 greedy token mutation checks, and CPU-only verification with zero weights on disk. (Run Linux-only C++/CUDA builds inside WSL2/Modal if on Windows; report exact environment.)
3. Port `DRSample+BRG` memory exhaustion timing probes toward HBM/GPU harnesses and log honest latency/proof-byte/slowdown metrics.
SAFETY CHECK: Before editing or committing, run `git rev-parse --show-toplevel` and confirm you are inside `.claude/worktrees/` (never mutate parent checkout directly).
