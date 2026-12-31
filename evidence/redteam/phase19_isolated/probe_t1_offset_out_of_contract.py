"""Target 1, OUT OF CONTRACT (the docstring says the top choice costs 0): rows offset by a large constant. Not counted as a break."""
import sys
from pathlib import Path
import mpmath as mp
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "pilot" / "src"))
from closure.traffic import token_choice_ceiling_bits as f

mp.mp.dps = 50
# p = (3/4, 1/4) on costs (off, off+1) spends exactly off + 1/4 on average: a feasible sender for mean_cost = off + 0.25
exact = -(mp.mpf(3) / 4) * mp.log(mp.mpf(3) / 4, 2) - (mp.mpf(1) / 4) * mp.log(mp.mpf(1) / 4, 2)
for off in [0, 1e3, 1e9, 1e12, 1e15]:
    for n in [1, 50]:
        out = f([[off, off + 1]] * n, off + 0.25)
        b = float(out["bits"])
        print(f"offset={off:g} n={n}: f={b!r} exact={mp.nstr(exact * n, 18)} gap_bits={mp.nstr(mp.mpf(b) - exact * n, 6)}")
