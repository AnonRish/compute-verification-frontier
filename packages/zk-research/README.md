# `packages/zk-research`: Lean-proved verifiers and memory challenges

Two lookup verifiers whose decision functions are proved sound in Lean 4, a bridge for testing FlashProve's C++ verifier against the same check, and a Rust crate for memory-hard challenges. Everything here runs on a CPU.

| Part | What it is |
|---|---|
| [`lean/`](lean/) | The core Lean package `ZkResearch` and the two executables: `cvf-bf16` (true SiLU on bf16) and `cvf-lookup` (hard-SiLU, the earlier verifier). Core Lean 4.36.0 only: no Mathlib and no network needed to build |
| [`real/`](real/) | The real-analysis half of the bf16 theorem, against Mathlib's `Real.exp`. A separate package that imports the core one; nothing in the core imports it |
| [`crates/pebbling/`](crates/pebbling/) | `cvf-pebbling`: DRSample and DRSample with bit-reversal edges (overlay and replace), honest and space-saving provers, fresh CSPRNG challenges, and the `pebble_bench` CLI. No dependencies |
| [`harness/`](harness/) | Python drivers for the prover, the negative controls, tamper sweeps and differential tests |
| [`bridge/`](bridge/) | The `cp_verify` bridge: a C++ reference on FlashProve's own field arithmetic, run in WSL2 from a pinned FlashProve checkout |
| [`scripts/`](scripts/) | The axiom audits: every listed theorem must depend on no axiom beyond `propext`, `Classical.choice` and `Quot.sound` |

## How `cvf-bf16` works

- **The "model" is an activation table**: one file of 65,536 bf16 entries. Its commitment is the SHA-256 of the file.
- **The prover** reads the table and answers a request (a list of bf16 inputs) with the claimed outputs and a lookup proof.
- **The verifier never reads the table.** It rebuilds the rows it needs from the Lean definition `ZkResearch.Bf16.siluTable` and checks the commitment against the pinned one.
- **The verdict is a proved function**, `ZkResearch.decideBytes`, of the four input files' raw bytes.

## What is proved

