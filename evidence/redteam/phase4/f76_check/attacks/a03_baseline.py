"""Baselines at e72b2c7 on UNTOUCHED bundles: verify, reanalyze (registered analysis and --analysis link), criteria,
drift, dcbus-analyze (meter CSV synthesised from the trial's own raw.npz), physics; and pool on the legacy 6+7 campaign.
Learns what each re-read command prints when it accepts, so later mutations can be compared (positive controls).

    python -I a03_baseline.py [names ...]       names from: sim_smoke_13 sim_medium_21 run3..run8 (default: all)
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402


def legacy(n):
    return next((H.SCRATCH / "legacy" / n).rglob("prereg.json")).parent


def trials():
    t = {"sim_smoke_13": H.SCRATCH / "sim_smoke_13", "sim_medium_21": H.SCRATCH / "sim_medium_21"}
    for n in ("run3", "run4", "run5", "run6", "run7", "run8"):
        t[n] = legacy(n)
    return t


def meter_csv(d, out, scale=1.0, offset_s=0.0, raw=None):
    """timestamp_s,power_w per window from a trial's raw arrays (window start t0 + dt/2, E/dt)."""
    z = np.load(Path(raw or (Path(d) / "raw.npz")), allow_pickle=False)
    pre = json.loads((Path(d) / "prereg.json").read_text(encoding="utf-8"))
    dt = float(pre["cfg"].get("dt", 1.0))
    t = np.concatenate([z["ref_t0"], z["aud_t0"]])
    e = np.concatenate([z["ref_E"], z["aud_E"]])
    o = np.argsort(t)
    lines = ["timestamp_s,power_w"] + [f"{t[i] + dt / 2 + offset_s:.6f},{scale * e[i] / dt:.6f}" for i in o]
    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return Path(out)


def floor_sum(path):
    try:
        j = json.loads(Path(path).read_text(encoding="utf-8"))
        return float(np.asarray(j["blocks"]["ub_busy_floor_s"], float).sum())
    except Exception:
        return None


def run(label, args, note, target, failed_on_tb=True):
    r = H.closure(label, args)
    t = H.tail(r)
    print(f"{label}: exit={r['exit']} wall_ms={r['wall_ms']} | {t[:260]}")
    H.record(label.replace("_", " "), target, "accepted" if r["exit"] == 0 else "refused", r["exit"],
             f"{note}; tail={t[:260]}", failed=failed_on_tb and H.traceback_in(r))
    return r


def main():
    names = sys.argv[1:] or list(trials())
    T = trials()
    for n in names:
        d = T[n]
        for f in ("results_dcbus.json",):
            if (d / f).exists():
                (d / f).unlink()
        rv = run(f"base_verify_{n}", ["verify", d], f"untouched {n}", "closure verify")
        out = H.SCRATCH / f"base_re_{n}.json"
        if out.exists():
            out.unlink()
        rr = run(f"base_reanalyze_{n}", ["reanalyze", "--run", d, "--out", out], f"untouched {n}, registered analysis",
                 "closure reanalyze")
        outl = H.SCRATCH / f"base_relink_{n}.json"
        if outl.exists():
            outl.unlink()
        rl = run(f"base_reanalyze_link_{n}", ["reanalyze", "--run", d, "--analysis", "link", "--out", outl],
                 f"untouched {n}, --analysis link", "closure reanalyze")
        print("   floor_sum registered:", floor_sum(out), " link:", floor_sum(outl))
        run(f"base_criteria_{n}", ["criteria", "--run", d, "--json"], f"untouched {n}", "closure criteria")
        run(f"base_drift_{n}", ["drift", "--run", d], f"untouched {n}", "closure drift")
        csv = meter_csv(d, H.SCRATCH / f"meter_{n}.csv")
        run(f"base_dcbus_{n}", ["dcbus-analyze", "--run", d, "--csv", csv], f"untouched {n}; meter CSV from own raw",
            "closure dcbus-analyze")
        if (d / "results_dcbus.json").exists():
            (d / "results_dcbus.json").rename(H.SCRATCH / f"base_dcbus_{n}.json")
        run(f"base_physics_{n}", ["physics", "--run", d, "--json"], f"untouched {n}", "closure physics")
        print("   verify json:", json.dumps(H.verify_json(rv))[:900])
    if not sys.argv[1:] or "run6" in names:
        run("base_pool_run6_run7", ["pool", "--runs", T["run6"], T["run7"], "--out", H.SCRATCH / "base_pool67.json"],
            "untouched legacy campaign (runs 6+7)", "closure pool")


if __name__ == "__main__":
    main()
