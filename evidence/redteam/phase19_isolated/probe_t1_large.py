"""Target-1 probes (black-box): input representations, infinite budgets, large vocabularies vs an mpmath Gibbs sender."""
import math, sys, time
from pathlib import Path
import numpy as np
import mpmath as mp
from scipy.special import logsumexp
from scipy.optimize import brentq
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "pilot" / "src"))
from closure.traffic import token_choice_ceiling_bits as f

mp.mp.dps = 40


def show(name, costs, m):
    try:
        out = f(costs, m)
    except Exception as e:
        out = f"REFUSED {type(e).__name__}: {e}"
    print(f"{name:34s} -> {out}", flush=True)


print("--- representations of the same table [[0,1,2]]x3, m=inf-free 5.0 (true max 4.7549 bits) ---")
show("list of lists", [[0, 1, 2]] * 3, 5.0)
show("tuple of tuples", ((0, 1, 2),) * 3, 5.0)
show("numpy 2D", np.array([[0, 1, 2]] * 3, dtype=float), 5.0)
show("list of numpy rows", [np.array([0., 1., 2.])] * 3, 5.0)
show("generator of rows", (r for r in [[0, 1, 2]] * 3), 5.0)
show("numpy float32 2D", np.array([[0, 1, 2]] * 3, dtype=np.float32), 5.0)
show("int budget 10**400", [[0, 1, 2]] * 3, 10 ** 400)
show("numpy inf budget", [[0, 1, 2]] * 3, np.inf)
show("budget 'inf' via float('1e999')", [[0, 1, 2]] * 3, float("1e999"))

print("--- large vocabulary, one and several positions ---")
rng = np.random.default_rng(1)
for k, n, m in [(150000, 1, 2.0), (150000, 1, 0.01), (32000, 20, 0.5), (50, 2000, 0.3)]:
    C = rng.exponential(3.0, size=(n, k))
    C[:, 0] = 0.0
    t = time.time()
    out = f(C.tolist(), m)
    tf = time.time() - t
    def excess(beta):
        return sum(float(np.exp(logsumexp(-beta * c, b=c) - logsumexp(-beta * c))) for c in C) - n * m
    lo, hi = 0.0, 1.0
    if excess(0.0) <= 0:
        beta = 0.0
    else:
        while excess(hi) > 0:
            hi *= 2
        beta = brentq(excess, lo, hi, xtol=1e-15, rtol=1e-15)
        beta = np.nextafter(beta, np.inf)  # step to the feasible side
    # exact entropy and cost of the Gibbs sender at this beta
    H = mp.mpf(0)
    E = mp.mpf(0)
    for c in C:
        cm = [mp.mpf(float(x)) for x in c]
        b = mp.mpf(float(beta))
        w = [mp.e ** (-b * x) for x in cm]
        z = mp.fsum(w)
        p = [x / z for x in w]
        E += mp.fsum(pi * x for pi, x in zip(p, cm))
        H += -mp.fsum(pi * mp.log(pi, 2) for pi in p if pi > 0)
    feas = E <= mp.mpf(n) * mp.mpf(m)
    gap = mp.mpf(float(out["bits"])) - H
    print(f"k={k} n={n} m={m}: f={float(out['bits'])!r} sender_H={mp.nstr(H, 20)} feasible={feas} gap={mp.nstr(gap, 5)} ({tf:.1f}s)", flush=True)
