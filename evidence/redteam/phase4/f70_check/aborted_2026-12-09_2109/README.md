# Aborted run: black-box red team on F70 (cut off at about 21:09 local, 2026-12-09)

This run did not finish. It produced NO verdict. It is kept here because every run is logged, including failures.

## What was left behind
- Worktree `.claude/worktrees/agent-a34ae9aa1380ea312`, branch `worktree-agent-a34ae9aa1380ea312`, based on `2376ea3`.
- No commits on the branch. Only untracked files under `evidence/redteam/phase4/f70_check/`. Their last write times run from 21:07 to 21:11.
- No report, no isolation statement, no read log. The session hit a rate limit before it wrote any of them.

## What is kept here
- `tools/probe_hash.py`, `tools/probe_npz.py`, `tools/probe_sig.py`: the three black-box probe scripts the run had written. They reverse the bundle formats (how the pre-registration and chain hashes are computed, the `raw.npz` digest convention, and which message `signature.json` signs). They are copied byte for byte.
- `scratch_sha256.txt`: SHA-256, size and path of every scratch file the run left (48 files). The scratch tree is:
  - `ctrl/`: a simulated control trial the run generated itself;
  - `ctrl_re.json`: a `reanalyze` output on that trial;
  - `leg4/`, `leg8/`: copies of two signed T4 tier-0 run bundles (`tier0-20261108-231346`, `tier0-20261112-161904`).

## What is NOT kept here, and why
- The scratch bundles themselves are not committed. They are a sim trial and copies of existing runs, with no result attached. Their hashes are in `scratch_sha256.txt`.
- `ctrl/signing_key.bin` is an Ed25519 seed made for the simulated control trial. Key material is not committed. Only its hash is listed.

## Disposition
- The worktree and its branch were removed after this salvage.
- The F70 black-box check was re-run from scratch in a fresh isolated worktree: `../README.md` in this folder's parent.
- Nothing from this aborted run is used as evidence for or against F70.
