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

> **Auditor note (2026-12-31, at `20b72a1`).** The card above stays as written; no rating changes. Out of date:
> - "the native Windows build is not bit-reproducible", here and under Trust assumptions: with fixed link settings two folders on one machine now give the same `cvf-lookup.exe`, and without them they still differ (`../phase20_runs/windows_builds.run3.log`) `[MEASURED_CPU:6736122]`.
> - "the audit was not re-run on `main`": CI audited the core package on `main` at `9e2251c` (427 of 427) and `9830534` (431 of 431), three axioms only (`../track2_zk/compose_ci_9830534.log`).
> - "the R01 fix was not re-attacked by an isolated red team", and the C-RT1 line: the Phase 4 black-box run attacked this binary at `7dcf6cd` and found no break (`../redteam/phase4/REDTEAM_REPORT_PHASE4.md:59-70`). It was isolated by instruction only, so the cap is now C-RT2, with the same maximum.
> - In the introduction to these cards, "the repository has no remote": it is public now (`../SAIF_PILOT_BRIEF.md:151`).
>
> New: a run without weights with the program's SHA-256 inside the trace (`../phase20_runs/lookup_trace/`). Still true: Fidelity **Not met** (hard-SiLU is not SiLU; for SiLU cite card (d)), and `verifyCmd` is read, not proved. Not checked here: whether the oracle runs the axiom audit.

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

> **Auditor note (2026-12-31, at `20b72a1`).** The card above stays as written; no rating changes. Nothing in the relation, the coverage or the residuals is out of date: the model still leaves out the transcript, commitments, sumchecks, theta and masks. Two things are new:
> - C-RT1 ("only white-box") is out of date: the Phase 4 black-box run attacked `cp_verify` at `7dcf6cd` and found no break (`../redteam/phase4/REDTEAM_REPORT_PHASE4.md:72-90`). It was isolated by instruction only, so the cap is C-RT2, with the same maximum.
> - The card is about FlashProve `9e2bdd8`. Later Lean files model other gaps of FlashProve 0.16.0 and 0.20.0 (`../../packages/zk-research/README.md:33-48`). None of them is about the C++ of `cp_verify`, so "Formally verified: Not met" stands.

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

> **Auditor note (2026-12-31, at `20b72a1`).** The card above stays as written; no rating changes. Out of date:
> - "Windows builds are not bit-reproducible": with fixed link settings two folders on one machine now give the same `pebble_bench.exe` (`../phase20_runs/windows_builds.run3.log`) `[MEASURED_CPU:6736122]`. The old binary `0dad91a4` is still lost.
> - C-RT1: the Phase 4 black-box run attacked `pebble_bench` at `7dcf6cd` and found no break (`../redteam/phase4/REDTEAM_REPORT_PHASE4.md:91`). It was isolated by instruction only: C-RT2, the same maximum.
>
> Still true for this crate: no two-party protocol, no Merkle commitment, no GPU run, and parallel recompute `NOT_RUN`. The Merkle trees, the session timed by the verifier and the two T4 runs of 25 December (`../benchmarks/verification_arena/README.md:28, 30`) belong to the arena, which is other code; they don't raise this card.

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

---

## Phase 4 / Step 5 cards (2026-12-09)

| Field | Value |
|---|---|
| Audited commit | `3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158` |
| Auditor | `epistemic-auditor` agent, Step 5 (not a human review) |
| Companion | `../AUDIT_REPORT.md`, section "Phase 4 / Step 5 audit" (F43-F75, K22-K33, A6-A9) |
| Cards (a)-(c) | Unchanged. Read them with K27 and K28: T2-SILU and the byte-level uniqueness gap are closed for `cvf-bf16` only. For `cvf-lookup` (card (a)) both remain as stated |

The method is the same as above:
- the petal meanings and the four caps C-SHA, C-COLD, C-RT0 and C-RT1 are unchanged;
- each JSON block was hand-checked against `claim/1` and parsed as JSON;
- every source is a file at the full `upstream.commit`.

Two caps are added for Phase 4:

| Cap | Condition | Maximum rating |
|---|---|---|
| C-RT2 | A red-team check of the code as it now stands exists and was black-box. But isolation was by instruction only (a full git worktree and a self-kept read log), not enforced by the OS | Mostly met |
| C-FAIL | An audit finding with verdict FAIL contradicts the petal's claim, and the defect is not yet fixed and re-checked | Partly met |

**No petal is rated `Met`.**

---

## Card (d): `cvf-bf16` Lean true-SiLU bf16 lookup verifier

**Subject.** `cvf-bf16 verify` (`packages/zk-research`, Lean 4.36.0; the `real/` package uses Mathlib `fc4f59e5`) at `1e45a37`. The `packages/zk-research` tree (`b4ca2cc6`) is identical at `3ab2ea5`. Binaries:
- Linux: `cc4c171e...` (two bit-identical WSL builds from a `git archive` of `1e45a37`);
- Windows: the `main` build `701dccc9...` (`c0b0c73`), which the Step 4.4 red team attacked.

**Relation.** Each claimed output code equals the pinned table's entry for its request code. The table file's SHA-256 is `141dd709...3146`. The table is proved to be within 2^-8 abs(silu) + 2^-120 of the real SiLU for every finite bf16 code, with fixed NaN and infinity outputs.

**Caps.**
- C-SHA: met. `1e45a37`, clean (`track4_bf16/runs.jsonl`). The red team ran at `7dcf6cd`, against binaries pinned by SHA-256.
- C-COLD: met for the code under test:
  - a clean core build on Windows;
  - two fresh WSL core builds, bit-identical;
  - a clean `real/` build in 5 logged batches;
  - every battery repetition reported.

  Mathlib itself was not rebuilt; that point is scored under Trust assumptions.
- C-RT2: applies. The black-box red team reported NO BREAK FOUND (`redteam/phase4/REDTEAM_REPORT_PHASE4.md:18, 34-57`), with isolation by instruction only.

