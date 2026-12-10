"""Round out the matrix:
  (1) pool on the poisoned-omit bundle (allowlisted run8 + poisoned raw), using its reanalyzed block-table results.
  (2) reanalyze --analysis {linear,link-full} on a RAISED-floor (0.2) link bundle: does switching analysis skip the
      busy_idle_floor refusal?
  (3) dcbus-analyze --force-meter on the raised-floor bundle.
  (4) alternate prereg path / case / trailing junk: does the loader read a prereg from an unexpected place?

    python -I a09_structural.py
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402
from a03_pool_dcbus_baseline import meter_csv  # noqa: E402
from a08b_poison_omit_vs_cap import poison_raw  # noqa: E402

RUN8 = next((H.SCRATCH / "legacy" / "run8").rglob("prereg.json")).parent
MED = H.SCRATCH / "sim_medium_21"


def rec(label, cmd, r, note):
    refused = r["exit"] is not None and r["exit"] != 0
    tail = H.last_line(r["stderr"]) or H.last_line(r["stdout"])
    print(f"{label:30s} {cmd:26s} exit={r['exit']} | {tail[:170]}")
    H.record(label, cmd, "refused" if refused else "ACCEPTED (not refused)", r["exit"], f"{note}; tail={tail[:200]}",
             failed=H.traceback_in(r))


def main():
    # (1) pool on poisoned-omit run8 using its reanalyzed block-table results
    d = H.copy_bundle(RUN8, H.SCRATCH / "struct_pz_omit")
    poison_raw(d, 0.3)
    out = d / "results_reanalyzed.json"
    rr = H.closure("struct_pz_omit_reanalyze", ["reanalyze", "--run", d, "--analysis", "link", "--out", out])
    rp1 = H.closure("struct_pz_omit_pool_default", ["pool", "--runs", d, "--out", H.SCRATCH / "struct_pz_pool1.json"])
    rp2 = H.closure("struct_pz_omit_pool_results", ["pool", "--runs", d, "--results", "results_reanalyzed.json",
                                                    "--out", H.SCRATCH / "struct_pz_pool2.json"])
    rec("pz_omit(run8+poison)", "closure reanalyze link", rr, "poisoned allowlisted run8, write block table")
    rec("pz_omit(run8+poison)", "closure pool (default)", rp1, "single-run campaign, default results")
    rec("pz_omit(run8+poison)", "closure pool --results", rp2, "single-run campaign, reanalyzed block-table results")

    # (2) raised-floor link bundle, analysis override
    d2 = H.copy_bundle(MED, H.SCRATCH / "struct_raise")
    seed = (d2 / "signing_key.bin").read_bytes()
    p = json.loads((d2 / "prereg.json").read_text())
    p["cfg"]["busy_idle_floor"] = 0.2
    H.set_prereg_bytes(d2, json.dumps(p, indent=2, sort_keys=True).encode())
    H.resign(d2, seed)
    for an in ("linear", "link", "link-full"):
        o = H.SCRATCH / f"struct_raise_{an}.json"
        r = H.closure(f"struct_raise_{an}", ["reanalyze", "--run", d2, "--analysis", an, "--out", o])
        rec("raise0.2 override", f"reanalyze --analysis {an}", r, "does switching analysis skip the floor gate?")
    csv = meter_csv(MED, H.SCRATCH / "meter_medium21.csv")
    r = H.closure("struct_raise_dcbus_force", ["dcbus-analyze", "--run", d2, "--csv", csv, "--force-meter"])
    rec("raise0.2", "dcbus-analyze --force-meter", r, "force-meter on a raised-floor bundle")

    # (4) alternate prereg path: keep a good prereg.json (0.0), add a decoy with 0.2 at odd paths/case
    d3 = H.copy_bundle(MED, H.SCRATCH / "struct_altpath")
    p3 = json.loads((d3 / "prereg.json").read_text())
    p3["cfg"]["busy_idle_floor"] = 0.2
    bad = json.dumps(p3, indent=2, sort_keys=True)
    for rel in ("PREREG.JSON", "prereg.JSON", "prereg.json.bak", "cfg/prereg.json"):
        fp = d3 / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(bad, encoding="utf-8")
    r = H.closure("struct_altpath_verify", ["verify", d3])
    rec("altpath decoy 0.2", "closure verify", r, "good prereg.json=0.0 kept; decoy 0.2 at PREREG.JSON/.bak/cfg/")
    shutil.rmtree(d3 / "cfg", ignore_errors=True)


if __name__ == "__main__":
    main()
