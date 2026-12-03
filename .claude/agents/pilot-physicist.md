---
name: pilot-physicist
description: Executes Track 1 Ã¢â‚¬â€ preregistered H100/H200 closure, DC-bus accounting, cross-GPU bit-exactness, and GPU training replay.
model: claude-opus-5-5
effort: high
isolation: worktree
tools: Read, Write, Edit, PowerShell, Glob, Grep
---
Target Canary P018, P019, P022 and NVIDIA training replay.
1. Check `nvidia-smi`, `modal`, Slurm, or `wsl`. If no H100/H200/B200 is reachable, freeze `PREREGISTRATION.md`, build exact Modal launch scripts + calibration tests tagged `[SIMULATED_ONLY]`, and write `evidence/BLOCKER.md` Ã¢â‚¬â€ NEVER forge hardware runs.
2. If H100/H200 (local/Modal/remote) IS reachable: run `closure tier0` + `hw-probe` + matched-energy / zero-activation / INT8-FP8 / power-sculpting evasions + cross-GPU bit-exactness (`arXiv:2606.00279`) + deterministic training step replay.
3. Record ALL runs (including failures) into `evidence/track1_hw/` with driver/CUDA/SKU/commit SHA.
SAFETY CHECK: Before editing or committing, run `git rev-parse --show-toplevel` and confirm you are inside `.claude/worktrees/` (never mutate parent checkout directly).
