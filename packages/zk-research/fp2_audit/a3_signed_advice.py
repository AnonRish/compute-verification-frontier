"""Priority A (3): bf16's test of advice under a signed and an unsigned reading ([SIMULATED_ONLY]).

FlashProve 0.20.0: "In bf16 klv reads the advice's 29 numbers with a sign and ../verifier without" (lean/GAPS.md
line 41, "Known differences of format"). The test: e1, e2, e3 and c are read as polynomials of eight digits of 16
bits, S is the sum of e1 e2 e3 c (29 numbers, degree 28), and the verifier checks that S(2^16) is the sum of
e1 e2 e3 (x + o) modulo q, draws Y modulo p, and later that S(Y) is that sum; "S's numbers are read in [0, p); true
ones are under p / 2" (spec/MACHINE.md line 328). q is a prime drawn per proof, a candidate 2^125 + 1 + 2 (string
mod 7 x 2^121) (spec/MACHINE.md line 293).

This mirrors ZkResearch.FP2.Advice: for q drawn in that range,
  * coefficients all under p/2: both readings give one verdict modulo q, for true and for false claims;
  * one coefficient in [p/2, p): a claim that passes the unsigned test fails the signed one (and the reverse);
  * modulo p the readings never differ, so the S(Y) check cannot tell them apart;
  * the range test 2 c < p (proposed for ../verifier) refuses every list on which they differ.
It models the test's arithmetic only; neither of FlashProve's verifiers is run.

    python -I a3_signed_advice.py [--out JSON] [--seed S] [--trials N]
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

P, B16, N = C.P, 2 ** 16, 29


def signed(c: int) -> int:
    return c if 2 * c < P else c - P


def unsigned(c: int) -> int:
    return c


def eval_at(read, b: int, cs: list[int]) -> int:
    acc = 0
    for c in reversed(cs):
        acc = read(c) + b * acc
    return acc


def check_q(read, q: int, target: int, cs: list[int]) -> bool:
    return eval_at(read, B16, cs) % q == target % q


def range_ok(cs: list[int]) -> bool:
    return all(2 * c < P for c in cs)


def draw_q(rng: random.Random) -> int:
    while True:
        c = 2 ** 125 + 1 + 2 * rng.randrange(7 * 2 ** 121)
        if C.is_probable_prime(c):
            return c


def run(seed: int, trials: int) -> tuple[dict, C.Checks]:
    ck, rng = C.Checks(), random.Random(seed)
    qs = [draw_q(rng) for _ in range(4)]
    agree_small = agree_small_false = differ_big = differ_big_rev = modp_equal = range_refuses = 0
    for t in range(trials):
        q = qs[t % len(qs)]
        small = [rng.randrange(2 ** 80) for _ in range(N)]  # honest-sized numbers, far under p/2
        truth = eval_at(unsigned, B16, small)
        agree_small += check_q(signed, q, truth, small) and check_q(unsigned, q, truth, small)
        wrong = truth + rng.randrange(1, q)
        agree_small_false += check_q(signed, q, wrong, small) == check_q(unsigned, q, wrong, small)
        big = list(small)
        i = rng.randrange(N)
        big[i] = rng.randrange((P + 1) // 2, P)  # one coefficient at or over p/2
        u_target, s_target = eval_at(unsigned, B16, big), eval_at(signed, B16, big)
        differ_big += check_q(unsigned, q, u_target, big) and not check_q(signed, q, u_target, big)
        differ_big_rev += check_q(signed, q, s_target, big) and not check_q(unsigned, q, s_target, big)
        y = rng.randrange(P)
        modp_equal += eval_at(signed, y, big) % P == eval_at(unsigned, y, big) % P
        range_refuses += not range_ok(big)
    doc = {"schema": "fp2-audit-signed-advice/1", "trials": trials, "q_drawn": [hex(q) for q in qs],
           "q_bits": [q.bit_length() for q in qs],
           "small_lists_same_verdict_true_claim": agree_small, "small_lists_same_verdict_false_claim": agree_small_false,
           "big_lists_unsigned_passes_signed_fails": differ_big, "big_lists_signed_passes_unsigned_fails": differ_big_rev,
           "big_lists_equal_mod_p_at_random_Y": modp_equal, "big_lists_refused_by_range_test": range_refuses,
           "lean": ["ZkResearch.FP2.Advice.checkQ_agree", "ZkResearch.FP2.Advice.evalAt_emod",
                    "ZkResearch.FP2.Advice.verdicts_differ"],
           "proposed_fix": "../verifier refuses any of S's 29 numbers with 2 c >= p before the test modulo q (the "
                           "spec's 'true ones are under p / 2'), so both verifiers read the same integers.",
           "not_shown": "That a whole proof exists which one verifier accepts and the other refuses: that needs the "
                        "rest of the batch, and FlashProve's verifiers were not run (any finding there goes to "
                        "FlashProve's private reporting, SECURITY.md line 30)."}
    ck.add("all coefficients < p/2, true claim: signed and unsigned verdicts agree (every trial)", trials, agree_small)
    ck.add("all coefficients < p/2, false claim: verdicts agree (every trial)", trials, agree_small_false)
    ck.add("one coefficient >= p/2: unsigned passes, signed fails (every trial)", trials, differ_big)
    ck.add("one coefficient >= p/2: signed passes, unsigned fails (every trial)", trials, differ_big_rev)
    ck.add("S(Y) mod p is the same under both readings (every trial)", trials, modp_equal)
    ck.add("the range test 2c < p refuses every list on which the verdicts differ", trials, range_refuses)
    ck.add("every drawn q is in FlashProve's range [2^125, 2^126)", [126] * len(qs), doc["q_bits"])
    return doc, ck


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--seed", type=int, default=20261221)
    ap.add_argument("--trials", type=int, default=2000)
    a = ap.parse_args(argv)
    t0 = time.time()
    doc, ck = run(a.seed, a.trials)
    doc["seed"], doc["meta"] = a.seed, C.meta(Path(__file__), measured=False)
    return C.finish(doc, ck, a.out, t0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
