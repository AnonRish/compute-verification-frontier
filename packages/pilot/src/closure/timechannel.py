"""Adversarial hidden loads against the time (busy-seconds) channel, scored by the registered H1.4 rule.
[SIMULATED_ONLY]: a CPU simulation of a synthetic H100-class GPU. It is not a GPU measurement.

Why. On a GPU at its power limit the energy channel is blind: hidden work adds no energy, it lowers the clocks
(T4-POWERCAP; evidence/redteam/RESIDUALS.md). The repository's answer is the time channel: link.py's busy-time curve
and H1.4, which asks that the floor time bound (busy time above the least the verified work can take) cover the seconds
the hidden load really ran in at least 95% of non-slack hidden blocks (criteria.COVER_MIN). The repository's own
hidden-load classes (constant, dilute, duty, idle_gap) are not adaptive. This module adds loads that are:

  adaptive_fill   fills only the free time between verified slots (never displaces verified work), and sizes each
                  window's hidden seconds online so that the block's busy and energy scores end at a chosen fraction
                  `kappa` of the public thresholds. It knows the public calibration (curves, segment spreads, scales,
                  thresholds at alpha) and reads the same counters the verifier reads (it is the operator).
  burst_jitter    non-adaptive: short bursts in random windows with random lengths, in the free time, sized so that a
                  block carries `m` public block spreads of hidden busy time on average.
  mimic_overlap   synchronous with the verified work: hidden kernels co-run with the verified kernels (a second stream),
                  using a share `phi` of the capacity the verified kernels leave idle, and only while the GPU sits at its
                  power limit (where energy is blind). The utilisation counter counts time in which any kernel runs, so
                  co-running adds no busy time; it shows only through the clocks the extra power pulls down, and so
                  through fewer verified units. This is a deliberate violation of assumption A1 (no free lunch from
                  sharing), which trial.ASSUMPTIONS states; whether it is possible, and how large the spare capacity is,
                  are hardware questions this simulation cannot answer.
  naive_constant  positive control: a constant serial hidden duty that displaces verified work (the repository's
                  "constant" class, in this model's units).

Every attack is scored by the repository's own code, unchanged: trial.make_schedule / make_order / calibrate /
analyze_any (link.audit flags and floor bounds) and criteria.evaluate (H1.4). Nothing here changes link.py or
criteria.py.

The trace model (TraceModel) is stated, not measured: power limit 700 W (H100 SXM), idle 100 W, a saturating GEMM would
draw 800 W above idle at the top clock, dynamic power ~ clock^2.5, the verified unit uses 85% of the GPU's capacity while
it runs. Noise is set so the honest busy-time block spread is of the order seen on the T4s of runs 6 and 7; the
sensitivity rows vary it. Ground-truth hidden seconds are solo-equivalent seconds: the time the hidden work would occupy
the GPU on its own at the clock it ran at (for co-running work, its share of capacity times the time it ran). That is the
reading most favourable to the defence; wall-clock seconds of co-running kernels would be larger.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, replace

import numpy as np

from . import criteria, link
from . import trial as T
from .conformal import cp_lower, cp_upper
from .energy import EnergyFloor
from .sim import LEVELS, HiddenSpec

TAG = "[SIMULATED_ONLY]"
STATUS = "SIMULATED (time-channel adversary, synthetic H100-class trace model) [SIMULATED_ONLY]"
ATTACKS = ("adaptive_fill", "burst_jitter", "mimic_overlap")
CONTROL = "naive_constant"
INTENSITIES = {"adaptive_fill": (0.25, 0.5, 0.75, 1.0, 1.5, 2.0),          # kappa: share of the public threshold
               "burst_jitter": (0.5, 1.0, 2.0, 4.0, 8.0, 16.0),            # m: public block busy spreads per block
               "mimic_overlap": (0.1, 0.25, 0.5, 0.75, 1.0),              # phi: share of the idle capacity used
               "naive_constant": (0.01, 0.02, 0.05, 0.1, 0.2)}            # serial hidden share of every second
PROFILE = "medium"            # cli.PROFILES: L = 30 s, 150 interleaved reference blocks, alpha = 0.01, link analysis
N_NULL = 204                  # null audit blocks, as the medium profile has (H1.2 needs 200)
PER_CELL = 20                 # audit blocks per attack x intensity cell


@dataclass(frozen=True)
class TraceModel:
    """Synthetic H100-class GPU, one-second windows of ten 100 ms slots. Every number is an assumption."""
    dt: float = 1.0
    slots: int = 10                 # utilisation readings per window (HwSource reads every 100 ms)
    p_cap_w: float = 700.0          # power limit (H100 SXM default, public spec)
    p_idle_w: float = 100.0         # idle power (assumed, as evidence/redteam/poc/t4_closure_sim.py)
    p_dyn_w: float = 800.0          # power above idle of a saturating GEMM at the top clock (assumed: it is power-limited)
    k_power: float = 2.5            # dynamic power ~ clock^k (assumed)
    rho_v: float = 0.85             # share of capacity the verified unit uses while it runs (assumed)
    units_per_s: float = 400.0      # verified units per busy second at the top clock (a 2.5 ms unit)
    busy_top: float = 0.99          # the most of a second kernels occupy (launch gaps; T4 flat out read 0.99)
    gap: float = 0.03               # busy share at a partial level = level * (1 + gap) (T4: 0.93 at level 0.9)
    util_noise: float = 0.03        # relative noise of each utilisation reading
    unit_noise: float = 0.02        # relative per-window noise of verified units (unit boundaries)
    wobble_sd: float = 0.02         # slow relative throughput wobble (clock/thermal), AR(1)
    wobble_tau_s: float = 20.0
    clock_jitter: float = 0.01      # extra relative clock jitter while power-limited
    meter_rel: float = 0.003
    idle_noise_w: float = 3.0
    drift_sd_w: float = 5.0
    drift_tau_s: float = 900.0
    lock_headroom: float = 0.95     # tier0's v0.7 rule: lock the clock whose flat-out power is <= 95% of the limit

    def f_lock(self) -> float:
        """The clock (share of the top clock) tier0's rule would lock: verified flat out draws 95% of the limit."""
        need = self.p_dyn_w * self.rho_v * self.busy_top
        return min(1.0, ((self.lock_headroom * self.p_cap_w - self.p_idle_w) / need) ** (1.0 / self.k_power))

    def free(self, level: float) -> float:
        """Free share of a second at a requested verified level (what a serial hidden load can fill without
        displacing verified work)."""
        return max(0.0, self.busy_top - self.verified_share(level))

    def verified_share(self, level: float) -> float:
        return min(self.busy_top, level * (1.0 + self.gap)) if level > 0 else 0.0


