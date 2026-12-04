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

## Phase 2C addendum (hardening; this section supersedes the statements it names)

This section was added in Phase 2C. The Phase 2B text below it is kept unchanged as the historical
record. Full register: `RESIDUALS.md`. Run index: `phase2c/README.md`.

- **R01 / T1a-MALLEABILITY: CLOSED.** `decision` rejects multiplicity-0 entries. Canonicity and
  uniqueness are proved in Lean (`decision_mults_pos`, `accepted_unique`, ...)
  `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`. R01 FAIL -> PASS (`phase2c/r01/`).
- **R02 / T3-CLAIRVOYANT: CLOSED** for the benchmark. Challenges come from a fresh OS-CSPRNG nonce
  drawn after the kept set is committed. R02 FAIL -> PASS (`phase2c/r02/`). It is a single-process
  benchmark, not a two-party protocol (see `RESIDUALS.md`).
- **3a BRG fidelity: no longer fully UNVERIFIED.** The reference code (Antiparallel-DRS-BRG `d2fe11d`)
  REPLACES the DRSample long edge with the BRG edge (indegree 2). Our `drsample+brg` ADDS it
  (indegree 3), so it is now tagged as an overlay variant, and a `drsample+brg-replace` variant was
  added. The paper's text is still unread. Details: `packages/zk-research/crates/pebbling/PROVENANCE.md`.
- **3b "best-vs-best BRG penalty ~1.37x at 1/4" is superseded.** That figure came from ONE fixed
  public challenge set. With fresh challenges (2 independent draws x 1,000 challenges per answer,
  n = 2^16, built clean from `c36ebe1`), the overlay variant's best-vs-best at 1/4 is **1.81x
  (1.66x and 1.96x)**; at 1/2 it is 1.47x; at 1/8 and 1/16 it is 1.05x and 0.99x. Greedy-vs-greedy
  at 1/4 is 5.32x. The reference-structure replace variant is **cheaper than plain DRSample** for the
  best strategy (spaced) at every budget from 1/4 down: 0.79x at 1/4, 0.64x at 1/8, 0.66x at 1/16.
  At 1/2 it is 0.95x. In this labels-recomputed metric it therefore adds no recomputation penalty
  over DRSample against a spaced prover `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`
  (`phase2c/r02/rebench_1000/`). A 5 x 100-challenge run
  (`phase2c/r02/rebench/`) gave 2.02x [1.06-2.94] for the overlay variant at 1/4: 100 challenges per
  answer is too few for this heavy-tailed metric.
- **T1d sanitizer differential: RUN (was NOT RUN).** UBSan, ASan (use-after-scope/return),
  pattern-init and gcov builds were done one at a time. Each built (peak RSS 1.37-1.88 GB, no OOM).
  Each gave 0 sanitizer reports and 0 verdict divergences on honest + 120 mutations, and gcov shows
  `lin_frame.h:176` executed. So the false-positive verdict now has runtime corroboration
  (`runs/t1d/phase2c/`).
- **T4-POWERCAP: wording corrected.** The statements above that the deployed time-channel defence
  "was not broken" (Changes item 3, Headline) and "held in my probe (T4-TIMECHANNEL / T4-DCBUS)"
  (T4-POWERCAP section) overstate the evidence. No time-channel probe was ever run: T4-DCBUS
  simulated the bus-energy channel only. The cited 321/321 is the repo's own non-adaptive Kaggle T4
  shakedown, not an H100 result and not a red-team result. Status: **`OPEN_UNTESTED_ON_GPU`**. The
  "Low" severity holds only if that defence survives an adversarial GPU test.

## Changes since commit 2660d3d (orchestrator review)

This commit addresses the review of `2660d3d`. Measurements here are tagged `2660d3d` (the pebbling
and sanitizer code is byte-identical to `7f739e4`; only `evidence/redteam/` changed between them).

1. **R01 and R02 can now turn PASS after a fix.** R01 no longer pins the vulnerable SHA-256; it runs
   the verifier built from the current checkout (`$CVF_LOOKUP_EXE` -> native `.lake` build -> WSL
   fallback), prints the path+SHA as provenance, and FAILs today on two independent builds (WSL
   `fd48303a...`, native Windows `8961327c...`). R02 no longer uses the red-team `t3adv` crate; it
   builds `pebble_bench` from the checkout (isolated temp copy, nothing under `packages/` written) and
   shows the bench's own `sweep` per-challenge fingerprint is reproduced from a public constant with
   no prover state. Both still FAIL at HEAD (`runs/run_all.out.txt`).
