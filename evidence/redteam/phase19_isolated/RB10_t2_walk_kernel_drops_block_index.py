"""RB10 -- target 2, run_sim.py: a walk kernel that ignores blockIdx (every block redoes walks 0-7, later walks are never
written) is reported "bytes equal the CPU path", because run_sim.py runs 8 walks = one block of 256 threads.

[SIMULATED_ONLY] GPGPU-Sim, no GPU. Black-box result for run_sim.py (from the batch), white-box direct run. Run INSIDE WSL.
Fault (cvf_arena_cuda.cu, walk_kernel): w = ((blockIdx.x * blockDim.x + threadIdx.x) / 32) becomes w = threadIdx.x / 32.
With 16 walks (two blocks) walks 8-15 are wrong on the GPU.
Secure behaviour asserted: run_sim.py must not report every byte check as expected for this kernel.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t2_faults_lib import fault_case  # noqa: E402

sys.exit(fault_case("rb10", [("kernels/cvf_arena_cuda.cu",
                              "const uint64_t w = ((uint64_t)blockIdx.x * blockDim.x + threadIdx.x) / cvf::kWalkLanes;",
                              "const uint64_t w = (uint64_t)threadIdx.x / cvf::kWalkLanes;")],
                    ["walk", "64", "96", "16", "3"]))
