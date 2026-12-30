"""The bulk check's reference, verifier and bound (cvf_arena_blue/bulk.py; BULK.md). Pure Python, no compiler.

    python -m pytest -q benchmarks/verification_arena/tests/test_bulk_cpu.py
"""
from __future__ import annotations

import hashlib
import math
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cvf_arena_blue import bulk as B  # noqa: E402

SEED, NONCE = bytes(range(32)), bytes(range(32, 64))
SMALL = B.Spec(arena_bytes=24 * 256, steps=6, walks=40, granule_bytes=256, cost=2)


def honest(seed: bytes, spec: B.Spec):
    cache = {}
    return lambda g: cache.setdefault(g, B.granule_words(seed, g, spec))


def test_a_slow_label_is_sha256_applied_cost_times():
    d = hashlib.sha256(b"cvf slow v1" + SEED + (7).to_bytes(8, "big")).digest()
    assert B.slow_label(SEED, 7, 1) == d
    assert B.slow_label(SEED, 7, 3) == hashlib.sha256(hashlib.sha256(d).digest()).digest()
    assert B.slow_label(SEED, 7, 3) != B.slow_label(SEED, 8, 3) != B.slow_label(bytes(32), 8, 3)


def test_the_next_state_depends_on_every_word_of_the_granule():
    words = list(B.granule_words(SEED, 0, B.Spec(4096, 1, 1, 4096, 1)))
    s = B.walk_start(NONCE, 0)
    base = B.step(s, words)
    for i in range(len(words)):
        changed = list(words)
        changed[i] ^= 1 << (i % 64)
        assert B.step(s, changed) != base, i
    assert B.step(s ^ 1, words) != base


def test_spec_reads_the_asked_share_and_refuses_bad_sizes():
    s = B.spec_for(1 << 30, 0.25, walks=2048)
    assert s.granules == (1 << 30) // 4096 and abs(s.reads - s.granules / 4) <= s.walks
    for bad in (dict(arena_bytes=1000, steps=1), dict(arena_bytes=4096, steps=0), dict(arena_bytes=512, steps=1, granule_bytes=100)):
        with pytest.raises(ValueError):
            B.Spec(**bad)


def answer(spec: B.Spec, nonce: bytes, read) -> list:
    return [B.run_walk(nonce, j, spec, read) for j in range(spec.walks)]


def test_the_verifier_accepts_an_honest_answer_and_refuses_the_rest():
    v = B.Verifier(SMALL, deadline_s=60.0, sample=16, seed=SEED)
    read = honest(SEED, SMALL)
    nonce = v.challenge()
    good = answer(SMALL, nonce, read)
    assert v.check(good)["accept"]
    assert not v.check(good)["accept"]                                    # a challenge is answered once
    nonce2 = v.challenge()
    r = v.check(good)                                                     # an old answer to a new nonce
    assert not r["accept"] and "sampled walks are wrong" in r["problems"][0]
    v.challenge(nonce2)
    assert "states for" in v.check(good[:-1])["problems"][0]
    t = [0.0]
    late = B.Verifier(SMALL, deadline_s=1.0, sample=4, seed=SEED, clock=lambda: t[0])
    n = late.challenge()
    t[0] = 2.0
    assert "deadline" in late.check(answer(SMALL, n, read))["problems"][0]


def test_a_cheater_that_guesses_missing_granules_gets_the_walks_that_touch_them_wrong():
    spec = B.Spec(arena_bytes=64 * 256, steps=5, walks=400, granule_bytes=256, cost=1)
    read = honest(SEED, spec)
    rng = random.Random(3)
    gone = set(rng.sample(range(spec.granules), 8))                       # an eighth of the arena dropped
    zeros = tuple([0] * spec.words)
    truth = answer(spec, NONCE, read)
    cheat = answer(spec, NONCE, lambda g: zeros if g in gone else read(g))
    touched = [bool(gone & set(B.walk_granules(NONCE, j, spec, read))) for j in range(spec.walks)]
    assert [t != c for t, c in zip(truth, cheat)] == touched              # wrong exactly where a dropped granule is read
    want = 1 - (1 - 8 / 64) ** spec.steps                                 # uniform, independent addresses
    assert abs(sum(touched) / spec.walks - want) < 0.07


def test_a_cheater_that_rebuilds_what_it_dropped_is_right_and_pays_for_it():
    spec = B.Spec(arena_bytes=32 * 256, steps=4, walks=50, granule_bytes=256, cost=3)
    read, rebuilt = honest(SEED, spec), []
    kept = set(range(0, spec.granules, 2))

    def cheat(g):
        if g in kept:
            return read(g)
        rebuilt.append(g)
        return B.granule_words(SEED, g, spec)
    assert answer(spec, NONCE, cheat) == answer(spec, NONCE, read)
    assert len(set(rebuilt)) >= 8                                         # each costs 8 labels x 3 compressions


