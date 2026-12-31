"""RB11 -- target 2, run_sim.py: a label kernel that ignores blockIdx (instances from 128 on are never labelled) is reported
"bytes equal the CPU path", because run_sim.py labels 8 instances = one block of 128 threads.

[SIMULATED_ONLY] GPGPU-Sim, no GPU. Black-box result for run_sim.py (from the batch), white-box direct run. Run INSIDE WSL.
Fault (cvf_arena_cuda.cu, label_kernel): t = blockIdx.x * blockDim.x + threadIdx.x becomes t = threadIdx.x.
With 130 instances (two blocks) instances 128 and 129 are wrong on the GPU.
Secure behaviour asserted: run_sim.py must not report every byte check as expected for this kernel.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t2_faults_lib import fault_case  # noqa: E402

sys.exit(fault_case("rb11", [("kernels/cvf_arena_cuda.cu",
                              "uint64_t t = (uint64_t)blockIdx.x * blockDim.x + threadIdx.x;\n    if (t >= m) return;",
                              "uint64_t t = (uint64_t)threadIdx.x;\n    if (t >= m) return;")],
                    ["label", "130", "16"]))