| Statement | Tag |
|---|---|
| For every finite bf16 code, the table is within 2^-8 · \|silu(x)\| + 2^-120 of silu(x) = x / (1 + e^-x) over the reals; NaN and ±Inf map to fixed outputs (`ZkReal.siluTable_correct`). The largest error is 0.996103 to 0.996104 of the bound (`siluTable_tight`, `siluTable_attained`) | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |
| On raw bytes, a claim that is not the table's output is accepted on at most a 2^-128 fraction of challenge triples (`decideBytes_sound`, `ZkReal.decideBytes_true_silu`) | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |
| The u32 decoders round-trip, rows must be strictly increasing with positive multiplicities, and accepted proofs are unique at the byte level with high probability (`decideBytes_unique_whp`) | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |
| `cvf-lookup`: soundness for hard-SiLU, rejection of zero-multiplicity entries (the R01 fix), and uniqueness of accepted canonical proofs | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |
| Four more bf16 tables meet the same bound, 2^-8 · \|f(x)\| + 2^-120 on every finite code, each with its `_tight` and `_attained` pair: exp and sigmoid (`ZkReal.ExpSigTheorem`; worst error 0.994158 to 0.994159 and 0.996103 to 0.996104 of the bound), cos and sin (`ZkReal.TrigTheorem`; 0.985801 to 0.985802 and 0.988298 to 0.988299). `cvf-bf16 verify-fn exp|sigmoid|cos|sin` checks lookup claims against each of the four (`ZkResearch.Bf16FnVerifier`, the same soundness statements as for SiLU; cos and sin since Phase 18) | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` at `620aa79` and `7065e1e`; the byte verifier of cos and sin at `cb275dc` |

The axiom audit covers 248 core, 1 `MainBf16` and 2,699 `real/` declarations at `7065e1e` (it covered 184, 1 and 558 at `1e45a37`, before the four new tables). Figures, logs and the CPU test battery are in [`evidence/track4_bf16/`](../../evidence/track4_bf16/README.md), [`evidence/phase4_expsig/`](../../evidence/phase4_expsig/README.md), [`evidence/phase4_trig/`](../../evidence/phase4_trig/README.md) and [`evidence/track2_zk/`](../../evidence/track2_zk/README.md).

**FlashProve's own gaps (Phase 8).** `lean/ZkResearch/ScaleFile.lean`, `HardenedEntry.lean` and `TableBinding.lean` state three gaps that FlashProve names in its own documents:
- scale files that switch blocks off;
- the four checks it leaves to its caller, as one predicate;
- binding the verifier to the pinned table commitment.

The core audit now covers 354 declarations, 106 of them new, with no axiom beyond the three `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`. What each statement covers, what is measured instead, and what is out of reach (FlashProve's CUDA and C++ binaries, BLAKE2b as a random oracle) is in [`FLASHPROVE_V1_GAP_MAP.md`](FLASHPROVE_V1_GAP_MAP.md). The runs are in [`evidence/phase8_flashprove/`](../../evidence/phase8_flashprove/README.md).

**FlashProve 0.20.0 (Phase 9).** `lean/ZkResearch/FlashProve2.lean` models three gaps that FlashProve 0.20.0 documents:
- a verifier program's label tied to its file by a list, not by a hash;
- a copy's count of answers, which a disk image can roll back, against a monotone counter outside the image;
- bf16 advice read with a sign and without one, and the range test that makes the two agree.

The core audit now covers 389 declarations, 34 of them new, with no axiom beyond the three
`[LEAN_PROVED:propext,Classical.choice,Quot.sound]`. [`FLASHPROVE_V2_GAP_MAP.md`](FLASHPROVE_V2_GAP_MAP.md) maps all
17 gap families with FlashProve's file and line, and [`fp2_audit/`](fp2_audit/README.md) has the CPU reproducers.
The Phase 8 map is now [`FLASHPROVE_V1_GAP_MAP.md`](FLASHPROVE_V1_GAP_MAP.md) (FlashProve 0.16.0, historical).

**Putting checks together (Phases 19 and 20).** `lean/ZkResearch/Compose.lean` is about a set of checks, each with the
violations it catches and the assumptions it rests on. That a check is sound while its own assumptions hold is taken as given.
It leaves a check no chance to miss, so one that draws at random has to list "the draw is not an unlucky one". Proved
from that `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` ([build and axioms at `9830534`](../../evidence/track2_zk/compose_ci_9830534.log)):
- a violation can stay hidden from every check exactly when an assumption of each check that catches it is broken. Where breaking
  an assumption is itself a violation that other checks look for, that one has to stay hidden too;
- by the first rule, one broken assumption, alone, is enough exactly when all of those checks rest on it: if the root that ten checks
  share breaks, they are worth one check, and against other failures they can be worth more. Where one failure brings another, both count
  as broken;
- it stays hidden at most as often as some assumption of any one of those checks is broken, however the failures are correlated.

**cos and sin (Phase 18).** The byte verifier now has instances for cos and sin: 19 new core declarations, and in `real/`
`decideBytesCos_true_cos` and `decideBytesSin_true_sin`, which tie an accepted claim to the real functions. Controls,
mutation battery and the trace without weights are in [`evidence/phase4_trig/`](../../evidence/phase4_trig/README.md).

## What is not proved

- The proofs cover the pure decision function. File I/O, the command-line wiring, the operating system's random source and the Lean compiler are read, not proved.
- The verifier reads inputs and outputs in the clear: it is not zero-knowledge and not succinct, and it covers one operation, not a model.
- `cvf-lookup` proves hard-SiLU (h-swish, Q8.8), not true SiLU; cite `cvf-bf16` for true SiLU.
- Nothing about `cp_verify`'s C++ is proved; the bridge tests it.

## Build and check

Needs [elan](https://github.com/leanprover/elan), which installs the Lean version in [`lean-toolchain`](lean-toolchain), and Rust for the crate.

```bash
cd packages/zk-research
lake build                                        # ZkResearch, cvf-lookup and cvf-bf16
lake env lean scripts/AxiomAudit.lean             # every line lists at most propext, Classical.choice, Quot.sound
lake env lean scripts/AxiomAuditMainBf16.lean     # the same for cvf-bf16's main
cargo test                                        # the pebbling crate
```

The real-analysis package downloads prebuilt Mathlib files instead of building Mathlib:

```bash
cd packages/zk-research/real
lake exe cache get
lake build
lake env lean scripts/AxiomAudit.lean
```

Regression R01 (`evidence/redteam/regressions/`) builds `cvf-lookup` from this checkout and checks the R01 fix. The commands used for the logged test battery are in [`evidence/track4_bf16/README.md`](../../evidence/track4_bf16/README.md).

## Provenance

What was taken from FlashProve, poc-memory-exhaustion and inference-proofs, and how, is in [`PROVENANCE.md`](PROVENANCE.md) and [`crates/pebbling/PROVENANCE.md`](crates/pebbling/PROVENANCE.md). The code here is Apache-2.0.