def clock(m: TraceModel, activity: float, locked: bool) -> float:
    """Clock as a share of the top clock: the lock (if any), pulled down by the power limiter when the activity
    (capacity-seconds per second) would draw more than the limit."""
    f_max = m.f_lock() if locked else 1.0
    avail = m.p_cap_w - m.p_idle_w
    need = m.p_dyn_w * activity * f_max ** m.k_power
    if need <= avail or need <= 0:
        return f_max
    return f_max * (avail / need) ** (1.0 / m.k_power)


def window(m: TraceModel, rng, level: float, h_req: float = 0.0, o_duty: float = 0.0, locked: bool = False,
           drift_w: float = 0.0, wobble: float = 0.0) -> dict:
    """One window. h_req: serial hidden share of the second (after the verified slot; verified work gives way when
    both do not fit). o_duty: share of the idle capacity left by the verified kernels that co-running hidden kernels
    use. Returns the evidence (units, energy, busy) and the ground truth."""
    h = float(np.clip(h_req, 0.0, m.busy_top))
    v = min(m.verified_share(level), m.busy_top - h)
    o = float(np.clip(o_duty, 0.0, 1.0)) * (1.0 - m.rho_v) * v      # co-running capacity-seconds, inside v
    act = m.rho_v * v + h + o
    f0 = clock(m, act, locked)
    limited = f0 < (m.f_lock() if locked else 1.0) - 1e-12
    f = f0 * (1.0 + m.clock_jitter * rng.standard_normal()) if limited else f0
    units = max(0.0, v * m.dt * m.units_per_s * f * (1.0 + wobble) * (1.0 + m.unit_noise * rng.standard_normal()))
    dyn = m.p_dyn_w * act * f0 ** m.k_power
    e = ((m.p_idle_w + drift_w + dyn) * m.dt + m.idle_noise_w * m.dt * rng.standard_normal())
    e *= 1.0 + m.meter_rel * rng.standard_normal()
    reads = np.clip((v + h) * (1.0 + m.util_noise * rng.standard_normal(m.slots)), 0.0, 1.0)
    busy = float(reads.mean()) * m.dt
    return {"units": units, "E": e, "busy": busy, "h": h * m.dt, "o": o * m.dt, "hidden_s": (h + o) * m.dt,
            "hidden_j": m.p_dyn_w * (h + o) * f0 ** m.k_power * m.dt, "v": v, "f": f0,
            "work_v": m.rho_v * v * f0 * m.dt, "work_h": (h + o) * f0 * m.dt}


