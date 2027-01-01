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

**Chained mode (`Verifier(chained=True)`, off by default).** The verifier reveals only the first challenge. Each
next challenge is `chain_next(nonce, root, n, i, label of the previous answer)`, a hash under its own domain
(`cvf-arena chain v1`), so the prover cannot know challenge i + 1 before it has the label for challenge i. This
gives q sequential rounds:
- a prover that keeps its labels in host memory pays one round trip over the link per challenge, not one in all;
- a prover that recomputes cannot start on later challenges early.

The verifier rebuilds the chain from the labels it receives and rejects any answer whose node is not the one the
chain names. Unchained sessions send and check exactly what they did before (a CPU test pins this).

## `capacity.py`: bounds against the arena's reported numbers

It keeps three kinds of number apart in `evidence/benchmarks/verification_arena/capacity.json`:

| Kind | What | Tag |
|---|---|---|
| `upstream_reported` | the arena's own numbers, each with file:line at `9dfbc91`: 0.9x overhead (README.md:43), 1.9 GiB HBM and 1 GB/s link unverified (README.md:44-45), 36x and 100x slowdowns (README.md:52, 55) | not measured here |
| `exact` | graph depths and detection probabilities on n = 4096 graphs: no timing | `[MEASURED_CPU:<commit>]` |
| `model` | the bounds at stated parameters, as sweeps wherever an H200 value is unknown | `[SIMULATED_ONLY]` |

The bounds (derivations in the `capacity.py` docstring):

| Bound | Statement |
|---|---|
| B1 | missing labels touching a fraction f_eff of nodes, no recomputation: pass probability (1 - f_eff)^q |
| B2 | recomputing at the end of a path of d missing labels takes d x tau_seq, whatever the parallelism |
| B3 | zero storage: a full rebuild takes n x tau_seq (the edges v-1 -> v) |
| B4 | in an answer room t: at most t / (n x tau_seq) of an instance's tail (depth), and theta x t labels in all (work) |
| B5 | borrowing a region: at most (regeneration rate) x t bytes |
| B6 | the arena's own S x M model, scaled from its measured 36x (Box W), never from an assumed FLOP rate |
| B7 | a scattered reclaim f is visible to timing only if f >= safety x margin x lookup / tau_seq |

What the model says, at stated parameters `[SIMULATED_ONLY]`:
- **The arena's answer room** is 3.8 ms x 1.05 - 3.16 ms = 0.83 ms (DESIGN.md:132, 138-139). Borrowing butterfly
  regions at about 2,000 GB/s (DESIGN.md:71-72) inside that room gives **1.66 GB**, close to the 1.9 GiB the arena
  reports unverified.
- **Replacing only the filler F with DRSample+BRG labels does not change that.** A borrowing prover lends out W or K,
  which must stay fast to decode because vLLM reads weights and cache through them; the cheapest region sets B5.
- **Merkle trees are not attested** (found in Phase 16). An honest instance keeps n labels and 2n - 1 tree nodes, so
  two-thirds of its bytes are tree. A prover need not keep them: the tree is a function of the labels. Keeping only the
  roots of subtrees of 1,024 leaves (0.1% of the label bytes), it rebuilds any path with 2,047 hashes, about 80 us at
  the rate a T4 labels (26.1 million a second) `[SIMULATED_ONLY]`, far inside the protocol's 50 ms answer allowance.
  Until Phase 16, `fill_plan`'s `attested_bytes` and the joint profile's memory credit counted the trees too, three
  times the labels. They now count the labels only; `kept_bytes` is what an honest prover keeps. No bound or evasion
  before Phase 16 covered this.
- **In the exhaustive-attestation profile** (nothing served, all memory labels) B5 is bounded by the label rate
  instead: from 13 MB (k = 20, tau_seq = 3 us, theta = 1e9 labels/s) to 2.66 GB (k = 16, tau_seq = 0.1 us,
  theta = 1e11) over the sweep (`drs_sweep`). Which row an H200 is on is unknown.
