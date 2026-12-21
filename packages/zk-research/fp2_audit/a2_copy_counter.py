"""Priority A (2): a copy's count of answers, the mask pad it protects, and a rollback ([SIMULATED_ONLY]).

FlashProve 0.20.0: a kept row's last r = max(16, T div 256) coefficients are its pad, and an answer at an outside
point z (3 x the square of a challenge) is the sum over the pad of coefficient i x z^i (spec/MACHINE.md lines 56,
61); answers at up to as many points as the pad is long are the pad under a Vandermonde map, plus a function of the
entries (spec/SECURITY.md line 184). "A commitment's encoding randomness is safe only while its count is true ...
an image of both disks does [fit its mark]"; "The prover shows 16 answers a row" (spec/LIMITS.md line 57). The log
of spent shares, private/revealed, is a plain file opened "a+" (run/seeds.py line 54), with no mark at all.

Part 1, the pad, exactly over F_p (p = FlashProve's prime): with r = 16, the answers at 16 distinct outside points
are uniform whatever the entries (the 16 x 16 map has full rank), and at a 17th point a nonzero combination of the
answers equals the same combination of the entries' terms alone: two entry vectors are told apart.
Part 2, the count (mirrors ZkResearch.FP2.Counter): spend the budget, restore the disk's image, spend again. Without
a counter outside the image the 17th answer is shown; with a monotone counter (a TPM NV counter, c_nv_counter_spec.md)
it is refused on every trace tried.

    python -I a2_copy_counter.py [--out JSON] [--seed S]
"""
from __future__ import annotations

import argparse
import itertools
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

P = C.P


def rank_mod(rows: list[list[int]], p: int = P) -> int:
    m = [list(r) for r in rows]
    rank, cols = 0, len(m[0]) if m else 0
    for c in range(cols):
        piv = next((i for i in range(rank, len(m)) if m[i][c] % p), None)
        if piv is None:
            continue
        m[rank], m[piv] = m[piv], m[rank]
        inv = pow(m[rank][c], p - 2, p)
        m[rank] = [x * inv % p for x in m[rank]]
        for i in range(len(m)):
            if i != rank and m[i][c] % p:
                f = m[i][c]
                m[i] = [(x - f * y) % p for x, y in zip(m[i], m[rank])]
        rank += 1
    return rank


def left_kernel_vector(rows: list[list[int]], p: int = P) -> list[int]:
    """A nonzero lam with sum_j lam_j rows[j] = 0 (rows: t vectors of length r, t > r)."""
    t, r = len(rows), len(rows[0])
    # solve lam^T M = 0: columns of M^T are the rows; reduce the augmented [M | I]
    aug = [list(rows[j]) + [int(i == j) for i in range(t)] for j in range(t)]
    rank = 0
    for c in range(r):
        piv = next((i for i in range(rank, t) if aug[i][c] % p), None)
        if piv is None:
            continue
        aug[rank], aug[piv] = aug[piv], aug[rank]
        inv = pow(aug[rank][c], p - 2, p)
        aug[rank] = [x * inv % p for x in aug[rank]]
        for i in range(t):
            if i != rank and aug[i][c] % p:
                f = aug[i][c]
                aug[i] = [(x - f * y) % p for x, y in zip(aug[i], aug[rank])]
        rank += 1
    for i in range(rank, t):  # rows whose first r entries are now zero carry a combination in their tail
        if all(x % p == 0 for x in aug[i][:r]):
            return [x % p for x in aug[i][r:]]
    raise ValueError("no left kernel vector")


