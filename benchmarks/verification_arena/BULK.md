# The bulk check: is this much memory really on the GPU?

A new design, built in Phase 16 after the first GPU runs. It has had no outside review. Code: `cvf_arena_blue/bulk.py`
(the reference, the verifier and the bound), `kernels/` (the same bytes in C++ and CUDA), `redteam/bulk_measure.py`
(the measurement) and `tests/test_bulk_cpu.py` with the bulk tests in `tests/test_arena_kernels_native.py`.

## Why

The chained challenge of `cvf_arena_blue/protocol.py` asks for single reads, one after another, inside a deadline. On a
real GPU that cannot work: a T4 needs 3.28 us an honest round and one core of the same machine 0.79 us
`[MEASURED_HW:Tesla T4:068d993]`, so the corrected rule finds no deadline (README, "Correction (Phase 12)"). GPU memory
is ahead in volume, not in latency: on the same T4 the device read its own memory at 253 GB/s, the machine's two cores
theirs at 13.9 GB/s, and the link carried 12.3 GB/s. The bulk check asks for volume.

## The check, for one device

1. **Fill** (not timed). The verifier draws a seed. The prover fills its arena with slow labels: label i is SHA-256
   applied `cost` times, first to ("cvf slow v1", seed, i), and the arena is labels 0, 1, 2, ... in order, 32 bytes
   each. A label that is not kept costs `cost` compressions to get back, and no shorter state stands in for it.
2. **Challenge** (timed). At a moment the prover cannot predict, the verifier sends a fresh nonce and starts its clock.
   The prover runs `walks` walks. Walk j starts at SHA-256("cvf walk v1", nonce, j). Each of its `steps` steps reads
   one granule (4 KiB) at the address the walk's state gives, and folds every word of it into the state in 32 lanes,
   so one GPU warp takes one walk and reads 256 bytes at a time. The answer is each walk's last state, 8 bytes.
3. **Check** (not timed). After the answer, the verifier picks `sample` walks at random and repeats them on a CPU,
   rebuilding every label they read from the seed. It keeps no copy of the memory.

An answer that comes in time and whose sampled walks are all right gives a bound.

## The bound

`missing_at_most(spec, deadline, link_bps, host_bps, regen_bps, devices=1)` is the largest share of the arena that can
have been missing from the device when the nonce arrived. It does not ask how the prover cheats. During the deadline,
bytes that are not on the device can only:

- come in over the device's link: at most `link_bps`;
- be read by a processor off the device that holds them and folds them into the walk: at most `host_bps`, the read
  bandwidth of every such processor, shared by the `devices` devices challenged at the same moment;
- be hashed again: at most `regen_bps`, on the device and off it, which is `cost` times slower than plain hashing;
- sit in processor caches off the device, which are read faster than memory: at most `cache_bytes`, a capacity.

A granule supplied once may be read again, so only distinct granules count. Every walk the prover gets right needs every
granule it reads. The addresses are uniform and independent of what is missing. So the number of distinct missing
granules that all the walks read is close to its mean: McDiarmid's inequality, since one read changes it by at most one.
The prover may get up to `wrong_walks_at_most(sample, 1%)` of the walks wrong (6.9% at 64 samples; more and it fails
the sample with probability above 99%). Whichever walks it gives up, each removes at most a Chernoff bound's worth of
missing reads. What is left is `needed(rho)`, a lower bound on the distinct missing granules that the right walks read,
except with probability 1e-9. The bound is the largest rho with `needed(rho)` no more than what the four channels can
supply. A prover missing more passes with probability below 1% + 1e-9. Even with nothing supplied, the bound is not zero
(about 1%): that is the walks the sample lets a prover get wrong. `tests/test_bulk_cpu.py` checks `needed` against
simulated cheaters that choose which walks to give up in two ways, and checks that the bound grows with every rate and
the deadline.

The bound counts whole granules. A prover that keeps part of a granule needs the rest whenever a walk reads it. On
average that costs it as much as dropping whole granules, and it gains less from giving up walks, so whole granules are
taken as its best choice. That last step is argued here, not proven.

What the rates are on a given machine is measured, not assumed: `bulk_measure.py` takes the link's rate as the largest
of the PCIe link's own rate, the walks over the link and the copy rate (`measure_device.py`), the host's from
`host_answer.cpp`, the device's hashing rate from the fill, and the caches from `lscpu`. Rates that are only measured get a margin (1.25 for
bandwidths, 2 for hashing), since a better program could beat them.

### What the bound gives at stated rates `[SIMULATED_ONLY]`

A quarter of the arena read per answer, a deadline 5% above the honest time, 1% chance to pass with a wrong answer:

