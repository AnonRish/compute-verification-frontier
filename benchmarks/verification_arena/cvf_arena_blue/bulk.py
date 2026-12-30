"""The bulk check: was this much memory really on the device when the challenge came? Reference, verifier and bound.

BULK.md has the design, the bound's derivation, its assumptions and what it does not show. In short, for one device:
  1. Fill (not timed). The verifier draws a seed. The prover fills its arena with slow labels: label i is SHA-256
     applied `cost` times, first to ("cvf slow v1", seed, i), 32 bytes each, kept in order.
  2. Challenge (timed). At a moment the prover cannot predict, the verifier sends a fresh nonce and starts its clock.
     The prover runs `walks` walks over the whole arena. Walk j starts from SHA-256("cvf walk v1", nonce, j). Each of
     its `steps` steps reads one granule, at the address its state gives, and folds every word of it into the state, in
     32 lanes (one GPU warp a walk). The answer is each walk's last state, 8 bytes.
  3. Check (not timed). After the answer the verifier picks `sample` walks at random and repeats them, rebuilding every
     label they read from the seed. It needs no copy of the memory and no GPU.

An answer in time whose sampled walks are all right gives `missing_at_most`: an upper bound on the share of the arena
that was not in the device's memory when the nonce arrived. It does not depend on how the prover cheats, only on how
fast anything off the device can supply the missing bytes: the link, processors that hold them, and hashing.

cvf_arena_core.h computes the same bytes in C++ for the CPU path and the CUDA kernels; the tests compare them.
"""
from __future__ import annotations

import hashlib
import math
import os
import random
import struct
import time
from dataclasses import dataclass, field

SLOW, WALK = b"cvf slow v1", b"cvf walk v1"
LABEL_BYTES, LANES, MASK = 32, 32, (1 << 64) - 1
GOLD, LANE = 0x9E3779B97F4A7C15, 0xD6E8FEB86659FD93


def slow_label(seed: bytes, i: int, cost: int) -> bytes:
    d = hashlib.sha256(SLOW + seed + i.to_bytes(8, "big")).digest()
    for _ in range(cost - 1):
        d = hashlib.sha256(d).digest()
    return d


def walk_start(nonce: bytes, j: int) -> int:
    return int.from_bytes(hashlib.sha256(WALK + nonce + j.to_bytes(8, "big")).digest()[:8], "big")


def mix(s: int, w: int) -> int:
    s ^= w
    return ((s << 23 | s >> 41) & MASK) * GOLD & MASK


def step(s: int, words) -> int:
    """One step over a granule (a sequence of 8-byte words, a multiple of 32)."""
    x = a = 0
    for lane in range(LANES):
        u = (s + (lane + 1) * LANE) & MASK
        for w in words[lane::LANES]:
            u = mix(u, w)
        x ^= u
        a = (a + u) & MASK
    return mix(mix(s, x), a)


@dataclass(frozen=True)
class Spec:
    """A session's public parameters."""
    arena_bytes: int
    steps: int
    walks: int = 1 << 13
    granule_bytes: int = 4096
    cost: int = 64

    def __post_init__(self):
        if self.granule_bytes < 256 or self.granule_bytes % 256 or self.arena_bytes % self.granule_bytes:
            raise ValueError("a granule is a multiple of 256 bytes, and the arena a whole number of granules")
        if min(self.arena_bytes, self.steps, self.walks, self.cost) < 1:
            raise ValueError("arena_bytes, steps, walks and cost must be positive")

    @property
    def granules(self) -> int:
        return self.arena_bytes // self.granule_bytes

    @property
    def words(self) -> int:
        return self.granule_bytes // 8

    @property
    def reads(self) -> int:
        return self.walks * self.steps


def spec_for(arena_bytes: int, read_share: float = 0.25, **kw) -> Spec:
    """A spec whose answer reads about read_share of the arena's bytes."""
    s = Spec(arena_bytes, 1, **kw)
    return Spec(arena_bytes, max(1, round(read_share * s.granules / s.walks)), **kw)


