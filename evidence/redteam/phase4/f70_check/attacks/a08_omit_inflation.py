"""Does an OMITTED busy_idle_floor (legacy, uncapped fitted c0) materially inflate the H1.4 floor bound versus the
a-priori 0.0 cap that a new trial must use?  Measured on run8 (link, allowlisted, floor omitted) -- its own data, so
no cfg/shape confound.

  run8_omit    run8 as unpacked: prereg omits busy_idle_floor -> floor uses the fitted c0 (uncapped)
  run8_cap0    run8 copy with cfg.busy_idle_floor = 0.0 inserted, chain re-hashed + re-signed -> floor capped at 0.0

Compare reanalyze --analysis link floor coverage, floor sum, and the per-block floor bound.  The gap is the evasion the
omission buys.  Also records the fitted busy c0 read from each bundle's calibration record (public artifact).

    python -I a08_omit_inflation.py
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

RUN8 = next((H.SCRATCH / "legacy" / "run8").rglob("prereg.json")).parent


def busy_c0(d):
    ch = H.read_chain(d)
    cal = [e["record"] for e in ch if e["record"].get("phase") == "calibration"][-1]
    return cal["channels"]["busy"]["curve"]["coef"][0]


def reanalyze_link(label, d):
    out = H.SCRATCH / f"{label}_re.json"
    if out.exists():
        out.unlink()
    r = H.closure(f"{label}_reanalyze_link", ["reanalyze", "--run", d, "--analysis", "link", "--out", out])
    stats = None
    if r["exit"] == 0 and out.exists():
        j = json.loads(out.read_text(encoding="utf-8"))
        ub = np.asarray(j["blocks"]["ub_busy_floor_s"], float)
        t = (j.get("bound") or {}).get("time") or {}
        stats = {"exit": r["exit"], "floor_sum": float(ub.sum()), "floor_cov": t.get("coverage_floor_bound"),
                 "n": t.get("n"), "outcome_tail": H.last_line(r["stdout"])}
    else:
        stats = {"exit": r["exit"], "tail": H.last_line(r["stderr"]) or H.last_line(r["stdout"])}
    return stats, out


def main():
    d0 = H.copy_bundle(RUN8, H.SCRATCH / "run8_omit")
    c0_omit = busy_c0(d0)
    rv0 = H.closure("run8_omit_verify", ["verify", d0])
    s0, out0 = reanalyze_link("run8_omit", d0)
    print("run8_omit    busy_c0_fitted=", c0_omit, "verify_exit=", rv0["exit"], s0)

    d1 = H.copy_bundle(RUN8, H.SCRATCH / "run8_cap0")
    seed = (H.SCRATCH / "sim_medium_21" / "signing_key.bin").read_bytes()
    p = json.loads((d1 / "prereg.json").read_text())
    p["cfg"]["busy_idle_floor"] = 0.0
    H.set_prereg_bytes(d1, json.dumps(p, indent=2, sort_keys=True).encode())
    H.set_results_hash(d1)
    H.resign(d1, seed)
    rv1 = H.closure("run8_cap0_verify", ["verify", d1])
    try:
        v1 = json.loads(rv1["stdout"].strip().splitlines()[-1])
    except Exception:
        v1 = {"unparsed": H.last_line(rv1["stdout"])}
    s1, out1 = reanalyze_link("run8_cap0", d1)
    print("run8_cap0    verify_exit=", rv1["exit"], "busy_idle_floor_ok=", v1.get("busy_idle_floor_ok"), s1)

    delta = None
    if s0.get("floor_sum") is not None and s1.get("floor_sum") is not None:
        a = np.asarray(json.loads(out0.read_text(encoding="utf-8"))["blocks"]["ub_busy_floor_s"], float)
        b = np.asarray(json.loads(out1.read_text(encoding="utf-8"))["blocks"]["ub_busy_floor_s"], float)
        delta = {"mean_floor_bound_omit": float(a.mean()), "mean_floor_bound_cap0": float(b.mean()),
                 "mean_inflation_s_per_block": float((a - b).mean()),
                 "floor_cov_omit": s0.get("floor_cov"), "floor_cov_cap0": s1.get("floor_cov")}
    print("INFLATION from omitting busy_idle_floor (uncapped c0 vs 0.0 cap):", json.dumps(delta, indent=1))
    H.record("omit inflation run8", "closure reanalyze --analysis link", "measured", s0.get("exit"),
             f"run8 link floor coverage omitted(uncapped) vs capped0.0 on the SAME data; fitted busy c0={c0_omit}; "
             f"{json.dumps(delta)}", failed=False)
    (H.LOGS / "a08_omit_inflation.json").write_text(json.dumps({"c0": c0_omit, "omit": s0, "cap0": s1,
                                                                "delta": delta}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