def solve_mod(m: list[list[int]], b: list[int], p: int = P) -> list[int]:
    """The x with m x = b, for a square m of full rank."""
    n = len(m)
    a = [list(m[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        piv = next(i for i in range(c, n) if a[i][c] % p)
        a[c], a[piv] = a[piv], a[c]
        inv = pow(a[c][c], p - 2, p)
        a[c] = [x * inv % p for x in a[c]]
        for i in range(n):
            if i != c and a[i][c] % p:
                f = a[i][c]
                a[i] = [(x - f * y) % p for x, y in zip(a[i], a[c])]
    return [a[i][n] for i in range(n)]


def answer(entries: list[int], pad: list[int], k: int, z: int) -> int:
    """The row's answer at z: the pad's terms z^(k+i), plus the entries' terms z^j (j < k)."""
    e = sum(c * pow(z, j, P) for j, c in enumerate(entries))
    return (e + sum(c * pow(z, k + i, P) for i, c in enumerate(pad))) % P


# ----------------------------------------------------------------------- part 2: mirror of the Lean model
def step_disk(B: int, s: tuple, x) -> tuple:
    disk, nv, rev = s
    if x == "spend":
        return (disk + 1, nv, rev + 1) if disk < B else s
    if x[0] == "restore":
        return (x[1], nv, rev)
    return s  # crash


def step_nv(B: int, s: tuple, x) -> tuple:
    disk, nv, rev = s
    if x == "spend":
        return (disk + 1, nv + 1, rev + 1) if disk == nv and nv < B else s
    if x[0] == "restore":
        return (x[1], nv, rev)
    return (disk, nv + 1, rev) if nv < B else s  # crash: the counter moved, the disk's write was lost


def run_trace(f, B: int, xs) -> tuple:
    s = (0, 0, 0)
    for x in xs:
        s = f(B, s, x)
    return s


def run(seed: int) -> tuple[dict, C.Checks]:
    ck, rng = C.Checks(), random.Random(seed)
    r, k, n_entries = 16, 24, 24  # minimum pad (spec/MACHINE.md line 61); k entries' coefficients below the pad
    points = []
    while len(points) < r + 1:  # outside points: 3 x the square of a challenge, distinct and nonzero
        z = 3 * pow(rng.randrange(2, P), 2, P) % P
        if z and z not in points:
            points.append(z)
    rows = [[pow(z, k + i, P) for i in range(r)] for z in points]
    rank16, rank17 = rank_mod(rows[:r]), rank_mod(rows)
    lam = left_kernel_vector(rows)
    e1 = [rng.randrange(P) for _ in range(n_entries)]
    e2 = list(e1)
    e2[3] = (e2[3] + 1) % P  # one entry differs
    pad = [rng.randrange(P) for _ in range(r)]
    a1 = [answer(e1, pad, k, z) for z in points]
    pad2 = [rng.randrange(P) for _ in range(r)]  # another pad: the combination does not depend on it
    a2 = [answer(e2, pad2, k, z) for z in points]
    # hiding, constructively: at 16 points some pad makes e2 give exactly e1's answers
    ent_at = lambda e, z: sum(c * pow(z, j, P) for j, c in enumerate(e)) % P
    pad_e2 = solve_mod(rows[:r], [(a1[j] - ent_at(e2, points[j])) % P for j in range(r)])
    same16 = [answer(e2, pad_e2, k, z) for z in points[:r]] == a1[:r]
    ck.add("16 answers: a pad exists under which the other entry vector gives exactly the same answers", True, same16)
    comb = lambda ans: sum(l * a for l, a in zip(lam, ans)) % P
    ent = lambda e: sum(l * sum(c * pow(z, j, P) for j, c in enumerate(e)) for l, z in zip(lam, points)) % P
    doc = {"schema": "fp2-audit-copy-counter/1", "pad_length": r, "points": len(points),
           "rank_of_16_answers_map": rank16, "rank_of_17_answers_map": rank17,
           "lambda_nonzero": any(lam),
           "combination_of_17_answers_equals_entries_term": [comb(a1) == ent(e1), comb(a2) == ent(e2)],
           "entries_told_apart_by_17_answers": comb(a1) != comb(a2)}
    ck.add("16 answers: the pad's map has full rank 16 (answers uniform whatever the entries)", 16, rank16)
    ck.add("17 answers: the map's rank stays 16, so a nonzero combination kills the pad", 16, rank17)
    ck.add("the combination of 17 answers is a function of the entries alone (both entry vectors)", [True, True],
           doc["combination_of_17_answers_equals_entries_term"])
    ck.add("17 answers tell two entry vectors apart that differ in one entry", True, doc["entries_told_apart_by_17_answers"])

    B = 16
    rollback = ["spend"] * B + [("restore", 0)] + ["spend"]
    d_disk, d_nv = run_trace(step_disk, B, rollback), run_trace(step_nv, B, rollback)
    ck.add("disk count only: spend 16, restore the image, spend: 17 answers shown", B + 1, d_disk[2])
    ck.add("monotone counter: the same trace shows 16", B, d_nv[2])
    worst = 0
    alphabet = ["spend", ("restore", 0), ("restore", 3), "crash"]
    for xs in itertools.product(alphabet, repeat=9):  # every trace of length 9 over 4 steps (262,144)
        worst = max(worst, run_trace(step_nv, 4, xs)[2])
    ck.add("monotone counter, budget 4: worst over all 4^9 traces of spends, restores and lost writes", 4, worst)
    doc["rollback"] = {"budget": B, "disk_only_revealed": d_disk[2], "nv_counter_revealed": d_nv[2],
                       "exhaustive_nv_traces": {"budget": 4, "length": 9, "steps": 4, "worst_revealed": worst},
                       "lean": ["ZkResearch.FP2.Counter.nv_budget", "ZkResearch.FP2.Counter.disk_rollback_exceeds",
                                "ZkResearch.FP2.Counter.nv_refuses_mismatch"],
                       "note": "Whether a row meets a 17th distinct outside point after a restore depends on the "
                               "prover drawing fresh challenges for the new tries; FlashProve states only that the "
                               "randomness is safe while the count is true. Not run on FlashProve's prover."}
    return doc, ck


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--seed", type=int, default=20261221)
    a = ap.parse_args(argv)
    t0 = time.time()
    doc, ck = run(a.seed)
    doc["seed"], doc["meta"] = a.seed, C.meta(Path(__file__), measured=False)
    return C.finish(doc, ck, a.out, t0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