def granule_words(seed: bytes, g: int, spec: Spec) -> tuple:
    per = spec.granule_bytes // LABEL_BYTES
    return struct.unpack(f"<{spec.words}Q", b"".join(slow_label(seed, g * per + i, spec.cost) for i in range(per)))


def granule_index(s: int, granules: int) -> int:
    return s * granules >> 64


def run_walk(nonce: bytes, j: int, spec: Spec, read) -> int:
    """Walk j; read(g) returns granule g's words."""
    s = walk_start(nonce, j)
    for _ in range(spec.steps):
        s = step(s, read(granule_index(s, spec.granules)))
    return s


def walk_granules(nonce: bytes, j: int, spec: Spec, read) -> list:
    """The granules walk j reads, in order."""
    s, out = walk_start(nonce, j), []
    for _ in range(spec.steps):
        out.append(granule_index(s, spec.granules))
        s = step(s, read(out[-1]))
    return out


@dataclass
class Verifier:
    spec: Spec
    deadline_s: float
    sample: int = 64
    seed: bytes = field(default_factory=lambda: os.urandom(32))
    clock: object = time.perf_counter
    _open: tuple | None = field(default=None, repr=False)

    def challenge(self, nonce: bytes | None = None) -> bytes:
        nonce = nonce or os.urandom(32)
        self._open = (nonce, self.clock())
        return nonce

    def check(self, states, recompute=None) -> dict:
        """states: each walk's last state. recompute(nonce, j) -> the right state; the default is this reference."""
        now = self.clock()
        if self._open is None:
            return {"accept": False, "problems": ["no open challenge"], "elapsed_s": None, "sampled": []}
        (nonce, t0), self._open = self._open, None
        elapsed, problems, picks = now - t0, [], []
        if elapsed > self.deadline_s:
            problems.append(f"answered in {elapsed:.4f} s > deadline {self.deadline_s:.4f} s")
        if len(states) != self.spec.walks:
            problems.append(f"{len(states)} states for {self.spec.walks} walks")
        else:
            redo = recompute or (lambda n, j: run_walk(n, j, self.spec, lambda g: granule_words(self.seed, g, self.spec)))
            picks = random.SystemRandom().sample(range(self.spec.walks), min(self.sample, self.spec.walks))
            bad = [j for j in picks if redo(nonce, j) != int(states[j]) & MASK]
            if bad:
                problems.append(f"{len(bad)} of {len(picks)} sampled walks are wrong, for example walk {bad[0]}")
        return {"accept": not problems, "problems": problems, "elapsed_s": elapsed, "sampled": picks}


# ------------------------------------------------------------------------------------------------ the bound
def wrong_walks_at_most(sample: int, pass_probability: float) -> float:
    """A prover with a larger share of wrong walks passes `sample` checks with less than pass_probability."""
    return 1.0 - pass_probability ** (1.0 / sample)


def deadline(honest_s, margin: float = 0.05, allowance_s: float = 0.0) -> float:
    """The answer time the verifier allows: the slowest honest answer measured, plus a margin and a fixed allowance
    for getting the nonce in and the answer out (zero when both clocks are the device's own)."""
    return max(honest_s) * (1.0 + margin) + allowance_s


def kl(a: float, p: float) -> float:
    """Relative entropy of Bernoulli(a) from Bernoulli(p)."""
    out = 0.0
    if a > 0.0:
        out += a * math.log(a / p)
    if a < 1.0:
        out += (1.0 - a) * math.log((1.0 - a) / (1.0 - p))
    return out


