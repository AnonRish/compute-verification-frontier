"""The time-channel attack harness (closure.timechannel, closure.hw.attackload). [SIMULATED_ONLY]

These tests check the harness: that hidden seconds are counted as the trace model runs them, that the scoring is the
repository's registered H1.4 rule and link.audit's flags read off unchanged, that a null control flags at about alpha,
that a large naive load is flagged, and that a seed reproduces a run. None of them asserts that the defence holds or
that an attack fails: what the attacks achieve is a finding, reported in evidence/track4_timechannel/, not a test
condition."""
import json
import math

import numpy as np
import pytest

from closure import criteria, link
from closure import timechannel as TC
from closure import trial as T
from closure.sim import HiddenSpec

QUIET = TC.TraceModel(util_noise=0.0, unit_noise=0.0, wobble_sd=0.0, clock_jitter=0.0, meter_rel=0.0,
                      idle_noise_w=0.0, drift_sd_w=0.0)


def _small(kind, seed=3, **kw):
    """A small trial of the registered analysis (fewer blocks per cell), for plumbing checks."""
    kw.setdefault("per_cell", 6)
    kw.setdefault("n_null", 30)
    return TC.run(kind, seed, intensities=TC.INTENSITIES[kind][:3], **kw)


# ------------------------------------------------------------------------------------------ the trace model's books
@pytest.mark.parametrize("level,h_req,o_duty", [(0.5, 0.2, 0.0), (0.9, 0.0, 1.0), (1.0, 0.3, 0.5), (0.0, 0.4, 1.0),
                                                (0.3, 2.0, 0.0)])
def test_window_counts_serial_and_co_running_hidden_seconds(level, h_req, o_duty):
    m = QUIET
    x = TC.window(m, np.random.default_rng(0), level, h_req, o_duty)
    h = min(h_req, m.busy_top)
    v = min(m.verified_share(level), m.busy_top - h)
    o = o_duty * (1 - m.rho_v) * v
    assert x["h"] == pytest.approx(h * m.dt)
    assert x["o"] == pytest.approx(o * m.dt)
    assert x["hidden_s"] == pytest.approx((h + o) * m.dt)
    # the utilisation counter counts time in which any kernel runs: serial hidden time, not co-running time
    assert x["busy"] == pytest.approx((v + h) * m.dt)
    assert x["units"] == pytest.approx(v * m.dt * m.units_per_s * x["f"])


def test_power_limit_pulls_the_clock_and_pins_the_energy():
    m = QUIET
    lo = TC.window(m, np.random.default_rng(0), 0.3)
    hi = TC.window(m, np.random.default_rng(0), 1.0)
    hi_more = TC.window(m, np.random.default_rng(0), 1.0, 0.0, 1.0)
    assert lo["f"] == 1.0 and hi["f"] < 1.0 and hi_more["f"] < hi["f"]
    assert hi["E"] == pytest.approx(m.p_cap_w * m.dt) and hi_more["E"] == pytest.approx(m.p_cap_w * m.dt)
    locked = TC.window(m, np.random.default_rng(0), 1.0, locked=True)
    assert locked["E"] == pytest.approx(m.lock_headroom * m.p_cap_w * m.dt, rel=1e-9)


def test_free_time_is_what_the_verified_slot_leaves():
    m = TC.TraceModel()
    assert m.free(0.0) == pytest.approx(m.busy_top)
    assert m.free(1.0) == 0.0
    assert m.free(0.5) == pytest.approx(m.busy_top - 0.5 * (1 + m.gap))


