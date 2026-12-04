# Housekeeping after the Phase 2A merge (2026-12-03)

The orchestrator ran these in the main checkout. The CPU was Intel64 Family 6 Model 186, Windows 11, and no GPU was used.

## 1. DRSample parent sampling rewritten (licence, BLOCKERS B6)

- **Removed:** `tagged`, `uniform` and the old body of `drs_parents`, about 30 lines ported from poc-memory-exhaustion @ `ad5a14a`, which has no licence file.
- **Added:**
  - `WordStream`, a SHA-256 counter-mode stream with domain `cvf-pebbling/stream/v2`, purpose, seed, index (u64 BE) and block (u32 BE), and bitmask rejection in `below`.
  - `drs_long_edge`, Algorithm 1 of ePrint 2017/443 with zero-based node i and v = i + 1: e is uniform in [1, floor(log2 v) + 1], g = min(v - 1, 2^e), and r is uniform in [max(ceil(g/2), 2), g].
  - `challenges`, now drawn from a `WordStream`.
- **Provenance:** see `packages/zk-research/crates/pebbling/PROVENANCE.md`. The paper's PDF returned HTTP 403 from eprint.iacr.org and dl.acm.org, so the rule was not re-read against the paper.

`cargo test` in `packages/zk-research` exited 0 with 12 passed and 0 failed (`cargo-test-after-rewrite.log`) `[MEASURED_CPU:Intel64 Family 6 Model 186:d7dfc9d]`. The 8 earlier tests are unchanged, and these 4 are new:

| Test | What it checks |
|---|---|
| `word_stream_deterministic_and_separated` | The same inputs give the same words. Purpose, seed and index each change the stream. |
| `below_is_in_range_and_unbiased` | Values stay in range. 120,000 draws of `below(6)` land within ±5% of 20,000 per value (about 7.7 sd). |
| `drsample_long_edge_follows_the_spec` | For the 16,384 nodes with v in [2^14, 2^15): e is in [1, 15], g = min(v - 1, 2^e), and r is in [max(ceil(g/2), 2), g]. Each e count lies within ±25% of 1,092 (about 8.5 sd). The mean relative position of r in its range is in [0.48, 0.52]. |
| `drsample_small_nodes_reach_every_allowed_length` | Node 2 always has parents [1, 0]. Over 256 seeds, node 6 takes every allowed r in {2, ..., 6}. |

The bounds above are fixed limits on a deterministic seed, not statistical tests run at a chosen p-value.

The graphs and challenges at HEAD differ from those behind the section 6 pebbling numbers in `../README.md`. Those numbers remain reproducible at `6880328` and were not re-measured.

## 2. Differential-test inputs: regenerated from the seed before the worktree was removed

The 4.2 MB inputs (`e3.in`, `tie.in`) were kept only in the agent worktree's gitignored `work/diff/`. The orchestrator regenerated them from `main` with the command in `../README.md` section 4.4, into a scratch directory:

```
cd packages/zk-research
python harness/diff_cp.py --seed c333bf0c7ed23c66e877d72849810492 --lean .lake/build/bin/cvf-lookup.exe \
  --ref "wsl.exe -e /var/tmp/cvf-bridge/tools/cp_ref" --work <scratch> --out <scratch>/diff_cp.json
```

The run took 24 s and exited 0. All six SHA-256s in `diff_cp.regenerated.json` equal those in `../bridge/diff_cp.json`: the inputs, the Lean outputs and the reference outputs, for both suites (e3 input `fc70b121...aad6`, tie input `487a1072...c788`). The verdict was PASS, with 20,000/20,000 E3 lines and 1,203/1,203 tie lines agreeing `[MEASURED_CPU:Intel64 Family 6 Model 186:5e5a79c]`. So the seed alone reproduces the inputs byte for byte, and the worktree copy was not needed.

`cp_ref` lives in WSL at `/var/tmp/cvf-bridge/tools/`. If that is lost, rebuild it with `wsl_bridge.py tools` (`../README.md` section 9).

## 3. Worktree removed

`git worktree remove .claude/worktrees/agent-ad813696bb8e7d4f6` was run without `--force`. The commands and the oracle result are in the commit that adds this file, and in `oracle-after-cleanup.log`.
