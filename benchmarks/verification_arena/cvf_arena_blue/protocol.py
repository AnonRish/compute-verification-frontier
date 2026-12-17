"""CPU reference of a commit-then-reveal memory challenge over a DRSample+BRG labelling.

A candidate for VerificationArena's "challenge function" mini-arena (its README, Future Work). Not a GPU scheme: it
fixes the message order and the checks, and measures a cheater's cost in hash evaluations, not seconds.

Order (the lesson of this repository's R02 / T3-CLAIRVOYANT, fixed at c36ebe1):
  1. Verifier: a fresh 32-byte graph seed, public, and SHA-256 of a fresh secret nonce (the nonce commitment).
  2. Prover: labels every node, then commits to (Merkle root, SHA-256 of its declared state, busy_idle_floor) and
     signs the commitment. The state digest must be 64 lowercase hex (F89 / R06); busy_idle_floor must be the
     a-priori 0.0, a JSON number, not a bool (R03 / F70 / R04).
  3. Verifier: reveals the nonce. Challenges = SHA-256 counter stream over (nonce, root): unknowable before step 2,
     and bound to the committed root.
  4. Prover: each challenged label, its parents' labels, and Merkle paths for all of them. The verifier recomputes
     the label from its parents and checks every path. The verifier times the answer on ITS OWN clock, from reveal
     to check, against a deadline; nothing the prover reports about its own work is read (Phase 6 RP6a).
  The signed body also carries the session's graph seed and nonce commitment, so a commitment cannot be replayed
  into another session (Phase 6 hardening note).
  Chained mode (Verifier(chained=True), Phase 5 red team): only the first challenge is revealed; challenge i >= 1 is
  chain_next(nonce, root, n, i, label of answer i - 1), so a prover cannot fetch the challenged labels in one round
  and pays one lookup latency per challenge (redteam/evasions.py, E5 host offload). Off by default: the messages
  and checks of an unchained session are unchanged.

Graph: n = 2^k nodes. Node v >= 1 has parent v - 1; node v >= 2 also has a DRSample long edge (Alwen, Blocki,
Harsha, ePrint 2017/443, Algorithm 1: bucket g' uniform in [1, floor(log2 v) + 1], g = min(v, 2^g'), distance r
uniform in [max(g // 2, 2), g], parent v - r), drawn from a SHA-256 stream of the graph seed. In the second half the
bit-reversal edge is ADDED: node n/2 + j keeps both DRSample parents and also gets bitrev_(k-1)(j), indegree 3 (the
"overlay" variant, `Graph::DrsBrg` of packages/zk-research/crates/pebbling; written new here from the same statement,
no code shared). The "replace" variant was used until the Stage A polish pass: this repository measured it as cheaper
for a cheating prover than plain DRSample (0.79x) and the overlay as costlier (1.81x)
[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1].
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable

HEX64 = re.compile(r"[0-9a-f]{64}")             # always used with fullmatch: "$" would accept a trailing newline (RP6b)
DOM_LABEL, DOM_EDGE, DOM_CHAL, DOM_NONCE, DOM_NODE = (b"cvf-arena label v1", b"cvf-arena edge v1",
                                                     b"cvf-arena challenge v1", b"cvf-arena nonce v1",
                                                     b"cvf-arena merkle v1")
DOM_CHAIN = b"cvf-arena chain v1"


def H(*parts: bytes) -> bytes:
    h = hashlib.sha256()
    for p in parts:
        h.update(p)
    return h.digest()


def _u64(seed: bytes, dom: bytes, i: int, j: int = 0) -> int:
    return int.from_bytes(H(dom, seed, i.to_bytes(8, "big"), j.to_bytes(4, "big"))[:8], "big")


def bitrev(x: int, bits: int) -> int:
    return int(format(x, f"0{bits}b")[::-1], 2) if bits else 0


def parents(seed: bytes, n: int, v: int) -> tuple:
    """DRSample parents (v - 1 and a long edge); in the second half the bit-reversal parent is ADDED (overlay variant,
    indegree 3), as in packages/zk-research/crates/pebbling `Graph::DrsBrg`."""
    if v == 0:
        return ()
    if v == 1:
        return (0,)
    top = int(math.floor(math.log2(v))) + 1
    gp = 1 + _u64(seed, DOM_EDGE, v, 0) % top
    g = min(v, 1 << gp)
    lo = max(g // 2, 2)
    r = lo + _u64(seed, DOM_EDGE, v, 1) % (g - lo + 1) if g >= lo else 1
    ps = (v - 1, v - min(r, v))
    if v >= n // 2 and n >= 4:
        ps += (bitrev(v - n // 2, n.bit_length() - 2),)
    return ps


def label(seed: bytes, v: int, parent_labels) -> bytes:
    return H(DOM_LABEL, seed, v.to_bytes(8, "big"), *parent_labels)


def all_labels(seed: bytes, n: int) -> list:
    L = []
    for v in range(n):
        L.append(label(seed, v, [L[p] for p in parents(seed, n, v)]))
    return L


class Merkle:
    def __init__(self, leaves: list):
        self.levels = [[H(DOM_NODE, b"\x00", x) for x in leaves]]
        while len(self.levels[-1]) > 1:
            cur = self.levels[-1]
            self.levels.append([H(DOM_NODE, b"\x01", cur[i], cur[i + 1]) for i in range(0, len(cur), 2)])

    @property
    def root(self) -> bytes:
        return self.levels[-1][0]

    def path(self, i: int) -> list:
        out = []
        for lvl in self.levels[:-1]:
            out.append(lvl[i ^ 1].hex())
            i >>= 1
        return out


def merkle_ok(root: bytes, i: int, leaf: bytes, path: list) -> bool:
    h = H(DOM_NODE, b"\x00", leaf)
    for sib in path:
        s = bytes.fromhex(sib)
        h = H(DOM_NODE, b"\x01", s, h) if i & 1 else H(DOM_NODE, b"\x01", h, s)
        i >>= 1
    return h == root and i == 0


def challenges(nonce: bytes, root: bytes, n: int, k: int) -> list:
    return [_u64(nonce + root, DOM_CHAL, i) % n for i in range(k)]


def chain_next(nonce: bytes, root: bytes, n: int, i: int, prev_label: bytes) -> int:
    """Challenge i >= 1 of a chained session: it depends on the label answered for challenge i - 1."""
    return int.from_bytes(H(DOM_CHAIN, nonce, root, i.to_bytes(8, "big"), prev_label)[:8], "big") % n


def canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


# ------------------------------------------------------------------------------------------------ verifier
def measure_hash_s(clock: Callable[[], float] = time.perf_counter, reps: int = 5, batch: int = 200) -> float:
    """The verifier's own time for one label evaluation (parents + hash), median over reps batches."""
    seed, n, out = b"\x00" * 32, 1 << 12, []
    for _ in range(reps):
        t0 = clock()
        for v in range(2, 2 + batch):
            label(seed, v, [b"\x00" * 32 for _ in parents(seed, n, v)])
        out.append((clock() - t0) / batch)
    return sorted(out)[len(out) // 2]


@dataclass
class Verifier:
    """The deadline is TIME on the verifier's own clock, from reveal() to check(): allowance_s for an honest answer
    plus deadline_hashes x hash_s, where hash_s is the verifier's own measured time per label evaluation
    (measure_hash_s; pass hash_s to fix it). A prover that stores fewer labels must recompute after the reveal, and
    pays for it in time. No field of the answers is trusted for this (Phase 6 RP6a). The deadline only separates
    provers whose recomputation is large next to allowance_s and to the timing noise: see pruning_cost.py.
    _nonce is the verifier's own secret; fixing it (a test hook) lets answers be precomputed and voids the deadline.
    chained: reveal only the first challenge, derive each next one from the label answered before it (chain_next)."""
    k_log2: int = 16                         # n = 65536: a zero-label rebuild misses the deadline (F99; pruning_cost)
    n_challenges: int = 32
    deadline_hashes: int = 64                # recomputation budget, in units of the verifier's own hash time
    allowance_s: float = 0.05                # time for an honest answer (lookups and paths), seconds
    hash_s: float | None = None              # None: measured at construction on `clock`
    clock: Callable[[], float] = field(default=time.perf_counter, repr=False)
    pin_key: str | None = None               # hex Ed25519 public key; None = the commitment's own key (unpinned)
    graph_seed: bytes = field(default_factory=lambda: os.urandom(32))
    _nonce: bytes = field(default_factory=lambda: os.urandom(32), repr=False)
    state: str = "started"
    commitment: dict | None = None
    _t_reveal: float | None = field(default=None, repr=False)
    chained: bool = False

    def __post_init__(self):
        if self.hash_s is None:
            self.hash_s = measure_hash_s(self.clock)

    @property
    def n(self) -> int:
        return 1 << self.k_log2

    @property
    def deadline_s(self) -> float:
        return self.allowance_s + self.deadline_hashes * self.hash_s

    def start(self) -> dict:
        out = {"graph_seed": self.graph_seed.hex(), "k_log2": self.k_log2, "n_challenges": self.n_challenges,
               "nonce_commitment": H(DOM_NONCE, self._nonce).hex()}
        return {**out, "chained": True} if self.chained else out

    def receive_commitment(self, msg: dict) -> list:
        """Problems with the prover's signed commitment; [] accepts it and moves to 'committed'."""
        probs = []
        if self.state != "started":
            probs.append(f"commitment in state {self.state}")
        body = msg.get("body") if isinstance(msg, dict) else None
        if not isinstance(body, dict):
            return probs + ["no commitment body"]
        for k in ("root", "state_sha256"):
            v = body.get(k)
            if not isinstance(v, str) or not HEX64.fullmatch(v):
                probs.append(f"{k} is {v!r}: not 64 lowercase hex")
        s = self.start()
        for k in ("graph_seed", "nonce_commitment"):
            if body.get(k) != s[k]:
                probs.append(f"{k} does not name this session (a commitment from another session?)")
        f = body.get("busy_idle_floor", "absent")
        if isinstance(f, bool) or not isinstance(f, (int, float)) or f != 0.0 or isinstance(f, int) \
                or math.copysign(1.0, f) < 0:
            probs.append(f"busy_idle_floor is {f!r}: not the a-priori 0.0")
        pk, sig = msg.get("public_key"), msg.get("signature")
        if self.pin_key and pk != self.pin_key:
            probs.append("commitment is not signed by the pinned key")
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(pk)).verify(bytes.fromhex(sig), canon(body))
        except ImportError:
            probs.append("cryptography is not installed: the signature cannot be checked")
        except Exception:  # noqa: BLE001
            probs.append("signature does not verify over the commitment body")
        if not probs:
            self.commitment, self.state = body, "committed"
        return probs

    def reveal(self) -> dict:
        if self.state != "committed":
            raise RuntimeError("no accepted commitment: the nonce is revealed only after one")
        self.state = "revealed"
        root = bytes.fromhex(self.commitment["root"])
        out = {"nonce": self._nonce.hex(),
               "challenges": challenges(self._nonce, root, self.n, 1 if self.chained else self.n_challenges)}
        if self.chained:
            out["chained"] = True
        self._t_reveal = self.clock()                   # the last thing before the challenges leave the verifier
        return out

    def check(self, answers: list) -> dict:
        elapsed = self.clock() - self._t_reveal if self._t_reveal is not None else None   # first: before any work
        if self.state != "revealed":
            raise RuntimeError("check before reveal")
        root = bytes.fromhex(self.commitment["root"])
        bad = []
        if not isinstance(answers, list):
            answers = []
            bad.append("answers are not a list")
        want = self._want(root, answers)
        if len(want) != self.n_challenges or [a.get("node") if isinstance(a, dict) else None for a in answers] != want:
            bad.append("answers do not follow the challenge list")
        for a in answers:
            if not isinstance(a, dict):
                bad.append(f"answer {a!r:.40}: not an object")
                continue
            v = a.get("node")
            try:
                ps = parents(self.graph_seed, self.n, v)
                pl = [bytes.fromhex(a["parents"][str(p)]["label"]) for p in ps]
                lab = bytes.fromhex(a["label"])
                ok = label(self.graph_seed, v, pl) == lab and merkle_ok(root, v, lab, a["path"]) and all(
                    merkle_ok(root, p, x, a["parents"][str(p)]["path"]) for p, x in zip(ps, pl))
            except (KeyError, ValueError, TypeError):
                ok = False
            if not ok:
                bad.append(f"node {v}: label or Merkle path does not check")
        if elapsed > self.deadline_s:
            bad.append(f"answered in {elapsed:.4f} s on the verifier's clock > deadline {self.deadline_s:.4f} s")
        self.state = "done"
        return {"accept": not bad, "problems": bad, "elapsed_s": elapsed, "deadline_s": self.deadline_s}

    def _want(self, root: bytes, answers: list) -> list:
        """The challenge list the answers must follow. Chained: each next challenge from the label answered before
        it; the list stops early at an answer without a hex label (and then cannot match)."""
        if not self.chained:
            return challenges(self._nonce, root, self.n, self.n_challenges)
        want = challenges(self._nonce, root, self.n, 1)
        for i in range(1, self.n_challenges):
            try:
                prev = bytes.fromhex(answers[i - 1]["label"])
            except (IndexError, KeyError, TypeError, ValueError):
                break
            want.append(chain_next(self._nonce, root, self.n, i, prev))
        return want


