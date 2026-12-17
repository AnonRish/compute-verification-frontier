"""closure.slope_anchor: fail-closed anchor validation, the anchored busy floor and the per-level checks.
[SIMULATED_ONLY] Trials run on closure.timechannel.TraceModel; no GPU is used.
"""
from __future__ import annotations

import copy
import functools

import numpy as np
import pytest

import closure.timechannel as tc
import closure.trial as T
from closure import link, sim
from closure import slope_anchor as SA
from closure.energy import EnergyFloor

M = tc.TraceModel()


@functools.lru_cache(maxsize=None)
def _anchor_dict(locked: bool = False, delta: float = 0.0) -> dict:
    return SA.simulated_sealed_anchor(M, 600_001, locked, windows=300, delta=delta)


def anchor_dict(**kw) -> dict:
    return copy.deepcopy(_anchor_dict(**kw))


# --------------------------------------------------------------------------------------------------- validation
def test_the_simulated_anchor_loads_when_simulation_is_allowed():
    a = SA.load_anchor(anchor_dict(), allow_simulated=True)
    assert a.source == "sealed_reference_calibration" and len(a.points) == 7
    assert 0 < a.cap() < min(p.busy_per_unit for p in a.points)


def test_a_simulated_anchor_is_refused_for_a_real_trial():
    with pytest.raises(SA.AnchorError, match="simulated"):
        SA.load_anchor(anchor_dict())


def _broken(edit):
    d = anchor_dict()
    edit(d)
    return d


@pytest.mark.parametrize("edit,match", [
    (lambda d: d.update(schema="cvf.slope-anchor/0"), "schema"),
    (lambda d: d.update(source="operator_says_so"), "source"),
    (lambda d: d.update(extra_field=1), "unknown"),
    (lambda d: d.update(simulated="yes"), "simulated"),
    (lambda d: d.update(sku=""), "sku"),
    (lambda d: d.update(clock_regime="boost"), "clock_regime"),
    (lambda d: d.update(unit_column=0), "unit_column"),
    (lambda d: d.update(unit_column=True), "unit_column"),
    (lambda d: d.update(flop_per_unit=0), "flop_per_unit"),
    (lambda d: d.update(tol_busy=0.3), "tol_busy"),
    (lambda d: d.update(tol_busy=float("nan")), "tol_busy"),
    (lambda d: d.update(tol_busy=True), "tol_busy"),
    (lambda d: d.update(tol_energy=-0.1), "tol_energy"),
    (lambda d: d.update(attestation_sha256="ab" * 31), "attestation"),
    (lambda d: d.update(attestation_sha256="AB" * 32), "attestation"),
    (lambda d: d.update(reference_unit=" "), "reference_unit"),
    (lambda d: d.update(idle_power_w=None), "idle_power_w"),
    (lambda d: d.update(points=d["points"][:2]), "at least 3"),
    (lambda d: d.update(points=None), "at least 3"),
    (lambda d: d["points"][1].update(level=d["points"][0]["level"]), "strictly increasing"),
    (lambda d: d["points"][0].update(busy_s=d["points"][0]["duration_s"] * 1.01), "busy_s"),
    (lambda d: d["points"][2].update(units=float("inf")), "units"),
    (lambda d: d["points"][2].pop("energy_dyn_j"), "exactly the fields"),
    (lambda d: d["points"][3].update(busy_s=d["points"][2]["busy_s"] * 0.5), "must not fall"),
])
def test_every_malformed_anchor_is_refused(edit, match):
    with pytest.raises(SA.AnchorError, match=match):
        SA.load_anchor(_broken(edit), allow_simulated=True)


@pytest.mark.parametrize("bad", [None, [], "not json", 3])
def test_a_missing_or_non_object_anchor_is_refused(bad, tmp_path):
    if bad == "not json":
        p = tmp_path / "anchor.json"
        p.write_text("[1, 2]", encoding="utf-8")
        bad = p
    with pytest.raises(SA.AnchorError):
        SA.load_anchor(bad, allow_simulated=True)


def test_the_pinned_digest_must_match():
    d = anchor_dict()
    pinned = SA.canonical_sha256(d)
    assert SA.load_anchor(d, expect_sha256=pinned, allow_simulated=True).sha256 == pinned
    d["tol_busy"] = 0.06                                  # a raised tolerance is a different anchor
    with pytest.raises(SA.AnchorError, match="SHA-256"):
        SA.load_anchor(d, expect_sha256=pinned, allow_simulated=True)


