# FlashProve gap map, v2 (FlashProve 0.20.0 and FlashProve-Next v2.0.0, December 2026)

- **What this is.** Each gap family below is one that FlashProve 0.20.0 states in its own files, with the file and line
  where it says so. Where CPU work can say something, the map adds a Lean theorem about a model, a CPU reproducer
  of a model, or a run of our own `cvf-bf16`. Everything else is marked out of reach.
- **Nothing new was found.** This audit found no flaw that FlashProve does not already document. It did not run,
  import or build any FlashProve code: one script reads two of its text files. FlashProve asks for flaws to be
  reported "by the host's private reporting or by an issue without details" (`SECURITY.md` line 30). Anything new
  would go there, not into this repository.
- **Check it.** `cd packages/zk-research && lake build && lake env lean scripts/AxiomAudit.lean`, then
  `python -I fp2_audit/run_all.py`, which writes `evidence/track8_flashprove_v2/`. Tests:
  `python -m pytest -q packages/zk-research/fp2_audit/tests`.
- **Biggest limitation.** The Lean theorems and the Python reproducers are about models of FlashProve's rules,
  written from its spec. No theorem or run ties them to FlashProve's Rust, Python or CUDA code.
- **Earlier map.** [`FLASHPROVE_V1_GAP_MAP.md`](FLASHPROVE_V1_GAP_MAP.md) covers FlashProve 0.16.0 (`9e2bdd8`, Phase
  8). It is kept as historical.

## Versions on disk (read 2026-12-21)

| Project | Revision | Where |
|---|---|---|
| FlashProve | tag `0.20.0` = `cb71ef0` (18 Dec 2026). `main` = `c0b9013` has the same tree. | `external_bench/FlashProve-0.20.0` (gitignored, read only) |
| FlashProve-Next | tag `v2.0.0` (object `5bd7966`) on `main` `8cff124`, 2026-12-05, "Release v2.0.0: Unified Dense + MoE Single Circuit, ...". Earlier tags: v1.0.0 `2270ade`, v0.3.0 `fc0b49e`, v0.2.0 `d14fa84`. | `external_bench/FlashProve-Next-latest` (gitignored, read only) |
| FlashProve-Next paper | arXiv:2611.33741, v1 25 Nov 2026, **v2 5 Dec 2026** (latest; its Comments field names v2.0.0). The repository itself cites no arXiv ID. | arxiv.org |

Files tracked in FlashProve 0.20.0, by folder:

| Folder | Files |
|---|---|
| `spec/` | 30, including `spec/LIMITS.md` (146 lines) |
| `guide/` | 13 |
| `readable/` | 2,911 |
| `lean/` | 3,457 |
| `client/` | 30 |
| `plan/` | 191 |
| `verifier/` | 56 (50 of them `.rs`) |
| `docs/` | absent |

`guide/known-limits.md` points to `spec/LIMITS.md` for the whole list. The string `H46.4` appears in none of
FlashProve's `.md`, `.py`, `.lean`, `.rs` or `.txt` files, so this map has no row for it.

## Tags

- `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]`: proved in core Lean 4.36.0 with no Mathlib, in
  `lean/ZkResearch/FlashProve2.lean`. This phase adds 34 declarations: 30 in that file and 4 derived instances.
  The axiom audit now lists 389 declarations, every one answered, none with an axiom outside the three.
- `[SIMULATED_ONLY]`: a CPU computation on a model or a toy. It says nothing measured about FlashProve's code.
- `[MEASURED_CPU:<cpu>:<commit>]`: a run on this machine, either of our own `cvf-bf16` or reading FlashProve's text
  files. The JSON files in `evidence/track8_flashprove_v2/` carry the exact tag.
- `[GPU_REQUIRED_UNRUN]`: work that needs FlashProve's or FlashProve-Next's GPU prover. It was not run.

## The map

