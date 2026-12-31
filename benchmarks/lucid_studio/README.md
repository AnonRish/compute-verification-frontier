# lucid_studio/: TPoW-v1 with a memory commitment, for Lucid Computing's programmes

- **Problem.** TPoW-v1 shows that a GPU's tensor cores were busy in a window, not that its memory was: model weights
  can stay parked in HBM between filler epochs (`INTEGRATION.md` section 10). This folder adds a memory commitment to
  the same epoch.
- **Check it.** `python -I benchmarks/lucid_studio/tpow_v1.py check --out tpow.json` (bit-exact against Lucid's two
  vector files, under a minute), then `python -m pytest -q benchmarks/lucid_studio/tests`. The beacon's signature check
  needs `pip install py_ecc`; without it those tests are skipped.
- **Biggest limitation.** CPU only. No GPU has run the joint epoch or either kit, and the memory part's answer
  deadline, which needs the GPU's own label time, is unmeasured. The request is in
  [`APPLY_FOR_COMPUTE.md`](../../evidence/APPLY_FOR_COMPUTE.md), sections 6 and 7.

**Status.** CPU reference only. No GPU has run any of it (`[GPU_REQUIRED_UNRUN]`). The results are in
[`evidence/phase8_lucid/`](../../evidence/phase8_lucid/README.md).

Lucid Computing's TPoW-v1 (autoresearch-challenge-tpow `7a440d1`) proves that a GPU evaluated `n` units of a
pseudorandom INT8 network in a window. Its deployment profile, `INTEGRATION.md`, turns that into
`rho = n / (R_max W)`, the occupied share of the chip's tensor cores. Its section 10 says what this leaves open. The
first item is memory: "A fused solver uses ~100 MiB of VRAM and little HBM bandwidth, so model weights can stay parked
in the rest of HBM between filler epochs. A companion VRAM-filling proof is on the roadmap."

This folder is that companion, built from this repository's VerificationArena pieces: DRSample+BRG labels, their
Merkle trees and the exhaustive fill plan, all in `benchmarks/verification_arena/cvf_arena_blue/`.

| File | What it is |
|---|---|
| `tpow_v1.py` | TPoW-v1 on a CPU, restated from `SPEC.md` alone, with no upstream code. `python -I tpow_v1.py check` compares it with Lucid's known-answer vectors |
| `vectors/` | `tpow-v1.json` and `tpow-tiny.json`, copied unchanged (Apache-2.0); `pins.json` holds their SHA-256 and the upstream commit |
| `joint_profile.py` | The joint epoch. It follows `INTEGRATION.md` 5.1-5.4 as written: the seed, the RFC 6962 tree, the claim nonce SHA-256(claim), the challenge indices and the credit. It adds a memory commitment over the arena's labels, under the new tags `cvf-pebbling/i1M` and `cvf-pebbling/i1C`. The verifier recomputes the opened units and labels |
| `beacon.py` | The check of the beacon's own signature (BLS12-381, drand quicknet), which `INTEGRATION.md` 5.4 step 2 asks for: a beacon value counts only if the round's signature verifies under the pinned public key. `python -I beacon.py check` runs it on six published rounds |
| `vectors/drand.json`, `vectors/rfc6962.json` | Outside known answers: five quicknet rounds, one of them the round that picks the prompts of Inference Proofs' Level 1, and one round of an older chain with the same scheme; 9 tree roots and 98 inclusion cases of an RFC 6962 tree |
| `attestation_map.json` | Where each RCP1 (`vcad_hw_telemetry`) field and each joint-claim field would go in a Sovereignty Certificate (EAT profile, Annex A), and which NVIDIA confidential-computing claim it relies on |
| `joint_measure.py` | Lucid's solver and the bulk memory check on one GPU at the same time: what each costs the other |
| `tests/` | The vectors, the RFC 6962 tree, honest and dishonest joint epochs, and the map's coverage of every RCP1 field and Annex A claim |

## TPoW-v1, bit-exact on CPU

`tpow_v1.py check` matches every field of both vector files:
- the parameters;
- each layer's first PRG blocks, first 16 weights, row-0 weight sum and first four biases;
- the input block and row;
- every layer's activations for unit 0;
- unit 0's output;
- all 8 digests, among them unit 2^32 + 5 and unit 2^40.

It also refuses `u >= U_max`. The matrix products run in float64. This is exact, because SPEC section 2 bounds every
accumulator below 2^31, far inside float64's 2^53. The code checks that every product came out integral.

## The joint profile