2. **Target 4 lag/window/alignment + tokens** (was missing): added `poc/t4_dcbus_sim.py` driving
   `closure.dcbus.align_offset`/`window_energy` -> T4-DCBUS, REFUTED in sim (energy conserved, 96-100%
   recovered across thermal-lag tau 0-5 s). Tokens: no FLOP-per-token constant exists in the energy
   closure path, so covert work is reported in FLOPs/joules (stated).
3. **T4-POWERCAP reclassified** High (scoped) -> Low (documented, HW-measured, already-mitigated
   limitation), citing `DEVIATIONS.md:289-291,355-357` and the repo's measured time-channel coverage
   (321/321); one sentence on why no regression; the deployed time-channel defence was not broken.
4. **Every CONFIRMED row now has a regression or a stated reason.** T3-DOS -> hardening note (Info,
   unreachable in the SUT); T2-SILU and T4-OPERAND each carry a one-line "why no regression".
5. **T2 tolerance arithmetic corrected.** The excess is measured against the full `Elem_f` bound
   `u_f|f|+η_silu`: 257x (bf16), 2056x (fp16), 1.68e7x (fp32), i.e. ~1/u_f, NOT 2^117. Qualitative
   conclusion unchanged.
6. **Hygiene.** T1d row now cites `runs/t1d/sanitizer.log` (no `sanitizer.json` exists: the run was
   OOM-reaped, see item 8); the T1c summary note was
   corrected (it wrongly said "A/B/C complete; D partial") and the report says so; six `runs.jsonl`
   entries got append-only correction lines; the "What was NOT RUN" list is now explicit.
7. **T1c finished** (SHOULD DO): all planned families run, 6,580 calls, 0 accept (`--jobs 6`, memory-
   safe after a `--jobs 16` attempt was OOM-reaped - logged in `failed_runs.jsonl`).
8. **T1d empirical** (SHOULD DO): the driver `poc/t1d_sanitizer.py` builds unmodified `cp_verify.cpp`
   with ASan+UBSan and with `-ftrivial-auto-var-init=pattern` and diffs verdicts+stdout vs stock. The
   run was **OOM-reaped mid-compile and NOT restarted** (reaper instruction), so this differential is
   NOT RUN; the T1d false-positive verdict rests on the static argument + the -O2 behavioural evidence.
9. **T3 best-vs-best + hybrid** (SHOULD DO): best-vs-best BRG penalty is ~1.37x at 1/4 (not 4x); the
   hub+spacing hybrid (`poc/t3_hybrid_run.py`, `runs/t3-hybrid.jsonl`) does not beat the best single
   strategy. Parallel-recompute latency is listed under "What was NOT RUN".

## Summary

