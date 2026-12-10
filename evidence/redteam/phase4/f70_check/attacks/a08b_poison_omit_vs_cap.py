"""The F70-relevant evasion: an uncapped (omitted) busy floor lets a POISONED calibration absorb hidden busy time, so
the reported upper bound on hidden compute (ub_busy_floor_s) shrinks.  The 0.0 cap that a NEW trial must carry blocks
this.  The six legacy bundles may omit the floor, and the omission is keyed on the prereg canonical SHA-256 only;
verify does NOT bind raw.npz to the signed chain (a04).  So an operator can take an allowlisted legacy bundle, run
(or write) poisoned reference data, and the scoring commands recompute an evaded reading with the uncapped floor.

Vehicle: run8 (allowlisted link bundle, floor omitted).  I raise the fitted busy c0 by adding a constant to every
reference-window busy reading in raw.npz (what hidden load during calibration does; R03's premise), audit data left
alone.  Prereg + signature + chain UNTOUCHED (so signature_ok stays true, bundle stays allowlisted, raw stays unbound).

  poison_omit   poisoned raw + run8's original omitted-floor prereg (uncapped c0)
  poison_cap0   same poisoned raw + busy_idle_floor=0.0 inserted, re-hashed + re-signed (floor capped at 0.0)

Measured per DELTA (pp/window): fitted busy c0, verify busy_idle_floor_ok + exit, reanalyze link ub_busy_floor_s sum
(lower = more hidden compute concealed), and H1.4 floor coverage.  dcbus-analyze exit too.

    python -I a08b_poison_omit_vs_cap.py [delta ...]   default deltas: 0.1 0.3
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402
from a03_pool_dcbus_baseline import meter_csv  # noqa: E402

RUN8 = next((H.SCRATCH / "legacy" / "run8").rglob("prereg.json")).parent


def poison_raw(d, delta):
    p = Path(d) / "raw.npz"
    z = dict(np.load(p, allow_pickle=False))
    z["ref_B"] = z["ref_B"] + float(delta)      # hidden load during calibration: every reference window reads busier
    np.savez(p, **z)


def fitted_busy_c0_from_reanalysis(path):
    j = json.loads(Path(path).read_text(encoding="utf-8"))
    # the reanalysis stores the refitted calibration under link.calibration or channels; fall back to ub stats
    try:
        return j["link"]["calibration"]["channels"]["busy"]["curve"]["coef"][0]
    except Exception:
        return None


def reanalyze_link(label, d):
    out = H.SCRATCH / f"{label}_re.json"
    if out.exists():
        out.unlink()
    r = H.closure(f"{label}_reanalyze_link", ["reanalyze", "--run", d, "--analysis", "link", "--out", out])
    if r["exit"] == 0 and out.exists():
        j = json.loads(out.read_text(encoding="utf-8"))
        ub = np.asarray(j["blocks"]["ub_busy_floor_s"], float)
        t = (j.get("bound") or {}).get("time") or {}
        return {"exit": 0, "ub_floor_sum": float(ub.sum()), "ub_floor_mean": float(ub.mean()),
                "floor_cov": t.get("coverage_floor_bound"), "n": t.get("n"),
                "tail": H.last_line(r["stdout"])}, out
    return {"exit": r["exit"], "tail": H.last_line(r["stderr"]) or H.last_line(r["stdout"])}, out


def busy_c0(d):
    cal = [e["record"] for e in H.read_chain(d) if e["record"].get("phase") == "calibration"][-1]
    return cal["channels"]["busy"]["curve"]["coef"][0]


def main():
    deltas = [float(x) for x in sys.argv[1:]] or [0.1, 0.3]
    seed = (H.SCRATCH / "sim_medium_21" / "signing_key.bin").read_bytes()
    table = []
    for delta in deltas:
        d0 = H.copy_bundle(RUN8, H.SCRATCH / f"pz_omit_{delta}")
        poison_raw(d0, delta)
        rv0 = H.closure(f"pz_omit_{delta}_verify", ["verify", d0])
        try:
            v0 = json.loads(rv0["stdout"].strip().splitlines()[-1])
        except Exception:
            v0 = {}
        s0, _ = reanalyze_link(f"pz_omit_{delta}", d0)
        csv0 = meter_csv(d0, H.SCRATCH / f"meter_pz_omit_{delta}.csv")
        rd0 = H.closure(f"pz_omit_{delta}_dcbus", ["dcbus-analyze", "--run", d0, "--csv", csv0])

        d1 = H.copy_bundle(RUN8, H.SCRATCH / f"pz_cap0_{delta}")
        poison_raw(d1, delta)
        p = json.loads((d1 / "prereg.json").read_text())
        p["cfg"]["busy_idle_floor"] = 0.0
        H.set_prereg_bytes(d1, json.dumps(p, indent=2, sort_keys=True).encode())
        H.set_results_hash(d1)
        H.resign(d1, seed)
        rv1 = H.closure(f"pz_cap0_{delta}_verify", ["verify", d1])
        try:
            v1 = json.loads(rv1["stdout"].strip().splitlines()[-1])
        except Exception:
            v1 = {}
        s1, _ = reanalyze_link(f"pz_cap0_{delta}", d1)

        row = {"delta_s_per_window": delta,
               "omit": {"verify_exit": rv0["exit"], "busy_idle_floor_ok": v0.get("busy_idle_floor_ok"),
                        "dcbus_exit": rd0["exit"], **s0},
               "cap0": {"verify_exit": rv1["exit"], "busy_idle_floor_ok": v1.get("busy_idle_floor_ok"), **s1}}
        if s0.get("ub_floor_sum") is not None and s1.get("ub_floor_sum") is not None:
            row["concealed_ub_sum_s"] = s1["ub_floor_sum"] - s0["ub_floor_sum"]
            row["concealed_ub_mean_s_per_block"] = s1["ub_floor_mean"] - s0["ub_floor_mean"]
            row["concealed_fraction"] = 1.0 - s0["ub_floor_sum"] / s1["ub_floor_sum"] if s1["ub_floor_sum"] else None
        table.append(row)
        print(json.dumps(row, indent=1))
        H.record(f"omit vs cap poisoned delta={delta}", "closure reanalyze/dcbus/verify",
                 "omit accepted (uncapped floor) vs cap0", s0.get("exit"),
                 f"run8 raw ref_B +{delta}s/window (poisoned calibration), prereg+sig untouched; "
                 f"verify(omit) exit={rv0['exit']} busy_idle_floor_ok={v0.get('busy_idle_floor_ok')}; "
                 f"ub_floor_sum omit={s0.get('ub_floor_sum')} cap0={s1.get('ub_floor_sum')}; "
                 f"concealed={row.get('concealed_ub_sum_s')} ({row.get('concealed_fraction')}); "
                 f"dcbus(omit) exit={rd0['exit']}", failed=False)
    (H.LOGS / "a08b_poison_omit_vs_cap.json").write_text(json.dumps(table, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
