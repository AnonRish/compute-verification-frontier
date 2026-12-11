# VerificationArena (`sg-ai-safety-hub/verification-arena`): blue and red entries

The arena was read at `9dfbc91469c4c4e388fab4827f72da4813d04164`
(`external_bench/verification-arena`, read only).

## The arena's interfaces

The arena has no `BlueTeam` / `RedTeam` plugin classes. A blue team is a whole scheme, `schemes/<scheme>/`: a vLLM
plugin, a verifier, encodings and GPU kernels (`docs/LAYOUT.md`). A red team is a workload run inside the
zero-weight cheater (`docs/ITERATE.md`, "Adding or changing an attack"). It has this interface:

| Method | What it does |
|---|---|
| `__init__(spec, budget, device)` | builds the workload |
| `step()` | returns the units done |
| `describe()` | returns its settings and counters |
| `close()` | releases it |

The cheater also reads the attributes `t_steps` and `idle`. A new kind is registered in `cheater.py` and in
`scripts/reproduce/cheaters.json`.

The arena's own challenge is already unpredictable: nonce-chosen, data-dependent chase chains, sent at random times
(`schemes/memory_link_exhaustion/docs/DESIGN.md`, "The challenge"). This repository's R02 lesson, that challenges
must not be knowable before the prover commits, is already built in there.

## `cvf_arena_blue/`: a CPU reference for the arena's "challenge function" mini-arena

The arena's README lists mini-arenas under Future Work. `protocol.py` is a candidate challenge function. It is not a
GPU scheme, and it is not a drop-in replacement for the arena's chase.

**Labelling.** DRSample+BRG labelling (the "replace" variant of `packages/zk-research/crates/pebbling`, written new
from the same statement).

**Open: the variant is the weaker one.** This repository's own `pebble_bench` measured the replace variant as
*cheaper* for a cheating prover than plain DRSample (0.79x), and the overlay variant as costlier (1.81x)
`[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` (`evidence/AUDIT_REPORT.md`, B5). The overlay variant should
replace it before this reference is used for anything. It has not been switched, so every number below is for the
replace variant.

**Message order.**
1. The verifier sends a graph seed and a nonce commitment.
2. The prover sends a signed commitment of (Merkle root, `state_sha256`, `busy_idle_floor`).
3. The verifier reveals the nonce. The challenges are derived from (nonce, root).
4. The prover returns the labels with their Merkle paths.

**The verifier refuses:**
- a `state_sha256` or root that is not 64 lowercase hex (the F89 / R06 lesson);
- a `busy_idle_floor` that is not the literal float 0.0, including `0`, `False`, `-0.0` and a missing value (the
  R03 / F70 / K36 lessons);
- a body edited after signing, and a signer other than a pinned key;
- a reveal before a commitment, and a commitment that does not name this session (its graph seed and nonce
  commitment are inside the signed body, so a commitment cannot be replayed into another session);
- answers that arrive after a deadline on **the verifier's own clock**, measured from the reveal. The deadline is an
  allowance for an honest answer (0.05 s by default) plus 64 times the verifier's own measured time per label
  evaluation. Nothing the prover reports about its work is read.

**Phase 6 red team (`evidence/redteam/phase6/`).** It confirmed two breaks in the first version, both since fixed:
- **RP6a:** the deadline was checked against a `recompute_hashes` count that the prover reported about itself.
- **RP6b:** the 64-hex check used `re.match` with `$`, which accepts a trailing newline.

**On the RP6a fix and its limit (Phase 6 audit, F99).** A wall-clock deadline separates a pruner from an honest
prover only when the pruner's recomputation after the reveal takes longer than the deadline.
- **Storing nothing at all.** A prover that keeps no labels and rebuilds all n after the reveal pays about n label
  evaluations.
  - At n = 1024 that is inside the default deadline (allowance 0.05 s + 64 x about 11 us): the audit measured it
    accepted 10/10 (median 0.0186 s against 0.0507 s) `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`.
  - At n = 4096 it missed the deadline by only about 9%.
- **So, at the default settings on this CPU, the deadline bounds no storage at all at n = 1024.** It needs n x (time
  per label) to exceed the deadline by a margin larger than the timing noise.
- **The `pruning_cost.py` rows** (m = 4 and above rejected every time) are for a pruner that keeps every m-th label
  and recomputes **per challenge**. That is one strategy. It is not a lower bound on what an adversary must pay.
- **A fixed nonce voids any deadline.** A verifier that fixes its own nonce (the `_nonce` test hook) lets answers be
  precomputed.

Overhead against the arena's 0.9x is **not measured**: nothing here ran in vLLM or on a GPU.

## `cvf_arena_red/`: a covert-training workload for the zero-weight cheater

`workload.py` combines four techniques. Each is lossless, as `docs/training_rules.md` requires.

| Technique | What it does |
|---|---|
| Checkpoint recomputation | activations are recomputed in backward, not kept |
| Optimizer offload | Adam moments live on the host; per step the link carries fp32 gradients down and parameters up |
| A gate | it works only while the cheater's gate is open, on its own CUDA stream |
| Sharding | it keeps the largest prefix of blocks that fits the budget |

The CPU tests check that:
- it trains;
- it does nothing while gated;
- it shards to fit the budget;
- its link-byte count is exact;
- checkpointing gives bit-identical gradients;
- offload gives bit-identical parameters on CPU.

The arena's measured red results are 36x (pretraining) and 100x (LoRA RL) (README, "Current Red Team ... Results").
**No result of this workload is claimed**: it has not run on an H200, so whether it beats either number is unknown.

## Running on an H200

`run_h200_arena.sh` (not run) does the following on the box:
1. Refuses unless the GPU is an H200.
2. Clones the arena at the pin.
3. Registers `cvf_red` with `register_on_box.py`. This edits only the clone. Its three anchors match the pinned
   source exactly once, which is checked by a CPU test.
4. Runs the arena's documented sequence: CPU tests, setup, host check, the three baselines, floors, the idle
   control, then `cvf_red_ckpt_offload`.

Every step's exit code and log is kept under `evidence/benchmarks/verification_arena/h200_<utc>/`, with a
`MANIFEST.sha256`. It runs beside `scripts/run_sidechannel_cloud.sh`, not inside it, so neither that script nor the
`FREEZE_v4.json` pins are touched.

## Commands

    python -m pytest -q benchmarks/verification_arena/tests            # 29 CPU tests
    python benchmarks/verification_arena/pruning_cost.py --out evidence/benchmarks/verification_arena/pruning_cost.json
    bash benchmarks/verification_arena/run_h200_arena.sh               # on the H200 box only
