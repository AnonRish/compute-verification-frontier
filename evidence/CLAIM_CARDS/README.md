# Claim Cards (Phase 3 audit)

| Field | Value |
|---|---|
| Audited commit | `bcfc5e313457d867c30e3139b7e1da39f766444f` |
| Auditor | `epistemic-auditor` agent (not a human review) |
| Date | 2026-12-04 |
| Companion files | `../AUDIT_REPORT.md` (figure table F01-F42, corrections K1-K21), `../CANARY_MATRIX.md` |

## How to read these cards

**Two layers.**
- *Petals*: the five petal ratings (Integrity, Confidentiality, Fidelity, Formally verified, Trust assumptions). The petals belong to the `board/1` page format, which is named in RFC-0012's change log but is not vendored in `packages/contracts`. The petal meanings below are therefore this audit's own reading. They are not copied from a schema.
- *JSON block*: one `claim/1` block per card. `claim/1` comes from RFC-0002 (`packages/contracts/schemas/iproofs/claim/1.schema.json`). It is not RFC-0004/0007, despite CLAUDE.md (see AUDIT_REPORT K8). The JSON uses only that schema's field names.

**Validation.** No `claim/1` validator was run, because this audit runs no code. Each block was checked by hand against the schema:
- required fields, enums and patterns;
- `additionalProperties: false`;
- the `sourceRef` pattern;
- INV-CLAIM-3: every non-"not stated" field has a source at the full `upstream.commit`.

Each block was also parsed as JSON. `upstream.repo` is `local/compute-verification-frontier` because the repository has no remote. That value matches the pattern, but it is not a fetchable repository.

**Copy, do not infer (INV-CLAIM-2).** These systems are this repository's own. Their documentation is the evidence files at the audited commit. Where those files are silent, the field says `not stated`.

### Petal meanings (auditor's reading)

| Petal | Question |
|---|---|
| Integrity | Does an accepted proof or answer imply the stated relation? Established by proof and by adversarial tests of the code that actually runs. |
| Confidentiality | What does the verifier or challenger not learn (zero knowledge, hidden weights), as claimed and established? |
| Fidelity | How closely does the verified computation match the thing it stands for (a production operator, a published construction)? |
| Formally verified | Do machine-checked proofs cover the code that runs, using only `{propext, Classical.choice, Quot.sound}` and 0 `sorry`? |
| Trust assumptions | Is everything that must be trusted stated, kept small, pinned and reproducible? |

Scale: `Met` / `Mostly met` / `Partly met` / `Not met` / `Unverified`.

### Caps (agent duty 3)

| Cap | Condition | Maximum rating |
|---|---|---|
| C-SHA | The petal's backing evidence has no pinned commit | Partly met |
| C-COLD | No un-cherry-picked cold start: no fresh build or clean tree, or not every repetition reported | Partly met |
| C-RT0 | No red-team check at all | Partly met |
| C-RT1 | A red-team check exists, but it was only white-box before the fix, or only the red team's regression re-run by the fixing (blue) side. No isolated re-attack of the code as it now stands (CLAUDE.md rule 6) | Mostly met |

C-RT1 applies to all three cards. **No petal is rated `Met`.**

---

## Card (a): `cvf-lookup` Lean hard-SiLU verifier

**Subject.** `cvf-lookup verify` (`packages/zk-research`, Lean 4.36.0) at `dcc7aee`. The `packages/zk-research/lean` tree (`075eb95b`) is identical at `bcfc5e3`.

**Relation.** Each claimed output code is hard-SiLU (h-swish) of its request code on Q8.8 codes. The table commitment is pinned: `10e8f2f3...c77e`.

**Caps.**
- C-SHA: met. `dcc7aee`, clean (`redteam/phase2c/r01/runs.jsonl`).
- C-COLD: met. Fresh-tar WSL build plus a bit-identical rebuild `d70fdb3a`, and the Phase 2A `lake clean` + build.
- C-RT1: applies. R01 was found by the white-box Phase 2B red team. The fix was re-checked with the red team's regression and mutation harness, but by the fixing agent.

