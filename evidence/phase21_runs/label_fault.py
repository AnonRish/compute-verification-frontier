"""One more planted fault, a label's number in unsigned 32 bits, beside those of evidence/phase20_runs/. It shows only above 137 GB: the size
of an H100 NVL's memory misses it, and 310 GB, more than a Rubin has, has to notice it. [SIMULATED_ONLY]: an emulator, no GPU.

    python3 evidence/phase21_runs/label_fault.py [--dir data_cache/sim]
"""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("large_faults", Path(__file__).resolve().parents[1] / "phase20_runs/large_faults.py")
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)

L.FILL += (["fill", "2048", "8", "9687497952"],)
L.WALK = L.ANSWER = ()                                    # the unchanged code runs in these three sizes only
CALL = "cvf::slow_label(seed.b, first + i, cost, be);"
L.FAULTS = [("a label's number in unsigned 32 bits", L.FILL, L.CUDA, CALL, CALL.replace("first + i", "(uint32_t)(first + i)"))]

if __name__ == "__main__":
    sys.exit(L.main())
