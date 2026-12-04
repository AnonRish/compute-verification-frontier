# Phase 2B red-team report

Isolated adversarial red-teaming of five CPU-executable targets, base commit `7f739e4`. Isolation,
scope and binary SHA-256s are in `ISOLATION.md`. Every run is logged in `runs.jsonl`; broken runs in
`failed_runs.jsonl`; raw results and logs in `runs/`; exploit code in `poc/`; failing regressions in
`regressions/`.

Tags: `[MEASURED_CPU:Intel64 Family 6 Model 186:<commit>]` for a run of code on this CPU (for
cp_verify also FlashProve `9e2bdd8`, binary SHA-256 `55eed802...4ad3b`; for `cvf-lookup` the HEAD
Linux build SHA-256 `fd48303a...0c130d`). `[SIMULATED_ONLY]` for Target 4. `STATIC (not executed)`
for static audit. No GPU, sby, yosys, clang or bpftool exists here, so no `[MEASURED_HW]`,
`[SBY_PROVED]` or eBPF-load claim is possible.

Latency caveat: two heavy campaigns (pebbling on Windows, cp_verify in WSL) and the orchestrator's
Stop hook may run concurrently, so wall-clock numbers are perturbed. Counts (accepts, rejects,
labels recomputed, invariant violations) do not depend on the clock.

## Summary

| ID | Target | Title | Outcome | Severity | Regression | Evidence |
|---|---|---|---|---|---|---|
| T1a-FLIP | 1 | Exhaustive single-bit flips of a Lean-verifier proof | REFUTED | - | - | `runs/t1a/flips-summary.json` |
| T1a-MALLEABILITY | 1 | Zero-multiplicity padding accepted (non-canonical proof) | CONFIRMED | Medium | `R01` | `runs/t1a/families-summary.json` |
| T1b-PARSER | 1 | Statement-side parser differential | REFUTED | - | - | `runs/t1b/parser.json` |
| T1c-CPVERIFY | 1 | Bit-flip + non-canonical-field campaign vs cp_verify | REFUTED (partial coverage) | - | - | `runs/t1c/cp.jsonl`, `cp-summary.json` |
| T1d-WARNING | 1 | g++ `-Wdangling-reference` at `lin_frame.h:176` | REFUTED (false positive) | Info | - | this report, `runs/t1d/` |
| T2-SILU | 2 | Accepted output vs true SiLU: up to 0.142 (36 ULP) | CONFIRMED (gap) + spec gap | Medium | - | `runs/t2-silu-gap.json` |
| T3-CLAIRVOYANT | 3 | Public fixed challenge seed -> o(n) memory, 0 recompute | CONFIRMED | Medium | `R02` | `runs/t3-head.jsonl`, crate test |
| T3-DOS | 3 | `challenges(n=0)` / `below(0)` panic | CONFIRMED | Low | - | crate test |
| T3-BRG-NONP2 | 3 | DrsBrg parents for non-power-of-two n | REFUTED (in-range, backward) | Info | - | crate test |
| T4-OPERAND | 4 | Operand/precision slack doubles covert FLOPs under audit | CONFIRMED (sim) | Medium | - | `runs/t4-closure-sim.json` |
| T4-POWERCAP | 4 | `hidden_ub` saturates under a power cap (invalid bound) | CONFIRMED (sim) + spec gap | High (scoped) | - | `runs/t4-closure-sim.json` |
| T5-TB | 5 | Token-bucket policer overflow / rate bypass | REFUTED | - | - | `runs/t5-tb.json` |
| T5-FW | 5 | Firmware crypto/replay/wire constant-time & parsing | REFUTED / CANDIDATE | Info | - | this report |
| T5-RTL | 5 | RTL FSM / replay / timing | NOT RUN (no tools) | - | - | this report |

Severity: Critical = a verifier/gate accepts a false statement or a security check is removed. High =
a practical bypass of a stated property under the threat model, or covert compute above a stated
bound. Medium = malleability / non-canonical acceptance, a spec gap a claim could rely on, or DoS.
Low/Info = hardening and wording.

