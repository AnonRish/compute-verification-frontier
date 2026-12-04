# Isolation record (Phase 2B red team)

Captured 2026-12-04T07:12Z, before any file was written.

| Check | Command | Output |
|---|---|---|
| Top level | `git rev-parse --show-toplevel` | `C:/Users/rishu/dev/compute-verification-frontier/.claude/worktrees/agent-ae72cde9c5e22a539` |
| HEAD | `git rev-parse HEAD` | `7f739e489baf4cc97167d730d43ffe5a1943d691` (`7f739e4`, as required) |
| Branch | `git branch --show-current` | `worktree-agent-ae72cde9c5e22a539` |
| Status | `git status --porcelain` | empty (clean) |
| Worktrees | `git worktree list` | main checkout at `7f739e4 [main]`; this worktree at `7f739e4`, locked |

The top level is inside `C:/Users/rishu/dev/compute-verification-frontier/.claude/worktrees/`, so work proceeded.

## Write scope used

- Tracked writes: only `evidence/redteam/**` in this worktree.
- Untracked, gitignored build output: `target/` of the red-team crate under `evidence/redteam/poc/` and of `packages/silicon/firmware/flexheg` (cargo), `packages/zk-research/.lake/build/` (lake), `__pycache__/`.
- WSL scratch: `/var/tmp/cvf-redteam/` only. `/var/tmp/cvf-bridge/` and `/var/tmp/cvf-lean/` were read and copied from, never written.
- Flag-only rebuilds (review item 8): the FlashProve `verifier`/`blocks`/`prover` source was copied from the read-only bridge to `/var/tmp/cvf-redteam/fp-build/` and `cp_verify.cpp` was rebuilt there UNMODIFIED with only two flag changes (`+ -fsanitize=address,undefined -fno-sanitize-recover=all`; and `-ftrivial-auto-var-init=zero` -> `=pattern`), per the task's "build an unmodified copy with different flags only in `/var/tmp/cvf-redteam/`". R02 likewise builds `pebble_bench` from an isolated temp copy of the pebbling crate; `packages/` is never written.
- Windows temp: the session scratchpad under `%LOCALAPPDATA%\Temp\claude\...` and `tempfile` directories made by the regression tests.

## Read scope used

Committed sources, specs, docs, tests and evidence of this repository; the upstream repositories under the parent checkout's `external_bench/` (read only); and compiled binaries. No session transcripts, memory directories or other worktrees were read.

## Binaries attacked (copied into `/var/tmp/cvf-redteam/bin/`, hashes re-checked after copy)

| Binary | Source of the copy | SHA-256 |
|---|---|---|
| `cp_verify` | `/var/tmp/cvf-bridge/bin-x/cp_verify` (FlashProve `9e2bdd8`, flags in `evidence/track2_zk/bridge/build-x.gxx-command.txt`) | `55eed8029abb2931e0ef0e1095382891d1c44a707ad899655a5f8b33d874ad3b` |
| `cvf-lookup` (Linux) | `/var/tmp/cvf-lean/packages/zk-research/.lake/build/bin/cvf-lookup` (built from `93f2e27`; `git log 93f2e27..7f739e4 -- packages/zk-research/lean packages/zk-research/lakefile.toml packages/zk-research/lean-toolchain` is empty, so it is the HEAD verifier) | `fd48303a76b53a53bf38fde777783f40f9725ada18ecdd0105857119010c130d` |
