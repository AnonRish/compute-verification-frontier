"""NVIDIA GPU attestation for the Lucid kits, through nv-attestation-sdk's local verifier (never run here).

    python lucid_attest.py --out <json>

The calls follow packages/pilot/external/cuda-guard/cuda_guard/hardware.py (NRASAttestationAdapter), the one place
in this repository that uses the SDK; they are not checked against NVIDIA's documentation here. The nonce is fresh
from the OS. The token's claims are written as they come; nothing is judged. Exit 0 when a token was obtained,
1 when the SDK ran but returned no evidence or no token, 2 on an exception (all recorded). The adapter's own call
is bounded by a timeout; here the kit bounds it (`timeout 300`, exit 124).
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time


def claims_of(token: str) -> dict:
    out = {}
    for part in (token if isinstance(token, list) else [token]):
        s = part if isinstance(part, str) else json.dumps(part)
        for seg in s.split(".")[1:2]:
            try:
                out.update(json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4))))
            except ValueError:
                pass
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    nonce = os.urandom(32).hex()
    rec = {"schema": "cvf.lucid.nras/1", "nonce": nonce, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    rc = 0
    try:
        from nv_attestation_sdk import attestation as nva
        c = nva.Attestation()
        c.set_name("cvf_lucid")
        c.set_nonce(nonce)
        c.add_verifier(nva.Devices.GPU, nva.Environment.LOCAL, "", "")
        ev = c.get_evidence()
        rec["evidence_found"] = bool(ev)
        if ev:
            rec["attest_result"] = bool(c.attest(ev))
            tok = c.get_token()
            rec["token_present"] = bool(tok)
            rec["claims"] = claims_of(tok) if tok else {}
        rc = 0 if rec.get("token_present") else 1
    except Exception as e:  # noqa: BLE001 - recorded, not judged
        rec["exception"] = f"{type(e).__name__}: {e}"
        rc = 2
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(rec, f, indent=1)
        f.write("\n")
    print(json.dumps({k: v for k, v in rec.items() if k != "claims"}))
    return rc


if __name__ == "__main__":
    sys.exit(main())
