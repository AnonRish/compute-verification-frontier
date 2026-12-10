"""Black-box probe of a trial bundle's formats, run on a sim trial I generated myself (no package source read).

Works out: how prereg_sha256 (chain record 'prereg') is computed from prereg.json (file bytes or a canonical form),
how each chain entry's hash is computed, which message signature.json signs, and how the raw.npz digests in the
'calibration'/'audit_data' records are computed.  Successor of ../aborted_2026-12-09_2109/tools/probe_*.py (the
prereg record is chain entry 1, not 0, in this version).

    python -I probe_formats.py <trial_dir>
"""
import hashlib
import json
import sys

d = sys.argv[1]
b = open(d + "/prereg.json", "rb").read()
p = json.loads(b)
chain = [json.loads(line) for line in open(d + "/chain.jsonl", encoding="utf-8") if line.strip()]
want = [e["record"]["prereg_sha256"] for e in chain if e["record"].get("phase") == "prereg"][0]
cands = {"file_bytes": b}
for name, kw in [("compact_sorted", dict(sort_keys=True, separators=(",", ":"))),
                 ("default_sorted", dict(sort_keys=True)),
                 ("indent2_sorted", dict(sort_keys=True, indent=2)),
                 ("indent2_unsorted", dict(indent=2)),
                 ("compact_unsorted", dict(separators=(",", ":")))]:
    cands[name] = json.dumps(p, **kw).encode()
    cands[name + "_ensure_ascii_false"] = json.dumps(p, ensure_ascii=False, **kw).encode("utf-8")
print("prereg_sha256 in chain:", want)
for name, blob in cands.items():
    h = hashlib.sha256(blob).hexdigest()
    print(f"  {name:40s} {h} {'MATCH' if h == want else ''}")

print("chain hash convention:")
for e in chain:
    hits = []
    for keys in [("i", "prev", "record", "ts"), ("prev", "record", "ts"), ("i", "prev", "record"), ("prev", "record")]:
        o = {k: e[k] for k in keys}
        for name, kw in [("compact_sorted", dict(sort_keys=True, separators=(",", ":"))),
                         ("default_sorted", dict(sort_keys=True))]:
            if hashlib.sha256(json.dumps(o, **kw).encode()).hexdigest() == e["hash"]:
                hits.append(("obj", keys, name))
            rec = json.dumps(e["record"], **kw)
            for lab, s in [("prev+rec", e["prev"] + rec), ("prev+rec+repr(ts)", e["prev"] + rec + repr(e["ts"]))]:
                if hashlib.sha256(s.encode()).hexdigest() == e["hash"]:
                    hits.append(("concat", lab, name))
    print("  i=", e["i"], e["record"].get("phase"), hits)

sig = json.load(open(d + "/signature.json"))
print("signature.json chain_head == last chain hash:", sig["chain_head"] == chain[-1]["hash"])
try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    pk = Ed25519PublicKey.from_public_bytes(bytes.fromhex(sig["public_key"]))
    for name, msg in [("hex-ascii", sig["chain_head"].encode()), ("raw", bytes.fromhex(sig["chain_head"]))]:
        try:
            pk.verify(bytes.fromhex(sig["signature"]), msg)
            print("  signature verifies over", name)
        except Exception:
            print("  signature does NOT verify over", name)
except ImportError as e:
    print("cryptography missing:", e)

try:
    import numpy as np
    z = np.load(d + "/raw.npz", allow_pickle=False)
    print("raw.npz arrays:", {k: (str(z[k].dtype), z[k].shape) for k in z.files})
    for e in chain:
        r = e["record"]
        for side in ("ref_digest", "audit_digest"):
            if side not in r:
                continue
            for name, want_d in r[side].items():
                hits = []
                for k in z.files:
                    a = z[k]
                    for lab, blob in [("tobytes", a.tobytes()),
                                      ("c-f8", np.ascontiguousarray(a, dtype=np.float64).tobytes())]:
                        if hashlib.sha256(blob).hexdigest() == want_d:
                            hits.append((k, lab))
                print(" ", side, name, hits)
except ImportError as e:
    print("numpy missing:", e)