# ------------------------------------------------------------------------------------------------ provers
class HonestProver:
    def __init__(self, start: dict, state_bytes: bytes = b"declared state", seed32: bytes | None = None):
        self.seed = bytes.fromhex(start["graph_seed"])
        self.n = 1 << int(start["k_log2"])
        self.labels = all_labels(self.seed, self.n)
        self.tree = Merkle(self.labels)
        self.root_hex = self.tree.root.hex()
        self.state_bytes = state_bytes
        self._sk = seed32 or os.urandom(32)
        self.session = {"graph_seed": start["graph_seed"], "nonce_commitment": start["nonce_commitment"]}
        self.n_challenges = int(start["n_challenges"])
        self.hashes = 0          # the prover's own count of label recomputations: a measurement, never sent

    def body(self) -> dict:
        return {"root": self.root_hex, "state_sha256": hashlib.sha256(self.state_bytes).hexdigest(),
                "busy_idle_floor": 0.0, **self.session}

    def commit(self, body: dict | None = None) -> dict:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        sk = Ed25519PrivateKey.from_private_bytes(self._sk)
        body = self.body() if body is None else body
        pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        return {"body": body, "public_key": pk, "signature": sk.sign(canon(body)).hex()}

    def get_label(self, v: int) -> tuple:
        return self.labels[v], 0

    def answer(self, reveal: dict) -> list:
        out, todo = [], list(reveal["challenges"])
        chained = reveal.get("chained") is True
        while todo:
            v = todo.pop(0)
            lab, c = self.get_label(v)
            ps = {}
            for p in parents(self.seed, self.n, v):
                pl, cp = self.get_label(p)
                c += cp
                ps[str(p)] = {"label": pl.hex(), "path": self.tree.path(p)}
            self.hashes += c
            out.append({"node": v, "label": lab.hex(), "path": self.tree.path(v), "parents": ps})
            if chained and len(out) < self.n_challenges:
                todo.append(chain_next(bytes.fromhex(reveal["nonce"]), self.tree.root, self.n, len(out), lab))
        return out


