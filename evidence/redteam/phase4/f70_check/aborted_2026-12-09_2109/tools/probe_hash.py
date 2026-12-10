"""Black-box probe: work out how prereg_sha256 and chain hashes are computed
for a sim trial I generated myself (no package source read)."""
import hashlib
import json
import sys

d = sys.argv[1]
b = open(d + "/prereg.json", "rb").read()
p = json.loads(b)
print("file_sha", hashlib.sha256(b).hexdigest())
for name, kw in [("compact", dict(sort_keys=True, separators=(",", ":"))),
                 ("sorted", dict(sort_keys=True)),
                 ("indent2", dict(sort_keys=True, indent=2))]:
    print(name, hashlib.sha256(json.dumps(p, **kw).encode()).hexdigest())

chain = [json.loads(l) for l in open(d + "/chain.jsonl")]
print("chain0 prereg_sha256", chain[0]["record"]["prereg_sha256"])
e = chain[0]
for keys in [("i", "prev", "record", "ts"), ("prev", "record", "ts"),
             ("i", "prev", "record"), ("prev", "record")]:
    o = {k: e[k] for k in keys}
    for name, kw in [("compact", dict(sort_keys=True, separators=(",", ":"))),
                     ("sorted", dict(sort_keys=True))]:
        h = hashlib.sha256(json.dumps(o, **kw).encode()).hexdigest()
        if h == e["hash"]:
            print("CHAIN MATCH", keys, name)
        rec = json.dumps(e["record"], **kw)
        for s in [e["prev"] + rec, e["prev"] + rec + repr(e["ts"])]:
            if hashlib.sha256(s.encode()).hexdigest() == e["hash"]:
                print("CHAIN MATCH concat", name)