| ID | Target | Title | Outcome | Severity | Regression | Evidence |
|---|---|---|---|---|---|---|
| T1a-FLIP | 1 | Exhaustive single-bit flips of a Lean-verifier proof | REFUTED | - | - | `runs/t1a/flips-summary.json` |
| T1a-MALLEABILITY | 1 | Zero-multiplicity padding accepted (non-canonical proof) | CONFIRMED | Medium | `R01` | `runs/t1a/families-summary.json` |
| T1b-PARSER | 1 | Statement-side parser differential | REFUTED | - | - | `runs/t1b/parser.json` |
| T1c-CPVERIFY | 1 | Bit-flip + non-canonical-field campaign vs cp_verify | REFUTED (full planned coverage: 6,580 calls, 0 accept) | - | - | `runs/t1c/cp.jsonl`, `cp-summary.json` |
| T1d-WARNING | 1 | g++ `-Wdangling-reference` at `lin_frame.h:176` | REFUTED (false positive; static + -O2 behaviour) | Info | - | this report; `poc/t1d_sanitizer.py`, `runs/t1d/sanitizer.log` (build OOM-reaped) |
| T2-SILU | 2 | Accepted output vs true SiLU: up to 0.142 (36 ULP) | CONFIRMED (gap) + spec gap | Medium | - | `runs/t2-silu-gap.json` |
| T3-CLAIRVOYANT | 3 | Public fixed challenge seed -> o(n) memory, 0 recompute | CONFIRMED | Medium | `R02` | `runs/t3-head.jsonl`, crate test |
| T3-DOS | 3 | `challenges(n=0)` / `below(0)` panic | CONFIRMED (reclassified hardening note) | Info | - (unreachable in SUT) | crate test |
| T3-BRG-NONP2 | 3 | DrsBrg parents for non-power-of-two n | REFUTED (in-range, backward) | Info | - | crate test |
| T3-PENALTY | 3 | Can the BRG penalty be cut? (best-vs-best; hub+spacing hybrid) | Best-vs-best penalty is about 1.37x at 1/4 (the 4x figure is greedy-vs-greedy); the hybrid does not beat the best single strategy | Info | - | `runs/t3-head.jsonl`, `runs/t3-hybrid.jsonl` |
| T4-OPERAND | 4 | Operand/precision slack doubles covert FLOPs under audit | CONFIRMED (sim) | Medium | - (detection floor, not a bypass) | `runs/t4-closure-sim.json` |
| T4-POWERCAP | 4 | `hidden_ub` blind at the power cap | LIMITATION (sim; documented + HW-measured + mitigated) | Low | - (documented limitation; the repo's own time-channel coverage, 321/321, is cited; not re-tested here) | `runs/t4-closure-sim.json`, DEVIATIONS.md:289-291,355-357 |
| T4-DCBUS | 4 | Hide covert work via thermal lag / window alignment | REFUTED (sim) | - | - | `runs/t4-dcbus-sim.json` |
| T5-TB | 5 | Token-bucket policer overflow / rate bypass | REFUTED | - | - | `runs/t5-tb.json` |
| T5-FW | 5 | Firmware crypto/replay/wire constant-time & parsing | REFUTED / CANDIDATE | Info | - | this report |
| T5-RTL | 5 | RTL FSM / replay / timing | NOT RUN (no tools) | - | - | this report |

Severity: Critical = a verifier/gate accepts a false statement or a security check is removed. High =
a practical bypass of a stated property under the threat model, or covert compute above a stated
bound. Medium = malleability / non-canonical acceptance, a spec gap a claim could rely on, or DoS.
Low/Info = hardening and wording.

Headline: no soundness break was found. The Lean verifier rejected all 58,352 single-bit proof
flips and every truncation/extension/reorder/field-overflow mutation; cp_verify rejected all 6,580
planned mutations (every header bit, all non-canonical field-element cases, every tail bit, truncation,
extension and a 1,536-flip body sample); the token-bucket policer held under 500k adversarial-time fuzz trials and UBSan. Two real
weaknesses: (1) the Lean verifier accepts non-canonical (zero-multiplicity-padded) proofs
(malleability), and (2) the pebbling memory-exhaustion *demonstration* uses a fixed public challenge
seed with no commit-then-challenge binding, so a challenge-aware prover answers with o(n) memory and
zero recomputation. One quantified simulation result on the closure math (operand/precision slack, a
detection-floor capacity). One spec gap: the verified activation is hard-SiLU, which violates
FlashProve-Next's `Elem_f` SiLU contract (`u_f|f|+η_silu`) by 257x (bf16) to 1.68e7x (fp32). The
power-cap `hidden_ub` blind spot (T4-POWERCAP) is a real limitation but is already documented,
hardware-measured and mitigated by the time channel in the repo, so it is reclassified Low; the
attempt to hide covert work from the independent DC-bus meter via thermal lag was REFUTED in sim.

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
unaffected (it bounds acceptance for a wrong claim, which padding does not change). `R01` tests the
verifier built from the current checkout. It checks `$CVF_LOOKUP_EXE`, then the native `.lake` build,
then falls back to WSL, and prints the SHA-256 as provenance. The SHA is not pinned (it was in
`2660d3d`, so a fixed build could only SKIP; that was corrected in review). It FAILs today on two
independent builds: the WSL Linux build `fd48303a...` and the native Windows build `8961327c...`.
`[MEASURED_CPU:Intel64 Family 6 Model 186:2660d3d]`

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
`poc/t1c_cpverify.py`, in-place byte mutate+restore; 8 parallel for A/B, 6 parallel for C/D (the
driver gained `as_completed`+flush and an `--only` region filter between runs; neither changes how a
mutation is built or scored).
`[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4 (A,B) / 2660d3d (C,D); cp_verify 55eed802..., FlashProve 9e2bdd8]`

**REFUTED, full coverage.** 6,580 mutations across every planned region, **0 accept, 0 neither**.
Assembled from two runs (review item 7): regions A and B from the first run (`--jobs 8`; it hit the
3000 s wrapper timeout at 77%, after A and B were complete), and regions C and D from a rerun of only
the missing families (`--only tail-flip,truncate,extend,stratified --jobs 6`, exit 0, 1,493 s). The
merged corpus is `runs/t1c/cp.jsonl` (889 KB, SHA-256 `c2ba412c...b1049`); the summary is
`runs/t1c/cp-summary.json`. The merged `cp.jsonl` is derived (the merge step rewrote it); the first
run's raw records are in `runs/t1c/cp-run1-2660d3d.jsonl`, restored byte-for-byte from `2660d3d`
(git blob `882f77c9...`), including its header line and the 229 tail-flip records
`[MEASURED_CPU:Intel64 Family 6 Model 186:7f739e4]` that the merge did not carry over.
**Correction:** the summary committed in `2660d3d` carried the note
"regions A/B/C complete; D=stratified partial", which contradicted its own data (C was 229/512;
truncate/extend and D were not run). The regenerated summary replaces it and says so in its `note`.
The interrupted attempts are kept for the record: `runs/t1c/cp-full-interrupted.jsonl` (1,125
records from a `--jobs 16` attempt cut off by the session limit) and `failed_runs.jsonl`. No call hit
the 60 s per-call timeout (each takes about 1-3 s on the 4.14 MB proof), so the long wall time is
the inherent cost of the checks, not a pathological input: there is **no DoS finding**.

| Region | Coverage | calls | accept | reject | neither |
|---|---|---|---|---|---|
| A leading (every bit of proof[0:512], the header) | COMPLETE | 4096 | 0 | 4096 | 0 |
| B element-noncanonical (x+p, (x+1)%p, 0xff*8 on field coords) | COMPLETE | 428 | 0 | 428 | 0 |
| C tail-flip (every bit of the last 64 bytes) | COMPLETE | 512 | 0 | 512 | 0 |
| C truncate (-1, -8, -64, -512 B) / extend (+1, +8, +64 zero, +8 0xff) | COMPLETE | 4 + 4 | 0 | 8 | 0 |
| D stratified whole-file sample (64 strata x 24 seeded flips) | COMPLETE | 1536 | 0 | 1536 | 0 |
| total | - | 6580 | **0** | **6580** | **0** |

Every mutation is a clean `NO: ...` reject (exit 1), caught at a well-defined stage. In the leading
region: 64 `NO: cp-proof-head` (header structure), 32 `NO: cp-entry-missing`, 4000 `NO: proof-refused`
(final verification). In the element region: 220 `NO: proof-refused` and 208 `NO: chain-refused`. In
tail, truncate, extend and stratified: all `NO: proof-refused` (512, 4, 4 and 1536). There was no
`YES`, no exit 0 and no "neither" anywhere in the file.

This specifically **closes the README 4.4 gap**: the worry there was that cp_verify's `Ex` assumes
field components `< p` and "no input `>= p` was ever compared." The element-noncanonical family
pushes real field-element coordinates to `x + p` (a non-canonical encoding that reduces to the same
Goldilocks value), `(x+1) mod p`, and `0xff*8`; all 428 were rejected (via `chain-refused` /
`proof-refused`). So cp_verify does NOT silently accept a `>= p` non-canonical coordinate as its
canonical value - at least for the first and last coordinate of every collapsed element group in the
accepted-proof (the family does not mutate every coordinate of every field; that bound is stated, not
extrapolated).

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

Empirical corroboration (static argument is dispositive): the stock `cp_verify` is built at `-O2`
(FlashProve `9e2bdd8`) and exercises the lincheck frame; it accepts the honest proof and rejects all
6,580 T1c mutations (see T1c). If the lifetime-extended loop had been miscompiled under `-O2` (the
behaviour a real dangling reference would risk), we would expect a crash or wrong verdicts; none
occurred, which is consistent with the false-positive reading.

The requested sanitizer differential (review item 8) was **attempted but NOT completed**. The exact
driver is committed (`poc/t1d_sanitizer.py`): it copies the FlashProve `verifier`/`blocks`/`prover`
source to `/var/tmp/cvf-redteam/fp-build` and rebuilds `cp_verify.cpp` UNMODIFIED twice - variant A
`+ -fsanitize=address,undefined -fno-sanitize-recover=all`, variant B `-ftrivial-auto-var-init=zero
-> =pattern` (the stock build zero-fills auto vars, so a `pattern` divergence would expose a
read-before-init) - then diffs verdict + stdout bytes vs stock on the honest example plus 120
mutations. The run was **killed by Claude Code's low-memory reaper mid-compile** (the ASan
instrumentation of the large single translation unit pushed `cc1plus` memory high); no binary was
produced and no diff ran (`failed_runs.jsonl`: `T1d-sanitizer-OOM-REAP`, `runs/t1d/sanitizer.log`).
Per the reaper's own instruction it was not restarted. So ASan/UBSan and `auto-var-init=pattern`
differentials are **NOT RUN**; the false-positive verdict rests on the static argument plus the -O2
behavioural evidence above, which are sufficient but are not a sanitizer result.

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
the `Elem_f` contract `|f^(x) - f(x)| <= u_f|f(x)| + η_f` (`specs/06-tolerance-and-cheats.md:33`),
with unit roundoffs `u_f` (line 30) bf16 `2^-8`, fp16 `2^-11`, fp32 `2^-24` and `η_silu = 2^-120`
(line 33). Measuring the excess against the FULL bound (not η alone), `max over codes of
|accepted - trueSiLU| / (u_f|trueSiLU| + η_silu)`: **257x for bf16, 2056x for fp16, 1.68e7x for
fp32** (`runs/t2-silu-gap.json` -> `flashprove_next_elem_f`). The worst excess is not at x=-3 but at
code 32767 (x = -0.0039, just below 0), where the relative error is ~100% (accepted -0.0039 vs true
-0.00195), so the relative term `u_f|f|` dominates `η_silu` and the ratio is ~1/u_f. (My earlier
"~2^117" was wrong: it compared against `η_silu` alone and ignored the `u_f|f(x)|` term; the
corrected factor is 2^8-2^24, i.e. 1/u_f.) The qualitative conclusion stands: hard-SiLU violates the
`Elem_f` contract for SiLU at every store format, by a factor of 257x (bf16) to 1.68e7x (fp32). So
anyone who cited the Phase 2A hswish proof as evidence for a FlashProve-Next-style "SiLU activation"
relation would be relying on a verified function that is not the specified one. `/autoresearch` (inference-proofs) uses only a generic
"value belongs to a public 2^16-row table" task (no SiLU text found), so the gap is specifically with
the FlashProve-Next SiLU relation.

