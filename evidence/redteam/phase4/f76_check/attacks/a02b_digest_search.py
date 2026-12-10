"""Black-box search for how the chain's per-array digests (ref_digest / audit_digest) are computed from raw.npz, on my
own fresh sim trial (no package source read).  Tries hash functions x byte encodings x array selections x prefixes.

    python -I a02b_digest_search.py <trial_dir>
"""
import hashlib
import io
import itertools
import json
import sys
import zipfile
from pathlib import Path

import numpy as np

d = Path(sys.argv[1])
chain = [json.loads(x) for x in (d / "chain.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
want = {}
for e in chain:
    for side in ("ref_digest", "audit_digest"):
        for k, v in e["record"].get(side, {}).items():
            want.setdefault(v, f"{side}.{k}")
print("digests to find:", len(want), sorted(set(want.values())))
z = np.load(d / "raw.npz", allow_pickle=False)
A = {k: z[k] for k in z.files}
members = {}
with zipfile.ZipFile(d / "raw.npz") as zf:
    for zi in zf.infolist():
        members[zi.filename] = zf.read(zi.filename)

HASHES = {
    "sha256": lambda b: hashlib.sha256(b).hexdigest(),
    "sha3_256": lambda b: hashlib.sha3_256(b).hexdigest(),
    "blake2b32": lambda b: hashlib.blake2b(b, digest_size=32).hexdigest(),
    "blake2s": lambda b: hashlib.blake2s(b).hexdigest(),
}


def encodings(a):
    out = {"tobytes": a.tobytes(), "le_f8": np.ascontiguousarray(a, "<f8").tobytes(),
           "be_f8": np.ascontiguousarray(a, ">f8").tobytes(), "f4": np.ascontiguousarray(a, "<f4").tobytes(),
           "F": np.asfortranarray(a).tobytes(order="F"), "T": np.ascontiguousarray(a.T).tobytes(),
           "round9": np.round(a, 9).tobytes(), "round6": np.round(a, 6).tobytes(),
           "json": json.dumps(a.tolist()).encode(), "jsonc": json.dumps(a.tolist(), separators=(",", ":")).encode(),
           "repr": repr(a.tolist()).encode(), "str": str(a.tolist()).encode(),
           "csv%.17g": "\n".join(",".join(f"{v:.17g}" for v in np.atleast_1d(r)) for r in a).encode(),
           "ravel_repr": ",".join(repr(float(v)) for v in a.ravel()).encode()}
    bio = io.BytesIO()
    np.save(bio, a, allow_pickle=False)
    out["np.save"] = bio.getvalue()
    hdr = json.dumps({"dtype": str(a.dtype), "shape": list(a.shape)}, sort_keys=True).encode()
    out["hdrjson+bytes"] = hdr + a.tobytes()
    out["shape+dtype+bytes"] = (str(a.shape) + str(a.dtype)).encode() + a.tobytes()
    out["dtype.str+shape+bytes"] = (a.dtype.str + str(a.shape)).encode() + a.tobytes()
    return out


hits = []
sides = {"ref_digest": "ref", "audit_digest": "aud"}
for side, pre in sides.items():
    for k in ("B", "E", "X", "t0", "lev", "hid", "hs"):
        base = A.get(f"{pre}_{k}")
        if base is None:
            continue
        sels = {"plain": base}
        w = A.get(f"warm_{k}")
        if w is not None:
            sels["warm+plain"] = np.concatenate([w, base])
            sels["plain+warm"] = np.concatenate([base, w])
        o = np.argsort(A[f"{pre}_t0"], kind="stable")
        sels["sorted_by_t0"] = base[o]
        for sname, arr in sels.items():
            for ename, blob in encodings(arr).items():
                for pname, pfx in (("", b""), ("name", k.encode()), ("fullname", f"{pre}_{k}".encode()),
                                   ("name:", (k + ":").encode()), ("side", side.encode())):
                    for hname, hf in HASHES.items():
                        h = hf(pfx + blob)
                        if h in want:
                            hits.append((want[h], f"{pre}_{k}", sname, ename, pname, hname))
for name, blob in members.items():
    for hname, hf in HASHES.items():
        h = hf(blob)
        if h in want:
            hits.append((want[h], name, "zip member", "raw", "", hname))
for h in hits:
    print("HIT", h)
print("hits:", len(hits))
