"""Joint TPoW-v1 + cvf-pebbling occupancy profile, CPU reference (Phase 8).

Lucid Computing's INTEGRATION.md (autoresearch-challenge-tpow `7a440d1`) proves that a GPU spent a window on TPoW
units, and its section 10 lists what it does not close. Two of those gaps are this profile's subject:
  - memory occupancy: "A fused solver uses ~100 MiB of VRAM and little HBM bandwidth, so model weights can stay
    parked in the rest of HBM between filler epochs. A companion VRAM-filling proof is on the roadmap";
  - chip binding: an attested runner and independent physical telemetry (its section 6), which this repository can
    map to (attestation_map.json) but not deliver.

The profile adds a memory commitment to INTEGRATION.md's epoch claim, from this repository's VerificationArena
pieces (benchmarks/verification_arena/cvf_arena_blue: DRSample+BRG labels, their Merkle trees and the exhaustive
fill plan). Everything from INTEGRATION.md is followed as written: the epoch seed (5.1), the RFC 6962 tree over the
digests (5.2), the claim's attestation nonce SHA-256(claim) (5.2), the challenge indices (5.3), the checks (5.4) and
the credit rho = n / (R_max W) (1). What is new here is tagged `cvf-pebbling/i1*`, disjoint from every `tpow/v1*`
and `tpow/i1*` tag:

  mem_master   = SHA-256("cvf-pebbling/i1M" || seed_m)      seed_m: the epoch seed of the memory epoch's first round
  instance i   = arena instance_seed(mem_master, i), 2^k labels each, with its own Merkle tree
  mem_root     = arena commitment_root(instance roots)
  claim        = {profile, gpu_id, r_e, n, root, runner_measurement, mem: {r_m, k_log2, instances, mem_root}}
  mem challenge j = SHA-256("cvf-pebbling/i1C" || beacon(r_c) || root || mem_root || le32(j)):
               bytes [0, 8) mod instances, bytes [8, 16) mod 2^k (little-endian), as INTEGRATION.md's indices
  mem opening  = the label, its parents' labels, each one's path in its instance tree, and the instance root's path
               in the commitment tree; the verifier recomputes the label from its parents (arena label/parents)

Credit: rho_compute = n / (R_max W); rho_memory = (attested bytes - borrowable bytes) / HBM bytes, where the
borrowable bytes are what the capacity analysis (benchmarks/verification_arena/capacity.py) says a prover can
regenerate inside the answer deadline. Memory is credited only for an epoch whose openings all check.

The beacon (INTEGRATION.md 5.4 step 2): verify() takes the rounds' randomness as given. verify_rounds() takes the
rounds themselves, checks each one's BLS signature (beacon.py) and that they are the rounds the claim and the profile
name, and only then calls verify(). A verifier that reads randomness out of a file should use verify_rounds().

Not in this reference, and each is a gap: the commitment log; a real attestation (the claim is signed with an Ed25519 test key that stands
for the CVM/GPU attestation key, [SIMULATED_ONLY]); the answer deadline, which needs the GPU's own sequential label
time and lookup latency [GPU_REQUIRED_UNRUN]; any GPU code of its own (the arena's kernels have run on a T4).
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verification_arena"))
import beacon as B  # noqa: E402
import tpow_v1 as T  # noqa: E402
from cvf_arena_blue import exhaustive as X  # noqa: E402
from cvf_arena_blue import protocol as A  # noqa: E402

PROFILE = "tpow-v1+cvf-pebbling/i1"
TAG_EPOCH, TAG_CHAL = b"tpow/i1E", b"tpow/i1C"              # INTEGRATION.md 5.1, 5.3
TAG_MEM, TAG_MEM_CHAL = b"cvf-pebbling/i1M", b"cvf-pebbling/i1C"


def sha(*parts: bytes) -> bytes:
    h = hashlib.sha256()
    for p in parts:
        h.update(p)
    return h.digest()


# ------------------------------------------------------------------------------------------------ INTEGRATION.md
def gpu_id(attest_public: bytes) -> bytes:
    return sha(attest_public)                                 # 4: gpu_id = SHA-256(attestation public key)


def epoch_seed(beacon_randomness: bytes, r: int, gid: bytes) -> bytes:
    return sha(TAG_EPOCH, beacon_randomness, T.le64(r), gid)  # 5.1


def rfc6962_leaf(d: bytes) -> bytes:
    return sha(b"\x00", d)


def rfc6962_node(l: bytes, r: bytes) -> bytes:
    return sha(b"\x01", l, r)


def _split(n: int) -> int:
    k = 1
    while k << 1 < n:
        k <<= 1
    return k                                                  # the largest power of two smaller than n (n >= 2)


def mth(hashes: list[bytes]) -> bytes:
    """RFC 6962 2.1 Merkle Tree Hash over leaf hashes (leaf() already applied)."""
    n = len(hashes)
    if n == 0:
        return sha(b"")
    if n == 1:
        return hashes[0]
    k = _split(n)
    return rfc6962_node(mth(hashes[:k]), mth(hashes[k:]))


def rfc6962_path(m: int, hashes: list[bytes]) -> list[bytes]:
    """RFC 6962 2.1.1 PATH(m, D[n]), as leaf-to-root sibling hashes."""
    n = len(hashes)
    if n <= 1:
        return []
    k = _split(n)
    if m < k:
        return rfc6962_path(m, hashes[:k]) + [mth(hashes[k:])]
    return rfc6962_path(m - k, hashes[k:]) + [mth(hashes[:k])]


def rfc6962_verify(m: int, n: int, leaf_hash: bytes, path: list[bytes], root: bytes) -> bool:
    """Inclusion check for leaf m of n (RFC 9162 section 2.1.3, the procedure for verifying an inclusion proof)."""
    if not 0 <= m < n or any(len(h) != 32 for h in (leaf_hash, root, *path)):
        return False
    fn, sn, r = m, n - 1, leaf_hash
    for p in path:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = rfc6962_node(p, r)
            if not fn & 1:
                while fn and not fn & 1:
                    fn >>= 1; sn >>= 1
        else:
            r = rfc6962_node(r, p)
        fn >>= 1; sn >>= 1
    return sn == 0 and r == root


def tpow_indices(beacon_rc: bytes, root: bytes, n: int, k: int) -> list[int]:
    return [int.from_bytes(sha(TAG_CHAL, beacon_rc, root, T.le32(i))[:8], "little") % n for i in range(k)]  # 5.3


# ------------------------------------------------------------------------------------------------ memory part
def mem_master(seed_m: bytes) -> bytes:
    return sha(TAG_MEM, seed_m)


def mem_indices(beacon_rc: bytes, root: bytes, mem_root: bytes, instances: int, k_log2: int, k: int):
    out = []
    for j in range(k):
        h = sha(TAG_MEM_CHAL, beacon_rc, root, mem_root, T.le32(j))
        out.append((int.from_bytes(h[:8], "little") % instances, int.from_bytes(h[8:16], "little") % (1 << k_log2)))
    return out


def canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


@dataclass
class Profile:
    """Parameters fixed in advance (INTEGRATION.md 4), with the memory part's."""
    params: T.Params = T.TPOW_V1
    epoch_s: float = 60.0
    k_open: int = 32
    k_mem_open: int = 32
    r_max: float = 1_020_802.0          # units/s, H100 SXM physical bound (INTEGRATION.md 4, 8.1)
    mem_k_log2: int = 16
    hbm_bytes: int = 80 * 10 ** 9
    borrow_bytes: int = 0                # from capacity.py for the device's measured deadline; 0 = not yet measured
    commit_slack_s: float = 3.0          # delta: time to finalise and log the root (INTEGRATION.md 4)