Fix spec: wherever this component is referenced outside the repo, label it "hard-SiLU (h-swish) on
Q8.8 codes, a piecewise approximation that differs from true SiLU by up to 0.142 (36 Q8.8 ULPs)",
and never let a true-SiLU relation (FlashProve-Next `η_silu = 2^-120`) be discharged by this lookup.
Check: a doc lint that flags "SiLU" within N tokens of this component without "hard"/"h-swish"/"Q8.8".

Why no failing regression: this is a spec gap, not a verifier bypass. The Lean verifier correctly and
soundly proves `hswish`; a regression on `cvf-lookup` would assert a property it correctly has. The
defect is a documentation/composition risk (citing this lookup for a true-SiLU relation), best caught
by the doc lint above, not by a test of the (correct) verifier.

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

**Best-vs-best BRG penalty (answers "can the 5-7x penalty be cut?"): YES, to ~1.37x.** The 4-5x
figure is greedy-vs-greedy; an adversary who picks the *cheapest* strategy per graph pays far less.
Comparing the best BRG strategy against the best DRS strategy at each budget (n = 2^16): 1/2 -> BRG
spaced 1.4 vs DRS spaced 1.0 = **1.4x**; 1/4 -> BRG spaced 3,938 vs DRS greedy 2,872 = **1.37x**; 1/8
-> BRG greedy 18,732 vs DRS greedy 17,237 = **1.09x**; 1/16 -> BRG greedy 25,380 vs DRS greedy 24,693
= **1.03x**. So BRG's advertised multiplier collapses to ~1.0-1.4x once the prover switches
greedy->spaced on BRG; BRG mostly punishes a prover that *insists* on greedy. (At n = 2^18 only
spaced and clairvoyant were measured, so a best-vs-best ratio there is not computed; see below.)