# ------------------------------------------------------------------------------------------------ the bound
BIG = B.Spec(arena_bytes=12 * 10 ** 9 // 4096 * 4096, steps=310, walks=2560)


def test_the_bound_grows_with_every_rate_and_the_deadline_and_shrinks_with_more_devices():
    base = dict(link_bps=15e9, host_bps=17e9, regen_bps=2e9)
    m = lambda d=0.014, **kw: B.missing_at_most(BIG, d, **{**base, **kw})["missing_at_most"]  # noqa: E731
    x = m()
    assert 0.0 < x < 1.0
    assert m(d=0.028) > x and m(link_bps=30e9) > x and m(host_bps=34e9) > x and m(regen_bps=20e9) > x
    assert m(devices=8) < x
    assert m(link_bps=0, host_bps=0, regen_bps=0) < 0.02                 # the floor: wrong walks the sample allows
    assert m(link_bps=1e15) == 1.0


def test_needed_grows_with_the_missing_share_and_the_bound_is_its_last_crossing():
    b = B.missing_at_most(BIG, 0.014, 15e9, 17e9, 2e9)
    xs = [b["needed"](r / 200) for r in range(1, 201)]
    assert all(y2 >= y1 for y1, y2 in zip(xs, xs[1:]))
    assert b["needed"](b["missing_at_most"]) > b["supplied_granules"] >= b["needed"](b["missing_at_most"] - 1e-6)
    c = B.missing_at_most(BIG, 0.014, 15e9, 17e9, 2e9, cache_bytes=2 * 10 ** 9)
    assert c["missing_at_most"] > b["missing_at_most"]


def drop_most_missing(walks, gone, k):
    return sorted(walks, key=lambda w: sum(g in gone for g in w))[: len(walks) - k]


def drop_most_unique(walks, gone, k):
    """Greedy: drop the walks whose missing granules no other kept walk reads."""
    kept = list(walks)
    for _ in range(k):
        count = {}
        for w in kept:
            for g in set(w) & gone:
                count[g] = count.get(g, 0) + 1
        kept.remove(max(kept, key=lambda w: sum(count[g] == 1 for g in set(w) & gone)))
    return kept


@pytest.mark.parametrize("drop", [drop_most_missing, drop_most_unique])
def test_needed_is_below_what_a_simulated_cheater_must_fetch(drop):
    """Model check: uniform, independent addresses; a cheater missing a share rho of the arena gets the most walks wrong
    that the sample allows, chosen two ways. The distinct missing granules its other walks read are never below
    needed(rho)."""
    spec = B.Spec(arena_bytes=4000 * 256, steps=12, walks=300, granule_bytes=256)
    b = B.missing_at_most(spec, 1e-4, 1e8, 1e8, 0.0, sample=64, error=1e-6)
    rng = random.Random(11)
    for rho in (0.05, 0.2, 0.5, 0.9):
        gone = set(rng.sample(range(spec.granules), int(rho * spec.granules)))
        for _ in range(2):
            walks = [[rng.randrange(spec.granules) for _ in range(spec.steps)] for _ in range(spec.walks)]
            kept = drop(walks, gone, b["dropped_walks_at_most"])
            distinct = len({g for w in kept for g in w if g in gone})
            assert distinct >= b["needed"](len(gone) / spec.granules), (rho, distinct)


def test_the_tolerated_share_of_wrong_walks():
    assert B.wrong_walks_at_most(64, 0.01) == pytest.approx(1 - 0.01 ** (1 / 64))
    assert (1 - B.wrong_walks_at_most(64, 0.01)) ** 64 == pytest.approx(0.01)
    assert B.deadline([0.010, 0.012, 0.011]) == pytest.approx(0.0126)
    assert B.deadline([0.010], allowance_s=0.001) == pytest.approx(0.0115)


def test_the_bound_refuses_negative_inputs():
    with pytest.raises(ValueError):
        B.missing_at_most(BIG, -1.0, 1, 1, 1)
    with pytest.raises(ValueError):
        B.missing_at_most(BIG, 1.0, 1, 1, 1, devices=0)
    with pytest.raises(ValueError):
        B.missing_at_most(BIG, 1.0, 1, 1, 1, cache_bytes=-1)
    assert math.isclose(B.missing_at_most(BIG, 0.014, 15e9, 8 * 17e9, 2e9, devices=8)["missing_at_most"],
                        B.missing_at_most(BIG, 0.014, 15e9, 17e9, 2e9)["missing_at_most"])