@dataclass
class Prover:
    """An honest runner, CPU only. `fake_units`: unit indices whose digest it reports without computing them
    (a random 16 bytes); `drop_instances`: instance indices it does not keep (it answers their openings with
    zero labels)."""
    prof: Profile
    attest_key: object
    fake_units: set = field(default_factory=set)
    drop_instances: set = field(default_factory=set)

    def run_epoch(self, beacon_re: bytes, r_e: int, n: int, beacon_rm: bytes, r_m: int, instances: int):
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        pub = self.attest_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        gid = gpu_id(pub)
        seed_e = epoch_seed(beacon_re, r_e, gid)
        model = T.Model(self.prof.params, seed_e)
        real = model.digests([u for u in range(n) if u not in self.fake_units])
        self.digests = [real.get(u) or sha(b"fake", T.le64(u))[:16] for u in range(n)]
        self.leaves = [rfc6962_leaf(d) for d in self.digests]
        root = mth(self.leaves)
        master = mem_master(epoch_seed(beacon_rm, r_m, gid))
        kl = self.prof.mem_k_log2
        self.inst = []
        for i in range(instances):
            seed_i = X.instance_seed(master, i)
            labels = A.all_labels(seed_i, 1 << kl)
            self.inst.append((seed_i, labels, A.Merkle(labels)))
        self.inst_roots = [m.root for _, _, m in self.inst]
        width = 1 << max(0, math.ceil(math.log2(max(1, instances))))
        self.ctree = A.Merkle(self.inst_roots + [b"\x00" * 32] * (width - instances))
        claim = {"profile": PROFILE, "gpu_id": gid.hex(), "r_e": r_e, "n": n, "root": root.hex(),
                 "runner_measurement": "00" * 32,
                 "mem": {"r_m": r_m, "k_log2": kl, "instances": instances, "mem_root": self.ctree.root.hex()}}
        sig = self.attest_key.sign(canon(claim))
        return {"claim": claim, "attest_public": pub.hex(), "signature": sig.hex(),
                "attestation_nonce": sha(canon(claim)).hex()}

    def open(self, signed: dict, beacon_rc: bytes) -> dict:
        c = signed["claim"]; root = bytes.fromhex(c["root"]); n = c["n"]; mem = c["mem"]
        t_open = []
        for u in tpow_indices(beacon_rc, root, n, self.prof.k_open):
            t_open.append({"u": u, "digest": self.digests[u].hex(),
                           "path": [p.hex() for p in rfc6962_path(u, self.leaves)]})
        m_open = []
        for i, v in mem_indices(beacon_rc, root, bytes.fromhex(mem["mem_root"]), mem["instances"], mem["k_log2"],
                                self.prof.k_mem_open):
            seed_i, labels, tree = self.inst[i]
            n_i = 1 << mem["k_log2"]
            lab = (lambda x: b"\x00" * 32) if i in self.drop_instances else (lambda x: labels[x])
            ps = A.parents(seed_i, n_i, v)
            m_open.append({"instance": i, "node": v, "label": lab(v).hex(), "path": tree.path(v),
                           "parents": [{"node": p, "label": lab(p).hex(), "path": tree.path(p)} for p in ps],
                           "instance_root": self.inst_roots[i].hex(), "instance_path": self.ctree.path(i)})
        return {"tpow": t_open, "mem": m_open}