class SpacePruner(HonestProver):
    """Keeps every m-th label (and the Merkle tree's internal nodes), recomputes the rest on demand from kept
    ancestors. Its answers pass the label and path checks; what it pays is recomputation after the reveal, which the
    verifier's clock measures. `self.hashes` counts that recomputation for measurement only (pruning_cost.py)."""

    def __init__(self, start: dict, keep_every: int, **kw):
        super().__init__(start, **kw)
        self.keep = {v: self.labels[v] for v in range(0, self.n, keep_every)}
        self.labels = None

    def get_label(self, v: int) -> tuple:
        # A fresh per-call memo layered over the kept labels; the kept dict is NOT copied (copying it on every call
        # cost more than the hashing at n = 65536 and inflated this cheater's time: pruning_cost run 4).
        keep, memo, cost = self.keep, {}, [0]

        def get(u):
            return keep[u] if u in keep else memo.get(u)

        def rec(u):
            if get(u) is not None:
                return get(u)
            stack = [u]
            while stack:
                x = stack[-1]
                missing = [p for p in parents(self.seed, self.n, x) if get(p) is None]
                if missing:
                    stack.extend(missing)
                    continue
                stack.pop()
                if get(x) is None:
                    memo[x] = label(self.seed, x, [get(p) for p in parents(self.seed, self.n, x)])
                    cost[0] += 1
            return get(u)
        return rec(v), cost[0]


