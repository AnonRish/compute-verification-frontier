"""Fast tests of the FlashProve 0.20.0 audit models (no clone, no GPU; c2 runs only where cvf-bf16 is built)."""
from __future__ import annotations

import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import a1_label_binding as A1  # noqa: E402
import a2_copy_counter as A2  # noqa: E402
import a3_signed_advice as A3  # noqa: E402
import b1_difr_grade as B1  # noqa: E402
import b2_judge as B2  # noqa: E402
import c1_exact_distance as C1  # noqa: E402


def test_label_list_parser_and_model():
    d = "ab" * 32
    rows, bad = A1.parse_labelled(f"# head\n{d} program L1\n{d} link L1\nnot a row\n")
    assert rows == [(d, "program", "L1"), (d, "link", "L1")] and bad == ["not a row"]
    doc, ck = A1.run(Path("no-such-clone"))
    names = {r["check"]: r["ok"] for r in ck.rows}
    assert names["FlashProve clone present for part 1"] is False  # a missing clone fails, it is not skipped
    assert all(ok for n, ok in names.items() if n.startswith("model"))


def test_pad_hides_16_and_leaks_at_17():
    doc, ck = A2.run(7)
    assert ck.ok, [r for r in ck.rows if not r["ok"]]
    assert doc["rank_of_16_answers_map"] == 16 and doc["rank_of_17_answers_map"] == 16


def test_nv_counter_never_exceeds_budget():
    rng = random.Random(3)
    steps = ["spend", ("restore", 0), ("restore", 2), "crash"]
    for _ in range(2000):
        xs = [rng.choice(steps) for _ in range(rng.randrange(1, 30))]
        assert A2.run_trace(A2.step_nv, 5, xs)[2] <= 5
    assert A2.run_trace(A2.step_disk, 5, ["spend"] * 5 + [("restore", 0), "spend"])[2] == 6


def test_signed_unsigned_agree_under_range_and_differ_over():
    q = 2 ** 125 + 27
    small = [5, 7, 2 ** 70]
    t = A3.eval_at(A3.unsigned, A3.B16, small)
    assert A3.check_q(A3.signed, q, t, small) and A3.check_q(A3.unsigned, q, t, small)
    big = [A3.P - 1]
    assert A3.check_q(A3.unsigned, q, A3.P - 1, big) and not A3.check_q(A3.signed, q, A3.P - 1, big)
    assert not A3.range_ok(big) and A3.range_ok(small)
    doc, ck = A3.run(11, 200)
    assert ck.ok


def test_difr_one_swap_threshold_is_48():
    assert B1.shortest_consistent_swap(B1.CLIP) == 48
    g = [0] * 47
    g[0] = B1.CLIP
    assert not B1.consistent(g)
    assert B1.consistent(g + [0])
    padded = [B1.CLIP - 1] * 16 + [0] * 48
    assert not B1.consistent(padded)
    extra = B1.filler_needed(16, B1.CLIP - 1, 64)
    assert B1.consistent(padded + [0] * extra) and not B1.consistent(padded + [0] * extra, content=64)


def test_judge_model():
    doc, ck = B2.run()
    assert ck.ok, [r for r in ck.rows if not r["ok"]]


def test_exact_distance_controls_on_small_matrix():
    m = C1.build({"slots": 64, "dealings": [(5, 8), (5, 8), (5, 8)], "range": 16, "width": 11, "sides": 1})
    rows = m["rows"]
    dup = [list(r) for r in rows]
    dup[5] = [2 * v for v in dup[3]]
    assert (3, 5) in C1.weight12(dup)[1]
    tri = [list(r) for r in rows[:20]]
    tri[9] = [u - 2 * v for u, v in zip(tri[4], tri[7])]
    assert (4, 7, 9) in C1.weight3(tri)[0]


def test_crafted_curve_helpers():
    """The executable runs in run_all.py (after lake build); here only the table helpers."""
    import c2_crafted_curve as C2
    assert C2.special(0x7F80) and C2.special(0x7FC0) and not C2.special(0x3F80)
    assert C2.to_bf16_rne(1.0) == 0x3F80 and C2.to_bf16_rne(-2.0) == 0xC000
    canon = list(range(C2.B.CODES))
    relu = C2.crafted(canon, "relu")
    assert relu[0x3F80] == 0x3F80 and relu[0xBF80] == 0 and relu[0x7F80] == 0x7F80