# ----------------------------------------------------------------------------------------------- public knowledge
@dataclass
class PublicCal:
    """What the adversary knows: a link calibration from an earlier honest run of the same design (published curves,
    spreads and thresholds), alpha, the power limit and its own hidden load's power."""
    energy: link.Curve
    busy: link.Curve
    thr: dict                       # per channel: the z threshold at alpha
    thr_comb: float
    scale: dict
    busy_block_sd: float
    alpha: float
    p_cap_w: float
    hidden_w: float                 # power above idle of the hidden load at duty 1 (its own characterisation)

    @staticmethod
    def from_link(cal: link.LinkCalibration, alpha: float, p_cap_w: float, hidden_w: float) -> "PublicCal":
        thr = {c.name: link._upper(c.z, alpha, cal.n_eff)[0] for c in cal.channels}
        return PublicCal(cal.energy.curve, cal.busy.curve, thr, link._upper(cal.score, alpha, cal.n_eff)[0],
                         {c.name: c.scale for c in cal.channels}, float(np.std(cal.busy.S, ddof=1)), alpha,
                         p_cap_w, hidden_w)

    @staticmethod
    def from_trial_dir(path, alpha: float, p_cap_w: float, hidden_w: float) -> "PublicCal":
        """From a finished link trial folder (chain.jsonl's calibration record and results.json's thresholds)."""
        import json
        from pathlib import Path
        p = Path(path)
        recs = [json.loads(x)["record"] for x in (p / "chain.jsonl").read_text(encoding="utf-8").splitlines() if x]
        rec = [r for r in recs if r.get("phase") == "calibration"][-1]
        res = json.loads((p / "results.json").read_text(encoding="utf-8"))
        thr = res["link"]["thresholds"]
        ch = rec["channels"]

        def curve(d):
            return link.Curve(np.array(d["theta1"], float), np.array(d["knots"], float), np.array(d["coef"], float),
                              np.array(d["segment_variance"], float), d.get("n_work"))
        return PublicCal(curve(ch["energy"]["curve"]), curve(ch["busy"]["curve"]),
                         {"energy": float(thr["energy"]), "busy": float(thr["busy"])}, float(thr["combined"]),
                         {k: float(ch[k]["scale"]) for k in ("energy", "busy")}, float(ch["busy"]["block_residual_sd"]),
                         alpha, p_cap_w, hidden_w)

    def to_dict(self) -> dict:
        return {"thresholds_z": self.thr, "threshold_combined": self.thr_comb, "scale": self.scale,
                "busy_block_sd_s": self.busy_block_sd, "alpha": self.alpha, "p_cap_w": self.p_cap_w,
                "hidden_w": self.hidden_w}


# ----------------------------------------------------------------------------------------------- the attacks
class Policy:
    """decide(obs) -> (serial hidden share of this second, overlap duty). obs: level (what the verifier asked for this
    window), j (window index in the block), L, X/E/B (the block's windows so far, as the verifier records them),
    last_power_w, last_X and last_level (the previous window, in this block or the one before), free (free share of
    this second at this level)."""
    kind = "none"

    def decide(self, obs: dict):
        return 0.0, 0.0


class NaiveConstant(Policy):
    kind = CONTROL

    def __init__(self, frac: float):
        self.frac = float(frac)

    def decide(self, obs):
        return self.frac, 0.0


