# Provenance of packages/zk-research

The upstream checkouts sit under `external_bench/` in the parent checkout. That directory is gitignored. They were read and never written.

| Upstream | Pinned SHA | Licence |
|---|---|---|
| FlashProve | `9e2bdd8ff5bf9c62f18263d7dac189b0400b260c` | Apache-2.0, "Copyright 2026 Anthropic PBC" (SPDX headers in its sources) |
| poc-memory-exhaustion | `ad5a14aeda119c61ed01bd9fef619c64ae8083da` | no licence file at this SHA; read only, no code at HEAD (the earlier port was replaced) |
| inference-proofs | `25769c4a10ae4e14681c886da0f64ef64e1d4db6` | read only, nothing taken |

## What is taken, and where it lands

| Here | Taken from | How | Changes |
|---|---|---|---|
| `lean/ZkResearch/Ext3.lean`: `Ext.mul`, `Ext.adj`, `Ext.nrm` | FlashProve `verifier/src/vf_common.h:864-878` | The product formula of E = F_p[x]/(x^3 - 2) and the adjugate inverse are restated as Lean definitions. No code is copied. | Generic over a commutative ring. |
| `lean/ZkResearch/CpTie.lean`: `cpLeaf`, `cpChain`, `cpBits`, `cpTieAccept` | FlashProve `verifier/src/vf_lookup_argument.h:201-202, 207-219, 258, 263-271, 306, 374` | The check equations are restated on values in the clear. | Not modelled: the transcript, commitments, sumchecks, theta and masks. See the CpTie docstring. |
| `bridge/cp_ref.cpp` | FlashProve `verifier/src/vf_common.h`, `blocks/` | Included at build time from the pinned checkout. Not copied. | None. |
| `bridge/cp_ref.cpp`, function `tieLine` | FlashProve `verifier/src/vf_lookup_argument.h` (the lines above) | About 30 lines transcribe the check equations. Each step cites its source line. | Values in the clear; one call; no theta. |
| `bridge/wsl_bridge.py` | FlashProve `verifier/build.sh`, `examples/accepted-proof/` | Run from a `git archive` of the pinned SHA, extracted inside WSL2. Nothing is copied into this repository. | Mutated copies of the example's files are made in the WSL scratch directory only. |
| `crates/pebbling` | ePrint 2017/443 Algorithm 1 (statement only) | Written new. Until `5e5a79c` it held about 30 lines ported from poc-memory-exhaustion, and those were replaced. See `crates/pebbling/PROVENANCE.md`. | |

Our new code here is under Apache-2.0, as is FlashProve's.