| Petal | Rating | Basis |
|---|---|---|
| Integrity | **Mostly met** | `decision_sound` (at most 2^-128 of challenge triples accepted when any claimed code is wrong), `decision_rejects_zero_mult`, `canonical_unique` and `accepted_unique` are `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` (59/59, `redteam/phase2c/r01/logs/final-axiom-audit.log`). Tests: 0 of 8,083 family mutations and 0 of 58,352 byte flips accepted; 512/512 tamper sweep rejected; R01 FAIL -> PASS `[MEASURED_CPU:Intel64 Family 6 Model 186:dcc7aee]`. Not `Met`: the parser and IO, the OS RNG and the compiler are outside the proof (RESIDUALS.md:51), and the cap C-RT1 applies. |
| Confidentiality | **Not met** | Nothing is hidden, and nothing is claimed hidden. "The verifier reads the request and the claimed output in the clear ... It is not a succinct or zero-knowledge proof system" (`track2_zk/README.md:61`). |
| Fidelity | **Not met** | The proved operator is hard-SiLU on Q8.8 codes, one elementwise op with no model. Against FlashProve-Next's true-SiLU `Elem_f` contract it exceeds the bound by 257x (bf16), 2056x (fp16) and 1.68e7x (fp32) `[SIMULATED_ONLY]` (`redteam/runs/t2-silu-gap.json`). T2-SILU is OPEN; the proof must not be cited for true SiLU. |
| Formally verified | **Mostly met** | 59/59 audited declarations use only the standard three axioms; 0 `sorry` and 0 forbidden tokens in 13 `.lean` files, re-scanned by this audit at `bcfc5e3` `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`. Not `Met`, for three reasons. First, the `verifyCmd` wiring in `Main.lean:142-170` (sets `orderOK := increasing prf`, passes three challenges) is checked by reading only. Second, the oracle does not run the axiom audit. Third, the audit was not re-run on `main` (AUDIT_REPORT F11, F13). |
| Trust assumptions | **Partly met** | The trusted components are stated (`track2_zk/README.md:53-59`; RESIDUALS.md:51): the Lean kernel, compiler and runtime; `IO.getRandomBytes` (`Main.lean:135`); the file parser; the pinned table commitment. The WSL build reproduces bit for bit (`d70fdb3a`). The native Windows build does not: `9fc825d4` at `dcc7aee` vs `e60a8c5c` at `da8fcdf`, with an identical Lean tree, and the second hash is in no log (F17 DOWNGRADED). The byte-level uniqueness of `mult.bin` is not proved. |

```json
{
  "schema": "claim/1",
  "system": "cvf-lookup",
  "configuration": "hswish-q8-8-lean-verifier",
  "card_version": 1,
  "upstream": {"repo": "local/compute-verification-frontier", "commit": "bcfc5e313457d867c30e3139b7e1da39f766444f"},
  "claim_class": "other/exact-match/other",
  "relation": "Every claimed output code equals hard-SiLU (h-swish) of its request code on Q8.8 codes, as looked up in the canonical 65,536-entry table whose commitment is pinned (10e8f2f3c623492e7df746dc98ab8e012d0840c10f0bb54c535a5aa6f8d4c77e). Only canonical proofs are accepted: rows strictly increasing and every multiplicity at least 1.",
  "relation_formal": "packages/zk-research/lean/ZkResearch/Verifier.lean@bcfc5e313457d867c30e3139b7e1da39f766444f",
  "security": {
    "notion": {"kind": "soundness", "verifier": "Lean 4 executable `cvf-lookup verify`; it prints YES exactly when the proved pure function `decision` returns true (that wiring is read, not proved)"},
    "level": "If any claimed output code differs from hard-SiLU of its request code, then for every proof and every framing, the pure function decision accepts at most a 2^-128 fraction of the p^3 challenge triples (p = 2^64 - 2^32 + 1).",
    "model": {"assumption": "the three challenges are uniform in F_p, drawn by rejection sampling from IO.getRandomBytes (the OS random source is not modelled)", "adversary": "not_stated"},
    "setup": "not_stated"
  },
  "zero_knowledge": {"claimed": false, "hidden": "nothing", "not_hidden": "request codes, claimed output codes and the proof's multiplicities", "status": "neither"},
  "assumptions": [
    "the Lean 4.36.0 kernel, compiler and runtime are correct",
    "the parser and file reading in Main.lean are correct (the theorem holds for every parsed proof)",
    "the OS random source behind IO.getRandomBytes is uniform",
    "the pinned table commitment is the canonical hard-SiLU table"
  ],
  "coverage": {
    "phase": "not_stated",
    "unit": "request",
    "tokens_covered": "every code in the request file (tested with n = 512, 4,096 and 65,536 codes)",
    "operations": "one elementwise hard-SiLU (h-swish) lookup on Q8.8 codes; no other model operation",
    "policy": {"kind": "exact_match", "detail": "each claimed code must equal hswish of its request code exactly"}
  },
  "binding": {"statement": "The verifier checks that meta.txt names the pinned canonical table commitment and that the command line passes the same commitment (commitmentOK). No binding to model weights, hardware, runtime or session is claimed."},
  "residual": [
    "hard-SiLU is not SiLU: 257x (bf16) to 1.68e7x (fp32) over FlashProve-Next's Elem_f bound [SIMULATED_ONLY]; T2-SILU OPEN",
    "the executable path (parser, IO, verifyCmd wiring, compiler, OS RNG) is not proved",
    "byte-level uniqueness of mult.bin (u32 decoding) is not proved",
    "not zero-knowledge and not succinct",
    "the R01 fix was not re-attacked by an isolated red team",
    "the native Windows build is not bit-reproducible"
  ],
  "availability": "research",
  "quality_gap": [
    {"metric": "maximum excess of the accepted hard-SiLU output over FlashProve-Next's Elem_f true-SiLU bound, bf16 store", "value": "257x [SIMULATED_ONLY]", "source": "evidence/redteam/runs/t2-silu-gap.json@bcfc5e313457d867c30e3139b7e1da39f766444f"}
  ],
  "sources": {
    "claim_class": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "relation": "evidence/redteam/phase2c/r01/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "relation_formal": "packages/zk-research/lean/ZkResearch/Verifier.lean@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "security.notion": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "security.level": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "security.model": "packages/zk-research/lean/Main.lean@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "zero_knowledge": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "assumptions": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "coverage": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "binding": "packages/zk-research/lean/Main.lean@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "residual": "evidence/redteam/RESIDUALS.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "availability": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "quality_gap": "evidence/redteam/runs/t2-silu-gap.json@bcfc5e313457d867c30e3139b7e1da39f766444f"
  },
  "reviewed_by": [
    {"handle": "epistemic-auditor", "organisation": "compute-verification-frontier Phase 3 audit (agent)", "date": "2026-12-04", "card_version": 1}
  ]
}
```

