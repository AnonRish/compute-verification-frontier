"""Target-1 edge probes (black-box). usage: python probe_t1_edges.py {budget|costs|misc|round}"""
import math, sys, time
from pathlib import Path
import numpy as np
import mpmath as mp
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "pilot" / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from probe_t1_reference import check, true_max_bits, f

mp.mp.dps = 60
big = sys.float_info.max
section = sys.argv[1]
if section == "budget":
    for m in [1e300, 1e307, 1e308, big, math.inf]:
        for n in [1, 2, 3]:
            try:
                out = f([[0, 1, 2]] * n, m)
            except Exception as e:
                out = f"REFUSED {e}"
            print(f"n={n} m={m!r:>24} -> {out}   (true max = {n*math.log2(3):.6f} bits)", flush=True)
if section == "costs":
    for costs, m in [([[0, 1.7e308, 1.7e308]], 1e308), ([[0, 1.7e308, 1.7e308]], big), ([[0, 1e308]] * 2, 1e308),
                     ([[0, 8e307, 8e307, 8e307]], 6e307)]:
        t = time.time()
        try:
            out = f(costs, m)
        except Exception as e:
            out = f"REFUSED {e}"
        print(f"costs={costs} m={m!r} -> {out}  ({time.time()-t:.2f}s)", flush=True)
if section == "misc":
    for m in [float('nan'), -0.0, np.float32(0.25), 0]:
        try:
            out = f([[0, 1]], m)
        except Exception as e:
            out = f"REFUSED {type(e).__name__} {e}"
        print(f"m={m!r} -> {out}", flush=True)
    for costs, m in [([[3, 4]], 3.25), ([[1000, 1001]], 1000.25), ([[1e6, 1e6 + 1]], 1e6 + 0.25)]:
        check(f"nozero {costs}", costs, m)
if section == "round":
    per = mp.mpf(1) / 2 + mp.log(6, 2) / 2  # exact max per position for costs [0,1,1,1], m = 0.5
    for n in [5, 100, 1000, 20000, 200000]:
        t = time.time()
        out = f([[0, 1, 1, 1]] * n, 0.5)
        ref = per * n
        gap = mp.mpf(float(out["bits"])) - ref
        print(f"n={n:7d} bits={float(out['bits'])!r:>22} exact={mp.nstr(ref, 20):>24} gap={mp.nstr(gap, 5)} ({time.time()-t:.2f}s)", flush=True)
