"""Recomputation rules for mixture-of-experts routing and speculative decoding (SITREP: frontier recomputation algorithms)."""
import numpy as np

from closure import frontier as F
from closure.repro import ToyLM
from closure.taphash import detection_probability


def test_moe_check_accepts_an_honest_fp16_router_and_needs_ties_only_where_routing_flips():
    m, rng = F.ToyMoE(seed=1), np.random.default_rng(0)
    results = []
    for _ in range(1500):
        toks = rng.integers(0, 64, 6)
        x = m.hidden(toks)
        flipped = m.routing(x) != m.routing(x, np.float16)
        r = F.moe_check(m, toks, m.logits(toks, score_dtype=np.float16), tol=1e-4, tie_tol=2e-3)
        results.append((r["ok"], r["via_tie"], flipped))
    assert all(ok for ok, _, _ in results)
    assert all(via == flipped for _, via, flipped in results)                 # a tie is used exactly when routing flipped


def test_moe_check_rejects_a_provider_that_skips_the_router():
    m, rng = F.ToyMoE(seed=1), np.random.default_rng(1)
    for _ in range(300):
        toks = rng.integers(0, 64, 6)
        x = m.hidden(toks)
        if (0, 1) in F.tied_routings(m, x, 2e-3) or m.routing(x) == (0, 1):
            continue                                                         # the cheap path happens to be right
        assert not F.moe_check(m, toks, m.logits_with(x, (0, 1)), tol=1e-4, tie_tol=2e-3)["ok"]


def test_tie_tolerance_is_the_knob_that_bounds_the_loophole():
    m, rng = F.ToyMoE(seed=2), np.random.default_rng(2)
    toks = rng.integers(0, 64, 6)
    x = m.hidden(toks)
    assert F.tied_routings(m, x, 0.0) == [m.routing(x)]                      # no tolerance: only the exact top-k
    assert len(F.tied_routings(m, x, 10.0)) > 1                              # a huge tolerance admits other routings


def test_speculative_decoding_output_is_the_targets_and_the_draft_is_ignored():
    target, draft, prompt = ToyLM(seed=0), ToyLM(seed=7), [3, 7, 11]
    for seed, temp in ((None, 1.0), (42, 0.8)):
        plain = F.generate(target, prompt, 12, seed, temp)
        spec = F.speculative_generate(target, draft, prompt, 12, k=4, seed=seed, temperature=temp)
        assert spec["tokens"] == plain and spec["proposed"] >= 12
        assert F.speculative_check(target, prompt, spec["tokens"], seed, temp)
    draft_only = F.generate(draft, prompt, 12)
    assert draft_only != F.generate(target, prompt, 12) and not F.speculative_check(target, prompt, draft_only)


def test_a_sampled_answer_is_reproducible_only_with_the_committed_seed():
    target, prompt = ToyLM(seed=0), [1, 2, 3]
    tokens = F.generate(target, prompt, 16, seed=5, temperature=1.0)
    assert F.speculative_check(target, prompt, tokens, seed=5, temperature=1.0)
    assert not F.speculative_check(target, prompt, tokens, seed=6, temperature=1.0)


EVERY, STRETCHES = 8, 24


def _tokens(seed):
    return np.random.default_rng(seed).integers(0, 64, EVERY * STRETCHES)


def _tol(m):
    """Twice the largest difference that float16 makes on other texts."""
    worst = 0.0
    for seed in range(100, 110):
        toks, rec = _tokens(seed), F.ssm_serve(m, _tokens(seed), EVERY)
        for i in range(STRETCHES):
            h, out = m.run(rec[i][0], toks[i * EVERY:(i + 1) * EVERY])
            worst = max(worst, np.abs(rec[i + 1][0] - h).max(), np.abs(rec[i + 1][1] - out).max())
    return 2 * float(worst)


def _all(m, toks, rec, tol, k=STRETCHES, nonce=b"n"):
    return F.ssm_check(m, toks, EVERY, F.ssm_commit(rec), rec, nonce, k, tol)


def _cheat(m, toks, bad, tamper):
    """Serves honestly, except that `tamper(state, tokens)` replaces the run of the stretches in `bad`; goes on from what it gives."""
    rec = [F.ssm_serve(m, toks, EVERY)[0]]
    for i in range(STRETCHES):
        seg = toks[i * EVERY:(i + 1) * EVERY]
        rec.append(tamper(rec[-1][0], seg) if i in bad else m.run(rec[-1][0], seg, np.float16))
    return rec


