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

**Labelling.** DRSample+BRG labelling, **overlay variant** (`Graph::DrsBrg` of `packages/zk-research/crates/pebbling`,
written new from the same statement): second-half nodes keep both DRSample parents and gain the bit-reversal parent.
Until the Stage A polish pass it used the replace variant. This repository's own `pebble_bench` measured replace as
*cheaper* for a cheating prover than plain DRSample (0.79x), and overlay as costlier (1.81x)
`[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` (`evidence/AUDIT_REPORT.md`, B5). Arena numbers from before the
switch are for the replace variant.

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

**F99 and the deadline's limit.** The Phase 6 audit found (F99) that a prover keeping **no labels** between commit
and reveal, and rebuilding them all after it, passed the deadline at the old default n = 1024. The default is now
**n = 2^16 = 65536** (`k_log2 = 16`), chosen from `pruning_cost.py`:

| Zero-label rebuilder | n = 16384 | n = 65536 (default) |
|---|---|---|
| `Rebuilder`: Python rebuild | rejected | rejected |
| `FastRebuilder`: keeps the public parent table, bare hashlib calls | **passed**, 0.044 s against a 0.050 s deadline | rejected, with a margin of about 3.6x |

At n = 65536 both are rejected 10/10 (`R07_f99_zero_storage_deadline.py`, run by `run_all.py`). Figures:
`evidence/benchmarks/verification_arena/`.

**The limit, stated plainly.**
- **The deadline is calibrated on the verifier's own Python label time.** A rebuilder in native code (SHA extensions,
  several cores) or on a GPU hashes far faster.
- **Nothing here bounds such a prover.** Neither n = 65536 nor any CPU-reference setting does, and no such rebuilder
  was measured.
- **So F99 is closed only against the two rebuilders measured, on this CPU.** A deployed challenge must set n and the
  deadline from the fastest hardware an adversary could use.

The pruner rows (keep every m-th label, recompute per challenge) are one strategy, not a lower bound on what an
adversary must pay. A verifier that fixes its own nonce (the `_nonce` test hook) lets answers be precomputed, which
voids any deadline.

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

    python -m pytest -q benchmarks/verification_arena/tests            # 31 CPU tests
    python benchmarks/verification_arena/pruning_cost.py --out evidence/benchmarks/verification_arena/pruning_cost.json
    bash benchmarks/verification_arena/run_h200_arena.sh               # on the H200 box only
