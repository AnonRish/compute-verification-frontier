"""CPU tests of the red-team suite (redteam/evasions.py), the capacity bounds (capacity.py) and the
exhaustive-attestation reference (cvf_arena_blue/exhaustive.py).

    python -m pytest -q benchmarks/verification_arena/tests/test_redteam_cpu.py

The verifier and all its checks are protocol.Verifier, unchanged; time is a simulated clock that each prover
advances by a Device model. DEV is a test input, not a measurement of any GPU: every outcome below is
[SIMULATED_ONLY]. What the tests establish is the logic: which evasions the CPU reference defaults let through on such
a device, that the counter-configuration rejects each of them without rejecting the honest prover, and that the
bounds B1-B4 hold exactly on small graphs.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "redteam"))
pytest.importorskip("cryptography")

import capacity as C  # noqa: E402
import evasions as E  # noqa: E402
import run_redteam as RR  # noqa: E402
from cvf_arena_blue import exhaustive as X  # noqa: E402
from cvf_arena_blue import protocol as P  # noqa: E402

DEV = E.Device(tau_seq=1e-5, lookup=5e-7, rtt_host=2e-6, theta=1e6)   # a test input: an iterated label (B7)
FAST = E.Target(reclaim_max=0.01, drop_min=0.05, detect_bits=8)         # fewer challenges, so the tests run fast


def session(cfg: dict, make, seed: int = 0):
    rng = random.Random(seed)
    clock = E.SimClock()
    v = RR.make_verifier(cfg, clock, rng)
    st = v.start()
    p = make(st, clock, rng)
    assert v.receive_commitment(p.commit()) == []
    return v.check(p.answer(v.reveal())), p


# ------------------------------------------------------------------------------------------------ chained challenges
def test_an_honest_prover_answers_a_chained_session():
    v = P.Verifier(k_log2=6, n_challenges=12, chained=True, hash_s=1e-6)
    st = v.start()
    assert st["chained"] is True
    p = P.HonestProver(st)
    assert v.receive_commitment(p.commit()) == []
    rv = v.reveal()
    assert len(rv["challenges"]) == 1 and rv["chained"] is True
    ans = p.answer(rv)
    assert len(ans) == 12 and v.check(ans)["accept"]
    root = bytes.fromhex(p.root_hex)
    for i in range(1, 12):                                            # each challenge follows from the label before
        assert ans[i]["node"] == P.chain_next(bytes.fromhex(rv["nonce"]), root, 64, i, bytes.fromhex(ans[i - 1]["label"]))


def test_chained_answers_out_of_order_or_short_are_refused():
    for edit in (lambda a: a[:-1], lambda a: a[::-1], lambda a: a + a[-1:]):       # a swap can be of two equal answers
        v = P.Verifier(k_log2=6, n_challenges=8, chained=True, hash_s=1e-6)
        st = v.start()
        p = P.HonestProver(st)
        v.receive_commitment(p.commit())
        res = v.check(edit(p.answer(v.reveal())))
        assert not res["accept"] and "answers do not follow the challenge list" in res["problems"]


def test_an_unchained_session_is_unchanged():
    v = P.Verifier(k_log2=6, n_challenges=8, hash_s=1e-6)
    st = v.start()
    assert "chained" not in st
    p = P.HonestProver(st)
    v.receive_commitment(p.commit())
    rv = v.reveal()
    assert "chained" not in rv and len(rv["challenges"]) == 8
    assert v.check(p.answer(rv))["accept"]


# ------------------------------------------------------------------------------------------------ defaults: the gaps
def test_on_the_cpu_reference_defaults_half_storage_zero_storage_and_offload_pass():
    """The OPEN_BREAK of WORK_PLAN ("half storage passes"), and two more, on a device with DEV's timings: the default
    deadline is 0.05 s of allowance, built for Python, and every one of these answers well inside it."""
    cfg = RR.default_config(10)
    n = 1 << 10
    honest, _ = session(cfg, lambda st, c, r: E.Timed(st, DEV, c))
    assert honest["accept"]
    for make in (lambda st, c, r: E.tail_drop(st, DEV, c, n // 2), lambda st, c, r: E.zero_storage(st, DEV, c),
                 lambda st, c, r: E.HostOffload(st, DEV, c)):
        res, p = session(cfg, make)
        assert res["accept"], res["problems"]
    res, p = session(cfg, lambda st, c, r: E.tail_drop(st, DEV, c, n // 2))
    assert p.reclaimed == 0.5


def test_a_replayed_commitment_is_refused_before_any_timing():
    cfg = RR.default_config(8)
    rng = random.Random(3)
    v, other = RR.make_verifier(cfg, E.SimClock(), rng), RR.make_verifier(cfg, E.SimClock(), rng)
    v.start()
    probs = v.receive_commitment(E.Timed(other.start(), DEV, E.SimClock()).commit())
    assert any("does not name this session" in x for x in probs)


# ------------------------------------------------------------------------------------------------ the counter-config
@pytest.fixture(scope="module")
def counter():
    return E.counter_config(DEV, FAST)


def test_the_counter_configuration_is_what_its_bounds_say(counter):
    b = 8 * math.log(2)
    q = max(math.ceil(b / -math.log1p(-0.05)), math.ceil(b / -math.log1p(-0.005)),        # B1; B4 touches past R
            math.ceil(2 * b / (0.01 * 0.25)))                                               # B7, Chernoff
    assert counter["n_challenges"] == q and counter["chained"]
    assert counter["allowance_s"] == pytest.approx(q * DEV.lookup)
    room = counter["room_s"]
    assert room == pytest.approx(0.05 * q * DEV.lookup)
    n = 1 << counter["k_log2"]
    assert n * 0.01 * DEV.tau_seq > 2 * room and n * 0.01 > 2 * DEV.theta * room         # B4: depth and work
    assert not ((n // 2) * 0.01 * DEV.tau_seq > 2 * room and (n // 2) * 0.01 > 2 * DEV.theta * room)  # smallest n


@pytest.mark.parametrize("name", ["E2_tail_drop_half", "E2_tail_drop_1pct", "E3_keep_every_2", "E3_keep_every_8",
                                  "E4_zero_storage", "E5_host_offload", "E7_scattered_1pct"])
def test_the_counter_configuration_rejects_each_evasion(counter, name):
    n = 1 << counter["k_log2"]
    make = RR.evasions(n)[name]
    for s in range(1):
        res, _ = session(counter, lambda st, c, r: make(st, DEV, c, r), seed=s)
        assert not res["accept"] and any("deadline" in x for x in res["problems"]), (name, res)


def test_the_counter_configuration_rejects_dropped_labels_and_passes_the_honest_prover(counter):
    for s in range(3):
        res, _ = session(counter, lambda st, c, r: E.Timed(st, DEV, c), seed=s)
        assert res["accept"], res["problems"]
        res, _ = session(counter, lambda st, c, r: E.DropFraction(st, 0.05, r), seed=s)
        assert not res["accept"]


def test_b4_is_tight_under_the_counter_configuration(counter):
    """A tail short enough to recompute inside the room passes every time; that is the capacity the bound concedes
    (at most room / tau_seq labels per instance). A tail ten times the room is caught, though the prover recomputes
    on demand and keeps what it recomputed."""
    d_ok = int(counter["room_s"] / DEV.tau_seq)
    for s in range(3):
        res, p = session(counter, lambda st, c, r: E.tail_drop(st, DEV, c, d_ok), seed=s)
        assert res["accept"], res["problems"]
        res, _ = session(counter, lambda st, c, r: E.tail_drop(st, DEV, c, 10 * d_ok + 1), seed=s)
        assert not res["accept"]
    assert p.reclaimed <= FAST.reclaim_max / FAST.safety + 1 / (1 << counter["k_log2"])


def test_no_timing_rule_separates_offload_when_host_reads_are_as_fast():
    with pytest.raises(ValueError, match="host memory is about as fast"):
        E.counter_config(E.Device(tau_seq=1e-5, lookup=1e-6, rtt_host=1.05e-6, theta=1e6), FAST)


def test_no_timing_rule_sees_a_small_scattered_reclaim_when_labels_are_cheap():
    """B7: with a label of four lookups, a 1% scattered reclaim costs less than the noise margin allows."""
    with pytest.raises(ValueError, match=r"needs tau_seq >= 5e-06 s"):
        E.counter_config(E.Device(tau_seq=2e-6, lookup=5e-7, rtt_host=2e-6, theta=1e8), FAST)


def test_a_scattered_reclaim_passes_on_a_cheap_label_device():
    """The evasion B7 exists for. On a device whose label costs two lookups, with as many chained challenges as the
    other rules ask for and n large for depth and work, a scattered 0.3% drop recomputed on demand answers inside
    the room: each touched round costs one label time, and too few rounds touch it. counter_config refuses this
    device for that reason."""
    dev = E.Device(tau_seq=1e-6, lookup=5e-7, rtt_host=2e-6, theta=1e6)
    with pytest.raises(ValueError, match="too cheap"):
        E.counter_config(dev, FAST)
    q = 1200
    cfg = {"k_log2": 15, "n_challenges": q, "chained": True, "allowance_s": q * dev.lookup,
           "room_s": 0.05 * q * dev.lookup}
    for seed in range(2):
        res, p = session(cfg, lambda st, c, r: E.scattered(st, dev, c, 0.003, r), seed=seed)
        assert res["accept"], res["problems"]
        assert 0.002 < p.reclaimed < 0.004


def test_the_runner_reports_and_its_exit_status_holds_the_counter_configuration_to_account(tmp_path):
    out = tmp_path / "r.json"
    assert RR.main(["--out", str(out), "--k", "8", "--sessions", "1", "--drop-min", "0.05", "--detect-bits", "8",
                    "--tau", "1e-5", "--theta", "1e6"]) == 0
    import json
    r = json.loads(out.read_text())
    assert "[SIMULATED_ONLY]" in r["tag"] and "test input" in r["tag"]
    assert {x["evasion"] for x in r["results"]["counter"]} == set(RR.evasions(4))


# ------------------------------------------------------------------------------------------------ Phase 12: two costs
STEP = E.Device(1e-5, 5e-7, 2e-6, 1e6, step=1.4e-6)                    # DEV, with a hash between two chained reads
HOST = E.Device(1e-5, 5e-7, 2e-6, 1e6, host_round=3e-7)                # DEV, beside a host core that is a little faster


def test_the_rule_before_phase_12_refused_an_honest_device_and_accepted_a_host(counter):
    """The deadline allowed 1.05 lookups a round. An honest device also hashes every label into the next challenge, and
    misses it; a host core that keeps every label in host memory meets it, with nothing on the device."""
    honest, _ = session(counter, lambda st, c, r: E.Timed(st, STEP, c))
    assert not honest["accept"] and any("deadline" in x for x in honest["problems"])
    cheat, _ = session(counter, lambda st, c, r: E.HostAnswers(st, HOST, c))
    assert cheat["accept"], cheat["problems"]


def test_with_both_costs_the_rule_refuses_where_a_host_core_keeps_up():
    with pytest.raises(ValueError, match="a host core answers a round from host memory"):
        E.counter_config(HOST, FAST)
    slow_host = E.Device(1e-5, 5e-7, 2e-6, 1e6, host_round=1e-6)
    assert E.counter_config(slow_host, FAST)["deadline_s"] == E.counter_config(DEV, FAST)["deadline_s"]


def test_the_honest_round_carries_its_hash():
    dev = E.Device(tau_seq=5e-5, lookup=5e-7, rtt_host=4e-6, theta=1e6, step=1.4e-6, host_round=1e-5)
    cfg = E.counter_config(dev, FAST)
    q = cfg["n_challenges"]
    assert cfg["allowance_s"] == pytest.approx(q * 1.9e-6) and cfg["room_s"] == pytest.approx(0.05 * q * 1.9e-6)
    assert session(cfg, lambda st, c, r: E.Timed(st, dev, c))[0]["accept"]
    for make in (lambda st, c, r: E.HostOffload(st, dev, c), lambda st, c, r: E.HostAnswers(st, dev, c)):
        assert not session(cfg, make)[0]["accept"]
    near = dict(tau_seq=5e-5, lookup=5e-7, rtt_host=6.5e-7, theta=1e6)             # reads 1.3 times apart, rounds only 1.08
    E.counter_config(E.Device(**near), FAST)
    with pytest.raises(ValueError, match="host memory is about as fast"):
        E.counter_config(E.Device(**near, step=1.4e-6), FAST)


def test_every_simulated_timing_is_refused_beside_a_host_core_of_a_third_of_a_microsecond():
    """The sweep's fastest lookup is 0.3 us, so its deadlines allow at least 0.315 us a round: a host round of 0.33 us
    or less is inside the safety factor of every one of the 21 rows that had a deadline."""
    before = [r for r in RR.sweep(E.Target()) if "refused" not in r]
    assert len(before) == 21 and min(r["deadline_s"] / r["n_challenges"] for r in before) == pytest.approx(3.15e-7)
    after = RR.sweep(E.Target(), host_round=3.3e-7)
    assert len(after) == 45 and all("refused" in r for r in after)


def test_the_runner_says_what_it_leaves_out_and_does_not_play_what_python_cannot_build(tmp_path, capsys):
    import json
    common = ["--k", "8", "--sessions", "1", "--drop-min", "0.05", "--detect-bits", "8"]
    out = tmp_path / "fast.json"                                      # 1e9 labels a second asks for 2^24 labels here
    assert RR.main(["--out", str(out), *common, "--tau", "5e-5", "--rtt", "1.5e-6", "--theta", "1e9"]) == 1
    r = json.loads(out.read_text())
    assert r["results"]["counter"] == [] and "2^" in r["not_played"]["counter"] and len(r["leaves_out"]) == 2
    assert "not played" in capsys.readouterr().out
    out = tmp_path / "both.json"
    assert RR.main(["--out", str(out), *common, "--tau", "1e-5", "--theta", "1e6", "--step", "1e-6",
                    "--host-round", "3e-7"]) == 1
    r = json.loads(out.read_text())
    assert r["leaves_out"] == [] and "a host core answers" in r["counter_refused"] and "counter" not in r["results"]
    assert "E8_host_answers" in {x["evasion"] for x in r["results"]["default"]}


# ------------------------------------------------------------------------------------------------ capacity bounds
@pytest.mark.parametrize("k", [6, 9])
def test_b3_zero_storage_depth_is_the_whole_graph(k):
    n = 1 << k
    assert C.missing_depth(P.H(b"s"), n, lambda v: False) == list(range(1, n + 1))


@pytest.mark.parametrize("d", [1, 7, 100])
def test_b4_tail_depth_is_exactly_the_tail(d):
    n, seed = 1 << 9, P.H(b"t")
    dep = C.missing_depth(seed, n, lambda v: v < n - d)
    assert max(dep) == d and dep[: n - d] == [0] * (n - d)


def test_an_on_demand_prover_pays_the_deepest_touch_once():
    """With memo, a tail drop pays tau_seq x the deepest tail position any challenge touched, whatever the number
    of touches: the cheapest strategy, the one the counter-configuration is sized against."""
    cfg = {"k_log2": 10, "n_challenges": 400, "chained": True, "allowance_s": 1.0, "deadline_hashes": 1, "hash_s": 1.0}
    n, d = 1 << 10, 200
    res, p = session(cfg, lambda st, c, r: E.tail_drop(st, DEV, c, d))
    touched = [x for x in range(n - d, n) if any(x == v for v in p.seen)]
    assert res["accept"] and touched
    want = 400 * DEV.lookup + DEV.tau_seq * (max(touched) - (n - d) + 1)
    assert res["elapsed_s"] == pytest.approx(want)


def test_b2_recomputing_prover_pays_its_critical_path():
    cfg = RR.default_config(8)
    res, p = session(cfg, lambda st, c, r: E.keep_every(st, DEV, c, 4))
    assert res["elapsed_s"] <= DEV.recompute_s(max(p.depth), p.missing) + DEV.lookup + 1e-12
    assert res["elapsed_s"] >= DEV.lookup + DEV.tau_seq          # at least one challenge needed a missing label


def test_b1_drop_pass_rate_matches_the_bound():
    k, q, frac, trials = 7, 6, 0.08, 240
    cfg = {"k_log2": k, "n_challenges": q, "chained": False, "allowance_s": 1.0, "deadline_hashes": 1, "hash_s": 1.0}
    passed, pred = 0, 0.0
    for s in range(trials):
        res, p = session(cfg, lambda st, c, r: E.DropFraction(st, frac, r), seed=s)
        f_eff = C.touched_fraction(p.seed, p.n, lambda v: v not in p.missing)
        pred += C.pass_probability(f_eff, q)
        passed += res["accept"]
    sd = math.sqrt(pred * (1 - pred / trials))
    assert abs(passed - pred) <= 4 * sd + 1, (passed, pred)


def test_the_model_reproduces_its_anchor_and_upstream_arithmetic():
    assert C.answer_room_s() == pytest.approx((3.8 * 1.05 - 3.16) / 1e3)
    assert C.slowdown_s_m(1.1 * C.GiB, 0.24 * C.GB) == pytest.approx(36.0)
    assert C.slowdown_s_m(1.1 * C.GiB, 0.12 * C.GB) == pytest.approx(72.0)        # S x M: half the link, twice
    m = C.model_section()
    assert m["consistency_check"]["inside"]
    assert m["profiles"]["arena_serving"]["borrowable_bytes_b5"] == pytest.approx(2000e9 * C.answer_room_s())
    assert C.drs_borrow_bytes(1e-3, 1 << 16, 1e-6, 1e12, 10) == pytest.approx(32 * 10 * (1e-3 / 1e-6))
    assert C.drs_borrow_bytes(1e-3, 1 << 16, 1e-6, 1e6, 10) == pytest.approx(32 * 1e6 * 1e-3)
    assert C.b7_floor(0.05, 5e-7, 1e-6) == pytest.approx(0.05)          # a label of two lookups: 5% is invisible
    assert C.b7_floor(0.05, 5e-7, 1e-5) == pytest.approx(0.005)
    E.counter_config(E.Device(1e-5, 5e-7, 2e-6, 1e6), E.Target(reclaim_max=C.b7_floor(0.05, 5e-7, 1e-5)))
    with pytest.raises(ValueError):                                         # just below the floor: refused
        E.counter_config(E.Device(1e-5, 5e-7, 2e-6, 1e6), E.Target(reclaim_max=0.99 * C.b7_floor(0.05, 5e-7, 1e-5)))


# ------------------------------------------------------------------------------------------------ exhaustive attestation
def test_fill_plan_and_commitment():
    plan = X.fill_plan(10 * X.instance_bytes(6) + 5, 6)
    assert plan["instances"] == 10 and plan["left_over_bytes"] == 5
    assert X.instance_bytes(6) == (64 + 127) * 32
    roots = X.instance_roots(P.H(b"m"), 3, 4)
    assert len(set(roots)) == 3 and X.commitment_root(roots) != X.commitment_root(roots[::-1])


def test_the_merkle_tree_is_not_attested():
    """A prover that drops a tree rebuilds the same root and every path from the labels alone, so only the labels
    count as attested (Phase 16)."""
    labels = [P.H(b"label", bytes([i])) for i in range(64)]
    kept, rebuilt = P.Merkle(labels), P.Merkle(list(labels))
    assert rebuilt.root == kept.root and all(rebuilt.path(i) == kept.path(i) for i in range(64))
    plan = X.fill_plan(10 * X.instance_bytes(6) + 5, 6)
    assert plan["kept_bytes"] == 10 * X.instance_bytes(6)
    assert plan["attested_bytes"] == 10 * X.label_bytes(6) == 10 * 64 * 32


def test_compute_floor_rules():
    f = X.ComputeFloor(honest_rate=100.0, margin=0.02, spot=0.01)
    assert f.judge(98, 1.0, 0)["accept"] and not f.judge(97, 1.0, 0)["accept"]
    assert not f.judge(100, 1.0, 1)["accept"]
    assert f.stolen_compute_fraction_bound() == 0.02
    assert f.fake_root_pass_probability(100) == pytest.approx(0.99 ** 100)
    n = f.fakes_for_detection(0.99)
    assert f.fake_root_pass_probability(n) <= 0.01 < f.fake_root_pass_probability(n - 1)