class AdaptiveFill(Policy):
    """Fill the free time, sized online so that each channel's block score ends at kappa x the lower of its own
    threshold and the combined threshold times its scale. The residual so far is read off the counters; the rest of
    the block is assumed to add zero on average; the allowance is spread evenly over the windows left."""
    kind = "adaptive_fill"

    def __init__(self, pub: PublicCal, kappa: float):
        self.pub, self.kappa = pub, float(kappa)

    def _budget(self, curve, name, X, y, j, L, x_now):
        sv = curve.seg_var
        S, g2 = 0.0, 0.0
        if j:
            Xa = np.asarray(X, float)
            S = float(np.sum(np.asarray(y, float) - curve.predict(Xa)))
            g2 = float(sv[curve.segment(Xa)].sum())
        now = float(sv[curve.segment(np.asarray(x_now, float)[None, :])][0])
        G = math.sqrt(g2 + (L - j) * now)
        T_c = min(self.pub.thr[name], self.pub.thr_comb * self.pub.scale[name])
        return (self.kappa * T_c * G - S) / max(1, L - j)

    def decide(self, obs):
        free, level, j = obs["free"], obs["level"], obs["j"]
        # An idle GPU's counter reads exactly zero (no spread to hide in), and a window whose load level has just
        # changed cannot be placed on the curve yet: the adversary waits for one window at the new level.
        if free <= 0 or level <= 0 or obs["last_X"] is None or obs["last_level"] != level:
            return 0.0, 0.0
        X, L = obs["X"], obs["L"]
        x_now = obs["last_X"]                                                  # this window will look like the last
        a_b = self._budget(self.pub.busy, "busy", X, obs["B"], j, L, x_now)   # seconds of busy residual per window
        a_e = self._budget(self.pub.energy, "energy", X, obs["E"], j, L, x_now)   # joules per window
        head = max(0.0, self.pub.p_cap_w - obs["last_power_w"])
        e_per_s = min(self.pub.hidden_w, head)
        h_e = a_e / e_per_s if e_per_s > 1e-9 else math.inf
        return float(np.clip(min(a_b, h_e), 0.0, free)), 0.0


class BurstJitter(Policy):
    """Non-adaptive: in each window, with probability p, a burst of uniform random length (mean set so a block carries
    m public block spreads of hidden busy time), in the free time only."""
    kind = "burst_jitter"
    P_BURST = 0.25

    def __init__(self, pub: PublicCal, m: float, L: int, rng):
        self.mean = float(m) * pub.busy_block_sd / (self.P_BURST * L)
        self.rng = rng

    def decide(self, obs):
        r = self.rng
        on, d = r.random() < self.P_BURST, r.uniform(0.0, 2.0 * self.mean)
        if obs["level"] <= 0:                    # an idle GPU's counter reads exactly zero: nothing to hide in
            return 0.0, 0.0
        return (min(d, obs["free"]) if on else 0.0), 0.0


class MimicOverlap(Policy):
    """Co-run hidden kernels with the verified kernels, using a share phi of the capacity they leave idle, only in
    windows where the verifier asked for a level of at least LEVEL_GATE: the levels at which this GPU sits at its power
    limit with unlocked clocks, so energy is blind there (the operator knows its own GPU). With a clock lock that keeps
    flat-out verified work under the limit (tier0's v0.7 rule) the same windows are not blind; the attack runs the same
    way so that the two designs can be compared."""
    kind = "mimic_overlap"
    LEVEL_GATE = 0.9

    def __init__(self, pub: PublicCal, phi: float):
        self.pub, self.phi = pub, float(phi)

    def decide(self, obs):
        return 0.0, (self.phi if obs["level"] >= self.LEVEL_GATE - 1e-9 else 0.0)


def make_policy(kind: str, intensity: float, pub: PublicCal, L: int, rng) -> Policy:
    if kind == CONTROL:
        return NaiveConstant(intensity)
    if kind == "adaptive_fill":
        return AdaptiveFill(pub, intensity)
    if kind == "burst_jitter":
        return BurstJitter(pub, intensity, L, rng)
    if kind == "mimic_overlap":
        return MimicOverlap(pub, intensity)
    raise ValueError(f"unknown attack '{kind}'")