def test_ssm_check_accepts_honest_float16_rounding():
    m = F.ToySSM(seed=1)
    tol = _tol(m)
    for seed in range(20):
        toks = _tokens(seed)
        r = _all(m, toks, F.ssm_serve(m, toks, EVERY), tol)
        assert r["ok"] and r["picked"] == list(range(STRETCHES))
    assert not _all(m, toks, F.ssm_serve(m, toks, EVERY), 0.0)["ok"]                # the rounding is really there


def test_ssm_check_catches_skipped_updates_and_swapped_states_as_often_as_the_stretches_checked_predict():
    m, toks = F.ToySSM(seed=1), _tokens(7)
    tol, other = _tol(m), F.ssm_serve(m, _tokens(8), EVERY)[5][0]

    def skips(h, seg):                                                              # half the updates left out, the outputs repeated
        h, out = m.run(h, seg[::2], np.float16)
        return h, np.repeat(out, 2, axis=0)

    def swaps(h, seg):                                                              # another conversation's state, and on from there
        return other, m.run(h, seg, np.float16)[1]

    trials = 400
    for tamper, bad in ((skips, {3}), (skips, {3, 4, 11}), (swaps, {9}), (swaps, {2, 15})):
        rec = _cheat(m, toks, bad, tamper)
        assert set(_all(m, toks, rec, tol)["bad"]) == bad                           # exactly the stretches that are wrong
        for k in (2, 6):
            want = detection_probability(STRETCHES, len(bad), k)
            got = np.mean([not _all(m, toks, rec, tol, k, b"%d" % t)["ok"] for t in range(trials)])
            assert abs(got - want) < 4 * (want * (1 - want) / trials) ** 0.5, (tamper.__name__, bad, k)
    rec = F.ssm_serve(m, toks, EVERY)                                               # a state swapped in the record only: both its sides are wrong
    rec[6] = (other, rec[6][1])
    assert _all(m, toks, rec, tol)["bad"] == [5, 6]


def test_ssm_check_refuses_openings_that_do_not_fit_the_commitments():
    m, toks = F.ToySSM(seed=1), _tokens(7)
    tol, rec = _tol(m), F.ssm_serve(m, toks, EVERY)
    com = F.ssm_commit(rec)
    late = list(rec)
    late[4] = F.ssm_serve(m, _tokens(8), EVERY)[4]                                  # changed after the commitment
    assert F.ssm_check(m, toks, EVERY, com, late, b"n", STRETCHES, tol)["bad"] == [3, 4]
    assert not F.ssm_check(m, toks, EVERY, com[:-1], rec, b"n", 2, tol)["ok"]
    for h0, wrong in ((rec[0][0] + 1, [0]), (np.full_like(rec[0][0], np.nan), [0])):   # a start that is not the empty state
        assert _all(m, toks, [(h0, rec[0][1]), *rec[1:]], tol)["bad"] == wrong
    nan = [*rec[:-1], (np.full_like(rec[-1][0], np.nan), rec[-1][1])]
    assert _all(m, toks, nan, tol)["bad"] == [STRETCHES - 1]
    nan_out = [*rec[:-1], (rec[-1][0], np.full_like(rec[-1][1], np.nan))]
    assert _all(m, toks, nan_out, tol)["bad"] == [STRETCHES - 1]
    one_row = [*rec[:-1], (rec[-1][0], rec[-1][1][:1])]                             # would broadcast
    assert _all(m, toks, one_row, tol)["bad"] == [STRETCHES - 1]


def test_ssm_check_does_not_see_a_change_below_the_tolerance():
    """The limit the docstring names, measured: a state moved by a quarter of the tolerance passes, by four times it doesn't."""
    m, toks = F.ToySSM(seed=1), _tokens(7)
    tol, rec = _tol(m), F.ssm_serve(m, toks, EVERY, np.float32)
    for share, passes in ((0.25, True), (4.0, False)):
        moved = [*rec[:6], (rec[6][0] + np.float32(share * tol), rec[6][1]), *rec[7:]]
        assert _all(m, toks, moved, tol)["ok"] is passes
