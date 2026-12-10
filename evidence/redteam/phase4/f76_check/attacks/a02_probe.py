"""Black-box probe of a trial bundle's on-disk formats at e72b2c7 (no package source read): chain records and their
keys, which raw.npz arrays the per-array digests cover (and how each digest is computed), whether a whole-file
raw_npz_sha256 is signed, the zip-level layout of raw.npz, and the hash conventions (prereg/results/chain/signature).

    python -I a02_probe.py <trial_dir> [<trial_dir> ...]
"""
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":")).encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def walk(o, path=""):
    """Yield (path, value) for every leaf of a JSON object."""
    if isinstance(o, dict):
        for k, v in o.items():
            yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, o


def probe(d: Path):
    print("=" * 100)
    print("TRIAL", d)
    print("files:", sorted(p.name for p in d.iterdir()))
    raw = d / "raw.npz"
    rb = raw.read_bytes()
    print("raw.npz size", len(rb), "sha256", sha(rb))
    pre = json.loads((d / "prereg.json").read_text(encoding="utf-8"))
    res = json.loads((d / "results.json").read_text(encoding="utf-8"))
    print("prereg top keys:", sorted(pre))
    print("prereg cfg keys:", sorted(pre.get("cfg", {})))
    print("prereg canonical sha:", sha(canon(pre)), " results canonical sha:", sha(canon(res)))
    print("prereg.calibration_head:", pre.get("calibration_head"))
    chain = [json.loads(x) for x in (d / "chain.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    ok_link = True
    prev = "0" * 64
    for e in chain:
        h = sha(canon({k: e[k] for k in ("i", "prev", "record", "ts")}))
        ok_link &= (e["prev"] == prev and h == e["hash"])
        prev = e["hash"]
    print(f"chain: {len(chain)} entries; linkage+hash convention holds: {ok_link}")
    z = np.load(raw, allow_pickle=False)
    arrays = {k: z[k] for k in z.files}
    print("raw.npz arrays:", {k: (str(a.dtype), a.shape) for k, a in arrays.items()})
    with zipfile.ZipFile(io.BytesIO(rb)) as zf:
        for zi in zf.infolist():
            print(f"   zip member {zi.filename!r} comp={zi.compress_type} flags={zi.flag_bits:#x} "
                  f"extra={len(zi.extra)}B comment={zi.comment!r} hdr_off={zi.header_offset} size={zi.file_size}")
        print("   zip comment:", zf.comment)
        members = {zi.filename: zf.read(zi.filename) for zi in zf.infolist()}
    # candidate digests per array
    cand = {}
    for k, a in arrays.items():
        cand[(k, "tobytes")] = sha(a.tobytes())
        cand[(k, "c_f8")] = sha(np.ascontiguousarray(a, dtype=np.float64).tobytes())
        cand[(k, "npy_member")] = sha(members.get(k + ".npy", b""))
        buf = io.BytesIO()
        np.save(buf, a, allow_pickle=False)
        cand[(k, "np.save")] = sha(buf.getvalue())
    covered = set()
    for e in chain:
        r = e["record"]
        ph = r.get("phase")
        print(f"-- chain[{e['i']}] phase={ph!r} keys={sorted(r)} ts={e['ts']}")
        for path, v in walk(r):
            if isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v):
                hits = [f"{k}:{how}" for (k, how), h in cand.items() if h == v]
                extra = []
                if v == sha(rb):
                    extra.append("== sha256(raw.npz file bytes)")
                if v == sha(canon(pre)):
                    extra.append("== canonical prereg")
                if v == sha(canon(res)):
                    extra.append("== canonical results")
                if v == sha((d / "results.json").read_bytes()):
                    extra.append("== results.json file bytes")
                if v == sha((d / "prereg.json").read_bytes()):
                    extra.append("== prereg.json file bytes")
                for ce in chain:
                    if v == ce["hash"]:
                        extra.append(f"== chain[{ce['i']}].hash")
                for hh in hits:
                    covered.add(hh.split(":")[0])
                print(f"     {path} = {v[:16]}..  {hits} {extra}")
            elif path.endswith(("digest", "sha256", "arrays", "names", "keys")) or "digest" in path:
                print(f"     {path} = {str(v)[:120]}")
    print("arrays covered by a per-array digest:", sorted(covered))
    print("arrays NOT covered by any per-array digest:", sorted(set(arrays) - covered))
    sig = json.loads((d / "signature.json").read_text(encoding="utf-8")) if (d / "signature.json").exists() else None
    if sig:
        print("signature.json keys:", sorted(sig), " chain_head==last hash:", sig.get("chain_head") == chain[-1]["hash"],
              " pubkey sha256:", sha(bytes.fromhex(sig["public_key"])))
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            pk = Ed25519PublicKey.from_public_bytes(bytes.fromhex(sig["public_key"]))
            pk.verify(bytes.fromhex(sig["signature"]), sig["chain_head"].encode())
            print("  signature verifies over ASCII-hex chain head: True")
        except Exception as ex:
            print("  signature verify over ASCII-hex head failed:", type(ex).__name__)


if __name__ == "__main__":
    for a in sys.argv[1:]:
        probe(Path(a))
