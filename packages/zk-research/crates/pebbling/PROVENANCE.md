# Provenance of cvf-pebbling

| Item | Source | What was taken | Changes |
|---|---|---|---|
| `uniform`, `drs_parents` in `src/lib.rs` | poc-memory-exhaustion @ `ad5a14aeda119c61ed01bd9fef619c64ae8083da`, `src/drsample.rs` lines 4-31 | Ported: the rejection sampler (domains 40 and 41, threshold `span.wrapping_neg() % span`) and Algorithm 1 of ePrint 2017/443 with zero-based indices. The long parent `node - r` is the same as upstream `v - r - 1`. | Returns a fixed `Parents` array instead of a `Vec`. |
| `tagged` in `src/lib.rs` | poc-memory-exhaustion @ `ad5a14a`, `src/main.rs` lines 85-91 | Ported: the same name, signature and construction, SHA-256 of the tag byte followed by the parts. `uniform` calls it. | Feeds an incremental hasher instead of building a `Vec`. Uses our `src/sha256.rs`. |
| `label` | none | Not taken. | Our label is `SHA-256(0x4c ‖ seed ‖ i as u64 LE ‖ parent labels)`. Upstream uses `tagged(42, ...)` over the same fields, so labels differ from upstream's. |
| BRG overlay in `parents` | Blocki, Harsha, Kang, Lee, Xing, Zhou, ePrint 2018/944 (CRYPTO 2019) | Our reading: on `n = 2^k` nodes, node `n/2 + j` gets the extra parent `bitrev_(k-1)(j)`. | Not checked against the paper's text in this run. Upstream has no BRG. |
| `src/sha256.rs` | FIPS 180-4 | Written from the standard. No code copied. | Tests use the FIPS 180-2 example digests. |
| Adversaries (`spaced_indices`, `greedy_indices`, `recompute`), `pebble_bench` | none | New code. | Not taken from upstream. |

Licence. The upstream repository has no licence file at the pinned SHA, so we have no upstream licence text to carry over. The port is about 30 lines: 25 for `uniform` and `drs_parents`, and 7 for `tagged`. The orchestrator should confirm that porting them is acceptable, or have the three functions rewritten from the paper. This crate's own manifest declares `Apache-2.0` for the new code.