Hub+spacing hybrid and the parallel-recompute latency angle: see "3d - hybrid" and "What was NOT RUN".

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
keep-set cannot depend on the challenges. Check: regression `R02`. It exercises `pebble_bench`
itself, built from the checkout: it hashes the public seed strings from `pebble_bench.rs`, runs
`answer` with them, and shows the bench's own `sweep` result is reproduced exactly (fingerprint
`(7496, 185, 540, 644)` for drsample n=2^10 spaced 8 with 32 challenges; a different seed gives
`(8860, 339, 544, 637)`). It FAILs now and PASSes once the challenges cannot be computed before
setup. (In `2660d3d`, R02 ran only the red-team `t3adv` crate, which re-derives the challenges
itself, so it could never have passed after a bench fix. That was corrected in review.)
`[MEASURED_CPU:Intel64 Family 6 Model 186:2660d3d]`

### 3c - PRNG / edge cases

- `challenges(seed, 0, count)` and `WordStream::below(0)` **panic** (assert `bound >= 1`), crate
  tests `challenges_n0_panics`, `below_zero_panics` (pass). **T3-DOS reclassified to a hardening note
  (Info), not a finding.** Reason: it is unreachable in the system under test - `pebble_bench` only
  ever calls these with `n = 1<<log2n >= 2` - so there is no path by which an attacker reaches the
  panic; it is a library-level robustness nit (a debug `assert!`, i.e. a clean controlled abort, not
  memory-unsafety). Why no failing regression: a regression asserting "n = 0 must not panic" would
  test a code path the SUT never exercises and that has no security consequence; the honest fix is a
  one-line `Result`/empty-return for `n = 0` if the library is ever exposed directly.
