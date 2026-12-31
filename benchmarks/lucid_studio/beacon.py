#!/usr/bin/env python3
"""Check a drand round's signature before its randomness is used: step 2 of INTEGRATION.md 5.4.

    python -I benchmarks/lucid_studio/beacon.py check [--out beacon.json]     # the known answers in vectors/
    python -I benchmarks/lucid_studio/beacon.py verify ROUND.json             # {"round", "signature"[, "randomness"]}

INTEGRATION.md (autoresearch-challenge-tpow `7a440d1`) takes the epoch seed and the challenge from a public beacon, so
that nobody can know either one early. That holds only if the verifier checks the beacon's signature. One that reads
`randomness` out of a file believes whoever wrote the file: a prover that picks the "randomness" picks its own seed and
its own challenge. Upstream lists the check as open (docs/SECURITY-REVIEW.md, M2: "drand BLS signature unverified").

The chain is drand's quicknet, scheme bls-unchained-g1-rfc9380:
  message     SHA-256(round as 8 big-endian bytes)
  signature   a point of G1, 48 bytes compressed; the public key is a point of G2, 96 bytes compressed
  check       e(signature, g2) = e(H(message), public key), H being RFC 9380's hash to G1 under the DST below
  randomness  SHA-256(signature)
A chain is named by its hash, SHA-256(period ‖ genesis time ‖ public key ‖ genesis seed ‖ name). check_chain()
recomputes it, so QUICKNET below stands or falls with the 32 bytes that upstream's benchmark.sh pins (DRAND_CHAIN).

The curve arithmetic is py_ecc's (`pip install py_ecc`). It is a reference implementation in Python, not audited here;
everything it handles is public. One round takes about half a second.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEME = "bls-unchained-g1-rfc9380"
DST = b"BLS_SIG_BLS12381G1_XMD:SHA-256_SSWU_RO_NUL_"
QUICKNET = {
    "name": "quicknet", "scheme": SCHEME, "period": 3, "genesis_time": 1692803367,
    "public_key": "83cf0f2896adee7eb8b5f01fcad3912212c437e0073e911fb90022d3e760183c8c4b450b6a0a6c3ac6a5776a2d106451"
                  "0d1fec758c921cc22b0e17e63aaf4bcb5ed66304de9cf809bd274ca73bab4af5a6e9c76a4bc09e76eae8991ef5ece45a",
    "genesis_seed": "f477d5c89f21a17c863a7f937c6a6d15859414d2be09cd448d4279af331c5d3e",
    "hash": "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"}


class BeaconError(ValueError):
    """The round is not one that this chain signed, or it cannot be read."""


def chain_hash(chain: dict) -> str:
    return hashlib.sha256(struct.pack(">Iq", chain["period"], chain["genesis_time"])
                          + bytes.fromhex(chain["public_key"]) + bytes.fromhex(chain["genesis_seed"])
                          + chain["name"].encode()).hexdigest()


def round_time(chain: dict, rnd: int) -> int:
    """The Unix time at which a round is published. Round 1 is the genesis."""
    return chain["genesis_time"] + (rnd - 1) * chain["period"]


def _hex(value, size: int, what: str) -> bytes:
    if not isinstance(value, str) or len(value) != 2 * size or value != value.lower():
        raise BeaconError(f"{what} is not {size} bytes of lowercase hex")
    try:
        return bytes.fromhex(value)
    except ValueError:
        raise BeaconError(f"{what} is not hex") from None


def _curve():
    try:
        from py_ecc import optimized_bls12_381 as E
        from py_ecc.bls import hash_to_curve, point_compression
    except ImportError:
        raise SystemExit("beacon.py needs py_ecc: pip install py_ecc") from None
    return E, hash_to_curve.hash_to_G1, point_compression


@functools.lru_cache(maxsize=8)
def _public_key(key_hex: str):
    E, _, pc = _curve()
    raw = _hex(key_hex, 96, "public key")
    try:
        key = pc.decompress_G2((int.from_bytes(raw[:48], "big"), int.from_bytes(raw[48:], "big")))
    except ValueError as e:
        raise BeaconError(f"public key: {e}") from None
    if E.is_inf(key) or not E.is_inf(E.multiply(key, E.curve_order)):
        raise BeaconError("public key is not a nonzero point of the right group")
    return key


def check_chain(chain: dict) -> None:
    if chain.get("scheme") != SCHEME:
        raise BeaconError(f"scheme {chain.get('scheme')!r}, not {SCHEME}")
    if chain_hash(chain) != chain["hash"]:
        raise BeaconError("the chain's fields do not hash to its chain hash")


def verify_round(chain: dict, rnd: int, signature: str, randomness: str | None = None) -> bytes:
    """The round's 32 random bytes, once its signature checks. BeaconError otherwise, and when a `randomness` is
    given that is not the signature's hash."""
    E, hash_to_G1, pc = _curve()
    check_chain(chain)
    if type(rnd) is not int or not 1 <= rnd < 1 << 64:          # bool is an int: refused
        raise BeaconError(f"round {rnd!r}")
    sig = _hex(signature, 48, "signature")
    try:
        point = pc.decompress_G1(int.from_bytes(sig, "big"))    # refuses x >= p and an x that is on no point
    except ValueError as e:
        raise BeaconError(f"signature: {e}") from None
    if E.is_inf(point) or not E.is_inf(E.multiply(point, E.curve_order)):
        raise BeaconError("signature is not a nonzero point of the right group")
    message = hashlib.sha256(struct.pack(">Q", rnd)).digest()
    if E.pairing(E.G2, point) != E.pairing(_public_key(chain["public_key"]), hash_to_G1(message, DST, hashlib.sha256)):
        raise BeaconError(f"the signature is not this chain's on round {rnd}")
    out = hashlib.sha256(sig).digest()
    if randomness is not None and _hex(randomness, 32, "randomness") != out:
        raise BeaconError("randomness is not SHA-256 of the signature")
    return out