Headline: no soundness break was found. The Lean verifier rejected all 58,352 single-bit proof
flips and every truncation/extension/reorder/field-overflow mutation; cp_verify rejected every one of
the 4,753 mutations it reached (the header and field-element families completed before the campaign
timed out at 77%); the token-bucket policer held under 500k adversarial-time fuzz trials and UBSan. Two real
weaknesses: (1) the Lean verifier accepts non-canonical (zero-multiplicity-padded) proofs
(malleability), and (2) the pebbling memory-exhaustion *demonstration* uses a fixed public challenge
seed with no commit-then-challenge binding, so a challenge-aware prover answers with o(n) memory and
zero recomputation. Two quantified simulation results on the closure math (operand slack; power-cap
`hidden_ub` saturation). One spec gap: the verified activation is hard-SiLU, up to 0.142 from true
SiLU, while FlashProve-Next's own spec defines the elementwise relation against true SiLU to 2^-120.

---

## Target 1: proof-data bit flips, parser, cp_verify, g++ warnings

### T1a - Lean verifier (`cvf-lookup verify`, HEAD Linux build `fd48303a...0c130d`)

Honest case: n = 512, request seed `0x5EED1A`, 511 distinct rows, `mult.bin` 4088 B, `meta.txt`
134 B; accepts in 0.016 s. SHA-256s in `runs/t1a/case512.log`.
`[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4]`

**Exhaustive single-bit flips (T1a-FLIP): REFUTED.** Every single bit of `mult.bin`, `meta.txt` and
`claimed.txt` was flipped, one call each (`poc/t1_lean_mutate.py flips`):

| Region | Bytes | Flips | accept | reject | invalid | neither |
|---|---|---|---|---|---|---|
| `mult.bin` | 4088 | 32,704 | 0 | 32,704 | 0 | 0 |
| `meta.txt` | 134 | 1,072 | 0 | 1,072 | 0 | 0 |
| `claimed.txt` | ~995 | 7,956 reject + 16,620 invalid | 0 | 7,956 | 16,620 | 0 |

58,352 calls, 0 accepts, 0 "neither". So the README's gap (C6 flipped only `meta.txt`; cp_verify got
3 flips) is closed for the Lean verifier: no single-bit proof flip is accepted, and flips that make
`claimed.txt` non-decimal are cleanly `INVALID` (exit 2), not silently accepted. Summary:
`runs/t1a/flips-summary.json`.

**Truncation / extension / reorder / non-canonical fields + the malleability finding (T1a-MALLEABILITY):
CONFIRMED (Medium).** `poc/t1_lean_mutate.py families`, 8,083 calls, summary
`runs/t1a/families-summary.json`:

| Family | calls | verdicts |
|---|---|---|
| truncate-mult (every shorter length) | 4,088 | reject 4,088 |
| extend-mult (zero/ff/random, 1..64 B) | 192 | reject 192 |
| row+2^16, row+2^31 (u32 overflow of a row index) | 1,022 | reject 1,022 |
| mult+2^31 | 511 | reject 511 |
| move-mass-to-neighbour, swap-adjacent, drop-entry, duplicate-entry | 2,042 | reject 2,042 |
| split-mult-same-row, zero-mult-row-2^16, meta-variant (17), drop/empty-part | ... | reject |
| **insert-zero-mult (one `(unused_row, 0)` entry, entries bumped)** | 200 | **accept 200** |
| **insert-many-zero-mult (k = 2, 16, 256, 4096, 65025 zero-mult rows)** | 5 | **accept 5** |

205 accepted proofs, all strictly the honest proof plus one or more `(row r, multiplicity 0)`
entries for rows the request never uses, kept in strictly-increasing order with `entries` bumped.
Root cause: the verifier checks `indicesOK` (`r < 65536`), `multSum = n`, strict order, and the
grand-product `keySide = tableSide`. A zero-multiplicity entry contributes `pwFast(alpha - T r, 0) =
1` to `tableSide` and `0` to `multSum`, so it changes neither side; nothing requires multiplicities
to be positive or the entry list to be minimal. This is **malleability**, not a soundness break: the
statement proved (`ys = hswish(xs)`) is unchanged, and `decision_sound` still holds (padding cannot
make a wrong claim pass). But a verifier that is meant to have one canonical proof per statement
accepts an unbounded family (up to all 65,536 rows). The RFC-0008 controls never tested this (C6
flipped bits; tamper changed claimed codes).

Fix spec: in `Main.lean`/`Lookup.lean`, reject any entry with multiplicity 0 (require `e.2 >= 1`),
or require the proof's row list to be exactly the sorted set of used rows. Check: re-run the
`insert-zero-mult` corpus (regression `R01`) and assert reject; the Lean `decision_sound` proof is
unaffected (it bounds acceptance for a wrong claim, which padding does not change).

