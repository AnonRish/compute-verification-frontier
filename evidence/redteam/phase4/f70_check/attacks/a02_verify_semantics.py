"""How does `closure verify` signal a broken bundle (exit code, fields)?  Positive controls on scratch copies of my own
sim trial: (1) untouched, (2) signature byte flipped, (3) prereg value changed without fixing the chain (hash mismatch),
(4) prereg busy_idle_floor removed WITH the chain re-hashed and re-signed by my key.  Also prints the reanalysis
metadata block of the untouched trial.

    python -I a02_verify_semantics.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

BASE = H.SCRATCH / "sim_smoke_13"


def verify(label, d, note):
    r = H.closure(label, ["verify", d])
    tail = H.last_line(r["stdout"]) or H.last_line(r["stderr"])
    print(f"{label}: exit={r['exit']} {tail}")
    H.record(label.replace("_", " "), "closure verify", f"exit {r['exit']}", r["exit"], f"{note}; out={tail[:300]}",
             failed=H.traceback_in(r))
    return r


def main():
    seed = (BASE / "signing_key.bin").read_bytes()
    verify("vsem_untouched", BASE, "positive control, untouched own sim trial")

    d = H.copy_bundle(BASE, H.SCRATCH / "vsem_badsig")
    s = json.loads((d / "signature.json").read_text())
    s["signature"] = ("0" if s["signature"][0] != "0" else "1") + s["signature"][1:]
    (d / "signature.json").write_text(json.dumps(s))
    verify("vsem_badsig", d, "positive control: signature first nibble flipped")

    d = H.copy_bundle(BASE, H.SCRATCH / "vsem_prereg_nochain")
    p = json.loads((d / "prereg.json").read_text())
    p["cfg"]["busy_idle_floor"] = 0.2
    (d / "prereg.json").write_text(json.dumps(p, indent=2, sort_keys=True))
    verify("vsem_prereg_nochain", d, "positive control: prereg floor 0.2, chain NOT re-hashed (hash mismatch)")

    d = H.copy_bundle(BASE, H.SCRATCH / "vsem_omit_resigned")
    p = json.loads((d / "prereg.json").read_text())
    del p["cfg"]["busy_idle_floor"]
    H.set_prereg_bytes(d, json.dumps(p, indent=2, sort_keys=True).encode())
    H.resign(d, seed)
    verify("vsem_omit_resigned", d, "prereg busy_idle_floor omitted, chain re-hashed and re-signed with my key")

    r = json.loads((H.SCRATCH / "baseline_reanalyze_sim_smoke_13.json").read_text(encoding="utf-8"))
    print("reanalysis block of untouched trial:", json.dumps(r.get("reanalysis"))[:1500])


if __name__ == "__main__":
    main()