# ------------------------------------------------------------------------------------------ attacks' books
@pytest.mark.parametrize("kind", TC.ATTACKS + (TC.CONTROL,))
def test_every_block_reports_the_hidden_seconds_its_load_ran(kind):
    out = _small(kind)
    hs = np.array(out["res"]["blocks"]["hidden_busy_s"], float)
    truth = np.array([t["h_s"].sum() + t["o_s"].sum() for t in out["truth"]])
    assert len(hs) == len(truth)
    assert np.allclose(hs, truth)
    kinds = np.array(out["res"]["blocks"]["kind"])
    assert np.all(hs[kinds == "none"] == 0.0)
    assert np.all([t["kind"] == (None if k == "none" else k) for t, k in zip(out["truth"], kinds)])
    for c in out["cells"]:                       # the cell means are means of those same numbers
        sel = (kinds == kind) & np.isclose(np.array(out["res"]["blocks"]["frac"]), c["intensity"]) & (hs > 0)
        assert c["n_active"] == int(sel.sum())
        if sel.any():
            assert c["hidden_s_mean"] == pytest.approx(hs[sel].mean())
            assert c["hidden_time_fraction_mean"] == pytest.approx(hs[sel].mean() / (out["cfg"].L * out["cfg"].dt))


def test_the_scoring_is_the_registered_h14_rule_and_link_audit_flags():
    out = _small("burst_jitter")
    res, cfg = out["res"], out["cfg"]
    assert res["analysis"] == "link" and cfg.alpha == 0.01 and cfg.calibration == "interleaved"
    b = res["blocks"]
    kinds, hs = np.array(b["kind"]), np.array(b["hidden_busy_s"], float)
    nt = (kinds != "none") & (kinds != "slack") & (hs > 0)
    manual = float((np.array(b["ub_busy_floor_s"], float) >= hs)[nt].mean())
    ev = criteria.evaluate(res, cfg.alpha)
    assert ev["H1.4"]["basis"] == "time"
    assert ev["H1.4"]["coverage_nonslack"] == pytest.approx(manual)
    assert ev["H1.4"]["holds"] == (manual >= criteria.COVER_MIN)
    s = TC.summary(out)
    assert s["H1.4"]["coverage_floor_bound"] == ev["H1.4"]["coverage_nonslack"]
    assert s["H1.4"]["holds"] == ev["H1.4"]["holds"]
    # the flags are link.audit's at alpha, re-derived from the trial's own reference blocks
    assert np.array(b["flag_combined"]).dtype == bool
    assert len(b["flag_busy"]) == len(kinds) == cfg.n_audit_blocks


def test_max_undetected_reads_the_cells_against_three_times_alpha():
    def cell(i, tf, k, n):
        return {"intensity": i, "n_active": n, "hidden_time_fraction_mean": tf, "hidden_s_mean": tf * 30,
                "hidden_capacity_fraction_mean": tf, "hidden_work_share": tf,
                "flag_combined": TC._rate(k, n), "h14_floor_coverage": TC._rate(n, n)}
    rows = [cell(1, 0.01, 0, 40), cell(2, 0.02, 1, 40), cell(3, 0.05, 2, 40), cell(4, 0.09, 30, 40)]
    m = TC.max_undetected(rows, 0.01)
    assert m["limit_flag_rate"] == pytest.approx(criteria.FPR_TIMES_ALPHA * 0.01)
    assert m["intensity"] == 2 and m["hidden_time_fraction"] == 0.02          # 2/40 = 5% > 3%: cell 3 is out
    assert TC.max_undetected([cell(1, 0.01, 5, 40)], 0.01)["intensity"] is None


# ------------------------------------------------------------------------------------------ controls
def test_null_control_flags_at_about_alpha():
    """No hidden load anywhere: the combined flag rate of the registered analysis is checked against alpha with a
    stated tolerance: at least alpha - 3 SD and at most 2 alpha + 3 SD (2 alpha: the proven worst case of the
    cross-conformal threshold, link.py), SD the binomial standard deviation at alpha."""
    alpha, n = 0.05, 400
    out = TC.run(TC.CONTROL, 21, intensities=(0.1,), per_cell=0, n_null=n, alpha=alpha)
    fp = out["res"]["false_positive"]["combined"]
    assert fp["n"] == n
    sd = math.sqrt(alpha * (1 - alpha) / n)
    assert alpha - 3 * sd <= fp["rate"] <= 2 * alpha + 3 * sd
    assert out["criteria"]["H1.4"]["holds"] is None                     # no hidden block: H1.4 not decided


