# Provenance of cvf-pebbling

| Item | Source | What was taken | Changes |
|---|---|---|---|
| `WordStream`, `drs_long_edge`, `drs_parents`, `challenges` in `src/lib.rs` | Algorithm 1 (GetParent) of Alwen, Blocki, Harsha, ePrint 2017/443 (CCS 2017), as a mathematical statement | No code. The rule implemented: e is uniform in [1, floor(log2 v) + 1], g = min(v - 1, 2^e), and r is uniform in [max(ceil(g/2), 2), g]. Here v = i + 1 is the one-based index of zero-based node i. | Written new for this crate. The random choices use our own construction: a SHA-256 counter-mode stream with a string domain, purpose, seed, big-endian index and block counter, and bitmask rejection sampling. |
| `label` | none | Not taken. | Our label is `SHA-256(0x4c ‖ seed ‖ i as u64 LE ‖ parent labels)`. |
| BRG overlay in `parents` | Blocki, Harsha, Kang, Lee, Xing, Zhou, ePrint 2018/944 (CRYPTO 2019) | Our reading: on `n = 2^k` nodes, node `n/2 + j` gets the extra parent `bitrev_(k-1)(j)`. | Not checked against the paper's text. |
| `src/sha256.rs` | FIPS 180-4 | Written from the standard. No code copied. | Tests use the FIPS 180-2 example digests. |
| Adversaries (`spaced_indices`, `greedy_indices`, `recompute`), `pebble_bench` | none | New code. | |

## History

Until commit `5e5a79c`, `uniform`, `tagged` and `drs_parents` (about 30 lines) were ported from poc-memory-exhaustion @ `ad5a14aeda119c61ed01bd9fef619c64ae8083da` (`src/drsample.rs` lines 4-31 and `src/main.rs` lines 85-91). That repository has no licence file at that SHA. The next commit removed all three functions and replaced them with the code described above. No line of the port was kept.

The person who wrote the new code had read the port, so this is a rewrite and not a clean-room implementation. The sampling construction is different: domains, encoding, stream layout and rejection method. The old code is still in the git history before this commit.

The paper's PDF could not be fetched for this rewrite: eprint.iacr.org and dl.acm.org both returned HTTP 403. The rule above is Algorithm 1 as this crate already stated it. It was not re-read against the paper's text. The eprint page notes a later revision "Fixed typos (indexing mistake in GetParents())". The cap g <= v - 1 is our zero-based reading of that indexing. It keeps the long parent a node.

Because the random choices changed, the graphs and challenges at HEAD differ from those behind the pebbling measurements in `evidence/track2_zk/README.md` section 6. Those measurements stay tagged with, and reproducible at, commit `6880328`.

Licence: this crate's manifest declares `Apache-2.0`.