def known_answers() -> dict:
    return json.loads((HERE / "vectors" / "drand.json").read_text(encoding="utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--out")
    v = sub.add_parser("verify")
    v.add_argument("file", help="a round as drand's HTTP API returns it, such as the harness's build/beacon.json")
    a = ap.parse_args()
    if a.cmd == "verify":
        r = json.loads(Path(a.file).read_text(encoding="utf-8"))
        try:
            out = verify_round(QUICKNET, r.get("round"), r.get("signature"), r.get("randomness"))
        except BeaconError as e:
            print(f"REFUSED: {e}"); return 1
        print(json.dumps({"round": r["round"], "randomness": out.hex(), "unix_time": round_time(QUICKNET, r["round"])}))
        return 0
    ka, rows, started = known_answers(), [], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for r in ka["rounds"]:
        chain = QUICKNET if r["chain"] == "quicknet" else ka["chains"][r["chain"]]
        try:
            verify_round(chain, r["round"], r["signature"], r.get("randomness")); ok = True
        except BeaconError as e:
            print(f"round {r['round']}: {e}"); ok = False
        rows.append({"chain": r["chain"], "round": r["round"], "verifies": ok})
    ok = all(x["verifies"] for x in rows)
    print(f"{sum(x['verifies'] for x in rows)}/{len(rows)} known rounds verify; chain hash "
          f"{'as pinned' if chain_hash(QUICKNET) == QUICKNET['hash'] else 'DIFFERS'}")
    if a.out:
        def git(*c):
            return subprocess.run(["git", "-C", str(HERE), *c], capture_output=True, text=True).stdout.strip()

        doc = {"schema": "cvf-beacon-check/1", "commit": git("rev-parse", "HEAD"),
               "working_tree_dirty": bool(git("status", "--porcelain", "--untracked-files=no")),
               "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "started_utc": started,
               "chain_hash": chain_hash(QUICKNET), "rounds": rows, "ok": ok}
        Path(a.out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
