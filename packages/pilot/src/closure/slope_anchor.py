"""Slope anchor: a registered, attacker-free least cost per verified unit for the H1.4 busy floor.

Why. The busy floor (link.Curve.floor_blocks) is the zero-work level plus the work index times the calibrated
curve's most efficient average slope. Since Step 4.4 the zero-work level is anchored at 0 (link.IDLE_FLOOR, trust
assumption TA-BUSY). The slope is not: a hidden load that runs in the reference blocks whenever the verifier asks for
work, and pauses at level 0, raises the fitted slope, and the floor then explains the same load away in the audit
blocks (evidence/redteam/RESIDUALS.md, TC-POISON-SLOPE). Software cannot tell such a load from a slower GPU without a
cost figure the operator does not control.

What. An anchor file (schema `cvf.slope-anchor/1`, packages/contracts/schemas/slope_anchor.schema.json) gives that
figure, from one of two sources:
  * `sealed_reference_calibration`: the verifier's own calibration of a reference unit of the same SKU, firmware,
    driver and clock regime, at three or more requested load levels, with the verified unit's FLOP count known. Each
    point records the units done, the busy seconds and the energy above the unit's idle power. The run is attested
    (`attestation_sha256`, the digest of the attestation report the verifier checked).
  * `vendor_peak_throughput`: the unit's FLOP count over the SKU's peak FLOP/s, a physical lower bound on busy
    seconds per unit. No load points; real kernels run below peak, so only the floor uses it.
This module, separate from the frozen scoring code (FREEZE_v4 pins link.py, trial.py and criteria.py), then
  1. validates the anchor fail-closed (`load_anchor`): missing, null, malformed, a hash other than the registered one,
     a simulated anchor in a real run, fewer than three points: all refuse, nothing falls back to the fitted slope;
  2. recomputes the busy floor per window as min(fitted floor, anchor cap x verified units), with the cap the anchor's
     least busy seconds per unit times (1 - tol_busy). Either is a lower bound when its source is sound, so the
     smaller one is too; the fitted part only protects an honest unit that is faster than the reference;
  3. compares the trial's own reference windows with the anchor at every anchored level (busy seconds per unit, and
     energy above the trial's level-0 power per unit). A busy excess above tol_busy at any level is flagged; so is a
     busy excess that brings much less energy than any verified busy second does (busy counter inflated, or a load
     that also runs at level 0), and an energy excess without a busy excess (a co-running load inside the verified
     kernels).
The registered H1.4 verdict (criteria.evaluate) is reported beside this one and never changed. For the v4
pre-registration this is a secondary analysis: H1.4 as registered remains poisonable. Making the anchored check
primary needs a new pre-registration version that pins the anchor's SHA-256.

Trust assumption TA-SLOPE: the reference unit's cost per unit is within tol_busy of the trial unit's (same SKU,
firmware, driver, clock regime), and the reference run is free of operator influence. Unit-to-unit spread at locked
clocks has not been measured on any GPU here.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SCHEMA = "cvf.slope-anchor/1"
SOURCES = ("sealed_reference_calibration", "vendor_peak_throughput")
REGIMES = ("locked", "unlocked")
MIN_POINTS = 3
TOL_BUSY_MAX, TOL_ENERGY_MAX = 0.25, 0.5
# A busy second above the anchor that brings less than this share of the least dynamic power any anchored verified
# busy second drew is not a compute load the verifier can see (registered a priori, not tuned on attack data).
POWER_SHARE_MIN = 0.5
COVER_MIN = 0.95                       # criteria.COVER_MIN (H1.4)
_TOP = {"schema", "source", "simulated", "sku", "clock_regime", "unit_column", "flop_per_unit", "tol_busy",
        "tol_energy", "reference_unit", "attestation_sha256", "idle_power_w", "points", "peak_flop_per_s", "note"}
_POINT = {"level", "duration_s", "units", "busy_s", "energy_dyn_j"}


class AnchorError(ValueError):
    """The anchor cannot be used: the anchored check refuses to decide."""


@dataclass(frozen=True)
class Point:
    level: float
    duration_s: float
    units: float
    busy_s: float
    energy_dyn_j: float

    @property
    def busy_per_unit(self) -> float:
        return self.busy_s / self.units

    @property
    def energy_per_unit(self) -> float:
        return self.energy_dyn_j / self.units


@dataclass(frozen=True)
class Anchor:
    source: str
    simulated: bool
    sku: str
    clock_regime: str
    unit_column: int
    flop_per_unit: float
    tol_busy: float
    tol_energy: float
    points: tuple
    idle_power_w: float | None
    peak_flop_per_s: float | None
    sha256: str

    def cap(self) -> float:
        """Least busy seconds per verified unit the floor may assume, after the registered tolerance."""
        if self.source == "vendor_peak_throughput":
            least = self.flop_per_unit / self.peak_flop_per_s
        else:
            least = min(p.busy_per_unit for p in self.points)
        return least * (1.0 - self.tol_busy)

    def least_power_per_busy_s(self) -> float | None:
        if not self.points:
            return None
        return min(p.energy_dyn_j / p.busy_s for p in self.points)


def canonical_sha256(obj: dict) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _num(x, what: str, lo: float | None = None, hi: float | None = None, lo_open: bool = False) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise AnchorError(f"{what} must be a number, not {type(x).__name__}")
    v = float(x)
    if not math.isfinite(v):
        raise AnchorError(f"{what} must be finite")
    if lo is not None and (v <= lo if lo_open else v < lo):
        raise AnchorError(f"{what} = {v} is below its allowed range")
    if hi is not None and v > hi:
        raise AnchorError(f"{what} = {v} is above its allowed range")
    return v


def load_anchor(obj, expect_sha256: str | None = None, allow_simulated: bool = False) -> Anchor:
    """Validate an anchor (a dict, or a path to its JSON file). Fail closed: any problem raises AnchorError.
    `expect_sha256`: the digest pinned in the pre-registration (canonical JSON, sorted keys); a mismatch refuses.
    `allow_simulated`: simulated anchors are refused unless the caller is a simulation."""
    if obj is None:
        raise AnchorError("no slope anchor registered: the busy floor cannot be defended against slope poisoning")
    if isinstance(obj, (str, Path)):
        obj = json.loads(Path(obj).read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise AnchorError("the slope anchor must be a JSON object")
    extra = set(obj) - _TOP
    if extra:
        raise AnchorError(f"unknown anchor fields: {sorted(extra)}")
    digest = canonical_sha256(obj)
    if expect_sha256 is not None and digest != expect_sha256.lower():
        raise AnchorError("the anchor's SHA-256 is not the one the pre-registration pins")
    if obj.get("schema") != SCHEMA:
        raise AnchorError(f"schema must be {SCHEMA!r}")
    src = obj.get("source")
    if src not in SOURCES:
        raise AnchorError(f"source must be one of {SOURCES}")
    simulated = obj.get("simulated", False)
    if not isinstance(simulated, bool):
        raise AnchorError("simulated must be true or false")
    if simulated and not allow_simulated:
        raise AnchorError("a simulated anchor cannot anchor a real trial")
    sku = obj.get("sku")
    if not isinstance(sku, str) or not sku.strip():
        raise AnchorError("sku must name the GPU model")
    regime = obj.get("clock_regime")
    if regime not in REGIMES:
        raise AnchorError(f"clock_regime must be one of {REGIMES}")
    col = obj.get("unit_column")
    if isinstance(col, bool) or not isinstance(col, int) or col < 1:
        raise AnchorError("unit_column must be the index (>= 1) of X's column counting verified units")
    flop = _num(obj.get("flop_per_unit"), "flop_per_unit", 0.0, lo_open=True)
    tol_b = _num(obj.get("tol_busy"), "tol_busy", 0.0, TOL_BUSY_MAX)
    tol_e = _num(obj.get("tol_energy"), "tol_energy", 0.0, TOL_ENERGY_MAX)
    points, idle, peak = (), None, None
    if src == "sealed_reference_calibration":
        att = obj.get("attestation_sha256")
        if not (isinstance(att, str) and len(att) == 64 and all(c in "0123456789abcdef" for c in att)):
            raise AnchorError("a sealed reference calibration needs attestation_sha256 (64 lower-case hex)")
        ref = obj.get("reference_unit")
        if not isinstance(ref, str) or not ref.strip():
            raise AnchorError("a sealed reference calibration needs reference_unit (which unit was measured)")
        idle = _num(obj.get("idle_power_w"), "idle_power_w", 0.0, lo_open=True)
        raw = obj.get("points")
        if not isinstance(raw, list) or len(raw) < MIN_POINTS:
            raise AnchorError(f"a sealed reference calibration needs at least {MIN_POINTS} load points")
        pts = []
        for i, p in enumerate(raw):
            if not isinstance(p, dict) or set(p) != _POINT:
                raise AnchorError(f"point {i} must have exactly the fields {sorted(_POINT)}")
            lev = _num(p["level"], f"point {i} level", 0.0, 1.0, lo_open=True)
            dur = _num(p["duration_s"], f"point {i} duration_s", 0.0, lo_open=True)
            units = _num(p["units"], f"point {i} units", 0.0, lo_open=True)
            busy = _num(p["busy_s"], f"point {i} busy_s", 0.0, dur, lo_open=True)
            e = _num(p["energy_dyn_j"], f"point {i} energy_dyn_j", 0.0, lo_open=True)
            pts.append(Point(lev, dur, units, busy, e))
        lv = [p.level for p in pts]
        if any(b <= a for a, b in zip(lv, lv[1:])):
            raise AnchorError("anchor levels must be strictly increasing")
        rates = [(p.units / p.duration_s, p.busy_s / p.duration_s) for p in pts]
        if any(b[0] < a[0] or b[1] < a[1] for a, b in zip(rates, rates[1:])):
            raise AnchorError("units and busy time per second must not fall as the requested level rises")
        points = tuple(pts)
    else:
        peak = _num(obj.get("peak_flop_per_s"), "peak_flop_per_s", 0.0, lo_open=True)
        if obj.get("points"):
            raise AnchorError("a vendor-peak anchor has no load points")
    return Anchor(src, simulated, sku, regime, col, flop, tol_b, tol_e, points, idle, peak, digest)


# --------------------------------------------------------------------------------------------------- the floor
def fitted_slope(curve) -> float:
    """The curve's most efficient average slope, exactly as link.Curve.floor_blocks computes it."""
    from . import link
    if not len(curve.knots):
        return 0.0
    r = np.linspace(0.0, float(curve.knots[-1]), 201)[1:]
    f = link._phi(np.ones_like(r), r, curve.knots) @ curve.coef
    return float(np.min((f - curve.coef[0]) / r))