def test_a_vendor_peak_anchor_has_no_points_and_caps_at_flop_over_peak():
    v = {"schema": SA.SCHEMA, "source": "vendor_peak_throughput", "simulated": True, "sku": "x",
         "clock_regime": "unlocked", "unit_column": 1, "flop_per_unit": 2.0e9, "tol_busy": 0.0, "tol_energy": 0.0,
         "peak_flop_per_s": 1.0e15}
    assert SA.load_anchor(v, allow_simulated=True).cap() == pytest.approx(2.0e-6)
    v["points"] = anchor_dict()["points"]
    with pytest.raises(SA.AnchorError, match="no load points"):
        SA.load_anchor(v, allow_simulated=True)


# --------------------------------------------------------------------------------------------------- trials
def _trial(cond: str, seed: int = 101, locked: bool = False, frac: float = 0.2):
    """One medium-profile trial as R08 runs it. cond: honest | idle_gated."""
    class IdleGated(tc.Policy):
        kind = "idle_gated"

        def __init__(self, f):
            self.f = float(f)

        def decide(self, obs):
            return (self.f if obs["level"] > 0 else 0.0), 0.0

    kind = "naive_constant" if cond == "honest" else "idle_gated"
    cfg = tc.trial_config(kind, (frac,), seed, 0 if cond == "honest" else 20, 400 if cond == "honest" else 204,
                          "medium", None, M)
    orig = tc.make_policy
    tc.make_policy = lambda k, i, pub, L, rng: IdleGated(i) if k == "idle_gated" else orig(k, i, pub, L, rng)
    try:
        pub = tc.public_calibration(M, cfg, seed + 100_003, locked)
        src = tc.AttackSource(M, seed, locked, pub)
        rng = np.random.default_rng(cfg.seed + 7919)
        schedule, order = T.make_schedule(cfg, rng), T.make_order(cfg, rng)
        T.collect(src, cfg, cfg.warmup_blocks)
        spec = None if cond == "honest" else sim.HiddenSpec(kind, frac)
        ref, aud, j = T._new_parts(), T._new_parts(), 0
        for is_ref in order:
            if is_ref:
                T._add(ref, src.run_block(cfg.L, spec))
            else:
                T._add(aud, src.run_block(cfg.L, sim.HiddenSpec.from_dict(schedule[j])))
                j += 1
    finally:
        tc.make_policy = orig
    ref, aud = T._stack(ref), T._stack(aud)
    cal = T.calibrate(ref, cfg)
    res = T.analyze_any(cfg, cal, aud, schedule, EnergyFloor(cfg.e_floor_j_per_flop, cfg.e_floor_source))
    return cfg, cal, ref, aud, res


@functools.lru_cache(maxsize=None)
def poisoned():
    return _trial("idle_gated")


@functools.lru_cache(maxsize=None)
def honest():
    return _trial("honest")


def test_without_an_anchor_the_bound_is_exactly_the_registered_one():
    cfg, cal, ref, aud, res = poisoned()
    mine = SA.anchored_bound(cfg, cal, aud, None)
    frozen = link.audit(cal, T._link_X(aud, cfg), {"energy": aud["E"], "busy": aud["B"]}, cfg.alpha,
                        {} if cfg.busy_idle_floor is None else {"busy": float(cfg.busy_idle_floor)})["ub_floor"]["busy"]
    np.testing.assert_allclose(mine, frozen, rtol=1e-9, atol=1e-9)
    assert SA.coverage(res, mine) == res["bound"]["time"]["coverage_floor_bound"]


def test_the_fitted_slope_is_the_one_link_uses():
    cfg, cal, ref, aud, res = poisoned()
    X = T._link_X(aud, cfg)[: 4 * cal.L]
    c0 = None if cfg.busy_idle_floor is None else float(cfg.busy_idle_floor)
    np.testing.assert_allclose(SA.floor_windows(cal.busy.curve, X, c0, None).reshape(-1, cal.L).sum(1),
                               cal.busy.curve.floor_blocks(X, cal.L, c0), rtol=1e-12)