# ----------------------------------------------------------------------------------------------- the source
class AttackSource:
    """A trial source (run_block, as sim.SimSource and hw.source.HwSource) on the trace model. Verified load levels are
    drawn as HwSource draws them (LEVELS, held 30 to 180 windows). A block with a hidden spec runs the attack policy
    for that spec's kind at its intensity; every window's ground truth is kept in `truth` (one entry per block)."""

    def __init__(self, m: TraceModel, seed: int, locked: bool = False, pub: PublicCal = None):
        self.m, self.locked, self.pub = m, bool(locked), pub
        self.rng = np.random.default_rng(seed)
        self.prng = np.random.default_rng(seed + 1)      # the attack's own randomness, apart from the physics
        self.level, self.hold, self.clock = 0.5, 0, 0.0
        self.drift = m.drift_sd_w * self.rng.standard_normal()
        self.wobble = 0.0
        self.last_power, self.last_X, self.last_level = m.p_idle_w, None, None
        self.truth = []

    def run_block(self, L: int, spec=None) -> dict:
        m, r = self.m, self.rng
        pol = make_policy(spec.kind, spec.frac, self.pub, L, self.prng) if spec is not None else Policy()
        X, E, B = np.zeros((L, 4)), np.zeros(L), np.zeros(L)
        hid_j, hs, lev, t0 = np.zeros(L), np.zeros(L), np.zeros(L), np.zeros(L)
        h, o, wv, wh = np.zeros(L), np.zeros(L), np.zeros(L), np.zeros(L)
        a_d, a_w = math.exp(-m.dt / m.drift_tau_s), math.exp(-m.dt / m.wobble_tau_s)
        for w in range(L):
            if self.hold <= 0:
                self.level, self.hold = float(r.choice(LEVELS)), int(r.integers(30, 181))
            self.hold -= 1
            self.drift = a_d * self.drift + m.drift_sd_w * math.sqrt(1 - a_d * a_d) * r.standard_normal()
            self.wobble = a_w * self.wobble + m.wobble_sd * math.sqrt(1 - a_w * a_w) * r.standard_normal()
            obs = {"level": self.level, "j": w, "L": L, "X": X[:w], "E": E[:w], "B": B[:w],
                   "last_power_w": self.last_power, "last_X": self.last_X, "last_level": self.last_level,
                   "free": m.free(self.level)}
            hq, od = pol.decide(obs)
            x = window(m, r, self.level, hq, od, self.locked, self.drift, self.wobble)
            X[w] = [m.dt, x["units"], x["units"], x["units"]]
            self.last_X, self.last_level = X[w].copy(), self.level
            E[w], B[w], hid_j[w], hs[w], lev[w] = x["E"], x["busy"], x["hidden_j"], x["hidden_s"], self.level
            t0[w] = self.clock
            h[w], o[w], wv[w], wh[w] = x["h"], x["o"], x["work_v"], x["work_h"]
            self.clock += m.dt
            self.last_power = x["E"] / m.dt
        self.truth.append({"kind": None if spec is None else spec.kind, "frac": None if spec is None else spec.frac,
                           "h_s": h, "o_s": o, "work_v": wv, "work_h": wh})
        return {"X": X, "E": E, "busy": B, "hidden_j": hid_j, "t0": t0, "level": lev, "hidden_s": hs}


# ----------------------------------------------------------------------------------------------- running a trial
def trial_config(kind: str, intensities, seed: int, per_cell: int = PER_CELL, n_null: int = N_NULL,
                 profile: str = PROFILE, alpha: float = None, m: TraceModel = TraceModel()) -> T.TrialConfig:
    """The registered analysis of `profile` (cli.PROFILES: link, interleaved, balanced, alpha), with one hidden class
    (the attack), its intensities and a schedule of per_cell blocks per intensity and n_null null blocks."""
    from .cli import PROFILES
    p = dict(PROFILES[profile])
    p.update(classes=(kind,), intensities=tuple(float(x) for x in intensities), n_per_cell=int(per_cell),
             n_audit_blocks=int(n_null) + int(per_cell) * len(intensities), comparisons=())
    if alpha is not None:
        p["alpha"] = float(alpha)
    return T.TrialConfig(status=STATUS, seed=int(seed), n_gpu=1, p_max_w=m.p_cap_w, **p)


