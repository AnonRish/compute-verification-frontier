"""RB05 -- target 3, Compose.lean: for a randomized check (sound in the usual sense, with soundness error), the README sentence
"it stays hidden at most as often as some assumption of any one of those checks is broken" is false, and Lean's SoundIn is a
hypothesis that no randomized check meets unless its own coin is listed as an assumption (the header and README never say so).

[SIMULATED_ONLY] exact enumeration over a toy Freivalds check on GF(2). Found black-box from the header/README; the white-box read
confirms SoundIn is deterministic: (all assumptions hold) -> accepts -> no caught violation occurs, in every scenario.

SYSTEM  one check C = Freivalds matrix-product check, one round over GF(2): pick r uniform in {0,1}^2, accept iff A(B r) = C' r.
        C catches [v = "the claimed product C' differs from A*B"], rests on [a = "the prover does not know r in advance"].
        Freivalds is sound in the standard sense: a wrong product is accepted with probability <= 1/2 per round.
WORLD   (four equally weighted scenarios, one per r) the prover sends a product with one wrong entry and never learns r, so a is
        broken in no scenario. The check accepts in the scenarios where r misses the wrong column.
SENTENCE (README) "it stays hidden at most as often as some assumption of any one of those checks is broken, however the
        failures are correlated" -> claims P(hidden) <= P(a broken) = 0. Actual P(hidden) = 2/4.
With k independent rounds the gap is 2^-k: never 0. Listing "the coin falls well" as a second assumption restores the bound.
Secure behaviour asserted: P(hidden) <= P(some assumption of C broken).  Run: python RB05_...py  (exit 1 = FAIL)
"""
import itertools
import sys
from fractions import Fraction

Am = [[1, 0], [0, 1]]
Bm = [[1, 1], [0, 1]]
true = [[sum(Am[i][k] * Bm[k][j] for k in range(2)) % 2 for j in range(2)] for i in range(2)]
claimed = [row[:] for row in true]
claimed[0][1] ^= 1                                           # one wrong entry: violation v occurs in every scenario


def mv(M, r):
    return [sum(M[i][k] * r[k] for k in range(2)) % 2 for i in range(2)]


scenarios = []
for r in itertools.product((0, 1), repeat=2):
    accepts = mv(Am, mv(Bm, list(r))) == mv(claimed, list(r))
    scenarios.append({"weight": 1, "broken": set(), "occurs": {"v"}, "accepts": accepts, "r": r})

total = sum(s["weight"] for s in scenarios)
hidden = Fraction(sum(s["weight"] for s in scenarios if "v" in s["occurs"] and s["accepts"]), total)
broken_a = Fraction(sum(s["weight"] for s in scenarios if "a" in s["broken"]), total)
soundin = [not (("a" not in s["broken"]) and s["accepts"] and ("v" in s["occurs"])) for s in scenarios]
for s, ok in zip(scenarios, soundin):
    print(f"  r={s['r']} accepts={s['accepts']!s:5s} SoundIn={ok}")
print(f"  P(hidden)={hidden}  P(some assumption of C broken)={broken_a}")
print(f"  scenarios violating Lean's SoundIn although the check is a standard sound check: {soundin.count(False)} of {total}")
fixed = Fraction(sum(s["weight"] for s in scenarios if s["accepts"]), total)   # broken weight of an added "coin falls well"
print(f"  with 'coin falls well' listed as an assumption: bound = {broken_a + fixed} >= {hidden}")
if not hidden <= broken_a:
    print("FAIL: violation hidden more often than any assumption of the catching check is broken")
    sys.exit(1)
print("PASS")