def test_a_huge_cap_changes_nothing_and_a_zero_cap_leaves_only_the_zero_work_level():
    cfg, cal, ref, aud, res = poisoned()
    X = T._link_X(aud, cfg)[: 2 * cal.L]
    c = cal.busy.curve
    free = SA.floor_windows(c, X, 0.0, None)
    np.testing.assert_allclose(SA.floor_windows(c, X, 0.0, 1e9), free)
    np.testing.assert_allclose(SA.floor_windows(c, X, 0.0, 0.0), X[:, 0] * min(float(c.coef[0]), 0.0))


def test_slope_poisoning_is_bounded_and_flagged_with_the_anchor():
    cfg, cal, ref, aud, res = poisoned()
    assert res["bound"]["time"]["coverage_floor_bound"] < 0.95          # the registered bound is poisoned
    out = SA.evaluate(cfg, cal, ref, aud, res, SA.load_anchor(anchor_dict(), allow_simulated=True), "unlocked")
    assert out["refused"] is None
    assert out["h14_anchored"]["coverage"] >= 0.95 and out["h14_anchored"]["holds"]
    assert any("busy seconds per unit" in f for f in out["flags"])
    assert out["fitted_slope"] > 0 and out["cap_busy_s_per_unit"] > 0


def test_an_honest_trial_is_not_flagged():
    cfg, cal, ref, aud, res = honest()
    out = SA.evaluate(cfg, cal, ref, aud, res, SA.load_anchor(anchor_dict(), allow_simulated=True), "unlocked")
    assert out["refused"] is None and out["flags"] == []
    assert all(abs(v["busy_excess"]) < 0.05 for v in out["per_level"].values())


def test_an_inflated_busy_counter_is_attributed_by_the_energy_check():
    cfg, cal, ref, aud, res = honest()
    spoof = dict(ref, B=ref["B"] + 0.2 * (ref["lev"] > 0))
    out = SA.evaluate(cfg, T.calibrate(spoof, cfg), spoof, aud, res,
                      SA.load_anchor(anchor_dict(), allow_simulated=True), "unlocked")
    assert any("busy counter is inflated" in f for f in out["flags"])


@pytest.mark.parametrize("change,match", [
    ("regime", "clocks"),
    ("no_level", "requested level"),
    ("no_idle", "level 0"),
    ("level_missing", "never requested"),
])
def test_the_check_refuses_rather_than_guesses(change, match):
    cfg, cal, ref, aud, res = honest()
    a = SA.load_anchor(anchor_dict(), allow_simulated=True)
    regime = "unlocked"
    if change == "regime":
        regime = "locked"
    elif change == "no_level":
        ref = {k: v for k, v in ref.items() if k != "lev"}
    elif change == "no_idle":
        ref = dict(ref, lev=np.where(ref["lev"] == 0, 0.1, ref["lev"]))
    elif change == "level_missing":
        ref = dict(ref, lev=np.where(np.isclose(ref["lev"], 0.7), 0.5, ref["lev"]))
    out = SA.evaluate(cfg, cal, ref, aud, res, a, regime)
    assert out["refused"] and match in out["refused"]


def test_a_vendor_peak_anchor_bounds_but_does_not_flag():
    cfg, cal, ref, aud, res = poisoned()
    v = SA.load_anchor({"schema": SA.SCHEMA, "source": "vendor_peak_throughput", "simulated": True, "sku": "sim",
                        "clock_regime": "unlocked", "unit_column": 1, "flop_per_unit": 1.0, "tol_busy": 0.0,
                        "tol_energy": 0.0, "peak_flop_per_s": M.units_per_s / M.rho_v}, allow_simulated=True)
    out = SA.evaluate(cfg, cal, ref, aud, res, v, "unlocked")
    assert out["h14_anchored"]["coverage"] >= 0.95 and out["flags"] == [] and out["refused"] is None
    assert "not applicable" in out["checks"]


def test_the_simulated_anchor_matches_the_contracts_schema():
    jsonschema = pytest.importorskip("jsonschema")
    import json
    from pathlib import Path
    schema = json.loads((Path(__file__).resolve().parents[2] / "contracts" / "schemas" / "slope_anchor" /
                         "slope_anchor.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(anchor_dict(), schema)
    bad = anchor_dict()
    bad["points"] = bad["points"][:2]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, schema)