def verify(prof: Profile, signed: dict, beacon_re: bytes, beacon_rm: bytes, beacon_rc: bytes, openings: dict,
           window_s: float, pinned_public: str | None = None) -> dict:
    """INTEGRATION.md 5.4 steps 1 and 4-5, plus the memory openings. Step 2 is verify_rounds()'s. Step 1's attestation
    chain and runner measurement, and step 3, are out of reach here: see the module docstring. Input that cannot be read is refused
    (no credit), never raised."""
    try:
        return _verify(prof, signed, beacon_re, beacon_rm, beacon_rc, openings, window_s, pinned_public)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
        return {"accept": False, "problems": [f"malformed claim or openings: {type(e).__name__}: {e}"],
                "rho_compute": 0.0, "rho_memory": 0.0}


def _verify(prof, signed, beacon_re, beacon_rm, beacon_rc, openings, window_s, pinned_public) -> dict:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    probs = []
    c = signed["claim"]; pub = bytes.fromhex(signed["attest_public"])
    if pinned_public is not None and signed["attest_public"] != pinned_public:
        probs.append("claim signed by a key other than the pinned one")
    try:
        Ed25519PublicKey.from_public_bytes(pub).verify(bytes.fromhex(signed["signature"]), canon(c))
    except (InvalidSignature, ValueError):
        probs.append("bad signature on the claim")
    if signed.get("attestation_nonce") != sha(canon(c)).hex():
        probs.append("attestation nonce is not SHA-256 of the claim")
    if c.get("profile") != PROFILE:
        probs.append(f"profile {c.get('profile')!r}")
    gid = gpu_id(pub)
    if c["gpu_id"] != gid.hex():
        probs.append("gpu_id is not SHA-256 of the attestation key")
    n, root = c["n"], bytes.fromhex(c["root"])
    seed_e = epoch_seed(beacon_re, c["r_e"], gid)
    want = tpow_indices(beacon_rc, root, n, prof.k_open)
    if [o["u"] for o in openings["tpow"]] != want:
        probs.append("TPoW openings are not the challenged units")
    model = T.Model(prof.params, seed_e)
    units = sorted({o["u"] for o in openings["tpow"] if isinstance(o.get("u"), int) and 0 <= o["u"] < n})
    again = model.digests(units)
    for o in openings["tpow"]:
        d = bytes.fromhex(o["digest"])
        if o["u"] not in again:
            probs.append(f"opening for unit {o['u']!r}, which is not below n = {n}")
            continue
        if d != again[o["u"]]:
            probs.append(f"unit {o['u']}: digest does not recompute")
        if not rfc6962_verify(o["u"], n, rfc6962_leaf(d), [bytes.fromhex(p) for p in o["path"]], root):
            probs.append(f"unit {o['u']}: path does not reach the root")
    mem = c["mem"]; kl, M = mem["k_log2"], mem["instances"]; mroot = bytes.fromhex(mem["mem_root"])
    if kl != prof.mem_k_log2:
        probs.append("memory instances of another size than the profile's")
    master = mem_master(epoch_seed(beacon_rm, mem["r_m"], gid))
    mwant = mem_indices(beacon_rc, root, mroot, M, kl, prof.k_mem_open)
    if [(o["instance"], o["node"]) for o in openings["mem"]] != mwant:
        probs.append("memory openings are not the challenged nodes")
    n_i = 1 << kl
    for o in openings["mem"]:
        i, v = o["instance"], o["node"]
        seed_i = X.instance_seed(master, i)
        ir = bytes.fromhex(o["instance_root"])
        if not A.merkle_ok(mroot, i, ir, o["instance_path"]):
            probs.append(f"instance {i}: root not in the memory commitment")
        ps = A.parents(seed_i, n_i, v)
        if [p["node"] for p in o["parents"]] != list(ps):
            probs.append(f"instance {i} node {v}: wrong parents")
            continue
        for q in [o] + o["parents"]:
            if not A.merkle_ok(ir, q["node"], bytes.fromhex(q["label"]), q["path"]):
                probs.append(f"instance {i} node {q['node']}: path does not reach the instance root")
        if A.label(seed_i, v, [bytes.fromhex(p["label"]) for p in o["parents"]]) != bytes.fromhex(o["label"]):
            probs.append(f"instance {i} node {v}: label does not recompute from its parents")
    attested = M * X.label_bytes(kl)                  # labels only: the trees are not attested (Phase 16)
    ok = not probs
    rho_c = n / (prof.r_max * window_s) if ok else 0.0
    rho_m = max(0.0, (attested - prof.borrow_bytes) / prof.hbm_bytes) if ok else 0.0
    return {"accept": ok, "problems": probs, "n": n, "window_s": window_s, "rho_compute": rho_c,
            "covert_tensor_share_at_most": 1 - rho_c, "attested_bytes": attested, "borrow_bytes": prof.borrow_bytes,
            "rho_memory": rho_m, "hbm_uncommitted_at_most": 1 - rho_m}


