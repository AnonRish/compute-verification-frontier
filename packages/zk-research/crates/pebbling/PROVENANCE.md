# Provenance of cvf-pebbling

| Item | Source | What was taken | Changes |
|---|---|---|---|
| `WordStream`, `drs_long_edge`, `drs_parents`, `challenges` in `src/lib.rs` | Algorithm 1 (GetParent) of Alwen, Blocki, Harsha, ePrint 2017/443 (CCS 2017), as a mathematical statement | No code. The rule implemented: e is uniform in [1, floor(log2 v) + 1], g = min(v - 1, 2^e), and r is uniform in [max(ceil(g/2), 2), g]. Here v = i + 1 is the one-based index of zero-based node i. | Written new for this crate. The random choices use our own construction: a SHA-256 counter-mode stream with a string domain, purpose, seed, big-endian index and block counter, and bitmask rejection sampling. |
| `label` | none | Not taken. | Our label is `SHA-256(0x4c ‖ seed ‖ i as u64 LE ‖ parent labels)`. |
| BRG overlay in `parents` (`Graph::DrsBrg`, `drsample+brg`) | Blocki, Harsha, Kang, Lee, Xing, Zhou, ePrint 2018/944 (CRYPTO 2019) `[BHKLXZ19]` | Our reading: on `n = 2^k` nodes, node `n/2 + j` gets the extra parent `bitrev_(k-1)(j)`. | **This is an OVERLAY VARIANT (indegree 3 in the second half), not the reference construction.** Checked against the reference code in Phase 2C (see below); not checked against the paper's text. |
| BRG replace variant in `parents` (`Graph::DrsBrgReplace`, `drsample+brg-replace`) | The reference implementation's structure (`core.c` `index_alpha`, see below) | No code. The structure only: in the second half, the BRG edge replaces the DRSample long edge, so node `n/2 + j` has exactly the parents `n/2 + j - 1` and `bitrev_(k-1)(j)` (indegree 2). | Added in Phase 2C. It uses the size-generic bijective bit reversal and our seeded DRSample sampler, not the reference's 18-bit reversal or its `srand` reseed (both are defects, see below). The switch point is `i >= n/2`; the reference switches at `a - 1 > m/2 + 1`, two to three nodes later. |
| `os_random`, `commit_kept`, `challenge_seed_from_nonce` in `src/lib.rs`; challenge flow of `pebble_bench answer` | none | New code (Phase 2C, closes red-team R02 / T3-CLAIRVOYANT). | Challenges come from SHA-256("cvf-pebbling challenge seed v2" ‖ nonce). The nonce is 32 bytes from the OS CSPRNG (BCryptGenRandom on Windows, `/dev/urandom` elsewhere). It is drawn only after the kept set is hashed. The old public constant now appears only in explicit `replay` runs. |
| `src/sha256.rs` | FIPS 180-4 | Written from the standard. No code copied. | Tests use the FIPS 180-2 example digests. |
| Adversaries (`spaced_indices`, `greedy_indices`, `recompute`), `pebble_bench` | none | New code. | |

## History

Until commit `5e5a79c`, `uniform`, `tagged` and `drs_parents` (about 30 lines) were ported from poc-memory-exhaustion @ `ad5a14aeda119c61ed01bd9fef619c64ae8083da` (`src/drsample.rs` lines 4-31 and `src/main.rs` lines 85-91). That repository has no licence file at that SHA. The next commit removed all three functions and replaced them with the code described above. No line of the port was kept.

The person who wrote the new code had read the port, so this is a rewrite and not a clean-room implementation. The sampling construction is different: domains, encoding, stream layout and rejection method. The old code is still in the git history before this commit.

The paper's PDF could not be fetched for this rewrite: eprint.iacr.org and dl.acm.org both returned HTTP 403. The rule above is Algorithm 1 as this crate already stated it. It was not re-read against the paper's text. The eprint page notes a later revision "Fixed typos (indexing mistake in GetParents())". The cap g <= v - 1 is our zero-based reading of that indexing. It keeps the long parent a node.

Because the random choices changed, the graphs and challenges at HEAD differ from those behind the pebbling measurements in `evidence/track2_zk/README.md` section 6. Those measurements stay tagged with, and reproducible at, commit `6880328`.

Licence: this crate's manifest declares `Apache-2.0`.

## Phase 2C: reference fidelity check of the BRG construction (read-only)

