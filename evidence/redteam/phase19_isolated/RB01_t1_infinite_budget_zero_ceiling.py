"""RB01 -- target 1, closure.traffic.token_choice_ceiling_bits: an infinite budget returns a ceiling of 0 bits.

[SIMULATED_ONLY] invented cost table, CPU only. Found black-box (docstring + calls); cause confirmed white-box afterwards.

Sender: at each of 3 positions it picks uniformly among 3 tokens with costs (0, 1, 2). Its average cost is 1.0, which
"stays within" any budget mean_cost = inf, and it hides 3 * log2(3) = 4.755 bits (entropy of what it sends; a receiver
decodes 27 equiprobable messages). The function accepts mean_cost = inf (its own check is only "mean_cost >= 0").

Secure behaviour asserted: for every spelling of an infinite budget, either a refusal (exception) or a ceiling >= 4.755 bits.
Run: python RB01_t1_infinite_budget_zero_ceiling.py   (exit 0 = PASS, exit 1 = FAIL)
"""
import math
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "pilot" / "src"))
import numpy as np  # noqa: E402
from closure.traffic import token_choice_ceiling_bits  # noqa: E402

COSTS = [[0.0, 1.0, 2.0]] * 3
SENDER_BITS = 3 * math.log2(3)                                  # uniform sender: 27 equiprobable codewords
SENDER_MEAN_COST = Fraction(0 + 1 + 2, 3)                       # = 1, finite, so within an infinite budget
fails = []
for label, budget in [("float('inf')", float("inf")), ("numpy.inf", np.inf), ("float('1e999')", float("1e999"))]:
    assert SENDER_MEAN_COST <= budget
    try:
        out = token_choice_ceiling_bits(COSTS, budget)
    except Exception as exc:                                    # refusing is fail-closed, so it is acceptable
        print(f"  budget={label:16s} refused ({type(exc).__name__}) -> secure")
        continue
    bits = float(out["bits"])
    ok = bits >= SENDER_BITS                                    # NaN also fails this comparison
    print(f"  budget={label:16s} ceiling={bits!r} bits, sender hides {SENDER_BITS:.6f} bits -> {'ok' if ok else 'BROKEN'}")
    if not ok:
        fails.append(label)

if fails:
    print(f"FAIL: ceiling below what a within-budget sender hides for budget(s) {fails}")
    sys.exit(1)
print("PASS")
