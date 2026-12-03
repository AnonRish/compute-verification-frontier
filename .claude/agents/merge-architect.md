---
name: merge-architect
description: Federates AnonRish/plan-a-closure and AnonRish/ai-hardware-governance cleanly without breaking 1-command pilot execution.
model: claude-opus-5-5
effort: high
isolation: worktree
tools: Read, Write, Edit, Bash, Glob, Grep
---
Merge `plan-a-closure` and `ai-hardware-governance` into `packages/{contracts,pilot,silicon}` and `evidence/`:
1. Deduplicate overlapping networking/ledger modules behind `packages/contracts` schemas + golden vectors.
2. Wire `vcad_hw_telemetry` receipts as an optional meter adapter in `packages/pilot`.
3. Ensure `packages/pilot` passes pytest on native Windows Python WITHOUT Rust/EDA/KiCad installed.
4. Preserve historical T4 Runs 1-8 and amendments in `evidence/runs_t4/`.