---

## Card (b): `cp_verify` differential and sanitizer bridge

**Subject.** FlashProve `cp_verify` at `9e2bdd8`, built in WSL Ubuntu 26.04 with g++ 15.2.0 (SHA-256 `55eed802...ad3b`, `track2_zk/bridge/build.json`). Around it sit:
- the Lean model of its lookup tie (`packages/zk-research/lean/ZkResearch/CpTie.lean`);
- the differential harness (`diff_cp.py`) against `cp_ref`;
- the T1c mutation campaign;
- the T1d sanitizer builds.

**Caps.**
- C-SHA: partial. T1c records are tagged `7f739e4` / `2660d3d`; the Phase 2C diff is at `dcc7aee`; T1d has no workspace commit.
- C-COLD: met for T1d (four fresh builds, one at a time, all reported). Not shown for cp_verify itself (one build).
- C-RT1: applies. T1c was the white-box Phase 2B red team.

| Petal | Rating | Basis |
|---|---|---|
| Integrity | **Partly met** | Tested only, never proved. T1c: 6,580 of 6,580 mutated inputs rejected with `NO:` `[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4/2660d3d; FlashProve 9e2bdd8]` (`redteam/runs/t1c/cp.jsonl`). The stored example is accepted 5/5 times and 6/6 mutations are rejected. The y-sweep rejects 511 of 512 candidate next tokens and accepts the stored one (`track2_zk/bridge/ysweep.json`). T1d: 0 sanitizer reports and 0 verdict divergences on 121 inputs (gcov: 9) `[MEASURED_CPU:Intel64 Family 6 Model 186:FlashProve 9e2bdd8; workspace commit not recorded]`. FlashProve itself says nothing is proved of the C++ verifier (quoted at `track2_zk/README.md:63`). |
| Confidentiality | **Unverified** | FlashProve's zero-knowledge and weight-hiding statements were neither tested nor re-checked here. The bridge exercised soundness only. The `cp_verify` banner statements are FlashProve's and "nothing here checks them" (`track2_zk/README.md:250`). |
| Fidelity | **Partly met** | The Lean `CpTie` model and `cp_ref` agree on 20,000/20,000 E operations and 1,203/1,203 tie instances `[MEASURED_CPU:Intel64 Family 6 Model 186:dcc7aee]` (`redteam/phase2c/r01/diff_cp.json`). But `cp_ref` is FlashProve's E arithmetic plus this repo's own transcription of the tie equations, not `cp_verify`'s code path. Non-canonical inputs were not compared. The model leaves out the transcript, commitments, sumchecks, theta and masks (`track2_zk/README.md:59`). 34 mutated tie inputs were accepted by both sides (`accepted_mutated.json`). |
| Formally verified | **Not met** | Nothing about `cp_verify`'s C++ is proved. Only the Lean model of the tie is: `cpTie_sound_E3`, `cpTie_count_le` and `cpTie_iff_lookup` are `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` "about the model, not about the C++ code" (`track2_zk/README.md:48`). |
| Trust assumptions | **Partly met** | The trusted parts are stated (`track2_zk/README.md:53-63`): the C++ verifier follows FlashProve's protocol (rests on tests); the no-wrap claim at `vf_lookup_argument.h:129`; the unmodelled transcript and commitments; g++ 15.2.0. The binary hash is pinned, and the Phase 2C stock binary matches Phase 2B. The three `-Wdangling-reference` warnings were cleared only on the executed inputs, and the `cp_ref` transcription is trusted. |

