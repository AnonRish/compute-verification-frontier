"""RB02 -- target 1, closure.traffic.token_choice_ceiling_bits: a NaN budget is accepted and returns a ceiling of 0 bits.

[SIMULATED_ONLY] invented cost table, CPU only. Found black-box; cause confirmed white-box (the final max(0.0, NaN) is 0.0).

This is an input-validation fail-open, not a sender that beats the bound: no sender's cost "stays within" NaN, so a NaN budget is
outside what the docstring describes. The function's own error text states the precondition "mean_cost >= 0", which NaN does not
meet, yet it is not refused; the caller gets the most permissive certificate there is (0 bits). A NaN can reach this argument from
upstream arithmetic (for example a 0/0 average), and every later "hidden_bits > ceiling" test then compares against 0.

Secure behaviour asserted: a NaN budget is refused (exception), or the answer is no lower than the trivial ceiling n * log2(k).
Run: python RB02_t1_nan_budget_accepted_zero_ceiling.py   (exit 0 = PASS, exit 1 = FAIL)
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "pilot" / "src"))
import numpy as np  # noqa: E402
from closure.traffic import token_choice_ceiling_bits  # noqa: E402

COSTS = [[0.0, 1.0, 2.0]] * 3
TRIVIAL = 3 * math.log2(3)
fails = []
for label, budget in [("float('nan')", float("nan")), ("numpy.nan", np.nan), ("inf-inf", float("inf") - float("inf"))]:
    try:
        out = token_choice_ceiling_bits(COSTS, budget)
    except Exception as exc:
        print(f"  budget={label:14s} refused ({type(exc).__name__}) -> secure")
        continue
    bits = float(out["bits"])
    ok = bits >= TRIVIAL
    print(f"  budget={label:14s} accepted, ceiling={bits!r} bits (trivial ceiling {TRIVIAL:.6f}) -> {'ok' if ok else 'BROKEN'}")
    if not ok:
        fails.append(label)

if fails:
    print(f"FAIL: NaN budget accepted and certified below the trivial ceiling for {fails}")
    sys.exit(1)
print("PASS")
