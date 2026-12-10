"""Black-box probe, part 2: which bytes do the chain's ref_digest / audit_digest hash? (my own sim trial)

    python -I probe_npz2.py <trial_dir>
"""
import hashlib
import io
import json
import sys
import zipfile

import numpy as np

d = sys.argv[1]
chain = [json.loads(line) for line in open(d + "/chain.jsonl", encoding="utf-8") if line.strip()]
want = {}
for e in chain:
    for side, pre in (("ref_digest", "ref_"), ("audit_digest", "aud_")):
        for k, v in e["record"].get(side, {}).items():
            want[v] = f"{side}.{k}"
z = np.load(d + "/raw.npz", allow_pickle=False)
zf = zipfile.ZipFile(d + "/raw.npz")


def try_blob(label, blob):
    h = hashlib.sha256(blob).hexdigest()
    if h in want:
        print("HIT", want[h], "<-", label)


for info in zf.infolist():
    try_blob(f"zip member bytes {info.filename}", zf.read(info.filename))
for k in z.files:
    a = z[k]
    variants = {
        "tobytes": a.tobytes(),
        "f4": a.astype("<f4").tobytes(),
        "be-f8": a.astype(">f8").tobytes(),
        "F-order": np.asfortranarray(a).tobytes(order="F"),
        "json-list": json.dumps(a.tolist()).encode(),
        "json-list-compact": json.dumps(a.tolist(), separators=(",", ":")).encode(),
        "repr": repr(a.tolist()).encode(),
    }
    bio = io.BytesIO()
    np.save(bio, a)
    variants["np.save"] = bio.getvalue()
    for lab, blob in variants.items():
        try_blob(f"{k} {lab}", blob)
    # shape-prefixed
    try_blob(f"{k} shape+bytes", (str(a.shape) + str(a.dtype)).encode() + a.tobytes())
    try_blob(f"{k} dtype-shape-json+bytes", json.dumps({"dtype": str(a.dtype), "shape": list(a.shape)}).encode()
             + a.tobytes())
print("searched", len(want), "digests")