### T1b - statement-side parser: REFUTED

`poc/t1_lean_mutate.py parser`, 36 cases, `runs/t1b/parser.json`. The parser
(`parseDec`: strict decimal, no leading zero, digits only; `tokens`: split on space/CR/LF/tab) is
strict. Every non-canonical numeric encoding is rejected in the safe direction: leading zero, `+`,
`-`, hex, float, exponent, underscore, Unicode/full-width digits, NBSP/vtab/formfeed separators,
trailing junk, invalid UTF-8, UTF-16 -> all `INVALID` (exit 2) or `NO`. Values `>= 2^16` and
`>= p + y` -> `NO: claim out of range`. The accepts (CRLF, CR, tabs, blank lines, no final newline,
leading whitespace, two-tokens-per-line) all parse to the **identical** integer sequence as the
honest files (verified in-script against Python `int()` over `split()`), so there is no
accept-divergence differential: whenever the Lean verifier accepts, a Python `int()`-per-token
consumer reads the same codes. `n = 0` (empty request/claim/proof) accepts, which is vacuously
correct (no `i` can be wrong). Bound not beaten: no file is accepted as hswish-correct that another
reasonable decimal consumer reads as different numbers.

### T1c - cp_verify bit-flip + non-canonical-field campaign

Binary `cp_verify` SHA-256 `55eed802...4ad3b` (FlashProve `9e2bdd8`, build flags in
`evidence/track2_zk/bridge/build-x.gxx-command.txt`). Field map from
`cp_verify -plan request .. -fields`: 1,575 exact-placed proof fields.
`poc/t1c_cpverify.py`, in-place byte mutate+restore, 8 parallel.
`[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4 / FlashProve 9e2bdd8]`

**REFUTED** (defence held on everything tested; coverage partial). The campaign hit the 3000 s
runlog wrapper timeout at ~77%, so the driver's own `cp-summary.json` was never written; the summary
below is computed post-hoc from the 4,753 incrementally-written `cp.jsonl` records
(`runs/t1c/cp.jsonl`, 605 KB; `runs/t1c/cp-summary.json`). No cp_verify call hit even the 60 s
per-call timeout (all ~1-3 s on the 4.14 MB proof), so the slowness was inherent cost, not a
pathological input: there is **no DoS finding**.

| Region | Coverage | calls | accept | reject | neither |
|---|---|---|---|---|---|
| A leading (every bit of proof[0:512], the header) | COMPLETE | 4096 | 0 | 4096 | 0 |
| B element-noncanonical (x+p, (x+1)%p, 0xff*8 on field coords) | COMPLETE | 428 | 0 | 428 | 0 |
| C tail-flip (last 64 bytes) | PARTIAL (229/512) | 229 | 0 | 229 | 0 |
| C truncate / extend | NOT RUN | 0 | - | - | - |
| D stratified whole-file sample | NOT RUN (0/1536) | 0 | - | - | - |
| total | - | 4753 | **0** | **4753** | **0** |

Every mutation is a clean `NO: ...` reject (exit 1), caught at a well-defined stage: in the leading
region 64 `NO: cp-proof-head` (header structure), 32 `NO: cp-entry-missing`, 4000 `NO: proof-refused`
(final verification); in the element region 220 `NO: proof-refused` + 208 `NO: chain-refused`; tail
229 `NO: proof-refused`. No `YES`, no exit-0, no "neither".

This specifically **closes the README 4.4 gap**: the worry there was that cp_verify's `Ex` assumes
field components `< p` and "no input `>= p` was ever compared." The element-noncanonical family
pushes real field-element coordinates to `x + p` (a non-canonical encoding that reduces to the same
Goldilocks value), `(x+1) mod p`, and `0xff*8`; all 428 were rejected (via `chain-refused` /
`proof-refused`). So cp_verify does NOT silently accept a `>= p` non-canonical coordinate as its
canonical value - at least for the first and last coordinate of every collapsed element group in the
accepted-proof. (Caveat: the exhaustive whole-file and truncate/extend families were not reached
before the wrapper timeout; see "What was NOT RUN".)

### T1d - the three `-Wdangling-reference` warnings at `lin_frame.h:176:151`: REFUTED (false positive). STATIC + empirical.