def challenge_round(prof: Profile, r_e: int, chain: dict = B.QUICKNET) -> int:
    """r_c = r_e + E/3 + delta/3 (INTEGRATION.md 5.2), for a beacon with a round every 3 s."""
    return r_e + round((prof.epoch_s + prof.commit_slack_s) / chain["period"])


def verify_rounds(prof: Profile, signed: dict, rounds: dict, openings: dict, window_s: float,
                  pinned_public: str | None = None, chain: dict = B.QUICKNET) -> dict:
    """verify(), with INTEGRATION.md 5.4 step 2 in front of it. `rounds` maps r_e, r_m and r_c to the beacon's own
    records, {"round", "signature"[, "randomness"]}. Each must carry the chain's signature. r_e and r_m must be the
    rounds that the claim names, and r_c the one the profile fixes: a prover that could offer a later round would
    draw its challenge again. Otherwise the epoch gets no credit."""
    try:
        c = signed["claim"]
        want = {"r_e": c["r_e"], "r_m": c["mem"]["r_m"], "r_c": challenge_round(prof, c["r_e"], chain)}
        rand = {}
        for name, number in want.items():
            r = rounds[name]
            if type(r["round"]) is not int or r["round"] != number:
                raise B.BeaconError(f"{name} is round {r['round']!r}, not {number}")
            rand[name] = B.verify_round(chain, number, r["signature"], r.get("randomness"))
    except (KeyError, TypeError, ValueError, AttributeError) as e:         # BeaconError is a ValueError
        return {"accept": False, "problems": [f"beacon: {type(e).__name__}: {e}"], "rho_compute": 0.0,
                "rho_memory": 0.0}
    return verify(prof, signed, rand["r_e"], rand["r_m"], rand["r_c"], openings, window_s, pinned_public)


def fill_for(prof: Profile, reserve_bytes: int) -> dict:
    """How many instances fill the HBM left after the TPoW solver and the driver (reserve_bytes, measured on the
    device: INTEGRATION.md 10 gives ~100 MiB for a fused solver; the driver's share is not known here)."""
    return X.fill_plan(max(0, prof.hbm_bytes - reserve_bytes), prof.mem_k_log2)


def escape_probability(f: float, k: int, epochs: int = 1) -> float:
    """A prover faking a fraction f of units (or keeping 1 - f of the labels it is opened on) survives k openings
    per epoch with (1 - f)^k, compounding over epochs (INTEGRATION.md 8.2)."""
    return (1 - f) ** (k * epochs)