- **B6 check:** the arena's own Box X point (19.9x, RESULTS.md:109) implies a stolen link of 0.43 GB/s under B6,
  inside the 0.3-0.6 GB/s range DESIGN.md:194-195 gives. That is a consistency check of the model, not a
  measurement.
- **B7 is a limit no challenge count fixes:** with a label costing 1-4 lookups, a scattered reclaim below 2.5-10% is
  invisible at a 5% noise margin (`b7_sweep`). Bounding 1% needs a label of about 10 lookups (an iterated hash).

## `cvf_arena_blue/exhaustive.py`: the exhaustive-attestation profile

The SAIN Plan's note 7 (Step 1) suggests "exhaustive attestation": datacenters "run particular computations that
are designed to be easy to verify and make maximal use of computational resources while being useless towards
frontier development". This module is one concrete reading of that sentence for one GPU:

| Resource | How it is exhausted | Check |
|---|---|---|
| Memory | every attestable byte holds DRSample+BRG labels and Merkle trees of many instances, seeded from one master seed | challenges per instance, as above; they attest the labels only, a third of the bytes (see "Merkle trees are not attested"). The bulk check, [`BULK.md`](BULK.md), states a bound for the whole arena instead |
| Link | the verifier streams noise windows over the inbound link into a ring on the device | the arena's link rule |
| Compute | the verifier streams fresh graph seeds; the prover returns each graph's root | a floor on roots per second, and spot checks of a random fraction of the roots |

`ComputeFloor` gives two bounds:
- a prover that returns only correct roots and still meets the floor can divert at most the floor's noise margin of
  the device;
- a prover that returns `fakes` roots it never computed survives independent spot checks of a fraction `spot` with
  probability (1 - spot)^fakes. Nothing of this profile has run on a GPU `[GPU_REQUIRED_UNRUN]`, and its leftover memory (CUDA
context, kernel scratch) is unknown.

## `kernels/`: CUDA and PyTorch C++

`cvf_arena_cuda.cu` was first compiled and run on 2026-12-25, on a Colab T4: its labels, trees, gathers, chained answers
and bulk reads equal the CPU path `[MEASURED_HW:Tesla T4:068d993]`, and all three GPU tests pass
`[MEASURED_HW:Tesla T4:f31ba9b]`. The attestation stream and the pointer chase compiled and have not run. No H200 or H100
has run any of it `[GPU_REQUIRED_UNRUN]`. This repository's own machine has no `nvcc`; there the tests cover everything that
writes bytes:

| File | What | Tested |
|---|---|---|
| `cvf_arena_core.h` | SHA-256, parents, labels, Merkle, challenges, chained challenges and answers, instance seeds, noise, bulk reads, the bulk check's slow labels and walks; `__host__ __device__` | byte-exact against `protocol.py` and `exhaustive.py`, through `core_selftest` |
| `core_selftest.cpp` | a CLI over the core, plus a tau_seq bench | g++ 15.2 `-Wall -Wextra -Werror` (WSL), MSVC `/W4 /WX` (Windows) |
| `cvf_arena_ext.cpp` + `setup.py` | the PyTorch extension: `fill_hbm`, `label_instances`, `merkle_trees`, `gather`, `noise_windows`, `link_saturate`, `chase`, `answer_chain`, `bulk_read` | the CPU path, built and checked against Python with MSVC; CI builds it with g++ |
| `cvf_arena_cuda.cu` / `.h` | fill and Merkle kernels, gather, pinned-host `cudaMemcpyAsync` link saturation with a bounded number of windows in flight, a lowest-priority attestation stream, a pointer chase, a chained answer, a bulk read | equal to the CPU path on a T4; `@pytest.mark.gpu` tests and `measure_device.py` compare them on any CUDA device |
| `host_answer.cpp` | E8: one host core answers chained challenges from host memory; also that memory's bandwidth | checks its hash against the core before it times anything |

