# Third-party notices and licence status

The repository's own code is under the [Apache License 2.0](LICENSE). This file lists everything in the tree, or
used by it, that comes from somewhere else, with its licence as recorded at the pinned commit. It is a provenance
record, not legal advice. Where a licence is missing or ambiguous, the row says so and names the decision it needs.

## Vendored repositories (`packages/pilot/external/`)

All 13 come from the repository owner's own GitHub account (`github.com/AnonRish`). They are pinned, with a
tree hash and the result of their own test suites, in [`packages/pilot/external/MANIFEST.json`](packages/pilot/external/MANIFEST.json)
(`closure external check` verifies the pin).

| Package | Pinned commit | Licence (MANIFEST) | Licence file in the tree | Recorded upstream tests (Linux, 2026-11-07) | Status |
|---|---|---|---|---|---|
| ai-2040-plan-a-toolkit | `4b18af09b0a1` | Apache-2.0 | yes | 282 passed | OK |
| ai-2040-verification | `0199a4bd0411` | Apache-2.0 | yes | 4 passed | OK |
| aisecurity-rfds | `00d44ecc5095` | **none** | **no** | 1,443 passed, 68 skipped | **Owner decision**: no licence upstream, so by default no one else may reuse it. Add a LICENSE upstream (and re-vendor), or state here that the root Apache-2.0 licence covers the vendored copy |
| assurance-curves | `17cf95003a99` | Apache-2.0 | yes | 112 passed | OK |
| compute-ledger | `2e962e09b5d9` | Apache-2.0 | yes | 87 passed | OK |
| continental-load-registry | `ad3292b47a76` | Apache-2.0 | yes | 84 passed | OK. Its pipeline needs data that is in the upstream repository only (MANIFEST note) |
| covert-timing-warden | `b27c17c317cc` | Apache-2.0 | yes | 115 passed | OK |
| cuda-guard | `c16cba4bebba` | **none** | **no** | 41 passed | **Owner decision**, as for aisecurity-rfds |
| fides | `076cd765eaca` | MIT | yes | 121 passed | **Check**: the vendored LICENSE names AnonRish as copyright holder, while the copy on GitHub names a different person (MANIFEST note). Confirm which is right |
| frontier-verify | `3e6e0dbcb9b7` | Apache-2.0 | yes | 131 passed, 4 skipped | OK |
| packet-forge | `3d41d9a4bc16` | Apache-2.0 | yes | 86 passed | OK |
| tap-logger-rtl | `b04264d183ec` | Apache-2.0 | yes | 44 passed | OK |
| weight-diode | `f305a745e606` | Apache-2.0 | yes | 158 passed | OK |

Neither missing licence is resolved by this file: choosing a licence is the copyright holder's decision. Until it is
made, treat `aisecurity-rfds` and `cuda-guard` as all rights reserved by their author.

## Specification text and schemas copied from upstream

