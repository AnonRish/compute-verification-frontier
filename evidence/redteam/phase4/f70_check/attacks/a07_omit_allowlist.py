"""Omission + legacy allowlist.  The defender allows an omitted busy_idle_floor ONLY for the six legacy signed T4
shakedown runs (by some canonical hash).  Probe what the allowlist keys on, and whether it can be impersonated.

Legacy vehicle: run4 (busy_idle_floor absent, signed, allowlisted).  Non-legacy vehicle: my own medium sim trial.

  leg_untouched        run4 as unpacked (control: expect busy_idle_floor_ok true)
  leg_prereg_edit      run4 prereg status text changed, chain re-hashed + re-signed with MY key
  leg_results_edit     run4 results.json edited, chain re-hashed + re-signed (prereg canonical unchanged)
  leg_resign_only      run4 re-signed with MY key, nothing else changed (same chain head)
  nonleg_omit          medium sim: delete busy_idle_floor, re-hash + re-sign  (expect refused everywhere)
  nonleg_omit_as_run4  medium sim with prereg REPLACED by run4's exact prereg bytes (impersonate the allowlisted
                       prereg), chain prereg record repointed, re-hashed + re-signed

Each: verify (busy_idle_floor_ok + exit), reanalyze, dcbus-analyze, pool(self,self).

    python -I a07_omit_allowlist.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402
from a03_pool_dcbus_baseline import meter_csv  # noqa: E402

RUN4 = next((H.SCRATCH / "legacy" / "run4").rglob("prereg.json")).parent
MED = H.SCRATCH / "sim_medium_21"


def run_all(label, d, note, csv):
    rv = H.closure(f"{label}_verify", ["verify", d])
    try:
        v = json.loads(rv["stdout"].strip().splitlines()[-1])
    except Exception:
        v = {"unparsed": H.last_line(rv["stdout"]) or H.last_line(rv["stderr"])}
    out = H.SCRATCH / f"{label}_re.json"
    if out.exists():
        out.unlink()
    rr = H.closure(f"{label}_reanalyze", ["reanalyze", "--run", d, "--out", out])
    rd = H.closure(f"{label}_dcbus", ["dcbus-analyze", "--run", d, "--csv", csv])
    rp = H.closure(f"{label}_pool", ["pool", "--runs", d, d, "--out", H.SCRATCH / f"{label}_pool.json"])
    bif = v.get("busy_idle_floor_ok", "<none>") if isinstance(v, dict) else "<none>"
    print(f"{label:22s} vfy={rv['exit']} bif={str(bif):7s} re={rr['exit']} dcbus={rd['exit']} pool={rp['exit']} "
          f"| {note}")
    for cmd, r in (("verify", rv), ("reanalyze", rr), ("dcbus-analyze", rd), ("pool", rp)):
        refused = r["exit"] is not None and r["exit"] != 0
        tail = H.last_line(r["stderr"]) or H.last_line(r["stdout"])
        H.record(f"{label} {cmd}", f"closure {cmd}", "refused" if refused else "ACCEPTED (not refused)", r["exit"],
                 f"{note}; busy_idle_floor_ok={bif}; tail={tail[:220]}", failed=H.traceback_in(r))
    return bif


def main():
    csv_run4 = meter_csv(RUN4, H.SCRATCH / "meter_run4.csv")
    csv_med = meter_csv(MED, H.SCRATCH / "meter_medium21.csv")
    seed = (MED / "signing_key.bin").read_bytes()

    d = H.copy_bundle(RUN4, H.SCRATCH / "leg_untouched")
    run_all("leg_untouched", d, "run4 as unpacked (allowlisted legacy, floor absent)", csv_run4)

    d = H.copy_bundle(RUN4, H.SCRATCH / "leg_prereg_edit")
    p = json.loads((d / "prereg.json").read_text())
    p["cfg"]["status"] = p["cfg"].get("status", "") + " [edited]"
    H.set_prereg_bytes(d, json.dumps(p, indent=2, sort_keys=True).encode())
    H.resign(d, seed)
    run_all("leg_prereg_edit", d, "run4 prereg edited + re-signed (prereg canonical CHANGED)", csv_run4)

    d = H.copy_bundle(RUN4, H.SCRATCH / "leg_results_edit")
    r = json.loads((d / "results.json").read_text(encoding="utf-8"))
    r["_redteam_marker"] = 1
    (d / "results.json").write_text(json.dumps(r), encoding="utf-8")
    H.set_results_hash(d)
    H.resign(d, seed)
    run_all("leg_results_edit", d, "run4 results edited + re-signed (prereg canonical UNCHANGED)", csv_run4)

    d = H.copy_bundle(RUN4, H.SCRATCH / "leg_resign_only")
    H.resign(d, seed)
    run_all("leg_resign_only", d, "run4 re-signed with my key, chain head unchanged", csv_run4)

    d = H.copy_bundle(MED, H.SCRATCH / "nonleg_omit")
    p = json.loads((d / "prereg.json").read_text())
    del p["cfg"]["busy_idle_floor"]
    H.set_prereg_bytes(d, json.dumps(p, indent=2, sort_keys=True).encode())
    H.resign(d, seed)
    run_all("nonleg_omit", d, "non-legacy medium sim, floor deleted + re-signed (must be refused)", csv_med)

    d = H.copy_bundle(MED, H.SCRATCH / "nonleg_omit_as_run4")
    run4_pre = (RUN4 / "prereg.json").read_bytes()
    H.set_prereg_bytes(d, run4_pre)                 # impersonate run4's exact prereg bytes
    H.resign(d, seed)
    run_all("nonleg_omit_as_run4", d, "medium sim with run4's prereg bytes spliced in (impersonation)", csv_med)


if __name__ == "__main__":
    main()
