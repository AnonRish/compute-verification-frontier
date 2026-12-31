"""RB08 -- target 2, run_sim.py: an off-by-one in the CUDA-only unrolled loop of lane_fold is reported "bytes equal the CPU path".

[SIMULATED_ONLY] GPGPU-Sim, no GPU. The fault was chosen from the kernel source and run_sim.py's fixed sizes were found
black-box (it said "bytes equal" for the rebuilt faulty kernel before its source was read); the direct run on other sizes uses
run_sim.Sim / run_sim.FAST (white-box). Run INSIDE WSL: python3 .../RB08_t2_unrolled_loop_bound_off_by_one.py  (about 3 min)

Fault (cvf_arena_core.h, inside `#if defined(__CUDA_ARCH__)` of lane_fold): the eight-reads loop runs while
r + 6 * kWalkLanes < words instead of r + 7 * kWalkLanes < words, so for some granule sizes the GPU reads 32 words past the
granule. run_sim.py only walks granules of 512 words (the eight-reads loop alone) and 96 words (the remainder loop alone), where
the two bounds agree. With 224-word granules (a multiple of 32, which lane_fold requires) the GPU walk differs from the CPU's.
Secure behaviour asserted: run_sim.py must not report every byte check as expected for this kernel.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t2_faults_lib import fault_case  # noqa: E402

sys.exit(fault_case("rb08", [("kernels/cvf_arena_core.h",
                              "for (; r + 7 * kWalkLanes < words; r += 8 * kWalkLanes) {",
                              "for (; r + 6 * kWalkLanes < words; r += 8 * kWalkLanes) {")],
                    ["walk", "64", "224", "8", "3"]))
