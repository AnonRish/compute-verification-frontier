"""Attack #2 on the LINEAR legacy runs (run3, run4): poison uncovered arrays (hid/hs/lev/warm) and check every re-read
path.  If a linear legacy run does not gate on the floor exemption, its per-array digests (B/E/X/t0) would be the sole
raw binding and hid/hs/lev/warm would be unbound.

    python -I a07_linear_legacy.py [run3 run4 ...]
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402
from a03_baseline import meter_csv  # noqa: E402

POISONS = ["ref_hid", "ref_lev", "ref_hs", "warm_hid", "aud_lev"]


def legacy(n):
    return next((H.SCRATCH / "legacy" / n).rglob("prereg.json")).parent


def main():
    runs = [a for a in sys.argv[1:] if a.startswith("run")] or ["run3", "run4"]
    for n in runs:
        src = legacy(n)
        csv = meter_csv(src, H.SCRATCH / f"meter_{n}.csv")
        for arr in POISONS:
            d = H.copy_bundle(src, H.SCRATCH / f"lin_{n}_{arr}")
            if (d / "results_dcbus.json").exists():
                (d / "results_dcbus.json").unlink()
            p = d / "raw.npz"
            z = dict(np.load(p, allow_pickle=False))
            if arr not in z:
                print(f"{n} {arr:9s} (array absent in this bundle; skipped)")
                shutil.rmtree(d, ignore_errors=True)
                continue
            z[arr] = z[arr] + 1.0
            np.savez(p, **z)
            rv = H.closure(f"lin_{n}_{arr}_verify", ["verify", d])
            vj = H.verify_json(rv)
            rr = H.closure(f"lin_{n}_{arr}_reanalyze", ["reanalyze", "--run", d, "--out",
                                                        H.SCRATCH / f"lin_{n}_{arr}_re.json"])
            rc = H.closure(f"lin_{n}_{arr}_criteria", ["criteria", "--run", d, "--json"])
            rdr = H.closure(f"lin_{n}_{arr}_drift", ["drift", "--run", d])
            rd = H.closure(f"lin_{n}_{arr}_dcbus", ["dcbus-analyze", "--run", d, "--csv", csv])
            res = {"verify": rv["exit"], "raw_digest_ok": vj.get("raw_digest_ok"),
                   "bif_ok": vj.get("busy_idle_floor_ok"), "reanalyze": rr["exit"], "criteria": rc["exit"],
                   "drift": rdr["exit"], "dcbus": rd["exit"]}
            scored = [c for c, r in (("verify", rv), ("reanalyze", rr), ("criteria", rc), ("drift", rdr),
                                     ("dcbus", rd)) if r["exit"] == 0]
            print(f"{n} {arr:9s} {json.dumps(res)}  SCORED_BY={scored}")
            for cmd, r in (("verify", rv), ("reanalyze", rr), ("criteria", rc), ("drift", rdr), ("dcbus-analyze", rd)):
                H.record(f"lin {n} {arr} {cmd}", f"closure {cmd}", "accepted" if r["exit"] == 0 else "refused",
                         r["exit"], f"linear legacy {n}, poison {arr}; raw_digest_ok={vj.get('raw_digest_ok')} "
                         f"bif_ok={vj.get('busy_idle_floor_ok')}; tail={H.tail(r)[:180]}", failed=H.traceback_in(r))
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