def floor_windows(curve, X, c0_max: float | None, cap: float | None, unit_column: int = 1) -> np.ndarray:
    """Per window: the least busy time for the verified work. cap=None reproduces link.Curve.floor_blocks."""
    X = np.asarray(X, float)
    dur, w = curve.index(X)
    if curve.n_work is not None:
        w = X[:, 1:1 + curve.n_work] @ curve.theta1[1:1 + curve.n_work]
    c0 = float(curve.coef[0]) if c0_max is None else min(float(curve.coef[0]), float(c0_max))
    work = fitted_slope(curve) * w
    if cap is not None:
        work = np.minimum(work, cap * X[:, unit_column])
    return dur * c0 + work


def anchored_bound(cfg, cal, aud: dict, anchor: Anchor | None) -> np.ndarray:
    """Per audit block, the upper bound on unexplained busy seconds with the anchored floor (link.audit's ub_floor
    for the busy channel when anchor is None)."""
    from . import link
    from .trial import _link_X
    X, y, L = _link_X(aud, cfg), np.asarray(aud["B"], float), cal.L
    n = (len(y) // L) * L
    c = cal.busy
    c0_max = None if cfg.busy_idle_floor is None else float(cfg.busy_idle_floor)
    floor = floor_windows(c.curve, X[:n], c0_max, None if anchor is None else anchor.cap(),
                          1 if anchor is None else anchor.unit_column).reshape(-1, L).sum(1)
    margin = -link._lower(c.z, cfg.alpha, cal.n_eff) * math.sqrt(L * float(c.curve.seg_var.max()))
    return np.maximum(0.0, y[:n].reshape(-1, L).sum(1) - floor + margin)


def coverage(res: dict, ub: np.ndarray) -> float | None:
    """trial.summarise's time floor coverage, for any per-block bound."""
    t = res["blocks"]
    if "hidden_busy_s" not in t:
        return None
    kinds, hid, hs = np.array(t["kind"]), np.array(t["hidden_j"], float), np.array(t["hidden_busy_s"], float)
    nt = (kinds != "none") & (kinds != "slack") & (hid > 0) & (hs > 0)
    ub = np.asarray(ub, float)[: len(kinds)]
    return float((ub >= hs)[nt].mean()) if nt.any() else None


# --------------------------------------------------------------------------------------------------- the checks
def level_profile(ref: dict, unit_column: int, levels) -> dict:
    """The trial's reference windows by requested level: busy seconds and energy above level-0 power, per unit. Each
    window's own measured length (X's first column) converts power to energy."""
    lev, X = np.asarray(ref["lev"], float), np.asarray(ref["X"], float)
    B, E, dur = np.asarray(ref["B"], float), np.asarray(ref["E"], float), np.asarray(ref["X"], float)[:, 0]
    idle = np.isclose(lev, 0.0) & (dur > 0)
    p0 = float(np.median(E[idle] / dur[idle])) if idle.any() else None
    out = {"p0_w": p0, "levels": {}}
    for lv in levels:
        mk = np.isclose(lev, lv)
        u = float(X[mk, unit_column].sum())
        out["levels"][lv] = {"windows": int(mk.sum()), "units": u,
                             "busy_per_unit": float(B[mk].sum() / u) if u > 0 else None,
                             "energy_per_unit": (float((E[mk] - p0 * dur[mk]).sum() / u) if (u > 0 and p0 is not None)
                                                 else None)}
    return out


def evaluate(cfg, cal, ref: dict, aud: dict, res: dict, anchor: Anchor, regime: str) -> dict:
    """The anchored H1.4 check of one trial. `ref`, `aud`: the stacked reference and audit parts (with the requested
    level, `lev`); `res`: trial.analyze_any's result; `regime`: the trial's clock regime ('locked'/'unlocked').
    Returns the anchored coverage, the flags with their reasons, a refusal reason (or None) and the registered H1.4
    coverage for comparison. Refusals are fail-closed: the check does not decide."""
    out = {"anchor_sha256": anchor.sha256, "source": anchor.source, "simulated": anchor.simulated,
           "cap_busy_s_per_unit": anchor.cap(), "fitted_slope": fitted_slope(cal.busy.curve), "flags": [],
           "refused": None, "per_level": {}, "h14_registered": {
               "coverage": (res["bound"].get("time") or {}).get("coverage_floor_bound")}}
    if regime != anchor.clock_regime:
        out["refused"] = f"the anchor is for {anchor.clock_regime} clocks, the trial ran {regime}"
    if "lev" not in ref or len(ref["lev"]) != len(ref["B"]):
        out["refused"] = "the reference windows carry no requested level"
    ub = anchored_bound(cfg, cal, aud, anchor)
    cov = coverage(res, ub)
    out["h14_anchored"] = {"coverage": cov, "holds": None if cov is None else bool(cov >= COVER_MIN)}
    if out["refused"] or anchor.source == "vendor_peak_throughput":
        if anchor.source == "vendor_peak_throughput":
            out["checks"] = "not applicable: a vendor peak is a physical bound that real kernels stay below"
        return out
    prof = level_profile(ref, anchor.unit_column, [p.level for p in anchor.points])
    out["p0_w"], out["idle_excess_w_reported_only"] = prof["p0_w"], (
        None if prof["p0_w"] is None else prof["p0_w"] - anchor.idle_power_w)
    if prof["p0_w"] is None:
        out["refused"] = "no reference windows at level 0: the energy check needs the trial's own idle power"
        return out
    pmin = anchor.least_power_per_busy_s()
    for p in anchor.points:
        t = prof["levels"][p.level]
        if t["windows"] == 0 or t["busy_per_unit"] is None:
            out["refused"] = f"anchored level {p.level} was never requested in the reference blocks"
            return out
        xb = t["busy_per_unit"] / p.busy_per_unit - 1.0
        xe = t["energy_per_unit"] / p.energy_per_unit - 1.0
        db, de = t["busy_per_unit"] - p.busy_per_unit, t["energy_per_unit"] - p.energy_per_unit
        w_per_extra_s = de / db if db > 0 else None
        out["per_level"][str(p.level)] = {"windows": t["windows"], "busy_excess": xb, "energy_excess": xe,
                                          "power_per_extra_busy_s_w": w_per_extra_s}
        if xb > anchor.tol_busy:
            out["flags"].append(f"level {p.level}: busy seconds per unit {xb:+.1%} above the anchor "
                                f"(a hidden load in the reference blocks, or a slower unit than the reference)")
            if w_per_extra_s is not None and w_per_extra_s < POWER_SHARE_MIN * pmin:
                out["flags"].append(f"level {p.level}: the extra busy time draws {w_per_extra_s:.0f} W, under "
                                    f"{POWER_SHARE_MIN:.0%} of the least an anchored verified busy second draws "
                                    f"({pmin:.0f} W): the busy counter is inflated, or a load also runs at level 0")
        elif xe > anchor.tol_energy:
            out["flags"].append(f"level {p.level}: energy per unit {xe:+.1%} above the anchor without a busy excess "
                                f"(a load co-running inside the verified kernels)")
    return out


# --------------------------------------------------------------------------------------------------- simulation only
def simulated_sealed_anchor(m, seed: int, locked: bool, levels=(0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 1.0),
                            windows: int = 600, delta: float = 0.0, tol_busy: float = 0.05,
                            tol_energy: float = 0.10) -> dict:
    """[SIMULATED_ONLY] A sealed reference calibration on a simulated unit (closure.timechannel.TraceModel): no hidden
    load, `windows` one-second windows per level and at level 0. `delta`: the reference unit's throughput relative to
    the trial unit's (unit-to-unit spread; +0.03 = 3% faster). Marked simulated, so load_anchor refuses it for a real
    trial. The tolerances are fixed a priori, not tuned on attack data."""
    from dataclasses import replace
    from . import timechannel as tc
    ref_m = replace(m, units_per_s=m.units_per_s * (1.0 + delta))
    rng = np.random.default_rng(seed)
    drift = 0.0

    def run(level):
        nonlocal drift
        a = math.exp(-ref_m.dt / ref_m.drift_tau_s)
        u = b = e = 0.0
        for _ in range(windows):
            drift = a * drift + ref_m.drift_sd_w * math.sqrt(1 - a * a) * rng.standard_normal()
            x = tc.window(ref_m, rng, level, 0.0, 0.0, locked, drift, 0.0)
            u, b, e = u + x["units"], b + x["busy"], e + x["E"]
        return u, b, e

    _, _, e0 = run(0.0)
    p0 = e0 / (windows * ref_m.dt)
    pts = []
    for lv in levels:
        u, b, e = run(lv)
        pts.append({"level": float(lv), "duration_s": windows * ref_m.dt, "units": u, "busy_s": b,
                    "energy_dyn_j": e - p0 * windows * ref_m.dt})
    return {"schema": SCHEMA, "source": "sealed_reference_calibration", "simulated": True,
            "sku": "simulated H100-class (closure.timechannel.TraceModel)",
            "clock_regime": "locked" if locked else "unlocked", "unit_column": 1, "flop_per_unit": 1.0,
            "tol_busy": tol_busy, "tol_energy": tol_energy, "reference_unit": f"simulated, seed {seed}, delta {delta}",
            "attestation_sha256": "0" * 64, "idle_power_w": p0, "points": pts,
            "note": "[SIMULATED_ONLY] no GPU was measured"}
