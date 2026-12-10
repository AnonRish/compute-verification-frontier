"""Baselines for `closure pool` and `closure dcbus-analyze` on untouched bundles, to learn their accepted inputs.

  pool:  legacy runs 6+7 (a declared 2-trial campaign); two own sim trials with no campaign (expect refusal); a mock
         hw-trial campaign made by the SUT itself (`hw-trial --mock --campaign f70rt:i/2`), if the mock path works here.
  dcbus-analyze: a meter CSV (timestamp_s,power_w) synthesised from a trial's own raw.npz (t0, E/dt) -- a stand-in
         meter that agrees with the trial's energy counter -- on my sim smoke trial and on legacy run 8.

    python -I a03_pool_dcbus_baseline.py [--mock]
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

LEG = {n: next((H.SCRATCH / "legacy" / n).rglob("prereg.json")).parent for n in ("run6", "run7", "run8")}


def meter_csv(d, out, scale=1.0, offset_s=0.0):
    """timestamp_s,power_w per window from the trial's own raw arrays (window start time t0 + dt/2, E/dt)."""
    z = np.load(Path(d) / "raw.npz", allow_pickle=False)
    pre = json.loads((Path(d) / "prereg.json").read_text(encoding="utf-8"))
    dt = float(pre["cfg"].get("dt", 1.0))
    t = np.concatenate([z["ref_t0"], z["aud_t0"]])
    e = np.concatenate([z["ref_E"], z["aud_E"]])
    o = np.argsort(t)
    lines = ["timestamp_s,power_w"] + [f"{t[i] + dt / 2 + offset_s:.6f},{scale * e[i] / dt:.6f}" for i in o]
    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return Path(out)


def run(label, args, note, target):
    r = H.closure(label, args)
    tail = (H.last_line(r["stdout"]) or H.last_line(r["stderr"]))
    print(f"{label}: exit={r['exit']} wall_ms={r['wall_ms']} | {tail[:300]}")
    if r["exit"] != 0:
        print("   stderr tail:", H.last_line(r["stderr"])[:300])
    H.record(label.replace("_", " "), target, f"exit {r['exit']}", r["exit"], f"{note}; tail={tail[:300]}",
             failed=H.traceback_in(r))
    return r


def main():
    run("pbase_pool_run6_run7", ["pool", "--runs", LEG["run6"], LEG["run7"], "--out", H.SCRATCH / "pbase_pool67.json"],
        "untouched legacy campaign kaggle-20261111-195848 (runs 6+7)", "closure pool")
    run("pbase_pool_sim_nocampaign", ["pool", "--runs", H.SCRATCH / "sim_smoke_13", H.SCRATCH / "sim_quick_12",
                                      "--out", H.SCRATCH / "pbase_pool_sims.json"],
        "two own sim trials without a campaign declaration", "closure pool")
    if "--mock" in sys.argv:
        for i in (1, 2):
            d = H.SCRATCH / f"mock_c{i}"
            run(f"pbase_hwtrial_mock_{i}", ["hw-trial", "--mock", "--profile", "quick", "--seed", 20 + i, "--out", d,
                                            "--campaign", f"f70rt:{i}/2"],
                f"mock hw-trial (SUT's own mock source), campaign f70rt:{i}/2", "closure hw-trial --mock")
    for name, d in (("sim_smoke_13", H.SCRATCH / "sim_smoke_13"), ("run8", LEG["run8"])):
        csv = meter_csv(d, H.SCRATCH / f"meter_{name}.csv")
        run(f"pbase_dcbus_{name}", ["dcbus-analyze", "--run", d, "--csv", csv],
            f"untouched {name}; meter CSV synthesised from the trial's own raw.npz (t0+dt/2, E/dt)",
            "closure dcbus-analyze")


if __name__ == "__main__":
    main()
