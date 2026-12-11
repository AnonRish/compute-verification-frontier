# Phase 6 red team: findings

**Who wrote what:**
- **The red team** (`red-team-breaker`, isolated worktree, effort max) attacked commit `2a5f8c6`, using public
  interfaces only. It committed the two reproducers in this folder on its worktree branch (`8f0083f`). The harness
  blocked it from writing this file, so its findings came back as a report.
- **The builder session** transcribed that report into this file and added the "after the fix" column.

The builder did not change either reproducer.

**Where it ran:**
- **Native Windows**, Python 3.12, no GPU: `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`.
- **WSL2 Ubuntu**, Python 3.14, for the Linux-only cvf-gpt2 container paths: `[MEASURED_CPU:WSL2-Ubuntu-py3.14:2a5f8c6]`.

## Confirmed breaks (2), both in `benchmarks/verification_arena/cvf_arena_blue/protocol.py`

| ID | Break | Severity | Reproducer | At `2a5f8c6` | After the fix |
|---|---|---|---|---|---|
| RP6a | `Verifier.check` enforced its deadline against a prover-reported `recompute_hashes`. A prover that stores 1 of 1024 labels and recomputes 1175 hashes was rejected while it reported the count honestly. The same answers with the count forged to 0 were **accepted** | Medium-High | `RP6a_arena_recompute_self_report.py` | FAIL (exit 1), `forged_accept=True` | **SKIP**, not PASS: "honest low-storage answers were not rejected on the deadline; cannot discriminate" (see below) |
| RP6b | `HEX64 = ^[0-9a-f]{64}$` used with `re.match` accepts `<64 hex>\n`, because `$` matches before a trailing newline. A signed commitment with such a `state_sha256` was accepted end to end. This is the F89 / R06 class again | Medium | `RP6b_arena_hex64_newline.py` | FAIL (exit 1), `full_protocol_accept=True` | **PASS**: "non-64-lowercase-hex state_sha256 refused" |

### The fixes (builder)

**RP6a.**
- The verifier now times the answer on its own clock, from `reveal()` to `check()`.
- The deadline is `allowance_s` (0.05 s) plus `deadline_hashes` times the verifier's own measured time per label
  evaluation.
- No field of the answers is read for the deadline, and provers no longer send `recompute_hashes`.

**RP6b.** Every 64-hex check in `benchmarks/` uses `fullmatch`. That covers the arena protocol, and also
`auditor_triage.py` (`evidence_sha256`, whitelist commitments) and `edge_envelope.py` / `inspector.py`, where the red
team had found the newline already refused by other checks.

**Hardening, from the red team's note on target 4d.** The signed commitment body carries the session's `graph_seed`
and `nonce_commitment`, so a replayed commitment is refused at commit time, not only at `check`.

### Why RP6a SKIPs and does not PASS

**A SKIP is no evidence either way.** The Phase 6 audit grades it that way, not as a PASS.

RP6a builds its verifiers with a fixed nonce, through the verifier's private `_nonce` test hook. It computes the
low-storage prover's answers once, before the reveal, and replays them. Under a wall-clock deadline those answers
arrive instantly and are accepted, so RP6a's own sanity check cannot discriminate and it SKIPs.

**In a real session the nonce is fresh and secret, so answers cannot be computed before the reveal.** The property
RP6a asserts (no prover-supplied count can turn a rejection into an accept) is asserted instead by two new tests in
`benchmarks/verification_arena/tests/test_arena_cpu.py`:
- `test_the_deadline_is_the_verifiers_clock_not_a_prover_field`: with an injected clock, late answers carrying
  `recompute_hashes: 0` are rejected;
- `test_a_real_space_pruner_is_rejected_on_time_and_an_honest_prover_is_not`: wall clock, n = 4096, 1 label kept in 16.

**Limit.** A wall-clock deadline separates a pruner only when its recomputation is large next to the allowance and the
timing noise. `evidence/benchmarks/verification_arena/` records where that holds on this CPU.

## Attacked and not broken (the red team's report: no logs kept)

**These rows are claims, not evidence (Phase 6 audit, K52).** The red team ran these attacks from harnesses in the session's
temporary scratchpad, outside the repository; none of those harnesses or their output is in evidence. This section records what it *reported*, condensed
by the builder; the report was not kept verbatim (K53). In particular, the `strace` result for cvf-gpt2 is **not**
evidence for the CLAUDE.md rule 5 requirement (zero weight files opened). The only logged check of that is the
adapter's own `sys.addaudithook` test (`evidence/benchmarks/inference_proofs/logs/`), and it covers a `verify` that
checks nothing.

| Target | What was tried | Result |
|---|---|---|
| F89 / R06: an edited `raw.npz` past `closure verify` | stale hash; the hash with spaces around it, with a trailing `\n`, as a list, as `{"sha256": ...}`, with a `0x` prefix; an edit to an array covered by a per-array digest while only the whole-file hash is updated; each re-signed with the trial's own key | **all refused**. The only edits that pass set the correct new whole-file hash and re-sign with the trial's own key, the control R06 itself sanctions. Re-signing with a foreign key without a pinned key is the documented residual |
| cvf-gpt2: `verify` returns `accept` | `{}`, `null`, non-JSON, `{"verdict":"accept"}` and other "accept" fields, a 2 MB blob, a top-level list, Unicode "accept", mutated or missing `/io/state/vk.json` (under WSL2) | **always `no_verdict`** (non-JSON crashes, still with no verdict) |
| cvf-gpt2: the same `commit` root for two weight sets | the same file committed twice; ambiguity in name, shape, dtype and byte boundaries | **not broken**: fresh salts per leaf, length-prefixed metadata, domain-separated Merkle tree |
| cvf-gpt2: `verify` opens a weight file | every path field in `job.json` / `vk.json` set to `/models/weights.safetensors` or to `/models/../tmp/secret`; `strace -f -e trace=openat,open` under WSL2 | **zero** weight or `/models` files opened |
| `inspector.py --trial --pin-key` | tampered folders, a hash with a trailing `\n`, stale hashes | **refused** (I2, I3). Only a correct re-sign with the pinned key passes, which is the intended behaviour |
| `inspector.py --envelope` | unhashed, mis-hashed, hash with `\n`, dropped samples, backwards and duplicate timestamps, sparse times | **all FAIL**. Not refused, and not breaks: extra samples (the count check is a lower bound), and altered values with a matching hash (TA-GOLDEN: I6 is undecidable without a golden). The envelope is unsigned, so replaying a whole envelope is undetectable by construction |
| `auditor_triage.py whitelist`: PASS below 90% | verdict variants, non-whitelisted or malformed commitments, absent or shared evidence, `verified` above `metered`, no meter | **not broken**. The 10% residual is inherent and is reported. Independence of the meter is an input assumption |
| `auditor_triage.py traffic` | 12-group GRPO-style traffic, single-turn, irregular spacing, temperature 0.8 | **not flagged** (only group_sampling fires). This is the documented limit (2 of 4 heuristics; "an adversary who masks every feature is not flagged"), not a new break. Severity Low |
| arena: reveal before commit; substituting a commitment | — | **refused** |
| arena: forged signature; replay across sessions | — | **refused**. A replay was refused at `check` at `2a5f8c6`, and is refused at commit time after the hardening |