```json
{
  "schema": "claim/1",
  "system": "cvf-cp-bridge",
  "configuration": "flashprove-9e2bdd8-cp-verify-wsl",
  "card_version": 1,
  "upstream": {"repo": "local/compute-verification-frontier", "commit": "bcfc5e313457d867c30e3139b7e1da39f766444f"},
  "claim_class": "other/exact-match/other",
  "relation": "FlashProve cp_verify at 9e2bdd8, built in WSL with g++ 15.2.0 (SHA-256 55eed8029abb2931e0ef0e1095382891d1c44a707ad899655a5f8b33d874ad3b), accepts FlashProve's stored example and rejected every tested mutation of it; separately, a Lean model of cp_verify's lookup tie is proved sound over E = F_p[x]/(x^3 - 2) and agrees byte for byte with a C++ reference on the tested inputs. Tested only for the C++ code.",
  "relation_formal": "packages/zk-research/lean/ZkResearch/CpTie.lean@bcfc5e313457d867c30e3139b7e1da39f766444f",
  "security": {
    "notion": {"kind": "other", "verifier": "FlashProve cp_verify (C++, tested only); the Lean CpTie model (proved, model only)"},
    "level": "Lean model only: if a key is neither a table row nor a padding key, at most #places of the p^3 challenges pass, which is at most 2^-128 of E for at most 2^63 places. cp_verify's own printed account (FlashProve's statement, not checked here): proof of work: up to 32 bits counted in 38 rounds; with it the least round has 128.00 bits, without it 96.23 bits.",
    "model": {"assumption": "not stated", "adversary": "not_stated"},
    "setup": "not_stated"
  },
  "zero_knowledge": {"claimed": "not stated", "hidden": "not stated", "not_hidden": "not stated", "status": "not_stated"},
  "assumptions": [
    "cp_verify's C++ code follows the protocol that FlashProve's Lean verifier checks (FlashProve: this rests on tests)",
    "cp_ref's transcription of the tie equations matches cp_verify's",
    "g++ 15.2.0 compiles cp_verify.cpp correctly; the -Wdangling-reference warnings at lin_frame.h:176 are false positives on the executed paths",
    "the no-wrap claim at vf_lookup_argument.h:129 (the model counts keys over Nat)"
  ],
  "coverage": {
    "phase": "not_stated",
    "unit": "other",
    "tokens_covered": "FlashProve's one stored example; y-sweep over 512 candidate next tokens",
    "operations": "cp_verify's full check on the stored example (tested); the Lean model covers only the lookup tie",
    "policy": {"kind": "exact_match", "detail": "only the stored next token is accepted; the other 511 are rejected with NO: reply-differs"}
  },
  "binding": "not stated",
  "residual": [
    "nothing about the C++ verifier is proved",
    "the differential is against cp_ref (FlashProve E arithmetic plus this repo's tie transcription), not against cp_verify's code path; non-canonical inputs not compared",
    "the transcript, commitments, sumchecks, theta and masks are not modelled",
    "zero-knowledge and weight hiding not tested here",
    "the sanitizer runs covered 121 inputs (gcov: 9), not the 6,580 of T1c"
  ],
  "availability": "research",
  "sources": {
    "claim_class": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "relation": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "relation_formal": "packages/zk-research/lean/ZkResearch/CpTie.lean@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "security.notion": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "security.level": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "assumptions": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "coverage": "evidence/track2_zk/bridge/ysweep.json@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "residual": "evidence/redteam/RESIDUALS.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "availability": "evidence/track2_zk/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f"
  },
  "reviewed_by": [
    {"handle": "epistemic-auditor", "organisation": "compute-verification-frontier Phase 3 audit (agent)", "date": "2026-12-04", "card_version": 1}
  ]
}
```