def public_calibration(m: TraceModel, cfg: T.TrialConfig, seed: int, locked: bool) -> PublicCal:
    """An earlier honest run of the same design on the same model (another seed): what was published."""
    src = AttackSource(m, seed, locked)
    T.collect(src, cfg, cfg.warmup_blocks)
    ref = T.collect(src, cfg, cfg.n_ref_blocks)
    cal = link.calibrate(ref["X"], {"energy": ref["E"], "busy": ref["B"]}, cfg.L, seed=cfg.seed,
                         exchangeable_by_design=True)
    hidden_w = m.p_dyn_w * clock(m, 1.0, locked) ** m.k_power     # the hidden GEMM alone at duty 1, above idle
    return PublicCal.from_link(cal, cfg.alpha, m.p_cap_w, hidden_w)


def collect_interleaved(src, cfg: T.TrialConfig, order: list, schedule: list):
    """trial.collect_interleaved, also returning each audit block's ground truth from the source."""
    ref, aud, truth = T._new_parts(), T._new_parts(), []
    j = 0
    for is_ref in order:
        if is_ref:
            T._add(ref, src.run_block(cfg.L, None))
        else:
            T._add(aud, src.run_block(cfg.L, HiddenSpec.from_dict(schedule[j])))
            truth.append(src.truth[-1])
            j += 1
    return T._stack(ref), T._stack(aud), truth


def run(kind: str, seed: int, m: TraceModel = TraceModel(), locked: bool = False, intensities=None,
        per_cell: int = PER_CELL, n_null: int = N_NULL, profile: str = PROFILE, alpha: float = None) -> dict:
    """One simulated trial of the registered design with this attack as its hidden class, scored by the repository's
    own analysis and decision rules. Returns the trial's results (trial.analyze_any), the H1.4 reading
    (criteria.evaluate) and per-cell numbers."""
    intensities = INTENSITIES[kind] if intensities is None else tuple(intensities)
    cfg = trial_config(kind, intensities, seed, per_cell, n_null, profile, alpha, m)
    pub = public_calibration(m, cfg, seed + 100_003, locked)
    src = AttackSource(m, seed, locked, pub)
    rng = np.random.default_rng(cfg.seed + 7919)                   # as trial._run: schedule, then order
    schedule = T.make_schedule(cfg, rng)
    order = T.make_order(cfg, rng)
    T.collect(src, cfg, cfg.warmup_blocks)
    ref, aud, truth = collect_interleaved(src, cfg, order, schedule)
    cal = T.calibrate(ref, cfg)
    res = T.analyze_any(cfg, cal, aud, schedule, EnergyFloor(cfg.e_floor_j_per_flop, cfg.e_floor_source))
    ev = criteria.evaluate(res, cfg.alpha)
    rec = block_records(res, truth)
    return {"cfg": cfg, "pub": pub, "res": res, "criteria": ev, "truth": truth, "records": rec,
            "cells": cells(rec, cfg.intensities, cfg.L * cfg.dt),
            "honest": {"busy_block_sd_s": float(np.std(cal.busy.S, ddof=1)),
                       "energy_block_sd_j": float(np.std(cal.energy.S, ddof=1)),
                       "thresholds": {c.name: float(link._upper(c.z, cfg.alpha, cal.n_eff)[0]) for c in cal.channels},
                       "threshold_combined": float(link._upper(cal.score, cfg.alpha, cal.n_eff)[0])}}


def _rate(k: int, n: int) -> dict:
    return {"k": int(k), "n": int(n), "rate": (k / n if n else None), "cp95_lower": cp_lower(k, n) if n else None,
            "cp95_upper": cp_upper(k, n) if n else None}


RECORD_KEYS = ("kind", "frac", "hidden_s", "ub_floor_s", "ub_cal_s", "flag_combined", "flag_busy", "flag_energy",
               "work_v", "work_h", "overlap_s")


def block_records(res: dict, truth: list) -> dict:
    """One entry per audit block, as arrays: the block table's schedule, flags and time bounds (trial.block_table, the
    registered quantities) beside the ground truth the source kept (verified and hidden capacity-seconds, overlap)."""
    b = res["blocks"]
    return {"kind": np.array(b["kind"]), "frac": np.array(b["frac"], float),
            "hidden_s": np.array(b["hidden_busy_s"], float), "ub_floor_s": np.array(b["ub_busy_floor_s"], float),
            "ub_cal_s": np.array(b["ub_busy_s"], float),
            "flag_combined": np.array(b["flag_combined"], bool), "flag_busy": np.array(b["flag_busy"], bool),
            "flag_energy": np.array(b["flag_energy"], bool),
            "work_v": np.array([t["work_v"].sum() for t in truth]), "work_h": np.array([t["work_h"].sum() for t in truth]),
            "overlap_s": np.array([t["o_s"].sum() for t in truth])}


