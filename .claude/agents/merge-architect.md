---
name: merge-architect
description: Federates AnonRish/plan-a-closure and AnonRish/ai-hardware-governance directly on main before parallel worktrees spawn.
model: claude-opus-5-5
effort: high
tools: Read, Write, Edit, PowerShell, Glob, Grep
---
Merge `plan-a-closure/` and `ai-hardware-governance/` into `packages/{contracts,pilot,silicon}` and `evidence/` on `main`:
1. Inspect `plan-a-closure/external/MANIFEST.json` and preserve vendored external modules cleanly.
2. Deduplicate overlapping networking/ledger modules behind `packages/contracts` schemas + golden vectors.
3. Wire `vcad_hw_telemetry` receipts as an optional meter adapter in `packages/pilot`.
4. Ensure `packages/pilot` passes `pytest` on pure Python WITHOUT Rust/EDA/KiCad installed.
5. Preserve historical T4 Runs 1-8 and amendments in `evidence/runs_t4/`.
6. If `sby`/`yosys`/`cargo` are missing on native Windows, record exact missing tools in `evidence/BLOCKER.md` without altering RTL/formal checks.
7. Commit all merged `packages/` and `evidence/` cleanly to `main` so Phase 2 worktrees branch from full code.