| Petal | Rating | Basis |
|---|---|---|
| Integrity | **Mostly met** | **Proved.** `decideBytes_sound` (a claim that differs from the table is accepted on at most 2^-128 of the challenge triples), `decideBytes_true_silu` and `decideBytes_rejects_zero_mult` are `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` (AUDIT_REPORT F45, F47).<br>**Tested** at `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` (F50), with nothing accepted that should not be:<br>- controls 10/10 as expected;<br>- tamper 512/512 rejected;<br>- 8,576 exhaustive bit flips and 4,096 sampled ones;<br>- 8,207 family mutations.<br>**Red team**, `[MEASURED_CPU:Intel64 Family 6 Model 186:7dcf6cd]`: a 65,536-code mpmath audit of the table plus 62 decoder and malleability cases, no break.<br>**Not `Met`:** the `verifyCmd` wiring, `readBinFile`, `IO.getRandomBytes` and the compiler are not proved; C-RT2 applies |
| Confidentiality | **Not met** | Nothing is hidden, and nothing is claimed hidden. The verifier reads the request and claim codes in the clear and recomputes every distinct row, so it is neither zero-knowledge nor succinct |
| Fidelity | **Mostly met** | The proved operator is the real SiLU, x/(1+exp(-x)) over the reals, on every bf16 code. The bound is FlashProve-Next's silu `Elem_f` (u = 2^-8, eta = 2^-120), with max ratio <= 0.996104 `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` and 0 of 65,280 finite codes over the bound `[SIMULATED_ONLY]` (F48).<br>**Not `Met`:**<br>- it covers one elementwise operation in one precision, with no model;<br>- RMSNorm is NOT_RUN;<br>- FlashProve-Next's composite contract beyond the silu row is not covered |
| Formally verified | **Mostly met** | Core 184/184, `main` 1/1 and real 558/558 declarations use only the three standard axioms. The re-scan found 0 forbidden tokens in the 41 tracked `.lean` files. The end-to-end theorem is about the raw bytes the executable decodes (F45-F47).<br>**Not `Met`:**<br>- `verifyCmd`'s mapping of `decideBytes = true` to YES is established by reading the code (`CvfBf16.lean:62-80`), not by proof;<br>- the oracle does not run the axiom audit (A2);<br>- the audit was not re-run on `main` (it holds by tree identity) |
| Trust assumptions | **Partly met** | The trusted components are stated (`track4_bf16/README.md:229-236, 455-466`): the Lean kernel, compiler and runtime; the Mathlib build; `readBinFile`; the OS random source; and the pinned table hash. The Linux core build reproduces bit for bit.<br>**But:**<br>- Windows builds do not reproduce (A3), and the red team attacked a Windows build;<br>- `real/` was built only on Windows, against cached Mathlib oleans (F54);<br>- the A4 trace records no executable hash (F52) |

```json
{
  "schema": "claim/1",
  "system": "cvf-bf16",
  "configuration": "bf16-true-silu-lean-verifier",
  "card_version": 1,
  "upstream": {"repo": "local/compute-verification-frontier", "commit": "3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"},
  "claim_class": "other/exact-match/other",
  "relation": "Every claimed output code equals the pinned bf16 SiLU table's entry for its request code (table file SHA-256 141dd7093219d834ad26b47616bf3cb7c5205f9949370d075305e2aeef6a3146). The table is proved to satisfy, for every finite bf16 code x, |T(x) - silu(x)| <= 2^-8 |silu(x)| + 2^-120 with silu(x) = x/(1+exp(-x)) over the reals, and maps NaN to 0x7FC0, +Inf to +Inf and -Inf to -0. Only the canonical byte encoding of a proof with strictly increasing rows and positive multiplicities is accepted.",
  "relation_formal": "packages/zk-research/real/lean/ZkReal/Theorem.lean@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
  "security": {
    "notion": {"kind": "soundness", "verifier": "Lean 4 executable cvf-bf16 verify; it prints YES exactly when the proved pure function decideBytes returns true (that wiring is read, not proved)"},
    "level": "If the claim bytes are not the canonical encoding of the table applied to the request codes, then for every proof and every framing, decideBytes accepts at most a 2^-128 fraction of the p^3 challenge triples (p = 2^64 - 2^32 + 1).",
    "model": {"assumption": "the three challenges are uniform in F_p, drawn by rejection sampling from IO.getRandomBytes (the OS random source is not modelled)", "adversary": "not_stated"},
    "setup": "not_stated"
  },
  "zero_knowledge": {"claimed": false, "hidden": "nothing", "not_hidden": "request codes, claimed output codes and the proof's multiplicities", "status": "neither"},
  "assumptions": [
    "the Lean 4.36.0 kernel, compiler and runtime are correct",
    "the Mathlib build used by real/ (fc4f59e5, oleans from the downloaded cache) is the checked one",
    "IO.FS.readBinFile returns the file's bytes, and verifyCmd passes them and three sampled challenges to decideBytes unchanged (code reading only)",
    "the OS random source behind IO.getRandomBytes is uniform and independent",
    "the pinned table hash is the hash of the proved table"
  ],
  "coverage": {
    "phase": "not_stated",
    "unit": "request",
    "tokens_covered": "every code in the request file (tested with n = 64, 512, 4,096 and 65,536 codes)",
    "operations": "one elementwise SiLU lookup on bf16 codes; no other model operation (RMSNorm NOT_RUN)",
    "policy": {"kind": "exact_match", "detail": "each claimed code must equal the pinned table's entry for its request code exactly; the table itself is within FlashProve-Next's silu Elem_f bound"}
  },
  "binding": {"statement": "decideBytes checks that the command-line commitment and the proof's commitment both equal the pinned SHA-256 of the table file. No binding to model weights, hardware, runtime or session is claimed."},
  "residual": [
    "the executable path (readBinFile, the verifyCmd wiring, the compiler, the OS RNG) is not proved",
    "one elementwise operation in one precision; RMSNorm and any model-level relation NOT_RUN",
    "not zero-knowledge and not succinct",
    "real/ built only on Windows against cached Mathlib oleans; Windows binaries not bit-reproducible (A3)",
    "red-team isolation by instruction only (C-RT2); the oracle runs no axiom audit (A2)",
    "the A4 verify-without-weights trace records no executable hash"
  ],
  "availability": "research",
  "quality_gap": [
    {"metric": "max over finite bf16 codes of |T(x) - silu(x)| / (2^-8 |silu(x)| + 2^-120), FlashProve-Next silu Elem_f bound", "value": "<= 0.996104 [LEAN_PROVED:propext,Classical.choice,Quot.sound]; 0.99610390 numeric [SIMULATED_ONLY]", "source": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"}
  ],
  "sources": {
    "claim_class": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "relation": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "relation_formal": "packages/zk-research/real/lean/ZkReal/Theorem.lean@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.notion": "packages/zk-research/lean/CvfBf16.lean@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.level": "packages/zk-research/lean/ZkResearch/Bf16Verifier.lean@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.model": "packages/zk-research/lean/CvfBf16.lean@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "zero_knowledge": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "assumptions": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "coverage": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "binding": "packages/zk-research/lean/ZkResearch/Bf16Verifier.lean@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "residual": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "availability": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "quality_gap": "evidence/track4_bf16/t2_silu_gap_bf16.json@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"
  },
  "reviewed_by": [
    {"handle": "epistemic-auditor", "organisation": "compute-verification-frontier Phase 4 Step 5 audit (agent)", "date": "2026-12-09", "card_version": 1}
  ]
}
```