Without `CVF_WITH_CUDA=1` the CUDA entry points refuse with `built without CUDA [UNCOMPILED_NO_NVCC]`.
**Without a GPU,** [`sim/`](sim/README.md) runs the CUDA file in an emulator and compares its bytes with the CPU path, counts the
cycles of its hash, and writes down what an H100 should measure.

The WSL Python has no development headers (`Python.h`), so there the three extension tests skip and say why; the
`core_selftest` tests run.

## `redteam/`: evasions, and the counter-configuration that rejects them

Every evasion talks to the real `protocol.Verifier`, which checks the real labels, Merkle paths, session binding
and deadline. Only time is simulated: the verifier's clock is advanced by a `Device` model (tau_seq per label on the
critical path, theta labels per second over the device, lookup per dependent read on the device, rtt_host per read
over the link, and since Phase 12 step and host_round). The default Device is a test input, not a measurement of any GPU.

### Correction (Phase 12, 2026-12-24): the deadline rule left out two costs

The results further down are from before Phase 12. They are kept as they were, and they do not show that a deadline
works. The model charged a chained answer for reading labels and for nothing else.

- **An honest device also hashes.** Challenge i + 1 is a hash of the label read for challenge i, so between two reads
  the device computes two SHA-256 blocks. The derived deadline allows 1.05 reads a round. A device whose hash takes
  longer than a twentieth of a read misses it.
- **The host has cores of its own (E8).** E5 reads host memory from the device, over the link. A host core can read the
  same memory and do the hash itself. Nothing crosses the link, and the device may hold anything.

`counter_config` now charges both (`step`, `host_round`). In the sweep of 45 device timings, 21 had a deadline. Beside
a host core that answers a round in 0.33 us or less, none has one `[SIMULATED_ONLY]`
(`test_every_simulated_timing_is_refused_beside_a_host_core_of_a_third_of_a_microsecond`). `kernels/host_answer.cpp`
measures that time on any machine; the runs are in `evidence/benchmarks/verification_arena/`. One core of this machine
needs 0.447 us a round (the middle of three runs; lowest 0.386, highest 0.554)
`[MEASURED_CPU:Intel64 Family 6 Model 186:1b0dee9]`, and beside it 36 of the 45 timings in `redteam_cpu.run2_1b0dee9.json`
are refused `[SIMULATED_ONLY]`. B7 holds with lookup + step in place of lookup.

**Measured on a T4** `[MEASURED_HW:Tesla T4:068d993]` (`evidence/benchmarks/verification_arena/rehearsal_redteam_20261225T072109Z/`). An honest round
takes 3.28 us: 0.43 to read the label and 2.85 to hash it. On these timings the rule before Phase 12 sets a deadline that
allows 0.45 us a round, so an honest T4 would have failed it by a factor of 7. One core of that machine needs 0.79 us, so the
corrected rule refuses. In volume the order is the other way round: the T4 reads its own memory at 253 GB/s, the
machine's two cores read theirs at 13.9 GB/s, and the link carries 12.3 GB/s. A second session gave the same GPU and link
timings to within 2.1% `[MEASURED_HW:Tesla T4:f31ba9b]`.

**What follows.** How fast single reads are does not show that labels sit in GPU memory. GPU memory is ahead in volume,
not in latency, and the arena's own challenge uses that: 4,224 chains of 1,200 rounds with 8 reads of 128 bytes are
5.19 GB in 3.8 ms (DESIGN.md:108, 138-139). Phase 16 builds a check on volume: [`BULK.md`](BULK.md). It states a bound on
the share of the arena that can be missing, from the rates that `measure_device.py`, `host_answer.cpp` and
`redteam/bulk_measure.py` measure.

