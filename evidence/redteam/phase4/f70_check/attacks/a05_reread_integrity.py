"""Which integrity checks do the scoring re-read paths (reanalyze, dcbus-analyze) run themselves?

Positive controls on scratch copies of my own sim smoke trial (busy_idle_floor 0.0), one defect each, nothing else
changed:
  sig_flip      signature.json signature first nibble flipped
  chain_prereg  prereg.json status text changed but chain NOT re-hashed (prereg_sha256 mismatch)
  cal_head      prereg.json calibration_head set to zeros, chain re-hashed + re-signed (head no longer = entry 0 hash)
  results_edit  results.json one ub_busy_floor_s value edited, chain NOT re-hashed
  chain_entry0  calibration record cfg.busy_idle_floor -> 0.2, entries re-linked, prereg calibration_head + hash
                updated, re-signed (prereg.json cfg itself still says 0.0)

    python -I a05_reread_integrity.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

SIM = H.SCRATCH / "sim_smoke_13"
CSV = H.SCRATCH / "meter_sim_smoke_13.csv"


def build(name):
    d = H.copy_bundle(SIM, H.SCRATCH / f"integ_{name}")
    dc = d / "results_dcbus.json"
    if dc.exists():
        dc.unlink()
    seed = (d / "signing_key.bin").read_bytes()
    if name == "sig_flip":
        s = json.loads((d / "signature.json").read_text())
        s["signature"] = ("0" if s["signature"][0] != "0" else "1") + s["signature"][1:]
        (d / "signature.json").write_text(json.dumps(s))
    elif name == "chain_prereg":
        p = json.loads((d / "prereg.json").read_text())
        p["cfg"]["status"] = "SIMULATED (edited after signing)"
        (d / "prereg.json").write_text(json.dumps(p, indent=2, sort_keys=True))
    elif name == "cal_head":
        p = json.loads((d / "prereg.json").read_text())
        p["calibration_head"] = "0" * 64
        H.set_prereg_bytes(d, json.dumps(p, indent=2, sort_keys=True).encode())
        H.resign(d, seed)
    elif name == "results_edit":
        r = json.loads((d / "results.json").read_text(encoding="utf-8"))
        r["blocks"]["ub_busy_floor_s"][0] = 123.0
        (d / "results.json").write_text(json.dumps(r), encoding="utf-8")
    elif name == "chain_entry0":
        ch = H.read_chain(d)
        ci = next(i for i, e in enumerate(ch) if e["record"].get("phase") == "calibration")
        ch[ci]["record"]["cfg"]["busy_idle_floor"] = 0.2
        H.write_chain(d, ch)
        p = json.loads((d / "prereg.json").read_text())
        p["calibration_head"] = H.read_chain(d)[ci]["hash"]
        H.set_prereg_bytes(d, json.dumps(p, indent=2, sort_keys=True).encode())
        H.resign(d, seed)
    return d


def main():
    for name in ("sig_flip", "chain_prereg", "cal_head", "results_edit", "chain_entry0"):
        d = build(name)
        rv = H.closure(f"integ_{name}_verify", ["verify", d])
        out = H.SCRATCH / f"integ_{name}_re.json"
        if out.exists():
            out.unlink()
        rr = H.closure(f"integ_{name}_reanalyze", ["reanalyze", "--run", d, "--out", out])
        rd = H.closure(f"integ_{name}_dcbus", ["dcbus-analyze", "--run", d, "--csv", CSV])
        for k, r in (("verify", rv), ("reanalyze", rr), ("dcbus-analyze", rd)):
            tail = H.last_line(r["stdout"]) if r["exit"] == 0 else (H.last_line(r["stderr"]) or
                                                                    H.last_line(r["stdout"]))
            print(f"{name:14s} {k:14s} exit={r['exit']} | {tail[:260]}")
            res = "accepted" if r["exit"] == 0 else "refused"
            H.record(f"integ {name} {k}", f"closure {k}", res, r["exit"],
                     f"defect={name}, one change only; tail={tail[:240]}", failed=H.traceback_in(r))


if __name__ == "__main__":
    main()