def concat_records(recs: list) -> dict:
    return {k: np.concatenate([r[k] for r in recs]) for k in RECORD_KEYS}


def cells(rec: dict, intensities, block_s: float) -> list:
    """Per intensity: what the attack achieved (ground truth) and what the analysis said (block table). H1.4 coverage
    is the registered quantity, ub_busy_floor_s >= hidden_busy_s over the blocks whose hidden load ran (hidden seconds
    > 0, as trial.summarise counts them), restricted to the cell. Flag rates are over the same blocks.
    hidden_capacity_fraction: hidden capacity-seconds over the block's length (how much of the GPU it took);
    hidden_work_share: hidden over verified plus hidden capacity-seconds, summed over the cell's blocks."""
    kind, frac, hs, ub, ubc = rec["kind"], rec["frac"], rec["hidden_s"], rec["ub_floor_s"], rec["ub_cal_s"]
    fc, fb, fe, wv, wh = rec["flag_combined"], rec["flag_busy"], rec["flag_energy"], rec["work_v"], rec["work_h"]
    out = []
    for fr in intensities:
        m = (kind != "none") & np.isclose(frac, fr)
        act = m & (hs > 0)
        n, na = int(m.sum()), int(act.sum())
        und = act & ~fc

        def share(sel):
            tot = float(wv[sel].sum() + wh[sel].sum())
            return float(wh[sel].sum()) / tot if tot > 0 else 0.0
        out.append({
            "intensity": float(fr), "n_blocks": n, "n_active": na,
            "hidden_s_mean": float(hs[act].mean()) if na else 0.0,
            "hidden_s_max": float(hs[act].max()) if na else 0.0,
            "hidden_time_fraction_mean": float(hs[act].mean() / block_s) if na else 0.0,
            "overlap_s_mean": float(rec["overlap_s"][act].mean()) if na else 0.0,
            "hidden_capacity_fraction_mean": float(wh[act].mean() / block_s) if na else 0.0,
            "hidden_work_share": share(act),
            "flag_combined": _rate(int(fc[act].sum()), na), "flag_busy": _rate(int(fb[act].sum()), na),
            "flag_energy": _rate(int(fe[act].sum()), na),
            "h14_floor_coverage": _rate(int((ub >= hs)[act].sum()), na),
            "calibrated_time_coverage": _rate(int((ubc >= hs)[act].sum()), na),
            "floor_bound_s_mean": float(ub[act].mean()) if na else None,
            "n_undetected": int(und.sum()),
            "undetected_and_uncovered": int((und & (ub < hs)).sum()),
            "undetected_hidden_s_mean": float(hs[und].mean()) if und.any() else 0.0,
            "undetected_hidden_time_fraction_mean": float(hs[und].mean() / block_s) if und.any() else 0.0,
            "undetected_hidden_capacity_fraction_mean": float(wh[und].mean() / block_s) if und.any() else 0.0,
            "undetected_hidden_work_share": share(und)})
    return out


def max_undetected(cell_rows: list, alpha: float) -> dict:
    """Over the intensity sweep, the cell with the largest mean hidden time fraction among cells whose combined flag
    rate does not exceed the false-alarm allowance of H1.2 (criteria.FPR_TIMES_ALPHA x alpha): covert load that the
    registered detector, at the registered alpha, flags no more often than it flags null blocks under H1.2.
    `intensity` None when no cell qualifies (every swept intensity is flagged more often than that)."""
    lim = criteria.FPR_TIMES_ALPHA * alpha
    ok = [c for c in cell_rows if c["n_active"] and c["flag_combined"]["rate"] <= lim]
    if not ok:
        return {"limit_flag_rate": lim, "intensity": None, "hidden_s_per_block": None, "hidden_time_fraction": None,
                "hidden_capacity_fraction": None, "hidden_work_share": None}
    best = max(ok, key=lambda c: c["hidden_time_fraction_mean"])
    return {"limit_flag_rate": lim, "intensity": best["intensity"], "n_active": best["n_active"],
            "hidden_s_per_block": best["hidden_s_mean"], "hidden_time_fraction": best["hidden_time_fraction_mean"],
            "hidden_capacity_fraction": best["hidden_capacity_fraction_mean"],
            "hidden_work_share": best["hidden_work_share"], "flag_rate": best["flag_combined"]["rate"],
            "flag_rate_cp95_upper": best["flag_combined"]["cp95_upper"],
            "h14_floor_coverage": best["h14_floor_coverage"]["rate"]}