| | TPoW part (`INTEGRATION.md`, unchanged) | Memory part (new) |
|---|---|---|
| Seed | `seed_e = SHA-256("tpow/i1E" ‖ beacon(r_e) ‖ le64(r_e) ‖ gpu_id)` | `mem_master = SHA-256("cvf-pebbling/i1M" ‖ seed_m)`, where `seed_m` is the epoch seed of the memory epoch's first round |
| Work | units `0 .. n-1` | `instances` DRSample+BRG graphs of `2^k` labels, each with its Merkle tree, filling the HBM the solver leaves free |
| Commitment | RFC 6962 root over the digests | the arena's `commitment_root` over the instance roots |
| Claim | `{profile, gpu_id, r_e, n, root, runner_measurement}`, attestation nonce `SHA-256(claim)` | `mem: {r_m, k_log2, instances, mem_root}`, in the same signed claim |
| Challenge | `SHA-256("tpow/i1C" ‖ beacon(r_c) ‖ root ‖ le32(i))` mod n | `SHA-256("cvf-pebbling/i1C" ‖ beacon(r_c) ‖ root ‖ mem_root ‖ le32(j))`: an instance and a node |
| Check | recompute each opened unit, and check its path | recompute each opened label from its parents' labels, and check every path up to `mem_root` |
| Credit | `rho_compute = n / (R_max W)` | `rho_memory = (attested bytes - borrowable bytes) / HBM bytes` |

The new tags are disjoint from every `tpow/v1*` and `tpow/i1*` tag, and a test checks that.

