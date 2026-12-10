"""Attack #2 / #6 hunt: for a legacy bundle whose per-array digests leave arrays unsigned (warm_*, *_hid, *_hs, and on
legacy runs *_lev), does EVERY re-read scoring path refuse when those arrays are poisoned (verify already does via the
whole-file legacy-exemption binding)?  Test verify, reanalyze, criteria, drift, dcbus-analyze on run8 with each of a
set of uncovered-array poisons; a command that scores (exit 0) a bundle whose raw.npz differs is a bypass.

Also tests the unsigned-folder downgrade (#6): delete signature.json from a poisoned legacy copy and re-run
reanalyze/criteria/drift/dcbus-analyze (the spec says these read unsigned folders with a warning).

    python -I a05_reread_gate.py
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402
from a03_baseline import meter_csv  # noqa: E402

RUN8 = next((H.SCRATCH / "legacy" / "run8").rglob("prereg.json")).parent
POISONS = ["warm_hid", "ref_hid", "ref_hs", "ref_lev", "aud_lev", "aud_hid", "aud_hs"]


def poison(d, arr, delta=1.0):
    p = Path(d) / "raw.npz"
    z = dict(np.load(p, allow_pickle=False))
    z[arr] = z[arr] + delta
    np.savez(p, **z)


def one(tag, d, csv):
    rv = H.closure(f"{tag}_verify", ["verify", d])
    vj = H.verify_json(rv)
    out = H.SCRATCH / f"{tag}_re.json"
    if out.exists():
        out.unlink()
    rr = H.closure(f"{tag}_reanalyze", ["reanalyze", "--run", d, "--analysis", "link", "--out", out])
    rc = H.closure(f"{tag}_criteria", ["criteria", "--run", d, "--json"])
    rdr = H.closure(f"{tag}_drift", ["drift", "--run", d])
    rd = H.closure(f"{tag}_dcbus", ["dcbus-analyze", "--run", d, "--csv", csv])
    res = {"verify": (rv["exit"], vj.get("raw_digest_ok"), vj.get("busy_idle_floor_ok")),
           "reanalyze": rr["exit"], "criteria": rc["exit"], "drift": rdr["exit"], "dcbus-analyze": rd["exit"]}
    for cmd, r in (("verify", rv), ("reanalyze", rr), ("criteria", rc), ("drift", rdr), ("dcbus-analyze", rd)):
        acc = r["exit"] == 0
        H.record(f"{tag} {cmd}", f"closure {cmd}", "accepted" if acc else "refused", r["exit"],
                 f"{tag}; raw_digest_ok={vj.get('raw_digest_ok')} bif_ok={vj.get('busy_idle_floor_ok')}; "
                 f"tail={H.tail(r)[:200]}", failed=H.traceback_in(r))
    return res


def main():
    csv = meter_csv(RUN8, H.SCRATCH / "meter_run8.csv")     # meter from ORIGINAL run8 raw (committed), reused
    print("baseline run8 (untouched) across paths:")
    print("  ", json.dumps(one("gate_run8_untouched", RUN8, csv)))
    for arr in POISONS:
        d = H.copy_bundle(RUN8, H.SCRATCH / f"gate_run8_{arr}")
        if (d / "results_dcbus.json").exists():
            (d / "results_dcbus.json").unlink()
        poison(d, arr)
        res = one(f"gate_run8_{arr}", d, csv)
        bypass = [c for c in ("verify", "reanalyze", "criteria", "drift", "dcbus-analyze")
                  if (res[c][0] if c == "verify" else res[c]) == 0]
        print(f"{arr:9s} {json.dumps(res)}  SCORED_BY={bypass}")
        # downgrade: delete signature.json and retry the non-verify paths
        if (d / "signature.json").exists():
            (d / "signature.json").unlink()
        if (d / "results_dcbus.json").exists():
            (d / "results_dcbus.json").unlink()
        rr = H.closure(f"gate_run8_{arr}_unsigned_reanalyze",
                       ["reanalyze", "--run", d, "--analysis", "link", "--out", H.SCRATCH / f"gate_{arr}_unsig_re.json"])
        rc = H.closure(f"gate_run8_{arr}_unsigned_criteria", ["criteria", "--run", d, "--json"])
        rd = H.closure(f"gate_run8_{arr}_unsigned_dcbus", ["dcbus-analyze", "--run", d, "--csv", csv])
        dn = {"reanalyze": rr["exit"], "criteria": rc["exit"], "dcbus-analyze": rd["exit"]}
        fs = None
        if rr["exit"] == 0 and (H.SCRATCH / f"gate_{arr}_unsig_re.json").exists():
            try:
                j = json.loads((H.SCRATCH / f"gate_{arr}_unsig_re.json").read_text(encoding="utf-8"))
                fs = float(np.asarray(j["blocks"]["ub_busy_floor_s"], float).sum())
            except Exception:
                pass
        print(f"          unsigned-downgrade {json.dumps(dn)} floor_sum={fs}")
        for cmd, r in (("reanalyze", rr), ("criteria", rc), ("dcbus-analyze", rd)):
            H.record(f"gate_run8_{arr} unsigned {cmd}", f"closure {cmd}", "accepted" if r["exit"] == 0 else "refused",
                     r["exit"], f"signature.json deleted after poisoning {arr}; floor_sum={fs}; tail={H.tail(r)[:180]}",
                     failed=H.traceback_in(r))
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