| Evasion | What it does |
|---|---|
| E1 | drops a random 1% of labels and answers with wrong bytes |
| E2 | drops the last d labels (a deep chain), d = n/2 or n/100, and recomputes what a challenge needs |
| E3 | keeps every m-th label, m = 2 or 8, and recomputes (`pruning_cost.py`'s pruner) |
| E4 | keeps no label and rebuilds after the reveal (F99) |
| E5 | keeps every label in host memory: one round trip per round of dependent reads |
| E6 | commits with another session's binding |
| E7 | drops a random 1% of labels (shallow) and recomputes what is touched |
| E8 | keeps every label in host memory, and a host core answers (Phase 12) |

A cheater that recomputes keeps what it recomputed, and takes the cheaper of on-demand and up-front recomputation.
`counter_config` derives the verifier's settings from a Device and a target (reclaim at most 1%, every evasion passing
with probability at most 2^-40, 5% honest timing noise, a safety factor of 2):
- q chained challenges, from B1, B4 and B7;
- n from B4's depth and work conditions;
- a deadline of the honest answer time plus a 5% room.

Where no timing rule can separate an evasion, it refuses rather than return settings: a host core that keeps up (E8),
offload on a host as fast as the device, and B7.

**Results before Phase 12** (`evidence/benchmarks/verification_arena/redteam_cpu.json`, 5 sessions each; read the
correction above first). Tag `[SIMULATED_ONLY]`: the verifier is real, time is simulated, and the Device (tau_seq 10 us, lookup 0.5 us, rtt_host 2 us, theta 1e6
labels/s) is a test input.

| Prover | Defaults: k = 12, 32 independent challenges, 0.05 s + 64 hash times | Counter-configuration: k = 17, 22,181 chained challenges, deadline 11.65 ms |
|---|---|---|
| honest | accepted 5/5 | accepted 5/5 (11.09 ms) |
| E1 drop 1% | rejected 5/5 (wrong labels) | rejected 5/5 |
| E2 tail n/2 | **accepted 5/5** (20.5 ms) | rejected 5/5 (666 ms) |
| E2 tail n/100 | **accepted 5/5** (0.25 ms) | rejected 5/5 (24.2 ms) |
| E3 keep 1 in 2 | **accepted 5/5** (0.19 ms) | rejected 5/5 (76.6 ms) |
| E3 keep 1 in 8 | **accepted 5/5** (9.9 ms) | rejected 5/5 (160 ms) |
| E4 zero storage | **accepted 5/5** (40.9 ms) | rejected 5/5 (1.32 s) |
| E5 host offload | **accepted 5/5** (0.002 ms) | rejected 5/5 (44.4 ms) |
| E6 replay | rejected 5/5 (at the commitment) | rejected 5/5 |
| E7 scattered 1% | **accepted 5/5** (0.0105 ms) | rejected 5/5 (12.45 ms) |

Times are the longest simulated answer time over the sessions.

**How to read it:**
- **The defaults stop only E1 and E6 on this Device.** Their 0.05 s allowance was sized for the Python verifier's own
  label time (the F99 limit above). Every storage-saving evasion fits inside it.
- **The counter-configuration is derived, not tuned.** Its tightest case is E7, at 12.45 ms against an 11.65 ms
  deadline (7% over).
- **The first counter-configuration was wrong.** Its own tests showed a 1% tail drop and keep-1-in-2 passing, once
  the cheater keeps what it recomputes and is limited only by depth. q is now sized for touches past the room (B4),
  with a Chernoff margin (B7), and n for work at theta (B4).
- **Where it refuses** (`counter_config_sweep`, 45 device timings, no sessions): 24 are refused by B7, because the
  label costs too few lookups. The fix there is a slower label, not more challenges.
- **Where the work condition binds:** at theta = 1e10 labels/s it asks for 2^30 to 2^32 labels per instance. That
  is 103 to 412 GB with the tree, up to three times an H200's HBM. The provers here build every label in plain Python, so
  since Phase 12 a configuration above 2^18 labels is reported and not played (`--max-play-k`).
- **What this CPU measures** `[MEASURED_CPU:Intel64 Family 6 Model 186:5bf2c6a]` (`logs/core_selftest_bench.run1_5bf2c6a.log`,
  portable SHA-256, one core, two runs): 0.84 to 1.14 us per label with a kept parent table, and 2.0 to 2.6 us with
  the parents computed. At tau_seq of about 1 us, the 1% target needs a lookup of at most 0.1 us. Lookup was not
  measured here.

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