Reference: https://github.com/antiparallel-drsbrg-argon/Antiparallel-DRS-BRG, cloned `--depth 1` into
`external_bench/Antiparallel-DRS-BRG` (gitignored, not vendored) at commit
`d2fe11d0697c8d798a398506c62d9705d9a6c517` (2018-05-09, "Initial commit", author Benjamin D Harsha,
a name on the [BHKLXZ19] author list). The repository is an Argon2 fork. Its README is the
unmodified upstream Argon2 README, and it has no link to the paper, so the attribution rests on the
repository name and the commit author. The DRS+BRG rule is the body of `index_alpha` in `src/core.c`,
lines 236-268 (file SHA-256 `84a6de03ca131cbdf7c31677e70902de9811f446a14efb306e4e7ba6c968c0f2`). It is
called once per block from `ref.c:174` / `opt.c:317`, so every block has exactly two inputs: the
previous block and the one reference block.

Nothing was copied from the reference. It was not compiled or run here. It uses the MSVC-only
`_BitScanReverse64`. The comparison below is STATIC, plus a Python transcription of `index_alpha`
for one lane and one pass: `evidence/redteam/phase2c/brg/brg_reference_transcription.py` ->
`.json`, `[SIMULATED_ONLY]` (it models the C; the C binary was not executed).

| Aspect | Reference `core.c` (block `a`, `ras = a - 1`, `m` = m_cost blocks) | Ours, `Graph::DrsBrg` |
|---|---|---|
| Second-half parents | `{a - 1, BRG}`: the BRG edge **replaces** the DRSample edge (indegree 2) | `{i - 1, i - r, BRG}`: the BRG edge is **added** (indegree 3) |
| BRG target | `rev18(ras & 0x1FFFF) % m`: a 17-bit mask and an 18-bit reversal (the loop runs `i = 0, j = 17`), hard-coded for one size | `bitrev_(k-1)(i - n/2)`: a bijection from the second half onto the first half, for any `n = 2^k` |
| BRG target quality (transcription) | m = 2^18: 32,640 of 131,069 BRG refs point at the block itself or forward (not yet computed in pass 0), and only 65,535 land in the first half. m = 2^16: 8,064 forward, 8,192 distinct targets. m = 2^10: 2 distinct targets. Every target is even. | Every n: 0 forward, all in the first half, n/2 distinct |
| DRSample long edge | Parent `ras - r`, `r ∈ [max(⌊g/2⌋, 2), g]`, `g = min(ras, 2^g1)`, `g1 ∈ [1, ⌊log2 ras⌋ + 1]`. The edge is measured from `a - 1`. | Parent `i - r`, `r ∈ [max(⌈g/2⌉, 2), g]`, `g = min(i, 2^e)`, `e ∈ [1, ⌊log2(i+1)⌋ + 1]` |
| Randomness | `srand(123456)` runs inside `index_alpha` on every call, so the two `rand()` draws are the same two constants for every block. Argon2's `pseudo_rand` is computed but not used (its mapping is commented out). In the transcription (MSVC LCG) the long-edge offset is one constant per dyadic band of `ras`. At m = 2^16, 13 of 15 bands have 1 distinct offset (the others have 4 and 20). | A per-node SHA-256 counter stream keyed by the graph seed and the node (`drs_long_edge`) |
| Passes / lanes | Argon2 passes, lanes and 4 slices. In passes >= 1 every block takes the BRG branch. The test compares the per-lane `ras` with the total `m_cost / 2`. | One pass, one lane, n a power of two |
| Labels | Argon2 compression G (BLAKE2b rounds) on 1 KiB blocks | SHA-256, 32-byte labels |

Conclusion: our `drsample+brg` graph differs architecturally from the reference: it is an overlay
with indegree 3, while the reference replaces the edge and has indegree 2. It is therefore tagged as
an **overlay variant**, and earlier `drsample+brg` numbers (README section 6, red-team T3) are numbers
for that variant. A byte-faithful port of the reference would copy three defects: the size-specific
18-bit reversal with forward edges, the per-call `srand` reseed, and the off-by-one anchoring. So the
faithful variant added here, `drsample+brg-replace`, keeps only the reference's structure (replace,
indegree 2) and uses the correct bijective bit reversal. Both variants are measured in Phase 2C
(`evidence/redteam/phase2c/r02/`). The paper's own text was still not read, so whether the paper
specifies replace or overlay is not established here. Phase 2A blocker B5 is narrowed: the paper's
text is still unread, but the code check is done.
