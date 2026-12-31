"""Four faults, planted one at a time in a copy of the arena's GPU code: the check at a small size misses each, and the check at the size of an
H100 NVL's memory (94 GB; 80 GB for the first) has to notice it. [SIMULATED_ONLY]: an emulator, no GPU.

    python3 evidence/phase20_runs/large_faults.py [--dir data_cache/sim]      # Linux or WSL, after benchmarks/verification_arena/sim/setup_sim.sh

The first fault is the one that Phase 19's red team described and could not run (evidence/redteam/RESIDUALS.md, RB08 to RB11). Exit 1 if the large
size misses a fault, or if the unchanged code differs from the CPU path.
"""
import argparse
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARENA = ROOT / "benchmarks/verification_arena"
spec = importlib.util.spec_from_file_location("run_sim", ARENA / "sim/run_sim.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)

WALK = (["walk", "96", "480", "16", "3"], ["far_walk", "22949218", "512", "16", "128"])
FILL = (["fill", "2048", "8"], ["fill", "2048", "8", "2937497856"])
ANSWER = (["answer", "1024", "200", "1"], ["far_answer", "1048576", "2801", "200"])
CORE, CUDA = "cvf_arena_core.h", "cvf_arena_cuda.cu"
READ = "        read_label(labels + (v * m + t) * 32, lab);\n"
FAULTS = [                                                # name, (small, large), file, old text, new text; each changes the GPU's path alone
    ("high product from the upper 32 bits", (WALK[0], ["far_walk", "78125000", "128", "16", "64"]), CORE, "return __umul64hi(a, b);", "return (a >> 32) * b >> 32;"),
    ("a walk's word index in 32 bits", WALK, CUDA, "dev + g * words :", "dev + (uint32_t)(g * words) :"),
    ("a label's number in signed 32 bits", FILL, CUDA, "cvf::slow_label(seed.b, first + i, cost, be);", "cvf::slow_label(seed.b, (int32_t)(first + i), cost, be);"),
    ("a label's place in 32 bits", ANSWER, CORE, READ, f"#if defined(__CUDA_ARCH__)\n{READ.replace('(v * m + t) * 32', '(uint32_t)((v * m + t) * 32)')}#else\n{READ}#endif\n"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=ROOT / "data_cache/sim")
    sim, bad = R.Sim(ap.parse_args().dir.resolve()), 0
    cu = sim.paths["CU"]
    print(f"commit {R.git('rev-parse', 'HEAD') or 'no git checkout'}")
    for name, sizes, file, old, new in [("the unchanged code", (*WALK, *FILL, *ANSWER, FAULTS[0][1][1]), CORE, "", "")] + FAULTS:
        with tempfile.TemporaryDirectory(dir=sim.dir) as d:
            kernels = Path(shutil.copytree(ARENA / "kernels", Path(d, "kernels")))
            text = (kernels / file).read_text(encoding="utf-8")
            if old and text.count(old) != 1:
                sys.exit(f"{name}: found {text.count(old)} places for it")
            (kernels / file).write_text(text.replace(old, new) if old else text, encoding="utf-8")
            subprocess.run([cu + "/bin/nvcc", "-std=c++17", "-O3", "-arch=sm_75", "-cudart=shared", f"-I{kernels}",
                            str(ARENA / "sim/emulator_check.cu"), "-o", str(Path(d, "emulator_check")), f"-L{cu}/lib"], check=True)
            sim.programs = Path(d)
            for i, args in enumerate(sizes):
                r = sim.run("emulator_check", args, R.FAST, 1800)
                equal, differs = R.as_expected(r, "bytes equal the CPU path"), R.as_expected(r, "BYTES DIFFER", 1)
                ok = differs if old and i == len(sizes) - 1 else equal
                bad += not ok
                print("ok  " if ok else "FAIL", f"{name}: {' '.join(args)}:", "equal" if equal else "not equal" if differs else r["exit"], flush=True)
    print(f"{bad} not as expected")
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