**What it does not do.** Each of these is a gap:
- **The answer deadline.** The memory part's soundness needs a deadline short enough that a prover cannot regenerate
  the labels it dropped. That needs the GPU's own sequential label time and lookup latency (`[GPU_REQUIRED_UNRUN]`).
  It also needs to fail a prover that keeps the labels in host memory and answers with a host core. A rule on the speed of
  single reads does not (the Phase 12 correction in
  [`verification_arena/`](../verification_arena/README.md#correction-phase-12-2026-12-24-the-deadline-rule-left-out-two-costs)).
  The beacon gives one round, 3 s, which is far longer than the arena's answer room. So a non-interactive memory
  check needs much larger instances, or an interactive challenger on site (the Lab kit's TAP).
- **Borrowable bytes.** These come from `benchmarks/verification_arena/capacity.py`, at the device's measured
  deadline. Until that is measured they are set to 0, so `rho_memory` is an upper bound.
- **The beacon's signature** is checked since Phase 18 (`joint_profile.verify_rounds`, with `beacon.py`), as
  `INTEGRATION.md` 5.4 step 2 asks; upstream lists the same step as open. What is left is fetching the rounds from more
  than one relay, and a clock the verifier trusts.
- **The commitment log.**
- **A real attestation.** The reference signs with an Ed25519 test key that stands in for the CVM/GPU key
  (`[SIMULATED_ONLY]`).
- **GPU code.** No GPU code runs units and the fill in one epoch. The arena's CUDA fill has run on a T4 only.
- **Contention.** Whether filling HBM slows the TPoW solver (memory bandwidth, SHA-256 on the same SMs) is not
  measured. Any slowdown lowers `rho_compute` for honest operators. `joint_measure.py` is written to measure it (below).

## Both at once, on one GPU

`joint_measure.py` asks the question that the two parts leave open: can one GPU prove its work and its memory at the same
moment, and what does each cost the other? It runs Lucid's solver untouched, as a process of its own, first alone, then
beside a memory full of the bulk check's labels ([`BULK.md`](../verification_arena/BULK.md)), then while that memory answers a
fresh challenge every second, and alone again. It reports the solver's rate in each phase, the answer's time with and
without the solver, and the bound that the slowest answers still give. Random units of every phase and random walks are
recomputed on the CPU, and a wrong one stops the run.

    bash scripts/run_lucid_studio.sh --gpus 1 --allow-cc-off --joint <bulk.json of the same machine>

It is a step of its own, off by default, and part of [`run_rented_gpu.sh`](../verification_arena/README.md#on-a-rented-machine).
It has run on the CPU path only, with a stand-in solver `[GPU_REQUIRED_UNRUN]`. Two processes share the GPU as its
driver sees fit, so a slow answer beside the solver says something about that sharing, and a fused program could do better.
It has no beacon, commitment or attestation, so it is not the joint profile.

## Attestation map: what does not fit

- **RCP1's countersignature cannot sign a Sovereignty Certificate token.** RCP1's countersignature is Ed25519, and
  Annex A (A.1.1, A.1.2) allows only ECDSA on P-256, P-384 or P-521. It can only travel inside such a token as opaque
  bytes.
- **No Annex A claim fits utilisation or the commitments.** The cycle counters, the TPoW count and root, and the
  memory commitment each need a private claim. Sovereignty Certificates attest identity, integrity and location.
- **The chip has two identifiers.** RCP1's `chip_id` is `SHA-256("flexheg/device-id" ‖ key)` and TPoW's `gpu_id` is
  `SHA-256(key)`. One key therefore has two identifiers, and a registry must hold both or settle on one.
- **The NVIDIA claim names have one source.** They come from the vendored `cuda-guard` adapter, the one place in this
  repository that calls NVIDIA's SDK. They have not been checked against NVIDIA's documentation.

## Kits for the two programmes

| Kit | Hardware (as the Phase 8 brief describes the programme) | What it runs |
|---|---|---|
| [`scripts/run_lucid_studio.sh`](../../scripts/run_lucid_studio.sh) | one node, 8 H200 or H100, confidential computing ON | <ul><li>the CPU check and the tests;</li><li>nvidia-smi at 1 Hz;</li><li>upstream's own TPoW harness on every GPU;</li><li>on H200, the arena session;</li><li>the CC ready state and NVIDIA attestation, when the SDK is installed</li></ul> |
| [`scripts/run_lucid_lab.sh`](../../scripts/run_lucid_lab.sh) | 4 H100 or RTX PRO 6000, wall power meters, 100G TAPs, no NVLink or InfiniBand | <ul><li>the same CPU steps;</li><li>nvidia-smi, the lab's meter command and a header-only TAP capture, all for the whole run;</li><li>upstream's harness on every GPU; on RTX PRO 6000 its unofficial <code>local-gpu</code> track, which builds the H100 solver for the native architecture and has no leaderboard <code>R_max</code> (whether it builds on Blackwell is not known here);</li><li>a 120 s idle baseline</li></ul> |

Neither kit runs the joint profile's epoch on a GPU: no such code exists. They print no verdict, and neither has run:
`--dry-run` on a machine without a GPU refuses at preflight with exit 3.

    python -I benchmarks/lucid_studio/tpow_v1.py check --out <json>     # about 40 s on this CPU
    python -m pytest -q -p no:cacheprovider benchmarks/lucid_studio/tests

## First run: one H100 NVL on Verifiable Studio

Not run (`[GPU_REQUIRED_UNRUN]`). It takes the timings that the memory part's answer deadline depends on:

    bash scripts/run_lucid_studio.sh --gpus 1 --allow-cc-off
    bash benchmarks/verification_arena/redteam/run_h200_redteam.sh

- The first command runs the CPU checks and Lucid's own harness on its `h100-nvl` track.
- The second builds the CUDA kernels, then measures label time, lookup and host round trip, the
  hash between two chained reads, a host core answering the same challenges, and how fast each memory reads in bulk.
  `counter_config` turns these into an answer deadline, or refuses when no timing rule can work. On 45 simulated
  timings it refused 24 `[SIMULATED_ONLY]` (`evidence/benchmarks/verification_arena/redteam_cpu.json`). That was before
  Phase 12, which added the hash and the host core: with a host round of 0.33 us or less it refuses all 45. So expect
  this run to report that no deadline works, as its rehearsal on a T4 did: an honest round took 3.28 us, and a host core
  answered one in 0.79 us `[MEASURED_HW:Tesla T4:068d993]`. Since Phase 16 the same command also measures the bulk check
  (`benchmarks/verification_arena/BULK.md`), a check on volume that states a bound instead of a deadline.
- A deadline alone is not enough: the simulated ones are 7 to 23 ms `[SIMULATED_ONLY]`, and the beacon's round is 3 s
  (see "What it does not do").
- This run leaves out the arena session (H200 only), attestation, the joint epoch, and the Lab kit's power and TAP
  recording.

The cluster, from Lucid's documentation (https://docs.verifiable.studio, read 2026-12-21):

| | As documented | What it means here |
|---|---|---|
| GPUs | 8 B300, 8 H100 SXM, 8 A100, 4 RTX PRO 6000, 2 H100 NVL (one per node), 8 MI355X; no H200 | the arena session cannot run |
| Confidential computing | on for the B300 and RTX PRO 6000 nodes only | an H100 needs `--allow-cc-off`, and there is nothing to attest |
| Access | SSH to a login node, then Slurm jobs; no `sudo` | no step may need root |
| Compilers | gcc 15, no `nvcc` | the CUDA toolkit goes in the user's own directory. CUDA 12.8 [stops at gcc 14](https://docs.nvidia.com/cuda/archive/12.8.0/cuda-installation-guide-linux/); CUDA 13 [needs driver 580 or newer](https://docs.nvidia.com/cuda/archive/13.0.0/cuda-toolkit-release-notes/index.html) |
| Not stated | the driver version, and whether users can run their own bubblewrap, which the `h100-nvl` track requires | confirm before the run |