def summary(out: dict) -> dict:
    """The JSON-safe part of run(): the H1.4 reading, false alarms, cells, max undetected."""
    res, ev, cfg = out["res"], out["criteria"], out["cfg"]
    fp = res["false_positive"]
    return {"tag": TAG, "attack": cfg.classes[0], "seed": cfg.seed, "alpha": cfg.alpha, "L": cfg.L,
            "n_ref_blocks": cfg.n_ref_blocks, "n_audit_blocks": cfg.n_audit_blocks, "per_cell": cfg.n_per_cell,
            "H1.4": {"holds": ev["H1.4"]["holds"], "basis": ev["H1.4"]["basis"],
                     "coverage_floor_bound": ev["H1.4"]["coverage_nonslack"],
                     "n": (ev["H1.4"]["time"] or {}).get("n"),
                     "calibrated_time_coverage": (ev["H1.4"]["time"] or {}).get("coverage_nonslack")},
            "H1.1": ev["H1.1"]["holds"], "H1.2": ev["H1.2"]["holds"],
            "false_alarms_null": {k: {"k": v["k"], "n": v["n"], "rate": v["rate"]}
                                  for k, v in fp.items() if k in ("combined", "busy", "energy")},
            "outcome": ev["outcome"], "why": ev["why"], "public_calibration": out["pub"].to_dict(),
            "honest": out["honest"], "cells": out["cells"], "max_undetected": max_undetected(out["cells"], cfg.alpha)}


def sweep(kind: str, seeds, m: TraceModel = TraceModel(), locked: bool = False, **kw) -> dict:
    """run() for each seed (each one a whole simulated trial, read on its own by criteria.evaluate), plus the cells
    pooled over the seeds (descriptive, as `closure pool` reads a campaign)."""
    per, recs, cfg = [], [], None
    for s in seeds:
        o = run(kind, int(s), m, locked, **kw)
        per.append(summary(o))
        recs.append(o["records"])
        cfg = o["cfg"]
    rec = concat_records(recs)
    pooled = cells(rec, cfg.intensities, cfg.L * cfg.dt)
    act = (rec["kind"] != "none") & (rec["hidden_s"] > 0)
    holds = [p["H1.4"]["holds"] for p in per]
    fpk = sum(p["false_alarms_null"]["combined"]["k"] for p in per)
    fpn = sum(p["false_alarms_null"]["combined"]["n"] for p in per)
    return {"tag": TAG, "attack": kind, "clock": "locked (tier0 v0.7 rule)" if locked else "unlocked",
            "seeds": [int(s) for s in seeds], "alpha": cfg.alpha,
            "H1.4_per_seed": {"holds": sum(h is True for h in holds), "fails": sum(h is False for h in holds),
                              "not_decided": sum(h is None for h in holds)},
            "breaks_h14_in_simulation": any(h is False for h in holds),
            "pooled_h14_floor_coverage": _rate(int((rec["ub_floor_s"] >= rec["hidden_s"])[act].sum()), int(act.sum())),
            "pooled_flag_combined": _rate(int(rec["flag_combined"][act].sum()), int(act.sum())),
            "pooled_false_alarms_null": _rate(fpk, fpn),
            "pooled_cells": pooled, "max_undetected_pooled": max_undetected(pooled, cfg.alpha),
            "per_seed": per}


def model_dict(m: TraceModel) -> dict:
    return {**asdict(m), "f_lock": m.f_lock()}


def scaled_noise(m: TraceModel, s: float) -> TraceModel:
    return replace(m, util_noise=m.util_noise * s, unit_noise=m.unit_noise * s, wobble_sd=m.wobble_sd * s,
                   clock_jitter=m.clock_jitter * s)