| # | Family (FlashProve's own words, shortened) | Where FlashProve says it | What this repository adds |
|---|---|---|---|
| 1 | **Identity.** "A proof ties replies to a commitment, not to a model's name … Only a voucher … can say which model it holds." | `guide/known-limits.md` 7-8; `spec/LIMITS.md` 9 | Nothing new. `cvf-bf16` has the same split at its own commitment (V1 map). |
| 2 | **False verifier key; schedules versus programs.** "A false key passes any proof"; a schedule's author "can have it compute a coming challenge" | `guide/known-limits.md` 10-12; `spec/LIMITS.md` 10; `lean/GAPS.md` 32 (item 8) | Nothing: it needs FlashProve's kit. |
| 3 | **Label bound by a list, not by a hash.** "Proofs then bind the text and the schedules, not the file that verifier/ runs"; "only a list in the builds ties it to the file … and no hash in the proof" | `spec/MACHINE.md` 284; `spec/LIMITS.md` 18 | **A1**: the list read and checked (below); Lean `FP2.Label`. |
| 4 | **Planner and audit faults.** "over a hundred … about ten known ones are open" | `guide/known-limits.md` 16; `spec/LIMITS.md` 93-94 | **Not attempted.** It would mean running FlashProve's planner on made-up functions, and any find belongs in private reporting. |
| 5 | **Soundness erosion.** "119.4 bits for one request … a bit fewer for each doubling of all that the provider hashes … 69 to 61 at the batches that a commitment is made for" | `guide/known-limits.md` 18 | Nothing: a count in FlashProve's own terms, with no CPU check to add. |
| 6 | **DiFR: early swapped token, short replies, filler.** "one swapped token early on … fits a reply's bar from 48 tokens"; "check.py stops bytes and blanks, but not filler words" | `spec/LIMITS.md` 26, 28; `guide/scores.md` 16, 69-74; `spec/ENDS.md` 44-49 | **B1**: the grade rule in exact integers, and three proposed checks on a toy. |
| 7 | **Crafted weights and functions.** "no word says which curve an activation's table follows … a GELU, a ReLU or a step on a table close to SiLU" | `guide/known-limits.md` 9; `spec/LIMITS.md` 36-38; `spec/ENDS.md` 172-181 | **C2**: the same curves fed to our `cvf-bf16`, whose curve is the Lean definition. |
| 8 | **Safeguard muting.** "the model's weights can mute probes, question and classifier" | `spec/LIMITS.md` 76; `guide/known-limits.md` 32 | Nothing: it needs FlashProve's models. |
| 9 | **Padding past safeguards.** "Sites take no classifier or judge, so a user can skip these, behind one door by padding a text"; `--padding skip` "is argued and tested on toys … not proved" | `spec/LIMITS.md` 34, 48-49 | Only the judge's form of it (B2). |
| 10 | **Judge: over-length bit 1; judge not hashed.** "a text that passes it [max_input] … gets the bit 1 without a proof, which clears under 'not judge'"; "the served batch doesn't hash them, so two clients may pin other judges beside one batch" | `spec/ENDS.md` 212, 215; `spec/LIMITS.md` 80 | **B2**: a model of both, with two proposed fixes. |
| 11 | **Rust against Lean: bf16 advice read without a sign.** "In bf16 klv reads the advice's 29 numbers with a sign and ../verifier without"; "S's numbers are read in [0, p); true ones are under p / 2" | `lean/GAPS.md` 41; `spec/MACHINE.md` 328 | **A3** and Lean `FP2.Advice`. |
| 12 | **Rust against Lean: what is not compared; RAM.** The comparison omits "most twins, judges, the page or the check of bits"; "The direct verifier needed 23 GB at 256K, past the test's cap" | `spec/LIMITS.md` 93, 19 | Nothing: it needs FlashProve's verifiers. |
| 13 | **Repeated signs, leaks, unaudited setup.** The secret signs "repeat after 8,192 places"; "one set serves all keys … never drawn anew"; "blind tests missed some planted leaks"; a listed provider "doesn't audit the listed files" | `spec/LIMITS.md` 69, 120, 13 | Nothing: it needs FlashProve's prover. |
| 14 | **Copy counter; image of both disks; the `revealed` file.** "A commitment's encoding randomness is safe only while its count is true … an image of both disks does [fit its mark]"; "The prover shows 16 answers a row" | `spec/LIMITS.md` 57; `guide/known-limits.md` 27; `spec/MACHINE.md` 61; `spec/SECURITY.md` 184; `run/seeds.py` 54 | **A2**, Lean `FP2.Counter`, and the spec [`fp2_audit/c3_nv_counter_spec.md`](fp2_audit/c3_nv_counter_spec.md). |
| 15 | **Distance in floating point.** "Nothing shows that a given matrix has its two distances. plan/distance.py evaluates it in floating point" | `spec/LIMITS.md` 89; `spec/MATRIX.md` 50-52; `plan/distance.py` 169 | **C1**: exact certificates for one toy matrix. |
| 16 | **Unaudited, AI-written code.** "There has been no independent security audit. AI systems, under human direction, wrote nearly all of this" | `guide/known-limits.md` 39 | Nothing; this audit is not one either. |
| 17 | **GPU and host wipe; RAM.** "The wipe leaves registers, caches, the driver's buffers"; "In bf16 the slower route pins over 500 GB" | `guide/known-limits.md` 28; `spec/LIMITS.md` 54, 58 | `[GPU_REQUIRED_UNRUN]`. |

