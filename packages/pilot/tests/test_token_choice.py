"""closure.traffic.token_choice_ceiling_bits: the most that can be hidden in the choice of tokens, for an average cost."""
import ast
import itertools
import math
from decimal import Decimal, localcontext
from pathlib import Path

import numpy as np
import pytest

from closure import traffic as T

ROOT = Path(__file__).resolve().parents[1]


def curves(rng, positions, tokens):
    return [np.concatenate([[0.0], np.sort(rng.exponential(1.0, tokens - 1))]) for _ in range(positions)]


def entropy(p):
    p = p[p > 0]
    return float(-(p * np.log2(p)).sum())


def test_two_tokens_match_the_closed_form():
    d, tau = 2.0, 0.3                                                      # pay d in a share tau / d of the positions
    p = tau / d
    want = -p * math.log2(p) - (1 - p) * math.log2(1 - p)
    got = T.token_choice_ceiling_bits([[0.0, d]] * 5, tau)
    assert got["bits_per_token"] == pytest.approx(want, abs=1e-9) and got["bits"] == pytest.approx(5 * want, abs=1e-8)


def test_the_ends_of_the_budget():
    cost = [[0.0, 1.0, 2.0, 5.0], [0.0, 0.0, 3.0, 4.0]]
    assert T.token_choice_ceiling_bits(cost, 0.0)["bits"] == pytest.approx(1.0, abs=1e-6)         # two free tokens at one position
    assert T.token_choice_ceiling_bits(cost, 100.0)["bits"] == pytest.approx(4.0)                 # every token affordable: 2 x log2(4)


def test_no_way_of_choosing_beats_the_ceiling_and_one_reaches_it():
    rng = np.random.default_rng(3)
    for _ in range(60):
        cost, tau = curves(rng, int(rng.integers(1, 6)), int(rng.integers(2, 9))), float(rng.uniform(0.02, 1.0))
        got = T.token_choice_ceiling_bits(cost, tau)
        for _ in range(40):                                                # random choices, scaled back until they fit the budget
            p = [rng.dirichlet(np.full(c.size, rng.uniform(0.1, 3.0))) for c in cost]
            spent = float(np.mean([(q * c).sum() for q, c in zip(p, cost)]))
            keep = min(1.0, tau / spent) if spent else 1.0
            p = [keep * q + (1 - keep) * (np.arange(q.size) == 0) for q in p]
            assert sum(entropy(q) for q in p) <= got["bits"] + 1e-9
        best = [np.exp(-got["beta"] * c) / np.exp(-got["beta"] * c).sum() for c in cost]
        assert np.mean([(q * c).sum() for q, c in zip(best, cost)]) <= tau + 1e-9
        assert sum(entropy(q) for q in best) == pytest.approx(got["bits"], abs=1e-6)


def test_the_best_sets_of_equally_likely_tokens_stay_below():
    rng = np.random.default_rng(4)
    for _ in range(40):
        cost, tau = curves(rng, 3, 5), float(rng.uniform(0.05, 0.8))
        sets = [sum(math.log2(k) for k in ks) for ks in itertools.product(range(1, 6), repeat=3)
                if sum(c[:k].mean() for c, k in zip(cost, ks)) <= 3 * tau]
        assert max(sets) <= T.token_choice_ceiling_bits(cost, tau)["bits"] + 1e-9


def test_the_old_script_is_not_a_ceiling():
    """external/ai-2040-verification/stego_capacity.py called its number a bound. It adds up the costs of all the tokens it allows at a
    position, not their average, so it stops at about half of its budget."""
    text = (ROOT / "external/ai-2040-verification/stego_capacity.py").read_text(encoding="utf-8")
    fn = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == "water_fill_capacity")
    space = {"np": np}
    exec(compile(ast.Module([fn], []), "stego_capacity.py", "exec"), space)  # noqa: S102 - its module needs files that aren't here
    rng = np.random.default_rng(7)
    cost = []
    for _ in range(200):
        s = np.sort(rng.normal(0, 2.5, 27) + rng.gumbel(size=27))[::-1][:12]
        cost.append(s[0] - s)
    bits, _, sizes = space["water_fill_capacity"](cost, 0.1)
    spent = float(np.mean([c[:k].mean() for c, k in zip(cost, sizes)]))
    assert spent < 0.6 * 0.1                                               # what its choice really costs
    assert T.token_choice_ceiling_bits(cost, 0.1)["bits"] > 1.7 * bits


@pytest.mark.parametrize("cost, tau", [([], 0.1), ([[]], 0.1), ([[0.0, -1.0]], 0.1), ([[0.0, float("nan")]], 0.1), ([[0.0, 1.0]], -0.1),
                                        ([[0.0, 1.0]], float("inf")), ([[0.0, 1.0]], float("nan"))])
def test_bad_input_is_refused(cost, tau):
    with pytest.raises(ValueError):
        T.token_choice_ceiling_bits(cost, tau)


@pytest.mark.parametrize("n", [5, 1000])
def test_rounding_never_puts_the_ceiling_below_a_sender_that_reaches_it(n):
    """Red team, Phase 19 (RB03): the choice (1/2, 1/6, 1/6, 1/6) costs 0.5 and has 1/2 + log2(6)/2 bits a token."""
    with localcontext() as d:
        d.prec = 50
        reached = n * (Decimal(1) / 2 + Decimal(6).ln() / Decimal(2).ln() / 2)
        got = Decimal(T.token_choice_ceiling_bits([[0.0, 1.0, 1.0, 1.0]] * n, 0.5)["bits"])
    assert reached <= got < reached + Decimal("1e-9") * n