- count > n is fine (challenges repeat; `count_greater_than_n_ok` passes).
- DrsBrg with n NOT a power of two (T3-BRG-NONP2): REFUTED. For n in {6,12,20,100,1000} and every
  node, `parents` returns only in-range, strictly-backward edges (`drsbrg_non_power_of_two_parents_
  in_range_and_backward` passes): `bitrev(node-n/2, k-1) < 2^(k-1) <= n/2 <= node`, so no forward or
  out-of-range edge. The overlay is still only *meaningful* for powers of two (`all_labels`/`challenges`
  assert that), but there is no out-of-bounds bug.

### 3d - hub+spacing hybrid (review item 9): NEGATIVE - does not beat the best single strategy

`poc/t3_hybrid_run.py` (runlog `T3-hybrid-2`, exit 0), `runs/t3-hybrid.jsonl`, crate test
`hybrid_within_budget_and_correct` (6/6 crate tests pass). `[MEASURED_CPU:Intel64 Family 6 Model
186:2660d3d]`. The hybrid keeps half its 1/denom budget as the highest-fanout nodes and half as a
spaced skeleton. Its kept fraction after dedup is slightly under budget (0.234 vs 0.25 at 1/4). Mean
labels recomputed per challenge at n = 2^16, 100 challenges (all 100/100 correct):

| budget | DRS spaced | DRS greedy | DRS hybrid | BRG spaced | BRG greedy | BRG hybrid |
|---|---|---|---|---|---|---|
| 1/4 | 3,462 | **2,872** | 7,389 | **3,938** | 11,603 | 9,564 |
| 1/8 | 19,460 | **17,237** | 19,170 | 19,789 | **18,732** | 19,961 |
| 1/16 | 25,890 | **24,693** | 25,707 | 26,024 | **25,380** | 26,143 |

