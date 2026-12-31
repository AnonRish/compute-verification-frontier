"""Black-box probe of closure.traffic.token_choice_ceiling_bits against an independent mpmath reference.

Reference: for a fixed cost table and an expected-average-cost budget m, the largest entropy any sender can reach is
max sum_i H(p_i) s.t. sum_i E_{p_i}[c_i] <= n*m, which the Gibbs sender p_ij ~ exp(-beta* c_ij) reaches exactly
(beta* = 0 if the uniform sender already fits the budget). We compute that sender's entropy in 60-digit arithmetic.
"""
import math, sys, random
from pathlib import Path
import mpmath as mp
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "pilot" / "src"))
from closure.traffic import token_choice_ceiling_bits as f

mp.mp.dps = 60


def gibbs(cs, beta):
    cs = [mp.mpf(c) for c in cs if c != math.inf]
    w = [mp.e ** (-beta * c) for c in cs]
    z = mp.fsum(w)
    p = [x / z for x in w]
    ec = mp.fsum(pi * c for pi, c in zip(p, cs))
    h = -mp.fsum(pi * mp.log(pi, 2) for pi in p if pi > 0)
    return h, ec


def true_max_bits(costs, m):
    n = len(costs)
    budget = mp.mpf(n) * mp.mpf(m)
    h0 = mp.fsum(gibbs(c, mp.mpf(0))[0] for c in costs)
    e0 = mp.fsum(gibbs(c, mp.mpf(0))[1] for c in costs)
    if e0 <= budget:
        return h0, mp.mpf(0)
    if budget == 0:
        # only zero-cost tokens may be used
        return mp.fsum(mp.log(sum(1 for x in c if x == 0), 2) for c in costs), mp.inf
    lo, hi = mp.mpf(0), mp.mpf(1)
    while mp.fsum(gibbs(c, hi)[1] for c in costs) > budget:
        hi *= 2
    for _ in range(400):
        mid = (lo + hi) / 2
        if mp.fsum(gibbs(c, mid)[1] for c in costs) > budget:
            lo = mid
        else:
            hi = mid
    beta = hi  # expected cost <= budget: a feasible sender
    return mp.fsum(gibbs(c, beta)[0] for c in costs), beta


def check(name, costs, m, ref_ok=True):
    try:
        out = f(costs, m)
    except Exception as e:  # refusal is fine
        print(f"{name:40s} REFUSED {type(e).__name__}: {e}")
        return None
    bits = out["bits"]
    if not ref_ok:
        print(f"{name:40s} out={out}")
        return out
    ref, beta = true_max_bits(costs, m)
    gap = mp.mpf(float(bits)) - ref
    flag = "OK" if (isinstance(bits, (int, float)) or hasattr(bits, "__float__")) and float(bits) >= float(ref) else "BELOW"
    if isinstance(bits, float) and math.isnan(bits):
        flag = "NAN"
    print(f"{name:40s} bits={float(bits)!r:>24} ref={mp.nstr(ref, 17):>24} gap={mp.nstr(gap, 5):>12} beta_f={out.get('beta')!r} beta_ref={mp.nstr(beta, 6)} {flag}")
    return out


if __name__ == "__main__":
    check("[[0,1]] m=0.25", [[0, 1]], 0.25)
    for s in [1e-300, 1e-200, 1e-100, 1e-30, 1e-12, 1e-6, 1, 1e6, 1e12, 1e30, 1e100, 1e200, 1e300]:
        check(f"[[0,s]] s={s:g} m=0.1s", [[0, s]], 0.1 * s)
    for s in [1e-300, 1e-12, 1, 1e12, 1e300]:
        check(f"[[0,s,s,s]]x5 s={s:g} m=0.5s", [[0, s, s, s]] * 5, 0.5 * s)
    check("m=inf", [[0, 1, 2]], math.inf)
    check("m=0 two zeros", [[0, 0, 5]], 0.0)
    check("m=1e-320 (subnormal)", [[0, 1]], 1e-320)
    check("one token", [[0]] * 1000, 0.0)
    check("one token m=1", [[0]] * 1000, 1.0)
    check("equal costs 3, m=3", [[3, 3, 3, 3]], 3.0)
    check("equal costs 3, m=2.9999", [[3, 3, 3, 3]], 2.9999, ref_ok=False)
    check("ragged", [[0, 1], [0, 1, 1, 1, 1, 1, 1, 1]], 0.4)
    check("ragged rev", [[0, 1, 1, 1, 1, 1, 1, 1], [0, 1]], 0.4)
    check("inf cost entry", [[0, math.inf, 1]], 0.2)
    check("empty costs", [], 0.0, ref_ok=False)