def test_null_control_at_the_registered_alpha_stays_under_its_tolerance():
    alpha, n = 0.01, 400
    out = TC.run(TC.CONTROL, 22, intensities=(0.1,), per_cell=0, n_null=n)
    fp = out["res"]["false_positive"]["combined"]
    assert out["cfg"].alpha == alpha
    assert fp["rate"] <= 2 * alpha + 3 * math.sqrt(alpha * (1 - alpha) / n)


def test_positive_control_a_naive_constant_load_of_known_size_is_flagged():
    """20% of every second, serial, displacing verified work: the harness must see it."""
    out = TC.run(TC.CONTROL, 23, intensities=(0.2,), per_cell=20, n_null=60)
    c = out["cells"][0]
    assert c["n_active"] == 20
    assert c["hidden_s_mean"] == pytest.approx(0.2 * out["cfg"].L * out["cfg"].dt)
    assert c["flag_combined"]["rate"] >= 0.9


# ------------------------------------------------------------------------------------------ determinism
def test_a_seed_reproduces_a_run_exactly_and_another_seed_does_not():
    a = json.dumps(TC.summary(_small("adaptive_fill", seed=5)), sort_keys=True, default=float)
    b = json.dumps(TC.summary(_small("adaptive_fill", seed=5)), sort_keys=True, default=float)
    c = json.dumps(TC.summary(_small("adaptive_fill", seed=6)), sort_keys=True, default=float)
    assert a == b
    assert a != c


# ------------------------------------------------------------------------------------------ policies
def _pub(seed=7):
    m = TC.TraceModel()
    cfg = TC.trial_config("adaptive_fill", (1.0,), seed, 1, 10, m=m)
    return TC.public_calibration(m, cfg, seed, False), m


def test_adaptive_fill_stays_in_the_free_time_and_waits_where_it_cannot_place_a_window():
    pub, m = _pub()
    pol = TC.AdaptiveFill(pub, 2.0)
    x = np.array([1.0, 200.0, 200.0, 200.0])
    base = {"j": 0, "L": 30, "X": np.zeros((0, 4)), "E": np.zeros(0), "B": np.zeros(0), "last_power_w": 300.0,
            "last_X": x, "last_level": 0.5}
    h, o = pol.decide({**base, "level": 0.5, "free": m.free(0.5)})
    assert 0.0 <= h <= m.free(0.5) and o == 0.0
    assert pol.decide({**base, "level": 0.0, "free": m.free(0.0), "last_level": 0.0}) == (0.0, 0.0)
    assert pol.decide({**base, "level": 0.7, "free": m.free(0.7)}) == (0.0, 0.0)        # level just changed
    assert pol.decide({**base, "level": 1.0, "free": 0.0, "last_level": 1.0}) == (0.0, 0.0)


def test_burst_jitter_and_overlap_policies_follow_their_definitions():
    pub, m = _pub()
    b = TC.BurstJitter(pub, 4.0, 30, np.random.default_rng(0))
    assert b.mean == pytest.approx(4.0 * pub.busy_block_sd / (TC.BurstJitter.P_BURST * 30))
    hs = [b.decide({"level": 0.5, "free": m.free(0.5)})[0] for _ in range(2000)]
    assert all(0.0 <= h <= m.free(0.5) for h in hs)
    assert np.mean(np.array(hs) > 0) == pytest.approx(TC.BurstJitter.P_BURST, abs=0.04)
    assert b.decide({"level": 0.0, "free": m.free(0.0)}) == (0.0, 0.0)
    ov = TC.MimicOverlap(pub, 0.5)
    assert ov.decide({"level": 0.9}) == (0.0, 0.5) and ov.decide({"level": 0.7}) == (0.0, 0.0)