| What | From | Licence | Record |
|---|---|---|---|
| `packages/contracts/checks/` (negative-control harness code) and `packages/contracts/schemas/iproofs/` | ai-verification-observatory/inference-proofs `25769c4` | Apache-2.0 (`checks/LICENSE`, `schemas/iproofs/LICENSE`) | [`packages/contracts/checks/PROVENANCE.json`](packages/contracts/checks/PROVENANCE.json) |
| `packages/contracts/checks/spec/` and `packages/contracts/spec/inference-proofs/` (RFC text, partial copy) | same | CC BY 4.0 (`LICENSE-CC-BY-4.0.txt` in each folder) | same. Some of the copied RFCs link to RFCs that were not copied; those links are left as they are upstream |
| `benchmarks/lucid_studio/vectors/tpow-v1.json`, `tpow-tiny.json` (known-answer vectors, copied unchanged) | Lucid-Computing/autoresearch-challenge-tpow `7a440d1` (`tests/vectors/`) | Apache-2.0 | [`benchmarks/lucid_studio/vectors/pins.json`](benchmarks/lucid_studio/vectors/pins.json): upstream path and SHA-256 of each file |
| `benchmarks/lucid_studio/vectors/rfc6962.json` (8 leaves, 9 roots and 98 inclusion cases, rewritten as JSON) | transparency-dev/merkle `dd85359` (`testonly/`, `testdata/inclusion/`) | Apache-2.0 | the file's `note` |
| `benchmarks/lucid_studio/vectors/drand.json` (six published rounds of public randomness and one chain's parameters) | api.drand.sh; drand/tlock `11afe7e`; drand/drand-client `a9c24d4`; OpenLabAIVerification/inference-proofs `b7b2a05` | Apache-2.0 or MIT (drand), Apache-2.0 (inference-proofs) | each round's `source` field |

## Code adapted or restated, not copied

| Here | Upstream | Licence | Record |
|---|---|---|---|
| `packages/zk-research/lean/ZkResearch/Ext3.lean`, `CpTie.lean` (equations restated in Lean); `bridge/cp_ref.cpp` (includes the pinned checkout at build time; about 30 transcribed lines in `tieLine`) | anthropics/FlashProve `9e2bdd8` | Apache-2.0, "Copyright 2026 Anthropic PBC" | [`packages/zk-research/PROVENANCE.md`](packages/zk-research/PROVENANCE.md) |
| `benchmarks/lucid_studio/tpow_v1.py` (TPoW-v1 restated from `SPEC.md`), `joint_profile.py` (INTEGRATION.md's seed, tree, challenge and credit formulas) | Lucid-Computing/autoresearch-challenge-tpow `7a440d1` | Apache-2.0 | no upstream code copied or imported; the module docstrings. `attestation_map.json` reads the Sovereignty Certificate specification `e65f5c1` (CC BY 4.0) and telemetry-verification `3c1ad58` (Apache-2.0) as text |
| `packages/zk-research/crates/pebbling` | ePrint 2017/443, Algorithm 1 (the statement); poc-memory-exhaustion `ad5a14a` was read only (no licence file at that commit; the earlier port was replaced) | n/a (written new) | [`crates/pebbling/PROVENANCE.md`](packages/zk-research/crates/pebbling/PROVENANCE.md) |
| `benchmarks/verifier_challenge/cvf_inspector_agent.py` | jasonhausenloy/inspector-agents `3828b76`: the `inspect(commitment, records)` interface and the keys of `Verdict.to_dict()`, read as text, never imported or run | no licence file in the upstream checkout; only an interface shape is reused, no code | the module docstring |
| `benchmarks/public_h200/eval_oneclass.py` | arXiv:2611.29982 v1 (T. Kimpson) and the replication report in Zenodo record 23521636: the detector's settings and the names of its 25 features, whose formulas were worked out from the values published there | CC BY 4.0 (the record) | no code of the paper was read or copied; the module docstring |
| `benchmarks/verification_arena/register_on_box.py` | sg-ai-safety-hub/verification-arena `9dfbc91` | Apache-2.0 | edits a scratch clone on the rented machine; nothing upstream is in the tree |
| `benchmarks/verifier_challenge/avo_adapter.py`, `evidence/benchmarks/avo_workload_detectors/` | OpenLabAIVerification/workload-detectors `1c1c0b0`: the field names and headings of `templates/detector.md` and the adversary levels A0-A2 | Apache-2.0 (code), CC BY 4.0 (text) | the cards follow the template's structure; their content is this repository's own results. The upstream clone lives in `data_cache/upstream/` (git-ignored) |

## Data read, never committed

| Data | Licence | Where it lives |
|---|---|---|
| Verifier Challenge Traces v0.1 (`huggingface.co/datasets/jasminexli/verifier-challenge-traces` at `0f53155`) | CC BY 4.0 (dataset card: "Telemetry and labels") | `external_bench/` (git-ignored). Only derived counts and scores are committed |
| NVIDIA H200 NVL current traces (Tom Kimpson, Zenodo record 23521636, DOI 10.5281/zenodo.23521636, v1.0.0) | CC BY 4.0 | `data_cache/kimpson_h200/` (git-ignored), fetched and checked by `benchmarks/public_h200/fetch.py`. Only derived scores are committed |
| H200 GPU Power-Draw Workload Traces, 10 MHz, 5 s (S. Gargiulo and G. Kulp, `huggingface.co/datasets/simgar/h200-power-workload-traces-10MHz_5s` at `bcd3f8d`; arXiv:2609.00309) | CC BY 4.0 | `data_cache/simgar_h200/` (git-ignored): the two feature tables only. Only derived scores are committed |
| Downloaded corpora and source PDFs | their own | `data_cache/` (git-ignored), with checksums recorded in `evidence/` |

## Source documents

The five third-party PDFs that used to be in `packages/silicon/docs/` were removed on 2026-12-16. Their citations,
official locations and SHA-256 digests are in [`packages/silicon/docs/SOURCES.md`](packages/silicon/docs/SOURCES.md).
The structured paraphrases in [`packages/silicon/docs/fetched/`](packages/silicon/docs/fetched/README.md) record
numbers and anchors only, not the authors' prose.