---

## Card (c): DRSample vs `drsample+brg` (overlay) vs `drsample+brg-replace` (pebbling)

**Subject.** `cvf-pebbling` / `pebble_bench` at `c36ebe1`. The crate tree (`b67d8a6f`) is identical at `bcfc5e3`. Three graphs, n = 2^16, SHA-256 labels:
- `drsample` (plain DRSample);
- `drsample+brg`, an overlay of indegree 3;
- `drsample+brg-replace`, indegree 2, which keeps only the reference code's structure.

**Caps.**
- C-SHA: met for the rebench (header `c36ebe1`); not met for `cargo_test_1.log` and the R02 run log (no commit recorded).
- C-COLD: met. Clean `git archive` build, and both 1,000-challenge repetitions are reported. The noisy 100-challenge run is kept too.
- C-RT1: applies. T3-CLAIRVOYANT was found by the Phase 2B red team; the fix was checked with its R02 regression, run by the blue side.

| Petal | Rating | Basis |
|---|---|---|
| Integrity | **Partly met** | R02 is CLOSED. Challenges come from SHA-256("cvf-pebbling challenge seed v2" \|\| 32-byte OS-CSPRNG nonce), drawn after the kept set is hashed. All 54 answers are correct, each with a distinct seed `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`. A prover that pre-knows the seed recomputes 0 labels; on fresh challenges it recomputes 1,370-2,032 per challenge (`r02/cargo_test_1.log`, commit not logged). Not more than `Partly met` because: it is a single process; there is no two-party protocol or Merkle commitment; `replay` still accepts an explicit seed; and the two adversaries (spaced, greedy) are heuristics, not a lower bound (RESIDUALS.md:52). |
| Confidentiality | **Not met** | No confidentiality property is claimed or provided. |
| Fidelity | **Not met (overlay) / Partly met (replace)** | The overlay is architecturally different from the reference `index_alpha`, which replaces the edge (indegree 2) (`PROVENANCE.md:42-59`). The replace variant keeps that structure but uses a bijective bit reversal and a SHA-256 sampler, deliberately not reproducing the reference's defects (`[SIMULATED_ONLY]`, F25). The paper's text was never read (HTTP 403), and the reference C was never compiled. Measured best-vs-best at the 1/4 budget: overlay 1.81x and replace 0.79x, so the replace variant is cheaper than plain DRSample `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`. The earlier 5.0x-7.4x (`6880328`) and 1.37x (Phase 2B) are SUPERSEDED. |
| Formally verified | **Not met** | No machine-checked statement exists about the graphs, the pebbling cost or the challenge flow. |
| Trust assumptions | **Partly met** | Stated in RESIDUALS.md (R02, BRG, GPU/HBM rows) and in `PROVENANCE.md`. Pinned to `c36ebe1`, with a cold build. However: the `pebble_bench` binary `0dad91a4` was not kept, and Windows builds are not bit-reproducible; the attribution of the reference repository rests on its name and commit author; all memory figures are CPU-process figures (GPU/HBM `OPEN_UNTESTED_ON_GPU`); parallel-recompute latency is `NOT_RUN`. |

