"""docs/ASSUMPTION_MAP.md: every cell of its data file opens, and the page is the one the data gives."""
import copy

import pytest

from closure import assumption_map as M


def test_every_cell_cites_a_line_that_says_so():
    d = M.load()
    assert M.problems(d) == []
    assert sum(1 for _ in M.cites(d)) > 100


def test_the_page_is_current():
    assert M.PAGE.read_text(encoding="utf-8") == M.to_markdown(M.load()), "run: python -m closure.assumption_map"


@pytest.mark.parametrize("break_it, said", [
    (lambda d: d["assumptions"]["meter"].update(at="packages/pilot/src/closure/trial.py:1"), "does not say"),
    (lambda d: d["hidden"]["label"].update(at="no/such/file.py:3"), "does not say"),
    (lambda d: d["checks"][0]["rests"]["meter"].update(says=""), "does not say"),
    (lambda d: d["checks"][0]["catches"].update(beside=d["checks"][0]["code"]), "backed by no test"),
    (lambda d: d["checks"].pop(), "defined or used, not both"),
    (lambda d: d["checks"][0]["rests"].update(unheard=d["checks"][0]["code"]), "defined or used, not both"),
])
def test_a_wrong_cell_is_refused(break_it, said):
    d = copy.deepcopy(M.load())
    break_it(d)
    assert any(said in p for p in M.problems(d))
    with pytest.raises(ValueError):
        M.to_markdown(d)


def test_the_single_points_are_what_every_check_shares():
    d = M.load()
    for v, alone in M.single_points(d).items():
        rests = [set(c["rests"]) for c in d["checks"] if v in c["catches"]]
        assert rests and set(alone) == set.intersection(*rests), v