def binomial_tail(p: float, trials: int, log_inv: float, upper: bool) -> float:
    """A share x with P(Binomial(trials, p) / trials beyond x) <= exp(-log_inv), by Chernoff: trials * kl(x, p) >=
    log_inv, x below p for the lower tail and above it for the upper."""
    if p >= 1.0:
        return 1.0
    lo, hi = (p, 1.0) if upper else (0.0, p)
    if upper and trials * kl(1.0, p) < log_inv:
        return 1.0
    if not upper and trials * kl(0.0, p) < log_inv:
        return 0.0
    for _ in range(60):
        mid = (lo + hi) / 2
        far = trials * kl(mid, p) >= log_inv
        if upper:
            lo, hi = (lo, mid) if far else (mid, hi)
        else:
            lo, hi = (mid, hi) if far else (lo, mid)
    return hi if upper else lo


def missing_at_most(spec: Spec, deadline_s: float, link_bps: float, host_bps: float, regen_bps: float, *,
                    cache_bytes: float = 0.0, devices: int = 1, sample: int = 64, pass_probability: float = 0.01,
                    error: float = 1e-9) -> dict:
    """The largest share of the arena that can have been missing from the device when the nonce arrived. A prover
    missing more passes with probability below pass_probability + error.

    Off the device, missing bytes can come in over the device's link (link_bps), be read by processors that hold them and
    fold them into a walk (host_bps: every such processor's read bandwidth, shared by the `devices` devices challenged at
    the same moment), be hashed again (regen_bps, on and off the device), or sit in caches off the device that are read
    faster than host_bps (cache_bytes, a capacity, not a rate). A granule supplied once may be read again, so the supply is
    in distinct granules: `supplied`.

    Against it: a walk the prover gets right needs every granule it reads (BULK.md, assumption 2). Every read's address
    is uniform and independent of what is missing. D, the number of distinct missing granules that all the walks read,
    is at least E[D] - sqrt(n ln(3 / error) / 2) by McDiarmid (one read changes D by at most 1). The prover may get up to
    `dropped` walks wrong (more fail the sample with probability above 1 - pass_probability). Whichever walks it drops,
    each removes at most `walk_hi` missing reads, a Chernoff bound for every walk at once, so the walks it gets right read
    at least needed(rho) = E[D] - slack - dropped * walk_hi distinct missing granules. The answer is the largest rho with
    needed(rho) <= supplied, found on a grid and refined by bisection, so it holds where needed is not monotone."""
    if min(deadline_s, link_bps, host_bps, regen_bps, cache_bytes) < 0 or devices < 1:
        raise ValueError("rates, the deadline and cache_bytes cannot be negative; devices >= 1")
    supplied = ((link_bps + host_bps / devices + regen_bps) * deadline_s + cache_bytes) / spec.granule_bytes
    dropped = math.floor(wrong_walks_at_most(sample, pass_probability) * spec.walks)
    n, s, G = spec.reads, spec.steps, spec.granules
    hit = -math.expm1(n * math.log1p(-1.0 / G)) if G > 1 else 1.0         # P(a given granule is read at least once)
    slack = math.sqrt(n * math.log(3 / error) / 2)
    walk_log = math.log(3 * spec.walks / error)

    def needed(rho: float) -> float:
        if rho <= 0.0:
            return 0.0
        walk_hi = s * binomial_tail(min(rho, 1.0), s, walk_log, upper=True)
        return max(0.0, rho * G * hit - slack - dropped * walk_hi)

    grid = [i / 1000 for i in range(1001)]
    ok = [r for r in grid if needed(r) <= supplied]
    lo = max(ok)
    if lo >= 1.0:
        hi = 1.0
    else:
        hi = lo + 1e-3
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if needed(mid) <= supplied else (lo, mid)
    return {"missing_at_most": hi, "resident_bytes_at_least": (1.0 - hi) * spec.arena_bytes, "deadline_s": deadline_s,
            "supplied_granules": supplied, "dropped_walks_at_most": dropped, "sample": sample,
            "pass_probability": pass_probability, "error": error, "devices": devices, "link_bps": link_bps,
            "host_bps": host_bps, "regen_bps": regen_bps, "cache_bytes": cache_bytes, "needed": needed}
