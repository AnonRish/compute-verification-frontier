"""Black-box probe: raw.npz layout and the chain's audit/ref digest convention."""
import hashlib
import json
import sys

import numpy as np

d = sys.argv[1]
z = np.load(d + "/raw.npz", allow_pickle=False)
for k in z.files:
    a = z[k]
    print(k, a.dtype, a.shape)
chain = [json.loads(l) for l in open(d + "/chain.jsonl")]
dig = chain[1]["record"]
for side in ("ref_digest", "audit_digest"):
    for name, want in dig[side].items():
        hits = []
        for k in z.files:
            a = z[k]
            for lab, b in [("tobytes", a.tobytes()),
                           ("c-f8", np.ascontiguousarray(a, dtype=np.float64).tobytes()),
                           ("le-f8", np.ascontiguousarray(a, dtype="<f8").tobytes())]:
                if hashlib.sha256(b).hexdigest() == want:
                    hits.append((k, lab))
        print(side, name, hits)
