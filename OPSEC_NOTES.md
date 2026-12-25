# OPSEC notes: what the repository reveals about the machine and the author, and what is done about it

The repository is public. This page records what identifying detail is already in it, what stops new detail from
being added, and the trade-off behind not rewriting history. Figures are from
[`evidence/work_plan/inventory.py`](evidence/work_plan/inventory.py) at `9283e0d` and from read-only git queries on
2026-12-16. No path, name or address is repeated here.

## What is already public

| Where | What | Count |
|---|---|---|
| Tracked files | A local home-folder path (Windows user folder, its WSL `/mnt/c/...` form, or a WSL `/home/...` folder), mostly in logs, run records and audit text under `evidence/` | 873 files: 605 under `evidence/redteam/`, 93 `evidence/track4_silicon_posix/`, 90 `evidence/track4_bf16/`, 55 `packages/silicon/`, 18 `evidence/track4_hw/`, 12 elsewhere |
| Tracked file names | A default Windows machine name inside run-folder names | 8 paths, all under `evidence/track4_hw/runs/` |
| Commit metadata | One author name (the alias `AnonRish`) and one author e-mail address, on all 139 commits. The address is not a GitHub `noreply` address | 139 commits |

## Why history is not rewritten here

Removing that detail from history needs a history rewrite (for example `git filter-repo`) and a force-push. This
plan never force-pushes, and a rewrite would also change every commit SHA. The evidence depends on those SHAs:
`FREEZE_v4.json` names `frozen_at_commit`, every `[MEASURED_CPU:<commit>]` tag names a commit, and the audit report
cites hundreds of them. A rewrite would break the chain from each claim to the code that produced it, and anyone who
has already cloned the repository keeps the old history anyway.

So the trade-off is this. **Pseudonymity of past commits is already limited** (an e-mail address and a user-folder
name are public), and fixing it would cost the audit trail. That decision belongs to the owner. The options:

1. Keep history and stop adding detail. This is what the repository does now (next section).
2. Rewrite history and force-push, then re-pin FREEZE files and re-run the audit against the new SHAs (a new
   pre-registration version, since FREEZE_v4's `frozen_at_commit` would no longer exist).
3. Publish a fresh repository from a squashed snapshot and keep this one private as the audit record.

For future commits, the owner can switch to GitHub's private commit e-mail (`<id>+<login>@users.noreply.github.com`,
under GitHub's e-mail settings) with `git config user.email`. This plan does not change git configuration.

## What stops new detail being added

| Safeguard | Where | What it does |
|---|---|---|
| Redaction helper | [`packages/contracts/cvf_contracts/redact.py`](packages/contracts/cvf_contracts/redact.py), tests `packages/contracts/tests/test_redact.py` | Replaces the repository root with `<REPO_ROOT>`, home folders with `<HOME>`, the host and default Windows machine names with `<HOST>`, the user name with `<USER>`, and GPU serial numbers and IDs with `<GPU_ID>`, in text and in JSON values. As a command it does this to a whole run folder. It is idempotent and needs only the standard library |
| Emitters that use it | `evidence/redteam/regressions/run_all.py` (every printed line); `evidence/phase4/tools/refresh_env.py` (every new `ENVIRONMENT.json` section); all new evidence writers from this plan's phases | New logs carry placeholders, not local paths |
| Leak scan in CI | [`.github/scripts/leak_scan.py`](.github/scripts/leak_scan.py), run by `repo-hygiene.yml` | Fails a push or pull request whose **added lines** contain a home-folder path, a default Windows machine name or a private IPv4 address. Old lines are not scanned, so existing evidence does not fail it, but nothing new may add to it |
| Ignore rules | `.gitignore` | `data_cache/`, archives (`*.tar`, `*.tar.*`, `*.tgz`), `*.parquet` and `*.safetensors` are never committed: downloaded datasets, upstream clones and raw traces stay local, and only checksums, manifests and compact summaries go into `evidence/` |

Placeholders keep the structure of a path (`<REPO_ROOT>\packages\zk-research\.lake\build\bin\cvf-lookup.exe`), so a
log still says which file was meant. The SHA-256 a log records is unchanged by redaction.

## Limits

- Redaction catches the patterns above. A person's name written some other way in free text is not detected.
- Frozen and historical files are not edited: `FREEZE_v4.json` and the files it pins, every committed log, and the
  T4 run bundles stay byte-identical, because their hashes are evidence.
- The scan covers text files. Binary artifacts (archives, `.npz`) are not opened; new ones are blocked by the ignore
  rules.
