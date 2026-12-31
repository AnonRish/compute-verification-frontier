"""RB04 -- target 3, packages/zk-research/lean/ZkResearch/Compose.lean: the "exactly when" / "so the bound is exact" sentences are
false for a system whose worlds are constrained (one check's violation is another check's broken assumption).

[SIMULATED_ONLY] a finite invented system, checked by enumeration. The system and sentence were found black-box (header + README);
the definitions of SoundIn / Undetected / Hits / singles used below are copied from the Lean source (white-box).

SYSTEM
  v = "the weights used are not the committed weights"        w = "the GPU runs firmware other than the attested one"
  a = "the GPU firmware that computes the weight hash is the attested firmware"   b = "the TPM endorsement key is secret"
  C1 = weight-hash check:   catches [v], rests on [a]
  C2 = firmware attestation: catches [w], rests on [b]
  Physical constraint: a is broken exactly when w occurs (it is the same fact, once as C1's assumption, once as C2's violation).
  Every check is sound while its own assumptions hold (Lean's SoundIn), as the header takes as given.

SENTENCES (header of Compose.lean and README "Putting checks together")
  S1 "a set of broken assumptions can hide a violation from every check exactly when it breaks an assumption of each check that
      catches the violation. Both directions: the 'if' gives a world in which it happens, so the bound is exact."
  S2 "one broken assumption is enough exactly when every check that catches the violation rests on it."

WORLD that falsifies them: broken = {a}. {a} breaks an assumption of every check that catches v (only C1 does), and `singles`
returns [a]. But a broken forces w, and C2 (b intact, sound) then rejects, so no possible world with broken = {a} hides v from
every check. The world the Lean proof builds (occurs = {v} only, every check accepts) breaks the constraint. Hiding v takes {a, b}.

Direction of the error: conservative (the table over-states what one failure does); no attacker gain. The false part is "exact".
Secure behaviour asserted: S1 and S2 hold in this system.  Run: python RB04_t3_constrained_world_exactness.py (exit 1 = FAIL)
"""
import itertools
import sys

V, A = ("v", "w"), ("a", "b")
C1 = (("v",), ("a",))           # (catches, rests)
C2 = (("w",), ("b",))
CS = (C1, C2)


def subsets(xs):
    return [frozenset(s) for r in range(len(xs) + 1) for s in itertools.combinations(xs, r)]


def sound_in(broken, occurs, accepts, c):                     # Lean: SoundIn
    catches, rests = c
    holds = all(x not in broken for x in rests)
    return (not holds) or (c not in accepts) or all(u not in occurs for u in catches)


def possible(broken, occurs, accepts):                       # the system: constraint + every check sound
    return (("a" in broken) == ("w" in occurs)) and all(sound_in(broken, occurs, accepts, c) for c in CS)


def undetected(occurs, accepts, v):                          # Lean: Undetected
    return v in occurs and all(c in accepts for c in CS)


def hits(broken, v):                                          # Lean: Hits
    return all(any(x in broken for x in c[1]) for c in CS if v in c[0])


def can_hide(broken, v):
    return any(possible(broken, o, acc) and undetected(o, acc, v)
               for o in subsets(V) for acc in subsets(CS))


def singles(as_, v):                                          # Lean: singles = filter (hides cs [a] v)
    return [x for x in as_ if hits(frozenset([x]), v)]


fails = []
for S in subsets(A):
    lhs, rhs = can_hide(S, "v"), hits(S, "v")
    print(f"  broken={sorted(S)!s:12s} can hide v in a possible world: {lhs!s:5s}  Hits: {rhs!s:5s}  {'ok' if lhs == rhs else 'S1 FALSE'}")
    if lhs != rhs:
        fails.append(f"S1 at broken={sorted(S)}")
for x in A:
    lhs = can_hide(frozenset([x]), "v")
    rhs = all(x in c[1] for c in CS if "v" in c[0])
    if lhs != rhs:
        fails.append(f"S2 at assumption {x}")
        print(f"  one broken assumption {x}: enough={lhs}, every catching check rests on it={rhs} -> S2 FALSE")
print(f"  singles(cs, [a, b], v) = {singles(A, 'v')}  (what the program reports as single points of failure)")
print(f"  smallest sets that really hide v: {[sorted(S) for S in subsets(A) if can_hide(S, 'v')]}")
if fails:
    print(f"FAIL: plain-English sentences false in this system: {fails}")
    sys.exit(1)
print("PASS")
