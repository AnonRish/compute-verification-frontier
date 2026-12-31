"""RB09 -- target 2, run_sim.py: a device-only mul_hi64 with a wrong constant is reported "bytes equal the CPU path", because
every walk it runs has 64 granules (a power of two).

[SIMULATED_ONLY] GPGPU-Sim, no GPU. Found black-box (rebuilt faulty kernel, run_sim.py unchanged said all ok); the direct run on
another size uses run_sim.Sim / run_sim.FAST (white-box). Run INSIDE WSL (about 3 min).

Fault (cvf_arena_core.h, `#if defined(__CUDA_ARCH__)` branch of mul_hi64): `return __umul64hi(a, b);` becomes
`return a >> 58;`, which is the granule index only when there are exactly 64 granules. Both walks of run_sim.py use 64 granules,
so it passes; with 96 granules the GPU walks other granules than the CPU. The realistic sibling (a 32-bit approximation
(a >> 32) * b >> 32, exact for every power of two) also passes run_sim.py; on the CPU it picks another granule in 0.9 % of steps
for 78,125,000 granules (not emulated: too large).
Secure behaviour asserted: run_sim.py must not report every byte check as expected for this kernel.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t2_faults_lib import fault_case  # noqa: E402

sys.exit(fault_case("rb09", [("kernels/cvf_arena_core.h", "return __umul64hi(a, b);", "return a >> 58;")],
                    ["walk", "96", "96", "8", "3"]))
