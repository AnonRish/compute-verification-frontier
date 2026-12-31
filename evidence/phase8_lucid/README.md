# evidence/phase8_lucid: TPoW-v1 and the joint profile on CPU (Phase 8)

What the code is and what it leaves open: [`benchmarks/lucid_studio/README.md`](../../benchmarks/lucid_studio/README.md).
No GPU has run any of it.

| File | What it is |
|---|---|
| `tpow_vectors.json` | `python -I benchmarks/lucid_studio/tpow_v1.py check --out ...`: every field of Lucid's `tpow-tiny.json` and `tpow-v1.json` (`autoresearch-challenge-tpow` `7a440d1`, SHA-256 pinned in `benchmarks/lucid_studio/vectors/pins.json`) recomputed from the specification. The file records its own commit, tag and script SHA-256 |
| `logs/pytest_lucid_studio.log` | `python -m pytest -v -p no:cacheprovider benchmarks/lucid_studio/tests` at `99f47ad`: 51 passed. `logs/pytest_lucid_studio_803571a.log` is the same at `803571a` (51 passed), before the citation rewording of `99f47ad` |
| `beacon_check.json` (Phase 18) | `python -I benchmarks/lucid_studio/beacon.py check --out ...` at `cb275dc`: the signatures of six rounds verify, five of drand's quicknet and one from the tests of drand's own client. The file records no commit or time; `beacon_check.run2_9830534.json`, the same check at `9830534`, records both. Upstream lists the check as open (`docs/SECURITY-REVIEW.md:253` at `7a440d1`, finding M2: "Low, open"). One is the round that picks the prompts of Inference Proofs' Level 1, whose own tools check its hash and not its signature `[MEASURED_CPU:Intel64 Family 6 Model 186:cb275dc]` |
| `logs/pytest_lucid_studio_cb275dc.log` (Phase 18) | the same tests with the beacon's and the outside tree vectors: 94 passed `[MEASURED_CPU:Intel64 Family 6 Model 186:cb275dc]`. `logs/pytest_lucid_studio_9830534.log` names every test: 95 passed `[MEASURED_CPU:Intel64 Family 6 Model 186:9830534]` |
| `logs/tpow_vectors.log` | The console output of the vector check at `803571a`: both files PASS (`tpow_v1.py` is unchanged since) |
| `runs/` | Where `scripts/run_lucid_studio.sh` and `scripts/run_lucid_lab.sh` write by default, one folder per run (`studio-<UTC>-<host>`, `lab-<UTC>-<host>`). It holds only its README: neither kit has run |

**What the tests cover.**
- **The RFC 6962 tree.** `joint_profile.py` follows RFC 6962 section 2.1 for the tree and RFC 9162 section 2.1.3 (verifying an inclusion proof) for path checks. It is checked against its own definition:
  the root of every tree from 1 to 19 leaves plus 31, 32, 33 and 100, and every inclusion path of those trees. No
  third-party known-answer roots were found on this machine at the time. Since Phase 18 it is also checked against 9 roots
  and 98 inclusion cases of transparency-dev/merkle (`benchmarks/lucid_studio/vectors/rfc6962.json`): all agree. They showed
  one gap: a hash that is not 32 bytes was not refused. It is now. The run that showed it was not logged. No joint epoch could reach it.
- **What a path does not bind.** An inclusion path does not bind the tree size: a test records that property. The
  joint claim binds `n` instead, because it is signed.
- **Dishonest epochs.** Each test changes one thing against the honest epoch, and the verifier gives zero credit:
  - faked units;
  - dropped instances;
  - edited memory openings (5 kinds);
  - openings for other indices;
  - memory from another epoch;
  - a claim edited after signing;
  - another signing key, when a key is pinned;
  - four malformed openings.

**Tags.** The vector check and the tests are `[MEASURED_CPU:<processor>:<commit>]`, at the commit each file
records. The signing key in the tests is an Ed25519 test key standing in for an attested key `[SIMULATED_ONLY]`.