## What the reproducers show

All of them run from [`fp2_audit/`](fp2_audit/README.md). Each prints its checks and exits 1 if any fails.

**A1, label binding** (`a1_label_binding.py`). The list part is `[MEASURED_CPU]`; it reads FlashProve's text files
only. `client/src/road/labelled.txt` has 189 entries: 92 programs, 24 links and 73 index checks. Each (kind, label)
pair has one digest. The file ends in a newline, which `client/src/road/proved.rs` line 94 needs because it matches
`"\n{digest} {kind} {label}\n"`. Every one of the 92 programs in `plan/written.txt` is listed. The model part is
`[SIMULATED_ONLY]`: under the listed design, one proof is accepted for whichever file the list names. With the
file's digest chained into the seed, the same proof is refused for another file.
`[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` `FP2.Label.listed_verdict_ignores_file`, `listed_swap_accepted`
and `hashed_swap_is_collision` prove the same statements for any verifier and hash. **Proposed fix:** chain
H(file; 9) into the transcript before the first challenge, as V proofs did (`spec/LIMITS.md` 18).

**A2, the pad and the count** (`a2_copy_counter.py`, `[SIMULATED_ONLY]`). This works exactly over FlashProve's p, with
a pad of 16, the minimum that `spec/MACHINE.md` 61 allows:
- The answers at 16 distinct outside points come from a rank-16 map of the pad, so they hide the entries. For an
  entry vector that differs in one place, a pad exists that gives exactly the same 16 answers.
- At a 17th point the rank stays 16. A nonzero combination of the 17 answers then equals a function of the entries
  alone, and it tells the two entry vectors apart.

The count model mirrors Lean:
- With the disk's count alone, spending 16 answers, restoring the image and spending again shows a 17th answer.
- With a monotone counter, every trace of length 9 over {spend, restore 0, restore 3, lost write} (262,144 traces,
  budget 4) shows at most 4 answers.
- `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` `FP2.Counter.nv_budget` proves this for every trace and
  budget, and `disk_rollback_exceeds` proves the B + 1 case.
- Not shown: that FlashProve's prover meets a 17th distinct point after a restore. That depends on fresh challenges
  in the new tries, and FlashProve's prover was not run.
- **Proposed fix:** [`c3_nv_counter_spec.md`](fp2_audit/c3_nv_counter_spec.md), a TPM 2.0 NV counter that moves
  before each spend, for the PRF key's count and for `private/revealed`.

**A3, signed against unsigned advice** (`a3_signed_advice.py`, `[SIMULATED_ONLY]`). q is drawn as FlashProve draws
it: a probable prime 2^125 + 1 + 2·(string mod 7·2^121), per `spec/MACHINE.md` 293. Over 2,000 trials of 29
coefficients:
- When every coefficient is under p/2, the two readings give the same verdict modulo q, for true and false claims.
- With one coefficient in [p/2, p), a claim that passes one reading fails the other, in both directions, on every
  trial.
- Modulo p the readings never differ, so the later check of S(Y) cannot see the difference.
- The range test 2c < p refuses every list on which the readings differ.

`[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` proves these for any q that does not divide p:
`FP2.Advice.checkQ_agree`, `evalAt_emod` and `verdicts_differ`. Not shown: that a whole proof exists which one
verifier accepts and the other refuses. FlashProve files this under "Known differences of format".
**Proposed fix:** `../verifier` refuses any of S's 29 numbers with 2c ≥ p.

**B1, DiFR's grade** (`b1_difr_grade.py`, `[SIMULATED_ONLY]`). This is FlashProve's rule in exact integers:
- One swapped token at the clip, with greedy honest tokens after it, is first consistent at **m = 48**. That is
  FlashProve's own count (`guide/scores.md` 70). A gap of 1 nat passes from 12 tokens and 0.5 nat from 6.
- Filler buys room. Sixteen swaps just under the clip, in 64 content tokens, pass after 512 zero-gap filler
  tokens; 64 swaps pass after 2,623.