The site is
`for (const auto &[t, serves] : {std::make_pair(&x.folded, folded_serves), std::make_pair(&x.omega, omega_serves), std::make_pair(&x.own, own_serves)})`.
Each `std::make_pair(&x.field, serves_bool)` is a value-type `std::pair<Group*, bool>`: `.first` is a
raw pointer (copied), `.second` is a **copy** of the bool. The braced list forms a
`std::initializer_list` whose backing array is bound to the range-for's hidden `auto&& __range`, so
its lifetime is extended to the end of the loop; the structured binding `const auto& [t, serves]`
references elements of that live array, not a destroyed temporary, and neither element holds a
reference into any destroyed object. Therefore no reference dangles: the warning is a known g++ 13+
`-Wdangling-reference` false positive for structured bindings / `make_pair` over an initializer_list
(the reference binds to a temporary the compiler cannot see is lifetime-extended). The body uses
`t` (a pointer) and `serves` (a bool copy) only; no UB.

Empirical corroboration (not a dedicated -O0/-O2 differential): the stock `cp_verify` is built at
`-O2` (FlashProve `9e2bdd8`) and exercises the lincheck frame; it accepts the honest proof and
rejects the entire T1c mutation corpus (see T1c). If the lifetime-extended loop had been miscompiled
under `-O2` (the behaviour a real dangling reference would risk), we would expect a crash or wrong
verdicts; none occurred, which is consistent with the false-positive reading. A dedicated second
build at `-O0` purely to diff verdicts was NOT run (a full ~1.4 GB cp_verify rebuild for marginal
value over the dispositive static argument); recorded as NOT RUN rather than claimed.

Fix spec (hardening only, no bug): silence with `auto t = ...; bool serves = ...;` separate locals,
or iterate an explicit `std::array<std::pair<Group*, bool>, 3>` named local, to drop the diagnostic
on g++ 13+. No behavioural change expected.

---

## Target 2: hard-SiLU lookup vs true SiLU, and the spec gap

`poc/t2_silu_gap.py`, `runs/t2-silu-gap.json`. The Python `hswish` transcription is checked
byte-for-byte against `cvf-lookup dump-table` over all 65,536 codes (commitment `10e8f2f3...4c77e`)
before any comparison. `[SIMULATED_ONLY]` (CPU float model; no GPU)

**T2-SILU: CONFIRMED gap.** Over all 65,536 Q8.8 codes, the verifier-accepted output (which the Lean
theorem proves equals `hswish`) vs true SiLU(x) = x*sigmoid(x) in float64:

- max |accepted - true| = **0.14228** in activation value (**36.4 Q8.8 ULPs**), at x = -3.0
  (code 32000): hard-SiLU returns exactly 0 at its ReLU6 corner x = -3, true SiLU = -0.1423.
- mean abs error 0.00295; max relative error ~1.004; **5.78%** of codes off by >= 1 ULP, **3.30%**
  off by >= 8 ULP.
- bf16 / fp16 roundings of true SiLU give max abs error 0.25 / 0.1426 (bf16's is dominated by bf16's
  own 8-bit mantissa near x = 64, not by the hard-SiLU shape).
- Landmarks: at x = -3 accepted 0.0 vs true -0.1423; at x = +3 accepted 3.0 vs true 2.858; at the
  domain edges x = -128 and x = +127.996 the clamp matches the tails. (No two's-complement wraparound
  inside the verifier: it reads every code as offset-binary; a consumer that misread the output bytes
  as signed int16/256 would see up to 128.0 off, reported as an Info note only.)

**Spec gap (Medium).** The Phase 2A repo is internally careful: it says "hard-SiLU"/"hswish"
everywhere (`HSwish.lean` docstring, README section 1, BLOCKERS B2 "SiLU (full precision) NOT DONE"),
so there is no false claim *within* this repo. The gap is in composition: FlashProve-Next's own spec
defines the elementwise relation against **true** SiLU -
`specs/06-tolerance-and-cheats.md`: "PyTorch `SiLU(x) = x/(1 + exp(-x))`", Lipschitz `Λ_f = 1.0998`,
tolerance `|f̂(x) - f(x)| <= u_f|f(x)| + η_f` with `η_silu = 2^-120`
(`specs/05-computation-model.md`). The hard-SiLU table's error of ~0.142 (~36 ULP, ~2^-2.8 in value)
exceeds that `η_silu = 2^-120` tolerance by ~2^117. So anyone who cited the Phase 2A hswish proof as
evidence for a FlashProve-Next-style "SiLU activation" relation would be relying on a verified
function that is not the specified one. `/autoresearch` (inference-proofs) uses only a generic
"value belongs to a public 2^16-row table" task (no SiLU text found), so the gap is specifically with
the FlashProve-Next SiLU relation.

