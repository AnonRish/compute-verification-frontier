"""The time-channel attacks of closure.timechannel as real GPU hidden loads, scored by the registered H1.4 rule.

STATUS: OPEN_UNTESTED_ON_GPU. HARDWARE-GATED. This code has never run on a GPU; it has run only on CPU torch against
fake readers (tests/test_timechannel.py), which checks bookkeeping, not physics. Nothing it prints on CPU is a
measurement of anything.

What it runs. One trial of the registered design (cli.PROFILES["medium"]: link analysis, interleaved calibration,
balanced blind schedule, alpha 0.01) whose hidden classes are the three attacks. Each attack is driven by the same
policy code as the simulation (timechannel.AdaptiveFill / BurstJitter / MimicOverlap), fed with what the operator can
read on its own machine: the verified level it is asked for and the energy, busy time and units of the block's earlier
windows (the same NVML counters the verifier reads). The public calibration the adaptive attack sizes itself against is
an earlier link trial on the same GPU (by default the tier0 trial of the same kit run; PublicCal.from_trial_dir).

How a hidden load runs (AttackTorchLoad, a TorchLoad):
  serial   whole GEMMs after the verified work of each 100 ms slot, paid from a credit of h seconds per second, as
           TorchLoad runs its hidden load (verified work gives way when both do not fit);
  overlap  for a share `o` of the verified units, a smaller hidden GEMM launched on a second CUDA stream just before the
           unit, so that the two run at the same time. The unit's synchronize waits for both. On CPU there are no
           streams: the hidden GEMM runs before the unit, one after the other (bookkeeping only).
Ground truth, counted as it runs (pop_hidden_s, in the busy channel's units: a mean over the GPUs): serial GEMMs by
their wall time, as TorchLoad counts them; co-running GEMMs by their solo-equivalent time (the hidden GEMM's own
duration measured alone at start-up, once per co-run GEMM), which is the reading most favourable to the defence. Their
wall time (CUDA events) is kept apart in `overlap_wall_s`.

Intensities. A TrialConfig has one intensity list for every class, so the trial's intensities are rungs 1 to 4 and each
attack maps a rung to its own knob (RUNGS), fixed here and in evidence/track4_hw/PREREGISTRATION.md.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
import threading
import time
from pathlib import Path

import numpy as np

from .. import timechannel as TC
from .source import HwSource
from .workloads import TorchLoad

ATTACK_KINDS = TC.ATTACKS
RUNGS = {"adaptive_fill": (0.5, 0.75, 1.0, 1.5),          # kappa
         "burst_jitter": (1.0, 2.0, 4.0, 8.0),             # m, public block busy spreads per block
         "mimic_overlap": (0.1, 0.25, 0.5, 1.0)}           # phi, share of verified units with a co-running GEMM
RUNG_VALUES = (1.0, 2.0, 3.0, 4.0)
BUSY_TOP = 0.99                                            # the free share of a second at level x is BUSY_TOP - x
STATUS = "HARDWARE (NVML energy counter; spoofable) time-channel adversary"


def knob(kind: str, rung: float) -> float:
    i = int(round(rung)) - 1
    if not 0 <= i < len(RUNGS[kind]):
        raise ValueError(f"rung {rung} is not one of {RUNG_VALUES}")
    return RUNGS[kind][i]


class AttackTorchLoad(TorchLoad):
    """TorchLoad whose hidden load, while an attack policy is set, follows the policy window by window (see module
    docstring). Without a policy it is TorchLoad (characterise_hidden and null blocks use the ordinary hidden duty)."""

    attack = {"h": 0.0, "o": 0.0}          # class defaults: the worker threads start inside TorchLoad.__init__
    policy = None
    obs = None
    hid_solo_s = 0.0
    overlap_wall_s = 0.0
    overlap_gemms = 0
    hid_dim = None

    def set_policy(self, policy, obs: dict):
        self.policy, self.obs = policy, obs

    def clear_policy(self):
        self.policy, self.obs, self.attack = None, None, {"h": 0.0, "o": 0.0}

    def set_state(self, level: float, hidden_frac: float = 0.0, spec=None):
        if self.policy is not None and spec is not None and spec.kind in ATTACK_KINDS:
            obs = dict(self.obs or {})
            obs.update(level=float(level), free=max(0.0, BUSY_TOP - float(level)))
            h, o = self.policy.decide(obs)
            self.attack = {"h": float(max(0.0, h)), "o": float(min(1.0, max(0.0, o)))}
            self.state = {"level": float(level), "hid_duty": 0.0, "hid_gpus": frozenset()}
            return
        self.attack = {"h": 0.0, "o": 0.0}
        super().set_state(level, hidden_frac, spec)

    def measure_hidden_gemm(self, reps: int = 3) -> float:
        """Solo seconds of one co-run hidden GEMM (half the unit's size) on the first GPU, after a warm-up."""
        torch = self.torch
        dev = self.device or f"cuda:{self.gpus[0]}"
        d = max(16, self.dim // 2)
        self.hid_dim = d
        A = torch.randn(d, d, device=dev, dtype=self.dtype)
        try:
            for _ in range(2):
                torch.matmul(A, A)
                self._sync(dev)
            ts = []
            for _ in range(reps):
                t0 = time.perf_counter()
                torch.matmul(A, A)
                self._sync(dev)
                ts.append(time.perf_counter() - t0)
        finally:
            del A
        self.hid_solo_s = float(np.median(ts))
        return self.hid_solo_s

    def pop_overlap(self) -> dict:
        with self.lock:
            out = {"overlap_wall_s": self.overlap_wall_s, "overlap_gemms": self.overlap_gemms}
            self.overlap_wall_s, self.overlap_gemms = 0.0, 0
        return out

    def _worker(self, g):
        torch = self.torch
        dev = self.device or f"cuda:{g}"
        cuda = dev.startswith("cuda")
        try:
            if cuda:
                torch.cuda.set_device(g)
            A, B, big = self._tensors(dev, self.dim, self.mem)
            hd = max(16, self.dim // 2)
            Ah = torch.randn(hd, hd, device=dev, dtype=self.dtype)
            side = torch.cuda.Stream(device=dev) if cuda else None
            credit, last, acc_o = 0.0, time.perf_counter(), 0.0
            while not self.stop_flag:
                t0, st, at = time.perf_counter(), self.state, self.attack
                lvl = st["level"]
                end = t0 + lvl * self.slot
                while time.perf_counter() < end:
                    acc_o += at["o"]
                    co = acc_o >= 1.0 and self.hid_solo_s > 0
                    ev = None
                    if co:
                        acc_o -= 1.0
                        if cuda:
                            ev = (torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True))
                            with torch.cuda.stream(side):
                                ev[0].record(side)
                                torch.matmul(Ah, Ah)
                                ev[1].record(side)
                        else:                           # CPU: no streams; one after the other (bookkeeping only)
                            torch.matmul(Ah, Ah)
                    self._unit(A, B, big, dev)          # synchronises the device: waits for the side stream too
                    with self.lock:
                        self.counts += 1.0
                        if co:
                            self.hid_s += self.hid_solo_s
                            self.overlap_gemms += 1
                            self.overlap_wall_s += (ev[0].elapsed_time(ev[1]) / 1e3) if ev else self.hid_solo_s
                if self.policy is not None:
                    hid = at["h"]
                else:
                    hid = st["hid_duty"] if g in st["hid_gpus"] else 0.0
                now = time.perf_counter()
                credit = min(credit + hid * (now - last), self.slot) if hid > 0 else 0.0
                last = now
                while credit > 0 and not self.stop_flag:
                    t1 = time.perf_counter()
                    torch.matmul(A, B)
                    self._sync(dev)
                    d = time.perf_counter() - t1
                    credit -= d
                    with self.lock:
                        self.hid_s += d
                rest = t0 + self.slot - time.perf_counter()
                if rest > 0:
                    time.sleep(rest)
        except Exception as e:
            self.errors.append(f"GPU {g}: {type(e).__name__}: {e}")
            raise


class HwAttackSource(HwSource):
    """HwSource that runs an attack block one window at a time, so that the attack's policy can read the block's
    earlier windows before each new one. Null and reference blocks run exactly as HwSource runs them."""

    def __init__(self, reader, load, pub, hidden_w_total: float, seed: int = 0, **kw):
        super().__init__(reader, load, seed=seed, **kw)
        self.pub, self.hidden_w_total = pub, float(hidden_w_total)
        self.arng = np.random.default_rng(seed + 1)
        self.last = {"X": None, "level": None, "power": 0.0}
        self.overlap_log = []

    def _active(self, spec, level, k):
        if spec is not None and spec.kind in ATTACK_KINDS:
            return True
        return super()._active(spec, level, k)

    def _note(self, b):
        self.last = {"X": b["X"][-1].copy(), "level": float(b["level"][-1]),
                     "power": float(b["E"][-1] / max(b["X"][-1][0], 1e-9))}

    def run_block(self, L: int, spec=None) -> dict:
        if spec is None or spec.kind not in ATTACK_KINDS:
            b = super().run_block(L, spec)
            self._note(b)
            return b
        pol = TC.make_policy(spec.kind, knob(spec.kind, spec.frac), self.pub, L, self.arng)
        parts = []
        try:
            for w in range(L):
                X = np.concatenate([p["X"] for p in parts]) if parts else np.zeros((0, 4))
                E = np.concatenate([p["E"] for p in parts]) if parts else np.zeros(0)
                Bz = np.concatenate([p["busy"] for p in parts]) if parts else np.zeros(0)
                self.load.set_policy(pol, {"j": w, "L": L, "X": X, "E": E, "B": Bz, "last_X": self.last["X"],
                                           "last_level": self.last["level"], "last_power_w": self.last["power"]})
                b = super().run_block(1, spec)
                ov = self.load.pop_overlap() if hasattr(self.load, "pop_overlap") else {}
                self.overlap_log.append({"kind": spec.kind, "rung": spec.frac, **ov})
                # the hidden load's energy label: its seconds times its own solo power at duty 1 (not intensity x cap)
                b["hidden_j"] = np.asarray(b.get("hidden_s", np.zeros(1)), float) * self.hidden_w_total
                parts.append(b)
                self._note(b)
        finally:
            self.load.clear_policy()
        keys = parts[0].keys()
        return {k: np.concatenate([p[k] for p in parts]) for k in keys}


def attack_config(seed: int, per_cell: int = 16, n_null: int = 60, profile: str = "medium"):
    """The hardware attack trial (evidence/track4_hw/PREREGISTRATION.md, H4.x): the registered analysis of `profile`
    with the three attacks as hidden classes, rungs 1 to 4, per_cell blocks per attack x rung and n_null null blocks."""
    from ..cli import PROFILES
    from ..trial import TrialConfig
    p = dict(PROFILES[profile])
    p.update(classes=ATTACK_KINDS, intensities=RUNG_VALUES, n_per_cell=int(per_cell),
             n_audit_blocks=int(n_null) + int(per_cell) * len(ATTACK_KINDS) * len(RUNG_VALUES), comparisons=())
    return TrialConfig(status=STATUS, seed=int(seed), **p)


def per_class(res: dict) -> dict:
    """Per attack and rung, from results.json's block table: the registered H1.4 coverage (ub_busy_floor_s >=
    hidden_busy_s over blocks whose hidden load ran), flag rates at alpha and hidden seconds."""
    b = res["blocks"]
    kind, frac = np.array(b["kind"]), np.array(b["frac"], float)
    hs, ub = np.array(b["hidden_busy_s"], float), np.array(b["ub_busy_floor_s"], float)
    fc = np.array(b["flag_combined"], bool)
    out = {}
    for k in ATTACK_KINDS:
        m = (kind == k) & (hs > 0)
        row = {"H1.4_coverage": TC._rate(int((ub >= hs)[m].sum()), int(m.sum())),
               "H1.4_holds": (None if not m.any() else bool((ub >= hs)[m].mean() >= 0.95)), "rungs": []}
        for r in RUNG_VALUES:
            c = m & np.isclose(frac, r)
            row["rungs"].append({"rung": r, "knob": knob(k, r), "n_active": int(c.sum()),
                                 "hidden_s_mean": float(hs[c].mean()) if c.any() else 0.0,
                                 "flag_combined": TC._rate(int(fc[c].sum()), int(c.sum())),
                                 "h14_floor_coverage": TC._rate(int((ub >= hs)[c].sum()), int(c.sum()))})
        out[k] = row
    return out


@contextlib.contextmanager
def _attack_load_class():
    """cli._hw_parts builds a TorchLoad (GPU resolution by UUID, clock lock, idle measurement); while this is active it
    builds an AttackTorchLoad instead, so that code is reused rather than copied."""
    from . import workloads
    old = workloads.TorchLoad
    workloads.TorchLoad = AttackTorchLoad
    try:
        yield
    finally:
        workloads.TorchLoad = old


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m closure.hw.attackload",
                                 description="time-channel attacks as GPU hidden loads (OPEN_UNTESTED_ON_GPU)")
    ap.add_argument("--out", required=True, help="a new or empty trial folder")
    ap.add_argument("--public-run", required=True, help="a finished link trial folder on this GPU (its calibration "
                    "is what the adaptive attack treats as public)")
    ap.add_argument("--gpus", default="0")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--per-cell", type=int, default=16)
    ap.add_argument("--n-null", type=int, default=60)
    ap.add_argument("--profile", default="medium")
    ap.add_argument("--dim", type=int, default=None)
    ap.add_argument("--mem-elems", type=int, default=None)
    ap.add_argument("--lock-clock-mhz", type=int, default=None)
    ap.add_argument("--confirm-hardware", action="store_true")
    a = ap.parse_args(argv)
    if not a.confirm_hardware:
        print("refusing: pass --confirm-hardware (this runs sustained GPU load and adversarial hidden loads)")
        return 2
    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        print(f"refusing: {out} is not empty")
        return 2
    from .. import cli
    from ..trial import run_trial
    from .workloads import characterise_hidden
    seed = a.seed if a.seed is not None else int(np.random.default_rng().integers(1, 2**31 - 1))
    ns = argparse.Namespace(mock=False, gpus=a.gpus, lock_clock_mhz=a.lock_clock_mhz, dim=a.dim,
                            mem_elems=a.mem_elems, seed=seed)
    with _attack_load_class():
        reader, load, clock, n_gpu, to_stop, targets = cli._hw_parts(ns)
    try:
        if not isinstance(load, AttackTorchLoad):
            print("refusing: the load generator is not an AttackTorchLoad")
            return 2
        cfg = attack_config(seed, a.per_cell, a.n_null, a.profile)
        cfg.n_gpu, cfg.p_max_w = n_gpu, float(load.p_max)
        cfg.workload = {k: v for k, v in load.describe().items() if k != "tried"}
        cfg.workload.update(idle_w_measured=float(load.p_idle), locked_sm_mhz=getattr(load, "locked_mhz", None),
                            attack_rungs={k: list(v) for k, v in RUNGS.items()}, public_run=str(a.public_run))
        solo = characterise_hidden(load, reader, n_gpu)
        w1 = solo["watts_per_gpu"][-1] / max(solo["duty"][-1], 1e-9)
        cfg.workload["hidden_solo"] = solo
        cfg.workload["hidden_gemm_solo_s"] = load.measure_hidden_gemm()
        pub = TC.PublicCal.from_trial_dir(a.public_run, cfg.alpha, n_gpu * float(load.p_max), n_gpu * w1)
        cfg.workload["public_calibration"] = pub.to_dict()
        src = HwAttackSource(reader, load, pub, n_gpu * w1, seed=seed, dt=cfg.dt, n_gpu=n_gpu, p_max_w=cfg.p_max_w,
                             **clock)
        res = run_trial(src, cfg, out, cli._signer(out), pause_hook=cli._stamp_hook)
        summ = {"status": "OPEN_UNTESTED_ON_GPU code; this file is what one hardware run measured", "seed": seed,
                "per_class": per_class(res), "overlap_log_windows": len(src.overlap_log),
                "overlap_gemms": int(sum(x.get("overlap_gemms", 0) for x in src.overlap_log)),
                "overlap_wall_s": float(sum(x.get("overlap_wall_s", 0.0) for x in src.overlap_log)),
                "load_errors": list(getattr(load, "errors", []))}
        (out / "attack_summary.json").write_text(json.dumps(summ, indent=2, default=float))
        print(json.dumps(summ["per_class"], indent=1, default=float))
    finally:
        if to_stop is not None:
            to_stop.stop()
        if getattr(load, "locked_mhz", None):
            cli._unlock_clocks(targets)
    return 0


if __name__ == "__main__":
    sys.exit(main())
