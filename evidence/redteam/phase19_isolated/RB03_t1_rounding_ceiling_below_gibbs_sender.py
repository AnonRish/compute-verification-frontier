"""RB03 -- target 1, closure.traffic.token_choice_ceiling_bits: the float result falls below an exactly reachable entropy.

[SIMULATED_ONLY] invented cost table, CPU only. Found black-box (comparison with a 50-digit reference); white-box reading shows
the per-position terms are added one by one in float64 and nothing rounds the result upward.

Costs (0, 1, 1, 1) at each of n positions, budget mean_cost = 0.5. The i.i.d. sender p = (1/2, 1/6, 1/6, 1/6) spends exactly
3 * (1/6) * 1 = 1/2 per position in expectation, which is the docstring's own budget step ("with the budget": sum of E[cost]),
and its entropy is exactly n * (1/2 + log2(6)/2) bits. That is also the true maximum, so the returned ceiling must be >= it.
The returned float is converted to mpmath exactly; the shortfall is tiny (about 1e-15 bits at n=5, 8e-11 bits at n=1000) and
grows roughly like n^2 * eps. Practical gain for an attacker: negligible. It is reported because the claim is a ceiling.

Secure behaviour asserted: returned bits >= exact entropy of that sender, for each n.
Run: python RB03_t1_rounding_ceiling_below_gibbs_sender.py   (exit 0 = PASS, exit 1 = FAIL)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "pilot" / "src"))
import mpmath as mp  # noqa: E402
from closure.traffic import token_choice_ceiling_bits  # noqa: E402

mp.mp.dps = 50
PER_POSITION = mp.mpf(1) / 2 + mp.log(6, 2) / 2      # entropy of (1/2, 1/6, 1/6, 1/6) in bits, exact to 50 digits
fails = []
for n in (5, 1000):
    out = token_choice_ceiling_bits([[0.0, 1.0, 1.0, 1.0]] * n, 0.5)
    got = mp.mpf(float(out["bits"]))                    # exact value of the returned double
    exact = PER_POSITION * n
    gap = got - exact
    ok = got >= exact
    print(f"  n={n:5d} ceiling={float(out['bits'])!r} sender={mp.nstr(exact, 22)} gap={mp.nstr(gap, 6)} bits -> {'ok' if ok else 'BROKEN'}")
    if not ok:
        fails.append(n)

if fails:
    print(f"FAIL: ceiling below the entropy of a within-budget sender for n in {fails}")
    sys.exit(1)
print("PASS")