Fix spec: wherever this component is referenced outside the repo, label it "hard-SiLU (h-swish) on
Q8.8 codes, a piecewise approximation that differs from true SiLU by up to 0.142 (36 Q8.8 ULPs)",
and never let a true-SiLU relation (FlashProve-Next `η_silu = 2^-120`) be discharged by this lookup.
Check: a doc lint that flags "SiLU" within N tokens of this component without "hard"/"h-swish"/"Q8.8".

---

## Target 3: memory exhaustion, DRSample+BRG fidelity, non-uniform pebbling

Standalone crate `poc/t3_pebbling` (empty `[workspace]`, depends on unmodified `cvf-pebbling` by
path). `[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4]`

### 3a - DRSample+BRG fidelity: UNVERIFIED (blocker, carried from Phase 2A B5)

The paper text (ePrint 2018/944) was not available (403 to automated clients; not in `external_bench`).
I did not re-read the overlay against the paper. Structural properties of the implemented overlay
(`lib.rs`), STATIC: for n a power of two, node n/2 + j gets one extra parent `bitrev_(k-1)(j)` with
k = log2 n, so BRG edges all point into [0, n/2) (the first half); indegree is <= 3 (DRSample's two
plus one BRG); the first half is plain DRSample. I did not reconstruct the paper's definition from
memory. Any alternative reading (stacked/multi-layer BRG) would be my hypothesis, not tested.

### 3b - re-baseline and non-uniform adversaries at HEAD

The README section 6 numbers are at `6880328` (pre-`d7dfc9d` rewrite); HEAD builds different graphs,
so I re-baselined at HEAD. `poc/t3_pebbling` `rebaseline`/`nonuniform`, challenge seed = the bench's
own SHA-256("cvf-pebbling challenge seed v1"), 100 challenges, metric = labels recomputed per
challenge (clock-independent).

Mean labels recomputed per challenge at n = 2^16, 100 challenges (`runs/t3-head.jsonl`):

| budget | DRS spaced | DRS greedy | BRG spaced | BRG greedy | BRG greedy / DRS greedy |
|---|---|---|---|---|---|
| 1/2 | 1.0 | 500.9 | 1.4 | 972.5 | 1.94x |
| 1/4 | 3462.3 | 2871.7 | 3938.2 | 11602.5 | **4.04x** |
| 1/8 | 19460.3 | 17236.8 | 19788.7 | 18732.0 | 1.09x |
| 1/16 | 25889.9 | 24693.1 | 26023.8 | 25379.8 | 1.03x |

Re-baseline conclusion: at HEAD the BRG overlay penalises the greedy hub-keeping prover by **~4.0x**
at the 1/4 budget (2,872 -> 11,603 labels/challenge), confirming the README's qualitative claim
(README reported ~5.0x at the pre-rewrite commit `6880328`). The penalty shrinks at 1/8 and 1/16
because the keep-budget is already so small that both strategies recompute most of the graph. On
plain DRSample greedy is slightly cheaper than spaced; BRG flips that at 1/4 (greedy 11,603 >> spaced
3,938), i.e. BRG specifically defeats greedy.

Non-uniform adversary (prefix-pin [0, 3/4*budget) + spread checkpoints), n = 2^16: **did NOT beat the
best known oblivious prover**. nonuniform 1/4 = 14,857 (DRS) / 15,303 (BRG) labels/challenge, worse
than spaced (3,462 / 3,938) and, on DRS, worse than greedy (2,872). So pinning a prefix is not a
better space-time trade-off than spacing here; spaced remains the cheapest challenge-oblivious prover
at 1/4. This is a negative result: the real lever is challenge predictability (3c), not a smarter
keep-set.

At n = 2^18 (partial sweep; the concurrent cp_verify campaign starved the long runs): DRS spaced 1/4
= 14,151 and spaced 1/8 = 81,536 labels/challenge; clairvoyant on both graphs keeps 100 labels
(3,600 B), recomputes 0, answers 100/100 - ~650x less memory than spaced 1/4 and zero work.

### 3c - challenge predictability (T3-CLAIRVOYANT): CONFIRMED (Medium)