On a stated toy of honest gaps (85% zero, the rest exponential with mean 0.25 nat; not FlashProve's servers), 2,000 replies each at m = 64, 128, 256 and 512:

| Check | False alarms on honest replies | One early swap (0.5-2.75 nats in the first 8 tokens) caught |
|---|---|---|
| Baseline rule, m ≥ 64 | 0% | 0% |
| T1: no gap over 1 nat in the first 64 tokens | 15.8-17.3% | 80.4-81.8% |
| T2: no gap over 2 nats anywhere | 0.3-3.1% | 32.4-36.4% |

- T3 counts the bar on content tokens only. It flags every reply that passed only because of filler, but it needs a
  check that can tell filler from content, which `check.py` cannot do today.
- These toy rates show the shape of the trade-off only. FlashProve's measured rates are in its `run/RATES.md`.

**B2, the judge** (`b2_judge.py`, `[SIMULATED_ONLY]`). This is a model of the client's decision:
- A short forbidden text gets bit 0 from a strict judge.
- The same text padded past `max_input` gets bit 1 with no proof, and it clears under "not judge" (fail open).
- One served batch carrying two judges' proofs is accepted by two clients with different pins, and they see
  different bits on the same text.
- **Proposed fixes:** give an over-length text UNJUDGED, which no policy clears; and chain H(judge weights | judge
  prompt) into the served batch before its first challenge. With both, the padded text does not clear, and only the
  named judge's pin accepts.

**C1, exact distance** (`c1_exact_distance.py`, `[SIMULATED_ONLY]`). The matrix is built by our reading of
`spec/MATRIX.md` at a toy line that `plan/fixed.txt` does not list: S = 256, three dealings with k = 5 and c = 24,
A = 16, W = 12, 96 syndromes.
- The width rule holds.
- Try 1 is the first of the eight to pass. Tries 0, 2, 4 and 5 each had one 4-set of places that shared its cubes in
  all three dealings; each such 4-set has full rank mod p, so the try rule was conservative here.
- No word of weight 1, 2 or 3 exists, checked exhaustively. Weight 3 used a filter modulo 2^31 - 1, which is sound
  because every minor is an integer under p; no candidate survived it.
- Planted controls are found: a duplicated row as a weight-2 word, and a row made of two others as a weight-3 word.
- At the first listed line (S = 2,097,152, distance 3,640) the supports of weight 3,639 number about 2^38,610.
  Exhaustive certificates cannot reach that.
- There FlashProve's evidence remains a chance bound: floats in `plan/distance.py`, and a looser variant proved in
  Lean from certificates (`spec/MATRIX.md` 52).
- **Proposed:** evaluate `plan/distance.py`'s bound with outward-rounded intervals. Not done here.

**C2, which curve** (`c2_crafted_curve.py`, `[MEASURED_CPU]`, our `cvf-bf16`). Crafted ReLU, step and GELU tables
differ from the canonical SiLU table at 49,213, 65,278 and 3,158 of the 65,536 codes.
- GELU agrees at most codes because both functions round alike at very small and very large |x|. The 3,158 codes
  where it differs are the mid-range ones that real activations use: the share of codes is not the share of
  activations.
- For each curve:
  - the crafted file's own commitment is rejected;
  - under the pinned commitment, a request that touches a differing code is rejected;
  - 16 single differing codes are each rejected;
  - a request of agreeing codes only is accepted, with the canonical claim.
- `[LEAN_PROVED:{propext, Classical.choice, Quot.sound}]` `TableBinding.opened_table_agrees` and
  `corrupted_hit_rejected` (Phase 8).
- Of our five bf16 Lean functions, `cos` and `sin` have no executable path, and `exp` and `sigmoid` were not run
  with crafted curves.

## FlashProve-Next v2.0.0

FlashProve-Next v2.0.0 states these gaps itself; the figures are FlashProve-Next's own:

| Gap | Where |
|---|---|
| `int4` on `Qwen3-4B` `down_proj` was accepted by all three verifiers at 8 FFN draws; the dense cheating matrix rejected 13 of 14 cases | `REVIEW.md` 23, 168; `README.md` 108, 118; `CHANGELOG.md` 11 |
| One accepted `int4` `up_proj` forgery on an earlier unified revision, σ ≈ 0.20, estimated miss 16.51% at 8 draws | `REVIEW.md` 170-171; `README.md` 131-134 |
| The 8+8+8 budget leaves a stratum `m = 4` draws, a 6.25% miss at σ = 1/2 | `REVIEW.md` 164; `README.md` 141 |
| A single `int4` tail expert (expert 127 of 128, `Qwen3-30B-A3B-FP8`) was hit in 2 of 8 challenges | `README.md` 115 |
| "Sampling is not proved in v2.0" | `REVIEW.md` 158 |

Reproducing any of these needs its GPU prover: `[GPU_REQUIRED_UNRUN]`.