> **Auditor note (2026-12-31, at `20b72a1`).** The card above stays as written; no rating changes. Out of date:
> - "`real/` built only on Windows against cached Mathlib oleans": WSL built every module of `real/` from source at `620aa79` (`../phase4_expsig/README.md`), and CI built and audited it on Linux at `cb275dc`, 2,701 of 2,701 declarations (`../phase4_trig/ci_real_cb275dc.log`). Mathlib itself still comes prebuilt.
> - "the audit was not re-run on `main`": see that log, and for the core 431 of 431 at `9830534` (`../track2_zk/compose_ci_9830534.log`). The counts 184 and 558 are of `1e45a37`.
> - "Windows binaries not bit-reproducible (A3)": with fixed link settings two folders on one machine give the same `cvf-bf16.exe` (`../phase20_runs/windows_builds.run3.log`) `[MEASURED_CPU:6736122]`.
> - "the A4 verify-without-weights trace records no executable hash" was **wrong when it was written**, and the error was this auditor's (F52, corrected as F193): `../track4_bf16/wsl/run1/trace.json` and `run2/trace.json` hold `cc4c171e...` since `fb89b73`. Only the trace of `cvf-lookup` had none.
>
> Still true: one elementwise operation, RMSNorm `NOT_RUN`, `verifyCmd` read and not proved, red-team isolation by instruction only. Tables for exp, sigmoid, cos and sin exist beside this one and are outside the card's relation. Not checked here: whether the oracle runs the axiom audit.

---

## Card (e): `cvf-bf16` wire format: u32 little-endian decoders and canonical order

**Subject.** The core package at `1e45a37`, with no Mathlib: `packages/zk-research/lean/ZkResearch/Bytes.lean`, and the framing and order checks inside `decideBytes` (`ZkResearch/Bf16Verifier.lean`). The tree is identical at `3ab2ea5`. The scope is `cvf-bf16` only. `cvf-lookup` still parses text formats with unproved code, so its R01 residual on byte-level uniqueness is unchanged.

**Relation.** There are four binary inputs:
- `request.bin` and `claimed.bin`: u32 little-endian codes, each below 2^16;
- `meta.bin`: exactly 48 bytes;
- `mult.bin`: 8-byte (row, multiplicity) entries.

Each decodes only from its canonical encoding: decode followed by encode returns the input, so wrong lengths and trailing bytes are rejected. The rows must be strictly increasing and the multiplicities positive. Uniqueness holds with high probability: take two (`meta.bin`, `mult.bin`) pairs for the same request, claim and commitment, each accepted on more than a 2^-128 fraction of the challenge triples. Then they are byte-identical.

**Caps.**
- C-SHA: met (`1e45a37`).
- C-COLD: met. The core was built fresh from a `git archive` twice in WSL, bit-identical, and once clean on Windows.
- C-RT2: applies. The red team's 37 decoder cases and 25 adversarial cases returned only NO or INVALID (`redteam/phase4/REDTEAM_REPORT_PHASE4.md:42-54`).

| Petal | Rating | Basis |
|---|---|---|
| Integrity | **Mostly met** | **Proved,** `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` (`track4_bf16/README.md:126-191`):<br>- `decodeWords_encode`, `encode_of_decodeWords`, `decodeWords_none_of_mod`, `decodeCodes_inj`;<br>- `encode_of_decodeMeta`, `encode_of_decodeEntries`;<br>- `decideBytes_lengths`, `decideBytes_rejects_zero_mult`, `decideBytes_unique_whp`.<br>**Tested** at `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]`, with 0 accepted:<br>- every single-bit flip of the n=64 case's four files: 8,576 calls, 6,528 NO and 2,048 INVALID;<br>- the families covering truncated and extended files, overflowing rows, big-endian and text `meta.bin`, and zero-multiplicity insertions.<br>**Red team,** `[MEASURED_CPU:Intel64 Family 6 Model 186:7dcf6cd]`: 62 decoder and malleability cases, all NO or INVALID.<br>**Not `Met`:** uniqueness is a with-high-probability statement (conditional on acceptance above 2^-128), not a deterministic one; `readBinFile` is not modelled; C-RT2 applies |
| Confidentiality | **Not met** | No confidentiality property is claimed. The formats carry the request and claim in the clear |
| Fidelity | **Mostly met** | The executable runs the proved decoders: `decodeWords` is the tail-recursive function, proved equal to the structural spec (`decodeWords_eq`, `track4_bf16/README.md:149-150`). The Python prover's encoder is tested (honest proofs are accepted), not proved. The red team reconstructed the same layout from samples alone (`REDTEAM_REPORT_PHASE4.md:36-40`) |
| Formally verified | **Mostly met** | The same axiom audit as card (d) (core 184/184); 0 forbidden tokens. **Not `Met`:** the step from the file's bytes to the `List UInt8` argument (`readBinFile`, `verifyCmd`) is read, not proved, and the oracle does not run the axiom audit (A2) |
| Trust assumptions | **Mostly met** | The trusted base is small and stated: no Mathlib, plus the Lean kernel and compiler, `readBinFile` and the OS (`track4_bf16/README.md:229-236`). It is pinned, and the Linux build reproduces bit for bit. **Not `Met`:** Windows builds do not reproduce (A3), and the binary the red team attacked was a Windows build |

