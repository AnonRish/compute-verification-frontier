# Track 2 soundness fuzzer for cvf-gpt2

`track2_fuzz.py` forges proofs for replies that are **not** the committed model's greedy reply. Every forgery is a
positive control: it is verified by the real verifier, and by the same verifier with exactly one defense removed.
The defense is removed by patching this process's copy of `cvfgpt2` for one call (`weakened()`); `cvfgpt2` itself
has no switch that turns a check off. Each forgery changes the last reply token, so only its logits row changes.

| Attack | Target weakness (Apart Track 2) | Forgery | Defense that stops it | Weakened verifier |
|---|---|---|---|---|
| `range-shift` | missing range proof | one logits accumulator moved by +p: congruent mod p, so every Freivalds check still passes | `|acc| ≤ d_in · 2047 · 127 < p/2`, checked with min and max (abs(−2^31) overflows int32) | bound 2^31 − 1 |
| `fs-unbound` | Fiat–Shamir binding flaw | challenges known before `acts.bin` is fixed. The forger boosts a token's logit by D and solves a 15-dimensional lattice (exact LLL) for changes to 14 other logits that cancel D in all 5 Freivalds checks. Every value stays in range. | `acts.bin` hashed into the transcript before any challenge | transcript without `acts.bin` |
| `embed-swap` | multiplicity malleability (R01's family: a check that binds a multiset, not positions) | two prompt positions' embedding rows swapped, and the forward pass recomputed honestly from them | embedding check weighted per position: b_v = Σ ρ_t over positions t holding token v | every ρ_t = 1, so b_v counts the occurrences of v |

The fuzzer also makes random single-bit flips and 4-byte rewrites anywhere in `acts.bin` and `pcs.bin`. Every one
must be rejected, and a verifier crash counts as a failure.

For cvf-bf16 (the Lean table verifier), multiplicity malleability (R01) was closed in Phase 2C with Lean theorems
(`evidence/redteam/phase2c/r01/`). Its probes (`insert-zero-mult`, `insert-many-zero-mult`, `mult+2^31`, and more)
are in `evidence/track4_bf16/t1_bf16_mutate.py`. In the Phase 4 clean runs they accepted nothing for exp or sigmoid
(`evidence/phase4_expsig/`). Multiplicities there are u32 and the field is Goldilocks (2^64 − 2^32 + 1), so a
multiplicity cannot wrap around the field.

```
python -I track2_fuzz.py OUT.json [--flips N] [--rewrites N] [--seed S]   # tiny random model, CPU, ~1 min
python -m pytest -q test_track2_fuzz.py
```

Results: `evidence/phase4_cvfgpt2/track2_fuzz.json`.