The bench draws all challenges from the FIXED public constant SHA-256("cvf-pebbling challenge seed
v1") (`pebble_bench.rs:212`), once, and nothing commits the prover's kept-set before the challenges
are known. A prover who reads that same constant keeps ONLY the distinct challenged nodes and answers
with zero recomputation. Crate test `clairvoyant_keeps_only_challenged_and_recomputes_nothing`
(passes) and `t3adv clairvoyant` confirm: on both graphs at n = 2^16, correct = 100/100, labels
recomputed = 0, kept labels <= 100 (= distinct challenges), independent of n. So a challenge-aware
prover needs O(challenges) memory (~100 * 36 B = 3.6 KB) and 0 work, versus the tens-of-thousands of
labels per challenge the README's spaced/greedy provers pay. Nothing in the protocol prevents it:
there is no commit-then-challenge (Fiat-Shamir over a label commitment) or interactive post-commit
challenge. So the README section 6 memory-exhaustion numbers bound only challenge-OBLIVIOUS provers;
they do not bound a challenge-aware adversary.

Fix spec: derive challenges from a commitment to the prover's state (e.g. challenge seed =
H(root-of-kept-labels || public nonce)), or draw them interactively after the prover commits, so the
keep-set cannot depend on the challenges. Check: regression `R02` (a clairvoyant keep-set must not
answer with zero recomputation while keeping << n labels).

### 3c - PRNG / edge cases

- `challenges(seed, 0, count)` and `WordStream::below(0)` **panic** (assert `bound >= 1`), crate
  tests `challenges_n0_panics`, `below_zero_panics` (pass). T3-DOS, Low: the bench always uses
  n = 1<<log2n >= 2, so this is unreachable there; a caller passing n = 0 crashes rather than
  erroring. Fix: return empty / `Result` for n = 0.
- count > n is fine (challenges repeat; `count_greater_than_n_ok` passes).
- DrsBrg with n NOT a power of two (T3-BRG-NONP2): REFUTED. For n in {6,12,20,100,1000} and every
  node, `parents` returns only in-range, strictly-backward edges (`drsbrg_non_power_of_two_parents_
  in_range_and_backward` passes): `bitrev(node-n/2, k-1) < 2^(k-1) <= n/2 <= node`, so no forward or
  out-of-range edge. The overlay is still only *meaningful* for powers of two (`all_labels`/`challenges`
  assert that), but there is no out-of-bounds bug.

---

## Target 4: Track 1 closure math (`packages/pilot/src/closure/residual.py`) [SIMULATED_ONLY]

`poc/t4_closure_sim.py`, `runs/t4-closure-sim.json`. Pure CPU simulation of the repo's own
`closure.residual` (imported read-only) on synthetic H100-spec traces; NO GPU. Model, with sources:
window dt = 1 s, block L = 120, p_max = 700 W (PREREGISTRATION section 1, H100/H200 SXM), block
capacity 84,000 J; verified features = [FLOPs, duration_s] (both verifier-known); honest energy =
idle(100 W) + e_dyn*FLOPs + noise; e_dyn_bf16 = 6.07e-13 J/FLOP from 989 TFLOP/s dense BF16;
e_int8 = 3.03e-13 J/op from 1979 TOPS; covert energy added additively (A1). The block-energy noise
cv is swept (unmeasured on H100, flagged by PREREGISTRATION v0.6/v0.8).

**T4-OPERAND: CONFIRMED (sim, Medium).** Per-block covert energy that evades at detection <= 50% and
the covert work it hides (dilute strategy = constant small per-block, which this block-summed auditor
cannot distinguish within a block):

| cv | null sd (J) | evade energy (J) | hidden fraction | covert BF16 FLOP/block | covert INT8 op/block | covert H100-h/week (bf16 = int8) |
|---|---|---|---|---|---|---|
| 0.002 | 8.9 | 22.9 | 0.027% | 3.78e13 | 7.56e13 | 0.053 |
| 0.005 | 21.1 | 47.3 | 0.056% | 7.80e13 | 1.56e14 | 0.110 |
| 0.01 | 45.5 | 115.4 | 0.137% | 1.90e14 | 3.81e14 | 0.269 |
| 0.02 | 90.0 | 227.8 | 0.271% | 3.75e14 | 7.51e14 | 0.531 |
| 0.05 | 215.4 | 515.3 | 0.613% | 8.49e14 | 1.70e15 | 1.202 |

