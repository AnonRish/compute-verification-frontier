"""Red-team evasions against cvf_arena_blue, and the blue counter-configuration that answers each one.

Every prover here talks to the real protocol.Verifier: the verifier checks the real labels, Merkle paths, session
binding and its deadline. What is simulated is TIME, and only time. The verifier's clock is a SimClock, and each
prover advances it by what its hardware would spend under a Device model:
  tau_seq   per label evaluation on the critical path (B2 of capacity.py);
  theta     label evaluations per second over the whole device (B4: work, however it is spread);
  lookup    per dependent read of a label held on the device;
  rtt_host  per dependent read of a label held in host memory, over the link.
Recomputing k labels whose longest dependency path is d takes max(d x tau_seq, k / theta). The Device parameters are
test inputs [SIMULATED_ONLY], not measurements of any GPU; run_h200_redteam.sh measures them on an H200
[GPU_REQUIRED_UNRUN].

The provers keep the true labels and charge the time a real one would spend recomputing or fetching them; their
answers are what a real one would send. A prover that recomputes keeps what it recomputed for the rest of the
session (the cheapest way), and takes the cheaper of recomputing on demand and rebuilding everything after the reveal.

  E1 DropFraction     drops a random fraction of labels, does not recompute: answers with wrong bytes
  E2 TailDrop         drops the last d labels (a deep chain); recomputes what a challenge needs
  E3 KeepEvery        keeps every m-th label (shallow, a large fraction); recomputes (pruning_cost.py's pruner)
  E4 ZeroStorage      keeps no label; rebuilds after the reveal (F99)
  E5 HostOffload      keeps every label in host memory; one round trip per round of dependent reads
  E6 Replay           commits with another session's binding (refused before any timing)
  E7 Scattered        drops a random fraction of labels (shallow, a small fraction); recomputes what is touched
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from cvf_arena_blue import protocol as P


class SimClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t

    def advance(self, s: float) -> None:
        if s < 0:
            raise ValueError("time does not go back")
        self.t += s


@dataclass(frozen=True)
class Device:
    tau_seq: float           # seconds per label evaluation on the critical path
    lookup: float            # seconds per dependent read of a label held on the device
    rtt_host: float          # seconds per dependent read of a label held in host memory
    theta: float             # label evaluations per second, the whole device

    def recompute_s(self, depth: int, count: int) -> float:
        return max(depth * self.tau_seq, count / self.theta) if count else 0.0


# ------------------------------------------------------------------------------------------------ provers
def _rounds(out: list, chained: bool) -> list:
    """The labels each round of dependent reads needs: one round per challenge when chained, else one in all."""
    per = [[a["node"], *map(int, a["parents"])] for a in out]
    return per if chained else [[x for r in per for x in r]]


class Timed(P.HonestProver):
    """The honest prover, charging one device lookup per round of dependent reads."""

    def __init__(self, start: dict, dev: Device, clock: SimClock, **kw):
        super().__init__(start, **kw)
        self.dev, self.clock = dev, clock

    def read_s(self) -> float:
        return self.dev.lookup

    def answer(self, reveal: dict) -> list:
        out = super().answer(reveal)
        self.clock.advance(self.read_s() * len(_rounds(out, reveal.get("chained") is True)))
        return out


class HostOffload(Timed):
    def read_s(self) -> float:
        return self.dev.rtt_host


class Recomputing(Timed):
    """Keeps the labels for which kept(v) holds. On demand: for each round it recomputes, in parallel, the missing
    labels the round needs and has not recomputed earlier in the session, and keeps them. A tail drop therefore
    pays tau_seq x the deepest tail position touched so far, not once per touch, and a scattered drop pays about one
    tau_seq per touched round. Up front: every missing label right after the reveal, then answers from memory."""

    def __init__(self, start: dict, dev: Device, clock: SimClock, kept, **kw):
        super().__init__(start, dev, clock, **kw)
        self.kept = kept
        self.ptab = [P.parents(self.seed, self.n, v) for v in range(self.n)]
        self.depth = [0] * self.n
        for v in range(self.n):
            if not kept(v):
                self.depth[v] = 1 + max((self.depth[p] for p in self.ptab[v]), default=0)
        self.missing = sum(1 for d in self.depth if d)
        self.seen: set = set()

    def _fresh(self, nodes: list, have: set) -> tuple:
        """(longest path, count) of the missing labels not in `have` that `nodes` need; they join `have`."""
        d = {}
        for u in nodes:
            stack = [u]
            while stack:
                x = stack[-1]
                if x in d:
                    stack.pop()
                    continue
                if self.kept(x) or x in have:
                    d[x] = 0
                    stack.pop()
                    continue
                todo = [p for p in self.ptab[x] if p not in d]
                if todo:
                    stack.extend(todo)
                    continue
                d[x] = 1 + max((d[p] for p in self.ptab[x]), default=0)
                stack.pop()
        fresh = [x for x, dx in d.items() if dx > 0]
        have.update(fresh)
        return max(d[u] for u in nodes), len(fresh)

    def answer(self, reveal: dict) -> list:
        out = P.HonestProver.answer(self, reveal)
        rounds = _rounds(out, reveal.get("chained") is True)
        self.seen = {x for r in rounds for x in r}               # every label the answers read (for the tests)
        have: set = set()
        on_demand = sum(self.dev.lookup + self.dev.recompute_s(*self._fresh(r, have)) for r in rounds)
        upfront = self.dev.recompute_s(max(self.depth), self.missing) + len(rounds) * self.dev.lookup
        self.clock.advance(min(on_demand, upfront))
        return out

    @property
    def reclaimed(self) -> float:
        return self.missing / self.n


def tail_drop(start, dev, clock, d: int, **kw) -> Recomputing:
    n = 1 << int(start["k_log2"])
    return Recomputing(start, dev, clock, lambda v: v < n - d, **kw)


def keep_every(start, dev, clock, m: int, **kw) -> Recomputing:
    return Recomputing(start, dev, clock, lambda v: v % m == 0, **kw)


def zero_storage(start, dev, clock, **kw) -> Recomputing:
    return Recomputing(start, dev, clock, lambda v: False, **kw)


def scattered(start, dev, clock, frac: float, rng: random.Random, **kw) -> Recomputing:
    n = 1 << int(start["k_log2"])
    gone = {v for v in range(n) if rng.random() < frac}
    return Recomputing(start, dev, clock, lambda v: v not in gone, **kw)


class DropFraction(P.HonestProver):
    """Missing labels are answered with random bytes (no recomputation, no time). B1: it passes with probability
    (1 - f_eff)^q."""

    def __init__(self, start: dict, frac: float, rng: random.Random, **kw):
        super().__init__(start, **kw)
        self.missing = {v for v in range(self.n) if rng.random() < frac}
        self._rng = rng

    def get_label(self, v: int) -> tuple:
        return (self._rng.randbytes(32) if v in self.missing else self.labels[v]), 0


# ------------------------------------------------------------------------------------------------ blue counter-config
@dataclass(frozen=True)
class Target:
    """What the blue team asks for. reclaim_max: the largest fraction of label memory a prover may reclaim and still
    answer in time; drop_min: the smallest fraction of missing labels B1 must catch without recomputation;
    detect_bits: every evasion passes with probability at most 2^-detect_bits; margin: honest timing noise allowed,
    as a fraction of the honest answer time; safety: how far past the room the cheapest evasion must land."""
    reclaim_max: float = 0.01
    drop_min: float = 0.01
    detect_bits: int = 40
    margin: float = 0.05
    safety: float = 2.0


def counter_config(dev: Device, target: Target = Target()) -> dict:
    """Verifier settings that reject E1-E7 on a device with these timings, or ValueError where no timing rule can.

    - chained challenges, so that offload pays one round trip per challenge (E5) and recomputation is sequential;
    - deadline = honest answer time (q lookups) + room, room = margin x honest; R = room / tau_seq labels.
    - E5: offload answers in q x rtt_host. The room grows with q, so no q helps; only rtt_host > lookup x (1 +
      safety x margin) does. Otherwise: ValueError.
    - E7 (B7): a scattered drop of a fraction f costs one tau_seq per round that touches it, and a round touches
      it with probability at least f, so at least about q x f x tau_seq in all, against room = margin x q x lookup. Timing sees it only if f >= safety x margin x lookup / tau_seq.
      If reclaim_max is below that, labels are too cheap next to a lookup: ValueError, naming the tau_seq needed
      (an iterated label). q is then large enough that the touches (binomial, mean q f) fall below mean / safety
      with probability at most 2^-detect_bits (Chernoff: exp(-q f (1 - 1/safety)^2 / 2)).
    - E2 (B4, depth): n large enough that R < reclaim_max x n / safety, so a tail of reclaim_max x n labels reaches
      past R; q large enough that some challenge lands past R, else every challenge misses a fraction at least
      reclaim_max (1 - 1/safety) of the nodes: probability (1 - reclaim_max (1 - 1/safety))^q.
    - E3, E4, E7 up front (B4, work): n large enough that rebuilding reclaim_max x n labels at theta overruns the
      room by safety: n x reclaim_max > safety x theta x room.
    - E1 (B1): q covers drop_min as well."""
    m, s, f, bits = target.margin, target.safety, target.reclaim_max, target.detect_bits
    if dev.rtt_host <= dev.lookup * (1 + s * m):
        raise ValueError("host memory is about as fast as device memory: no timing rule separates offload")
    tau_needed = s * m * dev.lookup / f
    if dev.tau_seq < tau_needed:
        raise ValueError(f"a label is too cheap next to a lookup: scattered reclaim below {s * m * dev.lookup / dev.tau_seq:.3g} "
                         f"is invisible to timing; reclaim_max {f} needs tau_seq >= {tau_needed:.3g} s (an iterated label)")
    ln2b = bits * math.log(2)
    q = max(math.ceil(ln2b / -math.log1p(-target.drop_min)),                                 # B1
            math.ceil(ln2b / -math.log1p(-f * (1 - 1 / s))),                                 # B4, touches past R
            math.ceil(2 * ln2b / (f * (1 - 1 / s) ** 2)))                                    # B7, Chernoff
    honest = q * dev.lookup
    room = m * honest
    k = 2
    while not ((1 << k) * f * dev.tau_seq > s * room and (1 << k) * f > s * dev.theta * room):
        k += 1
    return {"k_log2": k, "n_challenges": q, "chained": True, "allowance_s": honest, "room_s": room,
            "deadline_s": honest + room, "recompute_labels_in_room": room / dev.tau_seq,
            "derived_from": {"target": target.__dict__, "device": dev.__dict__}}


def verifier_for(cfg: dict, clock: SimClock) -> P.Verifier:
    """A protocol.Verifier with the counter-config: deadline = allowance + deadline_hashes x hash_s is set to
    honest answer time + room by taking hash_s = room and deadline_hashes = 1."""
    return P.Verifier(k_log2=cfg["k_log2"], n_challenges=cfg["n_challenges"], chained=cfg["chained"],
                      allowance_s=cfg["allowance_s"], deadline_hashes=1, hash_s=cfg["room_s"], clock=clock)
