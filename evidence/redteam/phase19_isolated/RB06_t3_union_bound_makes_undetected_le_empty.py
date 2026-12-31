"""RB06 -- target 3, Compose.lean: `undetected_le` proves a union bound, not the sentence it is cited for, and the union bound is
empty exactly in the correlated case the sentence advertises.

White-box (needs the definition of brokenWeight). [SIMULATED_ONLY] invented scenario weights.

SENTENCES  header: "for any chances, however correlated, a violation goes undetected at most as often as some assumption of any one
           check that catches it is broken."  README, tagged [LEAN_PROVED]: "it stays hidden at most as often as some assumption of
           any one of those checks is broken, however the failures are correlated."  Both say P(undetected) <= P(exists a broken).
LEAN       weight ps Undetected <= brokenWeight ps c.rests, and brokenWeight = foldr (weight of "a broken" + _) over c.rests, i.e.
           the SUM over the listed assumptions (an assumption listed twice counts twice). That sum can reach or pass the total weight,
           and then the theorem says nothing.
SYSTEM     one check C catching v, resting on five assumptions a1..a5 (say five firmware blobs signed by one vendor key).
WORLD      ten equally weighted scenarios; in two of them the vendor key leaks and all five assumptions break together (perfectly
           correlated); v occurs and C accepts only in those two. P(exists a broken) = 2/10, the sentence's bound. Lean's bound:
           5 * 2/10 = 10/10, which is no bound at all.
The sentence is true here (it is provable), but it is not what was proved: the [LEAN_PROVED] tag covers only the empty sum.
Secure behaviour asserted: the proved right-hand side is as strong as the sentence's (sum <= P(exists)).  (exit 1 = FAIL)
"""
import sys
from fractions import Fraction

rests = ["a1", "a2", "a3", "a4", "a5"]
scen = [{"w": 1, "broken": set(rests) if i < 2 else set(), "undetected": i < 2} for i in range(10)]
total = sum(s["w"] for s in scen)
und = Fraction(sum(s["w"] for s in scen if s["undetected"]), total)
p_exists = Fraction(sum(s["w"] for s in scen if s["broken"] & set(rests)), total)
lean_rhs = Fraction(sum(sum(s["w"] for s in scen if a in s["broken"]) for a in rests), total)   # brokenWeight / total
print(f"  P(undetected)={und}  sentence bound P(exists a broken)={p_exists}  Lean bound brokenWeight/total={lean_rhs}")
dup = Fraction(sum(sum(s["w"] for s in scen if a in s["broken"]) for a in ["a1", "a1"]), total)
print(f"  rests listed as [a1, a1]: Lean bound {dup} for the same check (sentence bound {p_exists})")
if lean_rhs > p_exists:
    print(f"FAIL: the theorem gives {lean_rhs} (empty when >= 1), the sentence tagged LEAN_PROVED claims {p_exists}")
    sys.exit(1)
print("PASS")
