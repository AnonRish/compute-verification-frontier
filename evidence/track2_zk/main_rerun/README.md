# Phase 2A re-check on `main` after merge

These checks were run by the orchestrator in the main checkout (not a worktree) after `main` was fast-forwarded to `df62fa6`. Everything was rebuilt from scratch: there was no `.lake/` or `target/` in the main checkout beforehand. The CPU was Intel64 Family 6 Model 186, Windows 11, and no GPU was used.

| Check | Command (cwd) | Result | Log |
|---|---|---|---|
| Lean build | `lake build` (`packages/zk-research`) | exit 0, 39 jobs, 18 s wall | `lake-build.log` |
| Axioms | `lake env lean scripts/AxiomAudit.lean` | 33 declarations, 0 outside `{propext, Classical.choice, Quot.sound}`. `decision_sound` and `cpTie_sound_E3` use exactly those three. `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | `print-axioms.txt` |
| Rust | `cargo test` (`packages/zk-research`) | exit 0, 8 passed, 0 failed | `cargo-test.log` |
| Contracts | `python -m pytest -q packages/contracts/tests` | exit 0, 144 passed | `pytest-contracts.log` |
| Negative controls | `python harness/hswish_lookup.py setup` then `controls` | C1-C8 rejected, P1 prover_failed, P2 not_applicable. Summary: run 10, passed 9, accepted 0. `[MEASURED_CPU:Intel64 Family 6 Model 186:df62fa6]` | `controls.json`, `controls.log` |
| Tampering | `python harness/hswish_lookup.py tamper` | honest accepted; 3/3 seeded trials rejected (seeds `0x25b0f37391848401`, `0x9e456551893a43db`, `0x2bde11608befdf6d`); sweep 512/512 rejected. `[MEASURED_CPU:Intel64 Family 6 Model 186:df62fa6]` | `tamper.json`, `tamper.log` |
| Oracle | `python .claude/hooks/verify_oracle.py` (empty stdin, repo root) | exit 0, empty stderr | `verify-oracle.log` (empty) |

- The Windows `cvf-lookup.exe` built here has SHA-256 `8961327c74a73abd7a41c6331040cdeb81800f9bbdab2d5b3cb835c1c72aba2a`. As `../README.md` notes, Windows builds differ only in the link timestamp.
- The control and tamper seeds are fresh for this run (from `new_control_seed`), so they differ from the seeds in `../lookup/`.