| Machine | Arena | Device GB/s | Link GB/s | Host GB/s | Rehash GB/s | Caches | Deadline | Missing at most |
|---|---|---|---|---|---|---|---|---|
| T4, Colab (Phase 14 rates) | 13.3 GB | 253 | 15.8 | 17.4 | 2 | 0.05 GB | 13.8 ms | 21.8% |
| H100 NVL, the VM's 16 cores | 92.0 GB | 3,900 | 63.0 | 150.0 | 30 | 0.20 GB | 6.2 ms | 10.6% |
| H100 NVL, a whole 2-socket host | 92.0 GB | 3,900 | 63.0 | 600.0 | 30 | 2.50 GB | 6.2 ms | 38.2% |
| 8 H100s challenged at once, one host | 92.0 GB | 3,900 | 63.0 | 600.0 / 8 | 30 | 0.31 GB | 6.2 ms | 8.6% |

The T4 row uses the device's bulk-read rate in place of the walk's own, which is not yet measured. The H100 rows use
the H100 NVL's published memory bandwidth and PCIe 5.0 x16, and host rates and caches that are guesses. The point of the table is
its shape: the bound is about the rate of everything outside the device over the rate of the device itself, so it is
strongest when every GPU of a machine is challenged at the same moment. What it should come to on an H200, B200, B300 and Rubin, from other people's measurements of these GPUs: [`gpu_estimates.md`](../../evidence/benchmarks/verification_arena/gpu_estimates.md) `[SIMULATED_ONLY]`.

## Assumptions

1. **Slow labels have no shortcut.** SHA-256 iterated `cost` times costs `cost` compressions (a random-oracle
   assumption), and labels cannot be compressed.
2. **Walks cannot be steered.** The next address needs every byte of the granule just read; addresses behave as uniform
   and independent of what the prover dropped. The fold is not a cryptographic hash (it is the arena's own kind of
   mix: rotate, xor, multiply), and no one has studied it.
3. **The rates are upper bounds** of what the machine can do, whatever program runs. Measured rates get margins; the
   link's own rate is a hard ceiling for it. Memory off the device that is faster than `host_bps` is counted in
   `cache_bytes`.
4. **Every device that can reach this one** over NVLink, or hold arena data and run walks for it, is challenged at the
   same moment, or its bandwidth is counted in `host_bps`. `bulk_measure.py` records whether NVLink is active.
5. **Challenges are unpredictable**, so the bound holds at each challenge, and the share missing over a session is
   bounded by it except for a short time between challenges that a prover cannot plan for.
6. **The verifier's sample** is chosen after the answer, with randomness the prover cannot predict.

## What it does not show

- What the device computes between challenges (exhaustive attestation's compute floor, `exhaustive.py`, is separate),
  or what the missing share holds.
- Anything about a device that is not challenged at the same moment, or about memory outside the arena (the CUDA
  context and the reserve that `bulk_measure.py` leaves free, 1 GiB by default).
- Anything on a real H100 or H200: it has run only on the CPU path, and in an emulator that gives the same bytes
  ([`sim/`](sim/README.md)) `[GPU_REQUIRED_UNRUN]`. The CUDA kernels compile without warnings for sm_75, sm_90, sm_100
  and sm_103, and the measurement compares the device with the CPU path first.

## Where it fits

- The SAIN Plan's "exhaustive attestation" (Step 1, note 7): this is a memory part for it with a number attached,
  in place of per-instance challenges that need a deadline.
- *The Feasibility of a Hardwired Pause*, section 3.3.3, non-invasive verification of existing hardware: a check that
  needs no new hardware and no secret on the device.
- The joint TPoW + cvf-pebbling profile (`benchmarks/lucid_studio/joint_profile.py`): its memory credit could use this
  bound in place of the borrowable-bytes estimate. Not done.
- VerificationArena's own challenge is also about volume: 4,224 chains of 1,200 rounds with 8 reads of 128 bytes, 5.19 GB
  in 3.8 ms on an H200 (DESIGN.md:108, 138-139). It judges answer times against an honest calibration; this check states
  a bound from rates instead.

## Running it

    python -m pytest -q benchmarks/verification_arena/tests/test_bulk_cpu.py
    python benchmarks/verification_arena/redteam/bulk_measure.py --ext-dir <built kernels> --out bulk.json \
        --device-json device.json --host-json host.json

`redteam/run_h200_redteam.sh` runs it as its `bulk` step, after `measure_device` and `host_answer`, so the Colab cell in
the README measures it on a T4. What it costs Lucid's TPoW solver on the same GPU, and what the solver costs it:
[`lucid_studio/joint_measure.py`](../lucid_studio/README.md#both-at-once-on-one-gpu).