```json
{
  "schema": "claim/1",
  "system": "cvf-pebbling",
  "configuration": "drsample-brg-overlay-vs-replace-c36ebe1",
  "card_version": 1,
  "upstream": {"repo": "local/compute-verification-frontier", "commit": "bcfc5e313457d867c30e3139b7e1da39f766444f"},
  "claim_class": "other/other/other",
  "relation": "A prover that keeps only a fraction 1/d of the n = 2^16 SHA-256 labels of a DRSample, DRSample+BRG overlay (indegree 3) or DRSample+BRG replace (indegree 2) graph must recompute labels to answer challenges drawn from a fresh OS-CSPRNG nonce after its kept set is committed; the benchmark reports labels recomputed per challenge for spaced and greedy space-saving provers.",
  "relation_formal": "not stated",
  "security": {
    "notion": {"kind": "other", "verifier": "pebble_bench answer, single process; every answer label is checked (54/54 correct)"},
    "level": "not stated",
    "model": {"assumption": "challenges are SHA-256('cvf-pebbling challenge seed v2' || 32-byte OS-CSPRNG nonce), with the nonce drawn only after the kept set is hashed", "adversary": "not_stated"},
    "setup": "not_stated"
  },
  "zero_knowledge": {"claimed": "not stated", "hidden": "not stated", "not_hidden": "not stated", "status": "not_stated"},
  "assumptions": [
    "single process: the commitment is the kept set hashed before the nonce exists; there is no two-party protocol and no Merkle commitment",
    "the spaced and greedy heuristics stand in for the best space-saving prover; no lower bound is proved",
    "CPU process memory only; GPU/HBM behaviour is untested"
  ],
  "coverage": {
    "phase": "not_stated",
    "unit": "other",
    "tokens_covered": "not applicable: graph labels, n = 2^16, 1,000 challenges per answer, 2 repetitions",
    "operations": "SHA-256 label computation on DRSample, DRSample+BRG overlay and DRSample+BRG replace graphs",
    "policy": {"kind": "other", "detail": "labels recomputed per challenge (hashes.mean); best of spaced and greedy at each budget 1/d"}
  },
  "binding": "not stated",
  "residual": [
    "the overlay variant is not the reference construction; the paper's text was not read and the reference C was not compiled",
    "the replace variant shows no penalty at the 1/4 budget (0.79x of plain DRSample) [MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]",
    "no two-party protocol or Merkle commitment; explicit replay seeds still accepted",
    "GPU/HBM pebbling OPEN_UNTESTED_ON_GPU; parallel-recompute latency NOT_RUN",
    "the 1.66x-1.96x bracket for the overlay is the two per-repetition ratios, not a confidence interval"
  ],
  "availability": "research",
  "quality_gap": [
    {"metric": "best-vs-best labels recomputed vs plain DRSample at budget 1/4, overlay variant", "value": "1.81x (repetitions 1.66x and 1.96x) [MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]", "source": "evidence/redteam/phase2c/r02/rebench_16_c1000.out.txt@bcfc5e313457d867c30e3139b7e1da39f766444f"},
    {"metric": "best-vs-best labels recomputed vs plain DRSample at budget 1/4, replace variant", "value": "0.79x (repetitions 0.70x and 0.87x) [MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]", "source": "evidence/redteam/phase2c/r02/rebench_16_c1000.out.txt@bcfc5e313457d867c30e3139b7e1da39f766444f"}
  ],
  "sources": {
    "relation": "packages/zk-research/crates/pebbling/PROVENANCE.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "security.notion": "evidence/redteam/phase2c/r02/rebench_16_c1000.out.txt@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "security.model": "packages/zk-research/crates/pebbling/PROVENANCE.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "assumptions": "evidence/redteam/RESIDUALS.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "coverage": "evidence/redteam/phase2c/r02/rebench.py@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "residual": "evidence/redteam/RESIDUALS.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "availability": "evidence/redteam/phase2c/README.md@bcfc5e313457d867c30e3139b7e1da39f766444f",
    "quality_gap": "evidence/redteam/phase2c/r02/rebench_16_c1000.out.txt@bcfc5e313457d867c30e3139b7e1da39f766444f"
  },
  "reviewed_by": [
    {"handle": "epistemic-auditor", "organisation": "compute-verification-frontier Phase 3 audit (agent)", "date": "2026-12-04", "card_version": 1}
  ]
}
```

## Summary of ratings

| Card | Integrity | Confidentiality | Fidelity | Formally verified | Trust assumptions |
|---|---|---|---|---|---|
| (a) cvf-lookup hard-SiLU verifier | Mostly met | Not met | Not met | Mostly met | Partly met |
| (b) cp_verify bridge | Partly met | Unverified | Partly met | Not met | Partly met |
| (c) pebbling, overlay vs replace | Partly met | Not met | Not met (overlay) / Partly met (replace) | Not met | Partly met |

What would raise a rating:
- **Toward `Met`, for any card:** an isolated red team re-attacks the code as it now stands, reading only public interfaces (CLAUDE.md rule 6).
- **(a) Formally verified:** a proof, or a pinned and audited extraction, of the `verifyCmd` path; plus an axiom audit run by the oracle on every change.
- **(b) Formally verified:** any machine-checked statement about the C++ verifier itself.
- **(c) Fidelity:** reading the paper and fixing which construction it specifies.
- **(c) Integrity:** a two-party protocol with a checkable commitment.