The hybrid is never the cheapest. On BRG at 1/4 it beats greedy (9,564 < 11,603) but is 2.4x worse
than spaced. The 6% smaller keep-set does not explain a 2.4x gap. So mixing hubs into a spaced
skeleton does not cut the BRG penalty below the best-vs-best ~1.37x found in 3b. The baseline
columns reproduce `runs/t3-head.jsonl` exactly (deterministic seeds). Only one hybrid split (50/50)
was tried; other splits are untested.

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
with fleet size and the (unmeasured) H100 block-energy noise cv. Why no failing regression: this is a
quantified detection-floor capacity, not a bypass - `residual.audit` behaves exactly as specified
(it flags at its preregistered alpha); the covert work fits *below* that threshold by design, which
is a property of any finite-power detector, not a defect in the code. The honest artefact is the
simulation itself (`poc/t4_closure_sim.py`), not a test asserting the auditor is wrong.

**T4-POWERCAP: reclassified to a quantified, documented, already-mitigated LIMITATION (Low), down
from the earlier "High (scoped)".** The simulation result stands: with verified load pinned at the
700 W cap and observed energy clamped there, covert work from 0.1x to 2.0x of headroom (covert
FLOPs/block 1.19e16 to 2.37e17, a 20x range) produces the IDENTICAL block residual (567.08 J) and
the IDENTICAL `hidden_ub` (677.17 J); read as a covert-energy bound, `hidden_ub` under-reports by up
to ~215x and is unbounded as covert work grows. **But this is not a new red-team discovery: the repo
already states it, measured it on hardware, and mitigates it by design.** `packages/pilot/docs/
DEVIATIONS.md:289-291` says "energy closure is blind to hidden work on a GPU at its power limit,
where the time channel and the displaced verified work carry the signal"; `:355-357` says "At the
power limit hidden work adds no energy; it displaces verified work ... the reason H1.4 is read on
time". The deployed defence is the time channel (H1.4), implemented in `closure/link.py` and
`criteria.py`, which the repo's own Kaggle campaign measured at **321/321 hidden blocks covered**
(DEVIATIONS.md:326). So `residual.py` alone is correctly NOT the cap-displacement defence, and it
does not claim to be. By my own R01 standard I cannot keep this "High" without breaking the deployed
defence; I did not break it (see T4-TIMECHANNEL below, REFUTED in simulation). Severity is therefore
Low: a real but documented and mitigated limitation of one channel used alone.

Why no failing regression: the deployed defence (the time channel) is what a High finding would have
to break, and it held in my probe (T4-TIMECHANNEL / T4-DCBUS below). A regression asserting that
`residual.py` bounds cap-displaced work would assert a property `residual.py` explicitly disclaims
(its docstring: valid "under additivity (A1)") and that the repo never claims of it alone - the same
reason R01 is fair (R01 asserts the canonical-proof property the lookup verifier is *supposed* to
have) and this is not (energy-only cap-bounding is a property `residual.py` is *not* supposed to
have). Fix/robustness: callers must not surface `hidden_ub` as a covert bound for a block at the cap
without the time-channel floor; label such blocks "energy channel uninformative".

### T4-DCBUS / T4-TIMECHANNEL - can thermal lag / window-alignment hide covert work? REFUTED (sim)

`poc/t4_dcbus_sim.py`, `runs/t4-dcbus-sim.json`, driving `closure.dcbus.align_offset` and
`window_energy` read-only. `[SIMULATED_ONLY]` (no GPU, no real meter). The user asked for the maximum
covert work hidden via thermal lag and sensor/window lag against the independent DC-bus channel.
Simulated an honest bus-power trace + a sustained covert load of known energy, convolved with a
first-order thermal-lag kernel (time constant tau from 0 to 5 s) under a true clock skew (0 and
7.3 s), then recovered the skew with `align_offset` and integrated per window with `window_energy`:

- covert-energy recovery ratio (bus-attributed / injected) = **0.96 to 1.001** across all tau; a
  unit-area lag kernel and trapezoid integration conserve energy, so the independent meter still sees
  essentially ALL covert joules - lag moves WHEN covert energy is attributed (by ~one time constant
  at window edges), not WHETHER it is seen.
- `align_offset` recovers the skew to within **~tau** (error 0.19 s at tau<=0.05 s, 1.0 s at
  tau=1 s, 3.7 s at an unrealistic tau=5 s); even then recovery is 96%.