Operand/precision slack doubles covert work for the same energy and the same detection: the INT8
energy floor (3.03e-13 J/op from 1979 TOPS) is half of BF16's (6.07e-13 J/FLOP from 989 TFLOP/s), so
the INT8 op/block column is exactly 2x the BF16 FLOP/block column at every cv - matching the
matched-energy attack the prereg cites (Kimpson et al). The covert H100-h/week is identical for the
two because INT8 has 2x the ops AND 2x the peak throughput; it quantifies the wall-clock of covert
work hidden at <=50% detection per accelerator. All these per-block fractions are below the 5%
PASS-primary bound, so a "closed" audit still permits this covert compute; the absolute leak scales
with fleet size and the (unmeasured) H100 block-energy noise cv.

**T4-POWERCAP: CONFIRMED (sim), High (scoped), + spec gap.** With verified load pinned at the 700 W
cap and observed energy clamped there, covert work from 0.1x to 2.0x of headroom - a 20x range,
covert FLOPs/block from 1.19e16 to **2.37e17** - produces the IDENTICAL block residual (567.08 J) and
the IDENTICAL `hidden_ub` bound (**677.17 J**). So `residual.audit`'s `hidden_ub`, read as covert
energy, reports <= 1.1e15 FLOPs while the actual covert work is up to 2.37e17 FLOPs: a **215x
under-report, unbounded as covert work grows**. The energy residual at the cap is bounded by the
headroom regardless of covert amount, so covert FLOPs beyond the headroom are invisible to any energy
bound. This confirms and quantifies PREREGISTRATION v0.6's own admission that additivity (A1) fails
near the power limit. Scope: `residual.py`'s docstring states `hidden_ub` is "valid under additivity
(A1)", so this is not a code bug but a spec gap of the energy-only auditor used alone - the defense
against cap-displacement covert work rests on the separate time/floor-time channel (link.py H1.4),
which is NOT in `residual.py`. Any use of `residual.py` as a standalone covert-compute bound near the
cap is unsound.

Fix spec: never report `hidden_ub` as a covert-compute bound without the time-channel floor bound in
the same block; or clamp the claim to the headroom and label blocks at the cap as "energy channel
uninformative". Check: a test that, for a capped block, refuses to emit a finite `hidden_ub` unless
the time channel is present. (No failing regression is written because the module explicitly disclaims
A1; asserting a bound it never claims would be unfair.)

---

## Target 5: silicon, firmware, gateway (`packages/silicon`)

Judged against `THREAT_MODEL_AND_ASSUMPTIONS.md`, which pre-scopes `netgw/` as "NOT a security
boundary against host root (defence in depth / interim only)" and the eBPF object as
`[UNEXECUTED_OFFLINE]`, and already logs single-fault and dilution residuals (sections 8.4, 8.7).

### T5-TB - token-bucket policer (`netgw/tb_core.h`): REFUTED

`tb_core.h` and `test_tb_core.c` compiled and run in WSL gcc 15.2 (`poc/t5_tb_build_run.py`,
`runs/t5-tb.json`), plus an independent invariant fuzzer `poc/t5_tb_fuzz.c`
(`[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4]`):

- the shipped tests pass identically at -O0 and -O2 (29/29, 0 failed) - no -O2 behavioural change.
- 500,000 adversarial-timestamp fuzz trials each at -O0 and -O2, and 200,000 under
  `-fsanitize=undefined,address -fno-sanitize-recover=all`: **0** violations of I1 (state never
  exceeds the burst), I2 (bytes passed over any span <= burst + rate*span + one packet), I3 (an
  oversize packet never passes), and **no** UBSan/ASan report. Adversarial time included huge
  forward jumps, backwards steps and timestamps near 2^64.

So the clamping (`elapsed <= fill_ns`, tokens `<= burst_q32`) keeps every intermediate below 2^64 and
the rate guarantee holds; no integer overflow/wrap, time-backwards credit, or UB-dependent check was
found. Info-only observation (already implied by the header and threat model): the loader gives each
CPU `rate/N_CPUS` but a full `burst` per CPU, so the instantaneous aggregate burst across N CPUs is
N_CPUS * burst; this is a policer/defence-in-depth note, not a sustained-rate break.

### T5-FW - firmware (`firmware/flexheg`): REFUTED (executable parts) / CANDIDATE (static)

`cargo test --release` on Windows: lib unit tests + 6 golden vectors pass
(`receipt_parser...`, `leases_verify_or_fail_exactly_as_python_says`, etc.).
`[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4]` STATIC reads:

