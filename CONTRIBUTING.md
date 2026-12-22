# Contributing

Thank you for looking. The most useful contributions are, in order:
1. a **break**: a check that accepts something it should refuse, or a stated result that does not hold;
2. a **reproduction problem**: a documented command that does not do what the docs say;
3. an **offer** of hardware, data or review.

Each has an [issue form](https://github.com/AnonRish/compute-verification-frontier/issues/new/choose).

## Before you report

- **Use the commit.** Say which commit you tested (`git rev-parse HEAD`), and give the command and its output.
- **Keep it public-safe.** Issues are public, so leave out credentials, private data and anything run on secret
  weights.
- **Third-party flaws go to their owners.** A flaw in FlashProve, FlashProve-Next or another project that this
  repository reads goes to that project's own private reporting, not here. FlashProve asks for "the host's private
  reporting or ... an issue without details" (its `SECURITY.md`). This repository maps only the limits those projects
  document themselves.

## If you change code

The rules are in [`CLAUDE.md`](CLAUDE.md). The ones that matter most:
- **Label every number.** Each quantitative claim carries one of the tags in the
  [README](README.md#how-results-are-labelled). GPU work that has not run gets `[GPU_REQUIRED_UNRUN]`, never a number.
- **Keep every run.** Failures, crashes and out-of-memory runs are logged in `evidence/`. Never weaken a test to make
  code pass, and never use an `--unsound-skip-*` flag.
- **Lean proofs** build with no placeholder proofs and only the axioms `propext`, `Classical.choice` and `Quot.sound`.
  `.claude/hooks/verify_oracle.py` enforces this.
- **Frozen files.** Never edit the 11 files pinned by `evidence/track4_hw/FREEZE_v4.json`; CI checks them.
- **Keep the layers apart.** Keep `packages/pilot` runnable with no Rust, EDA or KiCad tools.
- **Change little.** Keep each change small and within the task.

## Checks to run

```
python .github/scripts/check_md_links.py          # links in Markdown files
python .github/scripts/leak_scan.py origin/main   # no secrets or home paths
echo "{}" | python .claude/hooks/verify_oracle.py # the gate: tests, Lean build, forbidden words
```

- CI runs five workflows on every push. Their status is in the README.
- If you edit a workflow, parse it before pushing (`yaml.safe_load`).
- Run heavy jobs (`lake`, `cargo`, `pytest`, `yosys`/`sby`) one at a time, never side by side.