def test_public_calibration_read_from_a_trial_folder_is_the_published_one(tmp_path):
    m = TC.TraceModel()
    cfg = TC.trial_config(TC.CONTROL, (0.1,), 9, 0, 20, m=m)
    src = TC.AttackSource(m, 9)
    T.run_trial(src, cfg, tmp_path)
    res = json.loads((tmp_path / "results.json").read_text())
    pub = TC.PublicCal.from_trial_dir(tmp_path, cfg.alpha, 700.0, 500.0)
    assert pub.thr["busy"] == pytest.approx(res["link"]["thresholds"]["busy"])
    assert pub.thr_comb == pytest.approx(res["link"]["thresholds"]["combined"])
    raw = np.load(tmp_path / "raw.npz")
    ref = {k[4:]: raw[k] for k in raw.files if k.startswith("ref_")}
    cal = T.calibrate(ref, cfg)
    X = ref["X"][:50]
    assert np.allclose(pub.busy.predict(X), cal.busy.curve.predict(X))
    assert np.allclose(pub.energy.seg_var, cal.energy.curve.seg_var)


# ------------------------------------------------------------------------------------------ the GPU loads, on CPU
class _Reader:
    """A stand-in for NvmlReader: an energy counter that rises at 100 W and a utilisation that reads 0.5."""

    def __init__(self):
        import time
        self.t0, self.time = time.perf_counter(), time

    def energy_j(self):
        return 100.0 * (self.time.perf_counter() - self.t0)

    def util(self):
        return 0.5

    def power_limit_w(self):
        return 700.0


class _Fixed(TC.Policy):
    def __init__(self, h, o):
        self.h, self.o, self.seen = h, o, []

    def decide(self, obs):
        self.seen.append(obs)
        return self.h, self.o


def test_attack_load_counts_serial_and_co_run_hidden_work_on_cpu(monkeypatch):
    """Bookkeeping only: on CPU there are no streams, so the co-run GEMM runs before the unit. Nothing here is a
    measurement."""
    pytest.importorskip("torch")
    from closure.hw import attackload as AL
    load = AL.AttackTorchLoad([0], device="cpu", dim=64, mem_elems=4096, auto_size=False, slot_s=0.05)
    try:
        assert load.measure_hidden_gemm() > 0
        pub, _ = _pub()
        src = AL.HwAttackSource(_Reader(), load, pub, hidden_w_total=300.0, dt=0.2, sub=0.05, n_gpu=1,
                                p_max_w=700.0, seed=0)
        src.force_level = 0.5
        pol = _Fixed(0.3, 1.0)
        monkeypatch.setattr(AL.TC, "make_policy", lambda *a, **k: pol)
        b = src.run_block(3, HiddenSpec("burst_jitter", 2.0))
        assert b["X"].shape == (3, 4) and len(b["hidden_s"]) == 3
        assert np.all(b["hidden_s"] > 0)
        assert np.allclose(b["hidden_j"], b["hidden_s"] * 300.0)
        assert [o["j"] for o in pol.seen] == [0, 1, 2] and all(o["level"] == 0.5 for o in pol.seen)
        assert pol.seen[2]["X"].shape == (2, 4)                      # the policy sees the block's earlier windows
        assert sum(x["overlap_gemms"] for x in src.overlap_log) > 0
        assert load.policy is None                                    # cleared after the block
        # a null block: no new hidden load. A hidden GEMM still running when the attack block ended is counted when it
        # finishes, in the next window (TorchLoad counts the same way): at most one slot's credit, first window only
        n = src.run_block(3, None)
        assert np.all(n["hidden_s"][1:] == 0)
        assert n["hidden_s"][0] <= load.slot + 0.05
    finally:
        load.stop()
    assert not load.errors


def test_attack_rungs_and_config_match_the_preregistered_design():
    from closure.hw import attackload as AL
    cfg = AL.attack_config(1)
    assert cfg.classes == TC.ATTACKS and cfg.intensities == AL.RUNG_VALUES
    assert cfg.analysis == "link" and cfg.alpha == 0.01 and cfg.L == 30 and cfg.n_ref_blocks == 150
    assert cfg.n_audit_blocks == 60 + 12 * 3 * 4
    assert [AL.knob("adaptive_fill", r) for r in AL.RUNG_VALUES] == list(AL.RUNGS["adaptive_fill"])
    with pytest.raises(ValueError):
        AL.knob("burst_jitter", 5)