So thermal/window lag and alignment slack do NOT hide sustained covert work from the DC-bus energy
channel; the covert capacity against the bus is the same energy-detection floor as T4-OPERAND, not
larger. This is the mitigation that makes the T4-POWERCAP limitation acceptable at the energy level,
and it is why T4-POWERCAP is Low, not High. (The cap-displacement blind spot is covered by the *time*
channel, not the bus-energy channel; I did not find a bypass of either in simulation.)

Tokens: the closure energy auditor (`residual.py`, `dcbus.py`, `link.py`) works in FLOPs/ops and
defines **no** FLOP-per-token constant; "token" appears only in treaty/pause/external modules, not in
the energy closure path. So covert work is reported in FLOPs/joules, not tokens (stated, per the
user's instruction to say so if no conversion is defined). A full attack on `link.py`'s time-channel
bound itself (as opposed to the bus-energy channel) is listed under "What was NOT RUN".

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
- Target 4 direct attack on the `link.py` TIME channel / displaced-work bound (`criteria.py` H1.4):
  **NOT RUN**. T4-DCBUS attacked the independent energy channel (bus) and REFUTED lag/alignment
  hiding; the cap-displacement blind spot is covered by the *time* channel, which I did not attempt to
  bypass (it would need a model of verified-work displacement vs busy-seconds under the cap, i.e. a
  GPU-timing model this CPU-only environment cannot validate). So T4-POWERCAP's mitigation is cited
  as repo-measured (321/321, DEVIATIONS.md), not independently re-broken here.
- Target 3 parallel-recompute LATENCY angle: **NOT RUN**. The t3adv metric is labels-recomputed
  (clock-independent), which bounds work but not wall-clock; a space-saving prover that recomputes in
  parallel could answer within a latency budget while still paying the work. Measuring that needs a
  wall-clock/parallel harness and a stated latency bound, which the probe does not model. The
  work-based conclusions (and the clairvoyant 0-work bypass) are unaffected.
- Target 1c cp_verify: **now complete (no longer NOT RUN).** In `2660d3d` the tail (283 of 512),
  truncate/extend and stratified families were not run. They have now been run (6,580 calls in total,
  0 accept; see T1c). What remains not exhaustive *by design*: (i) only 512 header bytes are flipped
  exhaustively; (ii) the body is covered by a seeded sample of 64 strata x 24 flips, not every bit of
  the 4.14 MB proof (about 33.1M single-bit flips, far beyond this budget at about 1-3 s per call);
  (iii) the element family mutates the first and last coordinate of each collapsed field group, not
  every coordinate. These are coverage bounds, not untested claims.
- Target 1d cp_verify sanitizer differential (ASan+UBSan build; `-ftrivial-auto-var-init=pattern`
  build; verdict+byte diff vs stock on honest + 120 mutations): **NOT RUN** - the driver
  (`poc/t1d_sanitizer.py`) was launched but the ASan compile of the large `cp_verify.cpp` TU was
  killed by the low-memory reaper and, per its instruction, not restarted (`failed_runs.jsonl`:
  `T1d-sanitizer-OOM-REAP`). The T1d verdict stands on the static argument + the -O2 behavioural
  corroboration, not on a sanitizer run. Re-runnable when memory allows, e.g. one variant at a time
  with `--n` small.

## Negative results (defences that held)

- Lean verifier: 58,352/58,352 single-bit proof flips rejected or invalidated; every truncation,
  extension, row/mult overflow, reorder, duplicate, drop and meta-variant rejected. The ONLY accepted
  mutations were zero-multiplicity padding (malleability, T1a-MALLEABILITY).
- Lean parser: every non-canonical numeric encoding rejected in the safe direction; no accept-divergence.
- cp_verify: 6,580/6,580 mutations rejected with a clean `NO:` (exhaustive header bits, all 428
  non-canonical field-element mutations including `x+p`, every tail bit, truncations, extensions and a
  1,536-flip stratified body sample); 0 accept, 0 neither, no call near the 60 s timeout.
- Token-bucket policer: 1.2M fuzz trials + UBSan, 0 violations; -O0 == -O2.
- Firmware: constant-time compares, strict Ed25519, overflow-checked arithmetic, bounds-checked,
  exact-consumption wire parser; tests pass.
- DrsBrg non-power-of-two parents: in-range and backward (no forward/OOB edge).
