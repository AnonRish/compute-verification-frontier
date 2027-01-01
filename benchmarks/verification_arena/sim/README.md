# The GPU code without a GPU

Five tools that say something about the arena's CUDA code (`../kernels/cvf_arena_cuda.cu`) on a machine that has no GPU.
None of them turns a `[GPU_REQUIRED_UNRUN]` row into a result.

| Tool | What it answers | How far to trust it |
|---|---|---|
| `run_sim.py` | Does the CUDA code compute the same bytes as the CPU path? | It compares bytes. An emulator (GPGPU-Sim, with the fixes below) executes the portable code (PTX) of five kernels, compiled from this checkout at the start of each run; its file names every source by SHA-256, and the environment can't add flags. The walks, the slow labels and the chained answers are also compared over 94 GB and over 310 GB, more than any GPU here has; the sequential labels and the plain read only at small sizes, so a fault in those two that needs a large size is not caught. Every kernel also runs once with one changed byte, which has to be noticed. A fault that needs settings outside its list can still pass |
| `cycles.py` | How many cycles does the hash of one chained round take on a chip? | The compiler writes its own cycle counts into the machine code; their sum was within half a percent of what a T4 needed (4,517 against 4,537 and 4,526 cycles `[MEASURED_HW:Tesla T4:068d993]`, `[MEASURED_HW:Tesla T4:f31ba9b]`) |
| `run_sim.py --time` | How fast would it read the GPU's memory? | A model `[SIMULATED_ONLY]` of a T4, an H100 NVL, an H200 and a B300. For a T4 it can be compared with our measurements, for the others with other people's. The simulator has no settings for Blackwell, so its B300 is an H200 with the B300's cores, clocks and memory rate |
| `predict.py` | What should the H100 run measure? | A page written before the run, with ranges, and a comparison after it |
| `estimate.py` | What should the memory check measure on an H100, H200, B200, B300 and Rubin? | A [page](../../../evidence/benchmarks/verification_arena/gpu_estimates.md) written before any run of ours there, from the machine code and from other people's measurements of the same GPUs (`outside.json`, each with its file, commit and SHA-256), with ranges, and a comparison after a run |

## Why

The arena's code gets one session on an H100. Before the session a mistake in the kernels costs a commit. During it, it costs the
session. Work on these tools found one weakness in time: see "What it changed" below.

## Running it (Linux or WSL, no GPU)

    bash benchmarks/verification_arena/sim/setup_sim.sh          # 0.4 GB into data_cache/sim, a few minutes
    python benchmarks/verification_arena/sim/run_sim.py --out <a new file>.json
    python benchmarks/verification_arena/sim/run_sim.py --time --out <a new file>.json          # with the timing runs, about twenty minutes
    source data_cache/sim/paths.sh
    python benchmarks/verification_arena/sim/cycles.py --cuda "$CU" --out <a new file>.json --device <a T4's device.json>
    python benchmarks/verification_arena/sim/predict.py --cycles ... --sim ... --t4 ... --out <a new page>.md
    python benchmarks/verification_arena/sim/estimate.py --cycles ... --sim ... --t4 ... --out <a new page>.md
    python benchmarks/verification_arena/sim/estimate.py --compare <page>.json --gpu "H200 SXM" --device device.json --bulk bulk.json     # after a run

`setup_sim.sh` fetches Accel-Sim, GPGPU-Sim and pybind11 at fixed commits and NVIDIA's compiler as a Python package, and lists the Ubuntu packages
it needs. It installs nothing outside its folder.

## What had to be fixed in the emulator

GPGPU-Sim at `4195dd4` computed wrong hashes for this code: without the fixes, and with only the line that lets CUDA 13 programs start, five
kernels give other bytes than the CPU path and the walk stops at the missing `mul.hi.u64`
([log](../../../evidence/benchmarks/verification_arena/logs/sim_unpatched.run1.log)). `ops_check.cu` tests 22 kinds of instruction one at a time, and
`accel_sim.patch` fixes the seven faults it and the kernels found:

1. `prmt.b32` spread the sign of its first operand into the second.
2. `bfi.b64` changed only the low 32 bits.
3. `mul.hi.u64` was missing.
4. Whole-number constants were cut to 32 bits.
5. In the fast mode, shuffles read the registers of the wrong warp.
6. `shfl d|p` stored flags in `d` instead of the value.
7. Loads and stores cut every address to 32 bits, so whatever lies past the first 4 GB was read and written in the wrong place (found in Phase 20).

Two settings were wrong as well, both in the timing model alone and both found in Phase 21. The simulator's tested settings leave out the shuffle's latency, and the program then takes whatever
is in memory, so a walk could not be timed. And our H100 NVL had 48 memory parts with the clock for 40, which is 20% more than its 3.9 TB/s. `sim.run1.json` and `h100_prediction.md` were made
with that clock; the [evidence page](../../../evidence/benchmarks/verification_arena/README.md) says what it changes.

The emulator stores only the memory that is written and reads 0 everywhere else. So a buffer of 94 GB costs almost nothing, as long as a kernel
reads few places in it.

Programs made with CUDA 13 also call two launch functions that it doesn't have; `cuda13_shim.cpp` adds them. The project
hasn't been told yet.

## What it changed

`cvf::lane_fold` was meant to issue its reads without waiting. In the machine code each read waited for the one before, because the
loop tested its end after every read. With one 256-byte read in flight for each of its 8,448 warps, an H100 NVL reaches its full
3.9 TB/s only if a read comes back within 550 ns. Now the reads go out in groups, with the same bytes and no more
registers: all eight before the first mix in the T4's code, six of the eight in the H100's
([listing](../../../evidence/benchmarks/verification_arena/logs/walk_code.run1.log)). A slow answer makes a loose bound: by BULK.md's formula, with
its guesses for the link, the host and hashing, the bulk check would show that at most 26% of the memory is missing if it reads 1,350 GB/s, 14% at
2,700 GB/s and 11% at 3,900 GB/s `[SIMULATED_ONLY]` ([inputs](../../../evidence/benchmarks/verification_arena/h100_bound.run1.json)).

## What it does not show

- Anything a sensor would see: power, temperature, counters, or how an operator could fake them.
- Address translation. A real GPU that reads random pages of 90 GB may be slowed by its TLB; this model never is.
- The chip's own instructions: `--time` runs portable code (PTX) on settings that the Accel-Sim project tuned for an RTX 2060, an
  H100 SXM and an H200. Only the T4's memory has rows, which slow random reads down. `cycles.py` reads the real machine code, but only for code that computes without waiting for memory.
- The link, the host's processors, or two programs on one GPU.