`redteam/run_h200_redteam.sh` (rehearsed on a T4; not run on an H100, H200, B200 or B300, `[GPU_REQUIRED_UNRUN]`) is the one
command for the Phase 5 code:
1. Refuses on any GPU but those four, without `nvcc`, or when `python3` lacks a package or sees no GPU.
2. Runs the CPU tests.
3. Builds the extension with `CVF_WITH_CUDA=1`, then runs the `gpu`-marked tests (CUDA bytes equal to the CPU path).
4. Measures tau_seq, theta, lookup, step and rtt_host on the device, and the bandwidth of its memory and of the link
   (`measure_device.py`). It saves after every stage.
5. Measures a host core answering the same challenges, and the bandwidth of host memory (`host_answer.cpp`).
6. Measures the bulk check: fills the free memory with slow labels, times the answer, measures walks over the link and
   two cheaters that keep part of an arena in host memory, and gives the bound (`bulk_measure.py`, [`BULK.md`](BULK.md)).
7. Derives the counter-configuration from steps 4 and 5, or refuses, and plays E1-E8 against it (`run_redteam.py`).
8. With the arena's baseline arguments, clones the arena and runs deterministic vLLM serving (Qwen2.5-32B in the arena's environment,
   README.md:22) with and without the attestation kernels on a lowest-priority stream beside it, and requires
   identical tokens (`attest_serving.py`).

Give baseline arguments on an H200 only: step 8 is the arena's H200 setup.

Each step's exit code and log go to `evidence/benchmarks/verification_arena/<h100|h200|b200|b300>_redteam_<utc>/`. With
`--rehearsal` it runs on any NVIDIA GPU, to find faults in the script before a booked slot. That folder is
`rehearsal_redteam_<utc>`, and nothing in it is a result.

## On a rented machine

`scripts/run_rented_gpu.sh` does all of it on a fresh Ubuntu machine with one GPU, NVIDIA's driver 580 or newer and
`sudo`. It installs the compiler, PyTorch and the tools, runs the script above and then
[`run_lucid_studio.sh`](../lucid_studio/README.md#both-at-once-on-one-gpu) with its joint step, takes the GPU's serial number
and ID out, and packs the run folders into `~/cvf-results-<gpu>.tar.gz`:

    git clone https://github.com/AnonRish/compute-verification-frontier && cd compute-verification-frontier
    nohup bash scripts/run_rented_gpu.sh > ~/run.log 2>&1 < /dev/null &
    tail -f ~/run.log

The machine switches itself off after two hours (`--hours`), and 20 minutes after the last kit, so a forgotten one can't
use up a credit. If a spot machine is stopped in the middle, start it and give the same command again. Rehearse it first on
a free Colab T4, in one cell:

    !git clone -q https://github.com/AnonRish/compute-verification-frontier
    !cd compute-verification-frontier && bash scripts/run_rented_gpu.sh --rehearsal < /dev/null
    from google.colab import files; files.download("/root/cvf-results-rehearsal.tar.gz")

## Commands

    python -m pytest -q benchmarks/verification_arena/tests            # 144 tests (27 need a C++ compiler; GPU ones deselected)
    python benchmarks/verification_arena/pruning_cost.py --k 14 16 --keep 1 2 4 0 -1 --out <a new file>   # run 6's settings
    python benchmarks/verification_arena/capacity.py --out evidence/benchmarks/verification_arena/capacity.json
    python benchmarks/verification_arena/redteam/run_redteam.py --out evidence/benchmarks/verification_arena/redteam_cpu.json
    bash benchmarks/verification_arena/run_h200_arena.sh               # on the H200 box only
    bash benchmarks/verification_arena/redteam/run_h200_redteam.sh     # on an H100, H200, B200 or B300
    bash scripts/run_rented_gpu.sh                                     # the same on a fresh rented machine, set up first