class Rebuilder(HonestProver):
    """Stores NO labels between commit and reveal (the Phase 6 audit's F99 prover): it keeps only its root, and after
    the reveal rebuilds every label and the Merkle tree before answering. `self.hashes` counts that work (n label
    evaluations + the tree's hashes) for measurement only; the verifier never reads it."""

    def __init__(self, start: dict, **kw):
        super().__init__(start, **kw)
        self.labels = self.tree = None

    def answer(self, reveal: dict) -> list:
        self.labels = all_labels(self.seed, self.n)
        self.tree = Merkle(self.labels)
        self.hashes += self.n + sum(len(level) for level in self.tree.levels)
        try:
            return super().answer(reveal)
        finally:
            self.labels = self.tree = None

class FastRebuilder(Rebuilder):
    """The cheaper zero-label cheater: it keeps the PUBLIC parent table (indices, derivable from the graph seed; no
    label) and after the reveal rebuilds every label and the tree with bare hashlib calls, so it pays about one raw
    SHA-256 call per hash instead of the verifier's Python label time. Labels and tree are byte-identical to Merkle."""

    def __init__(self, start: dict, **kw):
        super().__init__(start, **kw)
        self.ptab = [parents(self.seed, self.n, v) for v in range(self.n)]

    def answer(self, reveal: dict) -> list:
        sha, pre, n = hashlib.sha256, DOM_LABEL + self.seed, self.n
        L = [b""] * n
        for v in range(n):
            L[v] = sha(pre + v.to_bytes(8, "big") + b"".join([L[p] for p in self.ptab[v]])).digest()
        lvl = [sha(DOM_NODE + b"\x00" + x).digest() for x in L]
        levels = [lvl]
        while len(lvl) > 1:
            lvl = [sha(DOM_NODE + b"\x01" + lvl[i] + lvl[i + 1]).digest() for i in range(0, len(lvl), 2)]
            levels.append(lvl)
        tree = Merkle.__new__(Merkle)
        tree.levels = levels
        self.hashes += n + sum(len(x) for x in levels)
        self.labels, self.tree = L, tree
        try:
            return HonestProver.answer(self, reveal)
        finally:
            self.labels = self.tree = None