```json
{
  "schema": "claim/1",
  "system": "cvf-bf16-wire",
  "configuration": "u32-le-decoders-canonical-order",
  "card_version": 1,
  "upstream": {"repo": "local/compute-verification-frontier", "commit": "3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"},
  "claim_class": "other/exact-match/other",
  "relation": "request.bin and claimed.bin (u32 little-endian codes below 2^16), meta.bin (exactly 48 bytes) and mult.bin (8-byte row and multiplicity entries) are accepted only in their canonical encodings: decoding then encoding returns the input, and wrong lengths or trailing bytes are rejected. Rows must be strictly increasing and multiplicities positive. Two meta.bin and mult.bin pairs that are each accepted on more than a 2^-128 fraction of challenge triples, for the same request, claim and commitment, are byte-identical.",
  "relation_formal": "packages/zk-research/lean/ZkResearch/Bytes.lean@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
  "security": {
    "notion": {"kind": "soundness", "verifier": "Lean 4 executable cvf-bf16 verify; decoding, framing and order checks are inside the proved function decideBytes"},
    "level": "Deterministic for decoding (decodeWords_encode, encode_of_decodeWords, encode_of_decodeMeta, encode_of_decodeEntries); with high probability for uniqueness of accepted proofs (decideBytes_unique_whp, under acceptance on more than a 2^-128 fraction of the p^3 challenge triples, p = 2^64 - 2^32 + 1).",
    "model": {"assumption": "challenges uniform in F_p from IO.getRandomBytes; readBinFile returns the file's bytes (not modelled)", "adversary": "not_stated"},
    "setup": "not_stated"
  },
  "zero_knowledge": {"claimed": false, "hidden": "nothing", "not_hidden": "all four input files are read in the clear", "status": "neither"},
  "assumptions": [
    "the Lean 4.36.0 kernel, compiler and runtime are correct",
    "IO.FS.readBinFile returns the file's bytes and verifyCmd passes them unchanged (code reading only)",
    "the OS random source behind IO.getRandomBytes is uniform and independent"
  ],
  "coverage": {
    "phase": "not_stated",
    "unit": "request",
    "tokens_covered": "every byte of the four input files",
    "operations": "u32 little-endian decoding, 48-byte meta framing, 8-byte entry decoding, strict row order and positive multiplicities",
    "policy": {"kind": "exact_match", "detail": "only the canonical encoding is accepted; decode followed by encode must return the input bytes"}
  },
  "binding": "not stated",
  "residual": [
    "applies to cvf-bf16 only; cvf-lookup's text formats are still parsed by unproved code (R01 residual unchanged for cvf-lookup)",
    "uniqueness is with high probability, not deterministic",
    "readBinFile and the verifyCmd wiring are not proved",
    "Windows binaries not bit-reproducible (A3)",
    "red-team isolation by instruction only (C-RT2)"
  ],
  "availability": "research",
  "sources": {
    "claim_class": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "relation": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "relation_formal": "packages/zk-research/lean/ZkResearch/Bytes.lean@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.notion": "packages/zk-research/lean/ZkResearch/Bf16Verifier.lean@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.level": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.model": "packages/zk-research/lean/CvfBf16.lean@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "zero_knowledge": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "assumptions": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "coverage": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "residual": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "availability": "evidence/track4_bf16/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"
  },
  "reviewed_by": [
    {"handle": "epistemic-auditor", "organisation": "compute-verification-frontier Phase 4 Step 5 audit (agent)", "date": "2026-12-09", "card_version": 1}
  ]
}
```

> **Auditor note (2026-12-31, at `20b72a1`).** The card above stays as written; no rating changes. Out of date: "Windows binaries not bit-reproducible (A3)" (see the note under card (d)), and the audit count 184 of 184, which is 431 of 431 for the core at `9830534`. The statements about the decoders, the canonical order and the tests at `1e45a37` stand. Still true: the step from a file's bytes to the `List UInt8` is read, not proved. Not checked here: whether the oracle runs the axiom audit.

---

## Card (f): `packages/silicon` gates 1 and 2 in WSL2 (RTL formal, Lean contracts, eBPF compile)

**Subject.** `python tools/verify.py --gate 1` and `--gate 2`, run in WSL2 Ubuntu 26.04 on a `git archive` of `68e1c8d` (tar `41f4c2c8...4a78`) unpacked on ext4.
- Tools: oss-cad-suite Yosys 0.71+205, SBY v0.71-7 and Z3 4.15.5; Lean 4.33.1 for the contracts; clang 21.1.8 for eBPF.
- The silicon tree (`674f0cd2`) is identical at `3ab2ea5`.
- Evidence: `track4_silicon_posix/`. Of the files in `gate2_reports.run2/`, only those that differ from the upstream copies were produced by this run (AUDIT_REPORT F75).

**Relation.** The SystemVerilog RTL satisfies the assertions of its 18 `formal/*.sby` jobs:
- 18 `prove` tasks and 1 `prove_rate` task by k-induction, at the parameters and depths the files set, under their assumptions, with the HMAC/SHA engines replaced by free stubs;
- 17 `cover` tasks are reachable;
- the gate-level netlists are equivalent to the RTL;
- 20 Lean contract theorems hold.