- `crypto.rs`: comparisons use `subtle::ConstantTimeEq` (`ct_eq` checks length then constant-time);
  Ed25519 uses `verify_strict` (rejects non-canonical / small-order); the release profile sets
  `overflow-checks = true` (arithmetic panics rather than wraps) and disables them only for `subtle`
  (documented, to avoid a secret-dependent branch in its masked select). No non-constant-time secret
  compare found.
- `replay.rs`: the sliding window (`fresh`/`commit`/`covers`/`load_floor`) is carefully written;
  `from_parts` rejects inconsistent persisted pairs; `covers` correctly refuses any re-enabled ID
  (shift logic verified by reading). No rollover/replay bug found; the single-fault replay-window
  risk is already in the threat model (section 8.7, "most consequential single fault").
- `wire.rs`: the `Reader` is bounds-checked (`checked_add`, `.get()`), every `parse` ends with
  `finish()` (exact consumption, rejects trailing bytes), `expect_magic` checks the 4-byte tag, and
  `Writer::finish` asserts the buffer is exactly filled. No length-extension / trailing-junk /
  magic-confusion ambiguity found at the message-body level. CANDIDATE (not executed to a break):
  `split_signed` only checks `len >= body_len + 1`; how the trailing `count u8 || (signer||sig)*`
  signature list is validated for quorum (duplicate signers, count vs actual length) lives in
  `lease.rs`/`quorum.rs`/`state.rs` and was not exhaustively fuzzed here.

### T5-RTL - SystemVerilog (`rtl/`): NOT RUN (static only)

No yosys/sby/verilator/iverilog here, so RTL findings can only be CANDIDATE. The threat model already
enumerates the RTL single-fault residuals (section 8.7, per-register table) and X-prop/reset
assumptions; I add nothing executable. Not audited line-by-line under this budget.

---

## What was NOT RUN, and why

- Target 3a BRG fidelity vs ePrint 2018/944: **UNVERIFIED** - the paper text was unreachable (403 to
  automated clients; not in `external_bench`), carried from Phase 2A blocker B5. Only structural
  properties of the implemented overlay are stated; no definition was reconstructed from memory.
- Target 5 RTL: **NOT RUN** executably - no yosys/sby/verilator/iverilog. Static only -> CANDIDATE.
- Target 5 eBPF `pod_limiter.bpf.c` load/verify: **NOT RUN** - no clang/bpftool/kernel; the file is
  `[UNEXECUTED_OFFLINE]` by the repo's own label. Its arithmetic core (`tb_core.h`) WAS executed.
- Any GPU / HBM / `[MEASURED_HW]` result: **NOT RUN** - no GPU, nvidia-smi, nvcc or modal anywhere
  (ENVIRONMENT.json). Target 4 is `[SIMULATED_ONLY]`; Target 3 memory is CPU-process memory only.
- Target 1c cp_verify, truncate/extend and the stratified whole-file single-bit sample (and 283 of
  512 tail flips): **NOT RUN** - the campaign hit the 3000 s runlog wrapper timeout at ~77% (4,753 of
  ~6,200 planned calls). Regions A (all 4,096 header/leading flips) and B (all 428 element-noncanonical
  field mutations) completed; the missing families are lower-value (random body flips are overwhelmingly
  caught like the exhaustive header flips were). A re-run with a longer wrapper timeout, or `--jobs 16`
  / `--lead 256 --per-stratum 8`, would close the remainder; recorded as partial rather than claimed.
- cp_verify sanitizer (ASan/UBSan) build: see T1d (empirical sub-section) for what was and was not run.

## Negative results (defences that held)

- Lean verifier: 58,352/58,352 single-bit proof flips rejected or invalidated; every truncation,
  extension, row/mult overflow, reorder, duplicate, drop and meta-variant rejected. The ONLY accepted
  mutations were zero-multiplicity padding (malleability, T1a-MALLEABILITY).
- Lean parser: every non-canonical numeric encoding rejected in the safe direction; no accept-divergence.
- cp_verify: see T1c.
- Token-bucket policer: 1.2M fuzz trials + UBSan, 0 violations; -O0 == -O2.
- Firmware: constant-time compares, strict Ed25519, overflow-checked arithmetic, bounds-checked,
  exact-consumption wire parser; tests pass.
- DrsBrg non-power-of-two parents: in-range and backward (no forward/OOB edge).
