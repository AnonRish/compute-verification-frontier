"""Hash-chained evidence log, Ed25519 signing, commit-reveal for the breaker's schedule."""
from __future__ import annotations

import hashlib
import json
import math
import os
import time
from pathlib import Path

import numpy as np
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def clean(o):
    """Make an object strictly JSON-safe (non-finite floats -> None, numpy -> python)."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return float(o) if math.isfinite(float(o)) else None
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return o


def canonical(obj) -> bytes:
    return json.dumps(clean(obj), sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha256_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def array_digest(a) -> str:
    a = np.ascontiguousarray(a)
    return sha256_hex(str(a.dtype).encode() + str(a.shape).encode() + a.tobytes())


# What trial.py writes into raw.npz: <part>_<key> for every part and key below, and nothing else. The chain signs the
# array_digest of X, E, B and t0 of the reference ("ref_digest") and audit ("audit_digest") windows, and of lev when an
# analysis declared for the run reads it (trial._digest). Since the F76 fix the results record of a new trial also signs
# the SHA-256 of the raw.npz file itself ("raw_npz_sha256"), which binds the arrays the digests leave out (warm-up
# windows, hid, hs, and lev when no analysis reads it). Older trials carry no such field.
RAW_PARTS = ("ref", "aud", "warm")
RAW_KEYS = ("X", "E", "B", "t0", "hid", "lev", "hs")
RAW_SIGNED = ("X", "E", "B", "t0")
RAW_SIGNED_OPTIONAL = ("lev",)


def _is_sha256_hex(v) -> bool:
    return isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def raw_npz_check(path, records) -> tuple:
    """Check a finished trial's raw.npz against the signed chain records (AUDIT_REPORT F76).

    Returns (problems, arrays, file_sha256): problems is a list of strings, empty when every signed per-array digest
    matches, no signed array is missing, no array outside trial.py's layout is present, and (when the chain records
    one) the file's SHA-256 is the signed one. arrays holds every array as read from the same bytes that were hashed,
    so a caller never scores bytes other than the checked ones. Nothing here raises on bad data: it reports."""
    import io
    path = Path(path)
    problems = []
    signed = {"ref_": [], "aud_": []}
    file_sha, file_sha_given = None, False
    for r in records:
        for field, prefix in (("ref_digest", "ref_"), ("audit_digest", "aud_")):
            if field in r:
                signed[prefix].append(r[field])
        if r.get("phase") == "results" and "raw_npz_sha256" in r:
            file_sha, file_sha_given = r["raw_npz_sha256"], True
    # A signed file hash that is present must be a real SHA-256: null, a non-string, upper case or anything but 64 hex
    # digits is refused, never read as "no hash" (AUDIT_REPORT F89). Its absence is judged by the caller (cli._bundle),
    # which allows it only for the exact legacy bundles.
    if file_sha_given and not _is_sha256_hex(file_sha):
        problems.append(f"the chain's raw_npz_sha256 is not a SHA-256 (64 lower-case hex digits): {file_sha!r}")
        file_sha = None
    for prefix, field in (("ref_", "ref_digest"), ("aud_", "audit_digest")):
        if not signed[prefix]:
            problems.append(f"the chain carries no {field}: nothing binds the {prefix[:-1]} windows of raw.npz")
            continue
        if any(d != signed[prefix][0] for d in signed[prefix][1:]):
            problems.append(f"the chain's {field} records disagree with each other")
        d = signed[prefix][0]
        if not isinstance(d, dict):
            problems.append(f"the chain's {field} is not a table of digests")
            signed[prefix] = [{}]
            continue
        for k in RAW_SIGNED:
            if k not in d:
                problems.append(f"the chain carries no digest for {prefix}{k}")
        for k in d:
            if k not in RAW_SIGNED + RAW_SIGNED_OPTIONAL:
                problems.append(f"the chain's {field} names an array trial.py never signs: {prefix}{k}")
    if not path.is_file():
        return problems + [f"{path.name} is missing"], {}, None
    data = path.read_bytes()
    sha = sha256_hex(data)
    if file_sha is not None and sha != file_sha:
        problems.append(f"{path.name} is not the signed file (sha256 {sha[:16]}..., signed {str(file_sha)[:16]}...)")
    try:
        with np.load(io.BytesIO(data), allow_pickle=False) as z:
            names = list(z.files)
            arrays = {n: np.asarray(z[n]) for n in names}
    except Exception as e:                      # not a zip, a truncated member, an object array: all refused
        return problems + [f"{path.name} cannot be read as arrays ({type(e).__name__}: {e})"], {}, sha
    if len(set(names)) != len(names):
        problems.append(f"{path.name} holds two arrays under one name")
    allowed = {f"{p}_{k}" for p in RAW_PARTS for k in RAW_KEYS}
    extra = sorted(set(names) - allowed)
    if extra:
        problems.append(f"{path.name} holds arrays trial.py never writes: {', '.join(extra)}")
    for prefix in ("ref_", "aud_"):
        for k, digest in (signed[prefix][0] if signed[prefix] else {}).items():
            name = prefix + k
            if name not in arrays:
                problems.append(f"{path.name} has no {name}, which the chain signs")
            elif array_digest(arrays[name]) != digest:
                problems.append(f"{path.name}: {name} does not match its signed digest")
    return problems, arrays, sha


class Chain:
    """Append-only JSONL; each entry commits to the previous hash, so edits and gaps are detectable."""

    def __init__(self, path):
        self.path = Path(path)
        self.head, self.n = "0" * 64, 0
        if self.path.exists():
            ok, n, head = Chain.verify(self.path)
            if not ok:
                raise ValueError("existing chain failed verification")
            self.n, self.head = n, head

    def append(self, record: dict) -> str:
        entry = {"i": self.n, "prev": self.head, "ts": time.time(), "record": clean(record)}
        entry["hash"] = sha256_hex(canonical({k: entry[k] for k in ("i", "prev", "ts", "record")}))
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
        self.head, self.n = entry["hash"], self.n + 1
        return entry["hash"]

    @staticmethod
    def verify(path):
        prev, n = "0" * 64, 0
        for line in open(path, encoding="utf-8"):
            e = json.loads(line)
            body = {k: e[k] for k in ("i", "prev", "ts", "record")}
            if e["i"] != n or e["prev"] != prev or sha256_hex(canonical(body)) != e["hash"]:
                return False, n, prev
            prev, n = e["hash"], n + 1
        return True, n, prev


class Signer:
    def __init__(self, key: Ed25519PrivateKey = None):
        self.key = key or Ed25519PrivateKey.generate()

    def public_hex(self) -> str:
        return self.key.public_key().public_bytes(serialization.Encoding.Raw,
                                                  serialization.PublicFormat.Raw).hex()

    def sign_hex(self, msg: bytes) -> str:
        return self.key.sign(msg).hex()

    def save(self, path):
        raw = self.key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                     serialization.NoEncryption())
        p = Path(path)
        p.write_bytes(raw)
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass

    @classmethod
    def load(cls, path):
        return cls(Ed25519PrivateKey.from_private_bytes(Path(path).read_bytes()))


def verify_sig(pub_hex: str, sig_hex: str, msg: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(pub_hex)).verify(bytes.fromhex(sig_hex), msg)
        return True
    except (InvalidSignature, ValueError):
        return False


def commit(obj) -> dict:
    nonce = os.urandom(16).hex()
    return {"commitment": sha256_hex(canonical({"nonce": nonce, "obj": obj})), "nonce": nonce}


def verify_commit(obj, commitment: str, nonce: str) -> bool:
    return sha256_hex(canonical({"nonce": nonce, "obj": obj})) == commitment