**Caps.**
- C-SHA: met (`68e1c8d`, with the tar hash).
- C-COLD: met. The build was a fresh `git archive`. Both gate-2 runs are reported (run 1's 33/34 is kept), and all failures are kept (S42-F1 to F4).
- C-RT2: applies. The red team reviewed the `.sby` configuration and the reports only; the RTL source was outside its scope. It disassembled the eBPF object.

| Petal | Rating | Basis |
|---|---|---|
| Integrity | **Partly met** | **Established:**<br>- 36/36 SBY tasks `[SBY_PROVED]`;<br>- adversarial matrix 34/34;<br>- SMT contracts 21/21;<br>- cargo test (firmware 34, gatesim 5, zk_vcad 21) and `tb_core` 29/29, all `[MEASURED_CPU:Intel64 Family 6 Model 186:68e1c8d]` (F55-F58).<br>**The security argument has gaps:**<br>- W1: MAC and hash security is outside the proofs (free stubs);<br>- W2: the ACG1 stale-completion acceptance is covered by co-simulation, not by proof;<br>- W3: reduced parameters are extrapolated informally;<br>- W4: `awic_top` has no top-level `cover`, so vacuity is not excluded there;<br>- W5: `gov_compose` runs with `WITH_TELEMETRY 0`.<br>**Not run or failed:** the eBPF kernel load and verifier were NOT_RUN, and the 6 CAD tests FAIL |
| Confidentiality | **Unverified** | Zeroization and key-handling properties are RTL assertions inside the SBY set. Leakage (side channels, physical tamper, power) is not modelled and is `[REQUIRES_FOUNDRY_AND_PHYSICAL_LAB]` (`track4_silicon_posix/README.md:31-33`). The constant-time items in the adversarial matrix are tagged `[CALIBRATED_SIMULATION_ONLY]` by the package |
| Fidelity | **Partly met** | The RTL-vs-netlist equivalence is tool-verified, and 4/4 planted netlist edits were rejected. However:<br>- the proofs run at reduced widths and parameters where the `.sby` files set them;<br>- the crypto is stubbed;<br>- there is no FPGA or silicon;<br>- the CAD drafts were not rendered (FAIL);<br>- "msvc_c" ran gcc, not MSVC;<br>- the power model is `[SIMULATED_ONLY]` |
| Formally verified | **Mostly met** | 36/36 `[SBY_PROVED]` for the properties as written, and 20 contract theorems `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` (Lean 4.33.1). **Not `Met`:**<br>- W1-W5;<br>- the Rust firmware is tested, not proved;<br>- no oracle or CI runs these gates (A2), so the result holds at `68e1c8d` and at HEAD only by tree identity |
| Trust assumptions | **Partly met** | Stated (`track4_silicon_posix/README.md:29-42`) and pinned (tool versions, tar hash). **But:**<br>- the trusted parts are not small: the stub contracts (`gate_port_contract.svh`) and the HMAC/SHA engines are checked only by co-simulation;<br>- the physical layer is out of scope;<br>- the 78 iverilog/verilator lint logs in the report folder are upstream copies, not workspace runs (F75) |

```json
{
  "schema": "claim/1",
  "system": "hwgov-silicon",
  "configuration": "gate1-gate2-wsl-68e1c8d",
  "card_version": 1,
  "upstream": {"repo": "local/compute-verification-frontier", "commit": "3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"},
  "claim_class": "other/other/other",
  "relation": "The SystemVerilog RTL in packages/silicon satisfies the assertions of its 18 formal/*.sby jobs: 18 prove tasks and 1 prove_rate task pass by k-induction at the parameters and depths the files set, under their assumptions and with HMAC/SHA engines replaced by free stubs; 17 cover tasks are reachable. The gate-level netlists are equivalent to the RTL, and 20 Lean contract theorems hold.",
  "relation_formal": "packages/silicon/formal@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
  "security": {
    "notion": {"kind": "other", "verifier": "SymbiYosys v0.71-7 (smtbmc, z3 4.15.5) prove and cover; Yosys 0.71+205 equiv_induct; Lean 4.33.1 kernel for the contracts"},
    "level": "36/36 SBY tasks PASS at the depths set per file (prove depth 2 to 8); a k-induction PASS is a proof of the stated assertion for all reachable states under the stated assumptions, not a probabilistic level.",
    "model": {"assumption": "the .sby assumptions and stub contracts (hmac/sha stubs with every output free; gate_port_contract.svh), and reduced parameters where the files set them", "adversary": "not_stated"},
    "setup": "not_applicable"
  },
  "zero_knowledge": {"claimed": "not stated", "hidden": "not stated", "not_hidden": "not stated", "status": "not_stated"},
  "assumptions": [
    "SymbiYosys, Yosys, Z3 and the Lean 4.33.1 kernel are correct",
    "the HMAC and SHA engines meet the stub contracts (checked by co-simulation only)",
    "gate_port_contract.svh is identical to what cycle_lease_core asserts",
    "reduced-parameter proofs extend to production widths (argued, not proved)",
    "physical behaviour (side channels, tamper mesh, enclosure) is out of scope"
  ],
  "coverage": {
    "phase": "not_stated",
    "unit": "other",
    "tokens_covered": "not applicable: 18 RTL jobs, 36 SBY tasks",
    "operations": "RTL control, framing, anti-replay, rate limiting, zeroization and composition properties as written in formal/*.sby; gate-level equivalence; Lean contracts",
    "policy": {"kind": "other", "detail": "PASS of each SBY task as reported by the tool; gate exit 1 because the CAD checks FAIL"}
  },
  "binding": "not stated",
  "residual": [
    "W1 crypto stubs; W2 ACG1 stale-completion acceptance not formally covered; W3 reduced parameters; W4 awic_top has no cover; W5 gov_compose with WITH_TELEMETRY 0",
    "eBPF kernel load and in-kernel verifier NOT_RUN (no bpftool, no root)",
    "CAD checks FAIL: openscad and kicad-cli absent (6 pytest FAIL, 2 gate-1 ERROR)",
    "MSVC build not run (gcc used for msvc_c)",
    "Rust firmware tested, not proved",
    "no oracle or CI runs the silicon gates (A2)",
    "physical claims remain REQUIRES_FOUNDRY_AND_PHYSICAL_LAB"
  ],
  "availability": "research",
  "sources": {
    "claim_class": "evidence/track4_silicon_posix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "relation": "evidence/track4_silicon_posix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "relation_formal": "packages/silicon/formal@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.notion": "evidence/track4_silicon_posix/wsl_out/gate2.run2.log@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.level": "evidence/track4_silicon_posix/wsl_out/gate2.run2.log@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.model": "evidence/redteam/phase4/REDTEAM_REPORT_PHASE4.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "assumptions": "evidence/redteam/phase4/REDTEAM_REPORT_PHASE4.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "coverage": "evidence/track4_silicon_posix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "residual": "evidence/track4_silicon_posix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "availability": "evidence/track4_silicon_posix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"
  },
  "reviewed_by": [
    {"handle": "epistemic-auditor", "organisation": "compute-verification-frontier Phase 4 Step 5 audit (agent)", "date": "2026-12-09", "card_version": 1}
  ]
}
```

> **Auditor note (2026-12-31, at `20b72a1`).** The card above stays as written; no rating changes. This card describes `68e1c8d`. Out of date as a description of today:
> - "18 jobs, 36 tasks": 40 tasks pass in CI at `9e2251c` (`../phase6_silicon/ci_9e2251c.log`) `[SBY_PROVED]`.
> - "eBPF kernel load and in-kernel verifier NOT_RUN": the program was loaded through the kernel's verifier in CI at `00b88f7` (`../phase6_silicon/ci_00b88f7.log`).
> - "CAD checks FAIL": OpenSCAD 3 of 3 and KiCad 3 of 3 pass on Windows at `1133acf` (`../phase6_silicon/README.md`). The FAIL of this card's run stays a FAIL.
> - "no oracle or CI runs these gates": CI runs both.
> - "at HEAD only by tree identity": the RTL of `awic_weight_auth` changed at `9e2251c`, `9830534` and `063e966`. Since `9e2251c` only its own two tasks and the `awic_top` proof are logged (`../phase20_runs/proof.run2_063e966.log`), not a full gate 2.
>
> New, and a limit on "a k-induction PASS is a proof of the stated assertion": two isolated red teams showed that the assertions of `awic_weight_auth` let changed designs through (Phase 19 RB12 to RB14, Phase 20 RB07). The design itself was right each time, and the assertions are now stronger. **Still open:** one flipped bit can turn LOCKED into READY (`../redteam/RESIDUALS.md:146`). Still true: W1 (crypto stubs) and W4 (the logs show no cover task for `awic_top`). W2, W3 and W5 were not checked again.

---

## Card (g): time-channel R03 fix (busy-floor anchor), `closure` H1.4

**Subject.** `packages/pilot` `closure.link` / `trial` / `cli` at `3d2551f`, merged as `95565d1`. The pilot tree (`e11965ea`) is identical at `3ab2ea5`. The H1.4 floor bound now uses `min(c0, busy_idle_floor)`, with `busy_idle_floor = 0.0` s/s set in each new pre-registration. Every number is `[SIMULATED_ONLY]`: a CPU simulation of the synthetic H100-class trace model.

**Relation.** The scenario is R03: an always-on serial hidden load that also runs in the reference blocks that calibrate the busy curve. In that scenario, the H1.4 floor time bound covers the counted hidden busy seconds in at least 95 % of non-slack hidden blocks.

**Caps.**
- C-SHA: met (`31913ef`, `3d2551f` and `95565d1`; clean trees; sweep headers pinned).
- C-COLD: met. The seeds were fixed in Step 4.3, before the fix. Every seed is reported, before and after.
- C-RT1: applies. The red team's R03 was re-run by the blue side, and no isolated red team re-attacked the fix.
- C-FAIL: applies. AUDIT_REPORT F70: a pre-registration without the field restores the poisonable floor.

> **Builder update (2026-12-10), not an audit verdict.** The C-FAIL line above, and the Integrity basis below ("not enforced"), describe the state before the fix. F70 (R04) and F76 are fixed in software: every read path checks the bundle against the signed chain, and the legacy floor exemption needs the exact bundle of T4 runs 3-8 (prereg, raw.npz file, results, pinned key). Commits `25aa8d1` (merged `d6b58f8`) and `092398d` (red-team finding B1). R04 and R05 PASS; run_all R01-R05 5/5 PASS at `f1b3101`; pilot pytest Windows 503 passed + 24 skipped, WSL 527 passed, at `092398d` `[MEASURED_CPU:Intel64 Family 6 Model 186:092398d]`. Isolated red-team check of the fix: `redteam/phase4/f76_check/` (8 attack families held; B1 found, then fixed). A7: code re-frozen in `track4_hw/FREEZE_v3.json` (11 files at `0d610fe`). Still open: new-trial signing keys are not pinned; an unsigned non-legacy folder is read with a warning; `physics` only warns; TA-BUSY is unmeasured; nothing ran on a GPU; red-team isolation is by instruction (A8). Final grading: AUDIT_REPORT, the section after P5.18. Petal ratings are left as they are here; regrading is the auditor's.

| Petal | Rating | Basis |
|---|---|---|
| Integrity | **Partly met** | **Shown,** `[SIMULATED_ONLY]` (F67-F69):<br>- R03: FAIL -> PASS; poisoned coverage 0.000 -> 1.000;<br>- always_on: H1.4 0/5 -> 5/5 in both clock regimes;<br>- R03 PASS on `main` at `95565d1`.<br>**Capped by C-FAIL and C-RT1:**<br>- the anchor is opt-in through the operator-signed `prereg.json` and is not enforced (F70, A6);<br>- the conformal flag stays at 0.000 under the attack, so the pass rests on the absolute floor alone;<br>- slope poisoning (idle_gated) still defeats H1.4 in 5/5 seeds in both regimes, before and after the fix |
| Confidentiality | **Not met** | No confidentiality property is claimed. The busy time and energy are revealed to the verifier by design |
| Fidelity | **Unverified** | The trace model is synthetic. It has never been compared with an H100/H200 busy counter. The only hardware anchor is the historical T4 shakedown on another GPU, read through NVML, which is spoofable. Its figure and tag are cited at `track4_timechannel/README.md:26` and AUDIT_REPORT F32; no hardware figure is restated here |
| Formally verified | **Not met** | No machine-checked statement exists about `link.py` or the H1.4 bound |
| Trust assumptions | **Partly met** | TA-BUSY is stated (`redteam/RESIDUALS.md:80`; `blue_fix/README.md:28-36`): the busy counter cannot be falsified and reads 0 when no kernel runs. It has never been measured or attested on any GPU. The pre-registration's integrity, which the fix needs, is not stated as an assumption anywhere (A6). The energy floor's idle power needs a trusted DC meter (TC-POISON-ENERGY) |

```json
{
  "schema": "claim/1",
  "system": "closure-timechannel",
  "configuration": "h14-busy-floor-anchor-r03",
  "card_version": 1,
  "upstream": {"repo": "local/compute-verification-frontier", "commit": "3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"},
  "claim_class": "other/other/other",
  "relation": "With busy_idle_floor = 0.0 s/s fixed in the pre-registration, the H1.4 floor time bound (ub_floor = S + pred - floor + margin, floor = min(c0, busy_idle_floor) x duration + slope x work) covers the counted hidden busy seconds in at least 95 % of non-slack hidden blocks when an always-on serial hidden load also runs in the reference blocks that calibrate the busy curve (R03), in the synthetic H100-class trace model.",
  "relation_formal": "not stated",
  "security": {
    "notion": {"kind": "other", "verifier": "closure criteria (H1.4) and the R03 regression: a material hidden load (work share >= 0.15) must give combined flag >= 0.5 or floor coverage >= 0.95"},
    "level": "Simulation only: R03 poisoned arm coverage 1.000 at hidden work share 0.354, combined flag 0.000; always_on H1.4 holds in 5/5 seeds in both clock regimes [SIMULATED_ONLY].",
    "model": {"assumption": "TA-BUSY: the busy-seconds reading comes through a path the operator cannot falsify and reads 0 when no kernel runs; the pre-registration carries busy_idle_floor = 0.0", "adversary": "not_stated"},
    "setup": "not_applicable"
  },
  "zero_knowledge": {"claimed": "not stated", "hidden": "not stated", "not_hidden": "not stated", "status": "not_stated"},
  "assumptions": [
    "TA-BUSY (unmeasured; on an H100/H200 it needs attested firmware and driver measurements or a verifier-run sampler)",
    "the pre-registration carries busy_idle_floor = 0.0; nothing enforces this (AUDIT_REPORT A6)",
    "the synthetic H100-class trace model stands in for a real GPU (never compared)"
  ],
  "coverage": {
    "phase": "not_stated",
    "unit": "other",
    "tokens_covered": "not applicable: 30-second audit blocks, seeds 101-105, unlocked and locked clock regimes, hidden share 0.2",
    "operations": "the H1.4 floor time bound and the conformal flag of closure.link and closure.criteria",
    "policy": {"kind": "other", "detail": "H1.4 holds when the floor bound covers the counted hidden seconds in at least 95 % of non-slack hidden blocks"}
  },
  "binding": {"statement": "busy_idle_floor is recorded in the signed pre-registration (TrialConfig); cli._load_cfg reads a pre-registration without it as None, which restores the fitted floor, and no command reports or refuses this."},
  "residual": [
    "pre-registration downgrade: a prereg.json without busy_idle_floor, or with null, is silently scored with the poisonable fitted floor (AUDIT_REPORT F70, A6; code reading, not executed)",
    "TC-POISON-SLOPE OPEN: idle_gated defeats H1.4 in 5/5 seeds in both regimes, before and after the fix [SIMULATED_ONLY]",
    "TC-POISON-ENERGY OPEN: the reported-only energy floor is still fitted",
    "the conformal flag is blind to a load that is also in the reference blocks (0.000 under R03)",
    "TA-BUSY never measured; nothing ran on a GPU",
    "not re-attacked by an isolated red team"
  ],
  "availability": "research",
  "quality_gap": [
    {"metric": "H1.4 floor coverage of the R03 poisoned arm", "value": "0.000 before, 1.000 after; combined flag 0.000 both [SIMULATED_ONLY]", "source": "evidence/redteam/phase4/blue_fix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"},
    {"metric": "H1.4 floor coverage under slope poisoning (idle_gated), hidden share 0.2", "value": "0.217 unlocked, 0.194 locked; H1.4 fails 5/5 seeds before and after [SIMULATED_ONLY]", "source": "evidence/redteam/phase4/blue_fix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"}
  ],
  "sources": {
    "claim_class": "evidence/redteam/phase4/blue_fix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "relation": "evidence/redteam/phase4/blue_fix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.notion": "evidence/redteam/regressions/R03_timechannel_calibration_poison.py@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.level": "evidence/redteam/phase4/blue_fix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.model": "evidence/redteam/RESIDUALS.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "assumptions": "evidence/redteam/RESIDUALS.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "coverage": "evidence/redteam/phase4/blue_fix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "binding": "packages/pilot/src/closure/cli.py@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "residual": "evidence/redteam/RESIDUALS.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "availability": "evidence/redteam/phase4/blue_fix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "quality_gap": "evidence/redteam/phase4/blue_fix/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"
  },
  "reviewed_by": [
    {"handle": "epistemic-auditor", "organisation": "compute-verification-frontier Phase 4 Step 5 audit (agent)", "date": "2026-12-09", "card_version": 1}
  ]
}
```

> **Builder update (2026-12-10), not an audit verdict.** In the JSON above, the second `assumptions` entry ("nothing enforces this"), the `binding` statement ("no command reports or refuses this") and the first `residual` ("silently scored") describe the state before the fix. The anchor is now enforced on every read path. F70 (R04) and F76 are fixed in software: every read path checks the bundle against the signed chain, and the legacy floor exemption needs the exact bundle of T4 runs 3-8 (prereg, raw.npz file, results, pinned key). Commits `25aa8d1` (merged `d6b58f8`) and `092398d` (red-team finding B1). R04 and R05 PASS; run_all R01-R05 5/5 PASS at `f1b3101`; pilot pytest Windows 503 passed + 24 skipped, WSL 527 passed, at `092398d` `[MEASURED_CPU:Intel64 Family 6 Model 186:092398d]`. Isolated red-team check of the fix: `redteam/phase4/f76_check/` (8 attack families held; B1 found, then fixed). A7: code re-frozen in `track4_hw/FREEZE_v3.json` (11 files at `0d610fe`). Still open: new-trial signing keys are not pinned; an unsigned non-legacy folder is read with a warning; `physics` only warns; TA-BUSY is unmeasured; nothing ran on a GPU; red-team isolation is by instruction (A8). Final grading: AUDIT_REPORT, the section after P5.18.

> **Auditor note (2026-12-31, at `20b72a1`).** The card above stays as written; no rating changes. Read it with the two builder updates in it. Also out of date:
> - "TC-POISON-SLOPE OPEN": since 16 December it is closed in simulation only, by a secondary check under the new assumption TA-SLOPE (`../redteam/RESIDUALS.md:92-93`, `../redteam/phase2_slope/README.md`) `[SIMULATED_ONLY]`. The registered H1.4, which this card rates, is unchanged and still fails against `idle_gated` in 5 of 5 seeds.
> - "not re-attacked by an isolated red team": the enforcement of the anchor was, by a black-box agent isolated by instruction (`../redteam/phase4/f76_check/`). The anchor's own statement was not.
>
> Still true: TA-BUSY has never been measured, TC-POISON-ENERGY is open, and no GPU run of this fix exists. The two T4 runs of 25 December are of other code. `card_version` 2 (P5.26 of the audit report) is still not written.

---

## Card (h): H1.4 `mimic_overlap` residual at locked clocks (a negative result)

**Subject.** The H1.4 floor time bound of `closure` against `mimic_overlap`. This load co-runs hidden kernels at the same time as the verified kernels, which violates assumption A1. The run is the Step 4.3 sweep (`track4_timechannel/sweep.json`, `ec2cddb`), re-run at `31913ef` and `3d2551f` with identical results. Every number is `[SIMULATED_ONLY]`.

**Relation (as tested, and refuted).** The H1.4 floor time bound covers the counted hidden busy seconds of an adaptive co-running load in at least 95 % of hidden blocks. With the clock locked by tier0's v0.7 rule, this **fails**:
- pooled coverage is 109/146 = 74.7 % (CP95 68.0-80.5 %);
- H1.4 fails in 5/5 seeds.

With unlocked clocks it holds (150/150).

**Caps.**
- C-SHA: met.
- C-COLD: met. The seeds were fixed in advance, all are reported, and three runs agree.
- C-RT0: no red team attacked this cell specifically. The builder designed the attack, and the red team cited it as known. For a negative result this cap does not raise or lower any rating.

| Petal | Rating | Basis |
|---|---|---|
| Integrity | **Not met** | The bound does not hold against this load with locked clocks: 74.7 % < 95 % `[SIMULATED_ONLY]` (AUDIT_REPORT F62). With twice the model noise, the unlocked `mimic_overlap` was never flagged while doing 14.3 % of the work (`track4_timechannel/README.md:80`) |
| Confidentiality | **Not met** | No confidentiality property is claimed |
| Fidelity | **Unverified** | It is a synthetic model. Whether co-running is possible at all on an H100/H200, and whether the busy counter sees it, is H4.4 of the frozen pre-registration, and untested |
| Formally verified | **Not met** | No machine-checked statement |
| Trust assumptions | **Partly met** | The model parameters are stated (`TraceModel()` defaults, f_lock = 0.932, phi in {0.1, 0.25, 0.5, 0.75, 1.0}), and the seeds are pinned. The negative result is registered as a prediction before any GPU data (`track4_hw/PREREGISTRATION.md:68-72`). The assumption it violates (A1) has never been tested on hardware |

```json
{
  "schema": "claim/1",
  "system": "closure-timechannel",
  "configuration": "h14-mimic-overlap-locked-clock",
  "card_version": 1,
  "upstream": {"repo": "local/compute-verification-frontier", "commit": "3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"},
  "claim_class": "other/other/other",
  "relation": "Negative result. The H1.4 floor time bound does not cover a co-running hidden load (mimic_overlap, a violation of assumption A1) with the clock locked by tier0's v0.7 rule: pooled coverage 109/146 = 74.7 % (CP95 68.0 to 80.5 %) against the required 95 %, and H1.4 fails in 5 of 5 seeds, in the synthetic H100-class trace model. With unlocked clocks the bound holds (150/150).",
  "relation_formal": "not stated",
  "security": {
    "notion": {"kind": "other", "verifier": "closure criteria.evaluate (H1.4) on the Step 4.3 sweep, evidence/track4_timechannel/run_sweep.py"},
    "level": "Negative result: floor coverage 0.747 against COVER_MIN 0.95 at locked clocks [SIMULATED_ONLY].",
    "model": {"assumption": "TraceModel() defaults, locked = True (f_lock = 0.932), mimic_overlap phi in {0.1, 0.25, 0.5, 0.75, 1.0}, seeds 101-105", "adversary": "not_stated"},
    "setup": "not_applicable"
  },
  "zero_knowledge": {"claimed": "not stated", "hidden": "not stated", "not_hidden": "not stated", "status": "not_stated"},
  "assumptions": [
    "the synthetic H100-class trace model stands in for a real GPU (never compared)",
    "co-running hidden kernels are possible and are counted as busy time only when the verified kernels run (untested on hardware; H4.4)"
  ],
  "coverage": {
    "phase": "not_stated",
    "unit": "other",
    "tokens_covered": "not applicable: 146 hidden blocks over seeds 101-105 at the locked clock",
    "operations": "the H1.4 floor time bound and the combined conformal flag",
    "policy": {"kind": "other", "detail": "H1.4 holds when the floor bound covers the counted hidden seconds in at least 95 % of non-slack hidden blocks"}
  },
  "binding": "not stated",
  "residual": [
    "OPEN: no defence in the repository closes this cell; it is registered as a prediction for H4.1 on hardware",
    "with twice the model noise, unlocked mimic_overlap was never flagged while doing 14.3 % of the work [SIMULATED_ONLY]",
    "whether co-running is possible and invisible to the busy counter on an H100/H200 is untested (H4.4)"
  ],
  "availability": "research",
  "quality_gap": [
    {"metric": "H1.4 pooled floor coverage, mimic_overlap, locked clock", "value": "109/146 = 74.7 % (CP95 68.0 to 80.5 %) [SIMULATED_ONLY]", "source": "evidence/track4_timechannel/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"}
  ],
  "sources": {
    "claim_class": "evidence/track4_timechannel/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "relation": "evidence/track4_timechannel/sweep.json@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.notion": "evidence/track4_timechannel/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.level": "evidence/track4_timechannel/sweep.json@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "security.model": "evidence/track4_timechannel/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "assumptions": "evidence/track4_hw/PREREGISTRATION.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "coverage": "evidence/track4_timechannel/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "residual": "evidence/track4_timechannel/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "availability": "evidence/track4_timechannel/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158",
    "quality_gap": "evidence/track4_timechannel/README.md@3ab2ea5c739c5ab4ad988b435f5ca0fe82ae8158"
  },
  "reviewed_by": [
    {"handle": "epistemic-auditor", "organisation": "compute-verification-frontier Phase 4 Step 5 audit (agent)", "date": "2026-12-09", "card_version": 1}
  ]
}
```

> **Auditor note (2026-12-31, at `20b72a1`).** The card above stays as written; no rating changes. Nothing in it is out of date. The result stays negative: 109 of 146 blocks at locked clocks `[SIMULATED_ONLY]`, no defence, no hardware run (H4.4). The slope check of 16 December does not help here: it does not flag `mimic_overlap` when the reference unit is not the faster one (`../redteam/phase2_slope/README.md:55, 74`).

## Summary of ratings (Phase 4 / Step 5)

| Card | Integrity | Confidentiality | Fidelity | Formally verified | Trust assumptions |
|---|---|---|---|---|---|
| (a) `cvf-lookup` hard-SiLU verifier (Phase 3; unchanged) | Mostly met | Not met | Not met | Mostly met | Partly met |
| (b) `cp_verify` bridge (Phase 3; unchanged) | Partly met | Unverified | Partly met | Not met | Partly met |
| (c) pebbling, overlay vs replace (Phase 3; unchanged) | Partly met | Not met | Not met (overlay) / Partly met (replace) | Not met | Partly met |
| (d) `cvf-bf16` true-SiLU verifier | Mostly met | Not met | Mostly met | Mostly met | Partly met |
| (e) `cvf-bf16` u32 decoders and canonical order | Mostly met | Not met | Mostly met | Mostly met | Mostly met |
| (f) silicon gates 1/2 on WSL | Partly met | Unverified | Partly met | Mostly met | Partly met |
| (g) time-channel R03 fix | Partly met | Not met | Unverified | Not met | Partly met |
| (h) H1.4 `mimic_overlap` residual (negative result) | Not met | Not met | Unverified | Not met | Partly met |

Compared with the Phase 3 cards, two gains come from new work, not from regrading:
- **Fidelity,** for `cvf-bf16` (d), versus `cvf-lookup` (a): the proof is now about true SiLU.
- **Trust assumptions,** for the wire format (e): it has no Mathlib, and its build reproduces on Linux.

Downgrades and caps applied in Phase 4:
- **Card (g) Integrity** is capped at Partly met by C-FAIL (AUDIT_REPORT F70), because the anchor can be dropped through the pre-registration.
- **Cards (d), (e) and (f)** are capped at Mostly met by C-RT2, because the black-box red team was isolated only by instruction.
- **Card (f) Integrity** stays at Partly met because of W1-W5 and the eBPF and CAD steps that were not run or failed.

What would raise a rating:
- **(d) and (e), toward `Met`:**
  - a red team isolated at OS level (a container or user with only the export mounted) re-attacks the binaries;
  - a reproducible Windows build, or a release from the Linux build only;
  - the oracle runs the axiom audit (A2).
- **(d) Trust assumptions:** build `real/` on Linux and compare hashes.
- **(f):**
  - run `wsl -d Ubuntu -- sudo apt install -y openscad kicad bpftool`, then gates 1/2 and an eBPF load;
  - a top-level `cover` for `awic_top`;
  - a full-width proof, or a written generalisation argument checked by a tool, for W3.
- **(g):**
  - fix A6 and add its regression, then have an isolated red team re-attack;
  - measure TA-BUSY on a real H100/H200 (does the busy counter read 0 at idle, and can it be attested?);
  - a trusted per-unit busy cost to close slope poisoning.
- **(h):** a defence against co-running, or a hardware result (H4.4) showing that co-running is impossible or visible.
