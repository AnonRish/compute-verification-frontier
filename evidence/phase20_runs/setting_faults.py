"""Three more faults for run_sim.py to notice (RB10 of ../redteam/phase20_isolated/): each shows only at a setting that its list of cases lacked
until then. The red team planted the first, and found the other two by reading. One at a time, in a copy of the arena's GPU code: the earlier
case misses each, and the new one has to notice it. [SIMULATED_ONLY]: an emulator, no GPU.

    python3 evidence/phase20_runs/setting_faults.py [--dir data_cache/sim]      # as large_faults.py, whose code it uses
"""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("large_faults", Path(__file__).with_name("large_faults.py"))
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)

L.WALK = (["walk", "64", "96", "8", "3"], ["walk", "64", "96", "40", "2"])
L.FILL = (["fill", "2048", "8"], ["fill", "256", "64"])
L.ANSWER = (["answer", "1024", "200", "1"], ["answer", "1024", "1000", "1"])
L.FAULTS = [
    ("a label's cost is capped at 8", (*L.FILL[:1], ["fill", "64", "67"]), L.CUDA, "cvf::slow_label(seed.b, first + i, cost, be);",
     "cvf::slow_label(seed.b, first + i, cost < 8 ? cost : 8, be);"),
    ("walk 16 repeats walk 0", L.WALK, L.CUDA, "cvf::walk_start(nonce.b, first + w);", "cvf::walk_start(nonce.b, (first + w) & 15);"),
    ("a session ends after 200 rounds", L.ANSWER, L.CUDA, "labels, n, m, t, start, q, hashed, nodes);",
     "labels, n, m, t, start, q < 200 ? q : 200, hashed, nodes);"),
]

if __name__ == "__main__":
    assert all(case in L.R.BYTES for case in (*L.WALK, *L.FILL, *L.ANSWER, L.FAULTS[0][1][1])), "a case that run_sim.py does not run"
    sys.exit(L.main())
