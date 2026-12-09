"""Step 4.3 Deliverable 1: run the time-channel attacks (closure.timechannel) and write one JSON. [SIMULATED_ONLY]

    python evidence/track4_timechannel/run_sweep.py --out evidence/track4_timechannel/sweep.json [--seeds 101,...]

Every number in the output is a CPU simulation of a synthetic H100-class GPU (closure.timechannel.TraceModel), scored
by the repository's own analysis (trial.analyze_any -> link.audit) and decision rule (criteria.evaluate, H1.4). No GPU.

The JSON starts with a header: the command, git HEAD and whether the tree differs from it, start and end UTC, wall
seconds, exit status and the seeds. A run that raises still writes its header with the error and exits 1.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "packages" / "pilot" / "src"))

import numpy as np  # noqa: E402

from closure import timechannel as TC  # noqa: E402


def git(*a) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True).stdout.strip()


def strip(sw: dict) -> dict:
    """A sensitivity sweep without its per-seed cell tables (kept for the primary runs)."""
    return {**sw, "per_seed": [{k: v for k, v in p.items() if k not in ("cells", "public_calibration")}
                               for p in sw["per_seed"]]}


def headline(sw: dict) -> dict:
    mu = sw["max_undetected_pooled"]
    return {"attack": sw["attack"], "clock": sw["clock"], "H1.4_per_seed": sw["H1.4_per_seed"],
            "breaks_h14_in_simulation": sw["breaks_h14_in_simulation"],
            "pooled_h14_floor_coverage": sw["pooled_h14_floor_coverage"],
            "pooled_flag_combined": sw["pooled_flag_combined"],
            "max_undetected": mu,
            "cells": [{k: c[k] for k in ("intensity", "n_active", "hidden_s_mean", "hidden_time_fraction_mean",
                                         "hidden_capacity_fraction_mean", "hidden_work_share")}
                      | {"flag_rate": c["flag_combined"]["rate"], "h14_coverage": c["h14_floor_coverage"]["rate"],
                         "undetected_and_uncovered": c["undetected_and_uncovered"]}
                      for c in sw["pooled_cells"]]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", default="101,102,103,104,105")
    ap.add_argument("--sens-seeds", default="201,202,203")
    ap.add_argument("--null-seeds", default="301,302,303")
    a = ap.parse_args()
    seeds = [int(s) for s in a.seeds.split(",")]
    sseeds = [int(s) for s in a.sens_seeds.split(",")]
    nseeds = [int(s) for s in a.null_seeds.split(",")]
    t0, start = time.perf_counter(), dt.datetime.now(dt.timezone.utc).isoformat()
    head = {"command": [sys.executable, *sys.argv], "git_head": git("rev-parse", "HEAD"),
            "dirty": bool(git("status", "--porcelain", "--", "packages", "evidence/track4_timechannel")),
            "utc_start": start, "seeds": {"primary": seeds, "sensitivity": sseeds, "null_control": nseeds},
            "python": platform.python_version(), "numpy": np.__version__, "host": platform.platform()}
    out = {"tag": TC.TAG, "what": "time-channel attacks against H1.4 (T4-POWERCAP), CPU simulation, no GPU",
           "header": head}
    code = 0
    try:
        m = TC.TraceModel()
        out["model"] = TC.model_dict(m)
        out["design"] = {"profile": TC.PROFILE, "per_cell": TC.PER_CELL, "n_null": TC.N_NULL,
                         "intensities": {k: list(v) for k, v in TC.INTENSITIES.items()},
                         "cfg_example": {k: v for k, v in vars(TC.trial_config("adaptive_fill",
                                                                               TC.INTENSITIES["adaptive_fill"],
                                                                               seeds[0])).items()
                                         if k not in ("workload",)}}
        out["primary"], out["headline"] = {}, []
        for locked in (False, True):
            key = "locked" if locked else "unlocked"
            out["primary"][key] = {}
            for kind in TC.ATTACKS + (TC.CONTROL,):
                sw = TC.sweep(kind, seeds, m, locked)
                out["primary"][key][kind] = sw
                out["headline"].append(headline(sw))
                print(f"[{key}] {kind}: H1.4 per seed {sw['H1.4_per_seed']}, pooled coverage "
                      f"{sw['pooled_h14_floor_coverage']['k']}/{sw['pooled_h14_floor_coverage']['n']}", flush=True)
        out["null_control"] = {}
        for locked in (False, True):
            rows = []
            for s in nseeds:
                o = TC.run(TC.CONTROL, s, m, locked, intensities=(0.1,), per_cell=0, n_null=400)
                fp = o["res"]["false_positive"]
                rows.append({"seed": s, **{c: {"k": fp[c]["k"], "n": fp[c]["n"], "rate": fp[c]["rate"]}
                                           for c in ("combined", "busy", "energy")}})
            k, n = sum(r["combined"]["k"] for r in rows), sum(r["combined"]["n"] for r in rows)
            out["null_control"]["locked" if locked else "unlocked"] = {"per_seed": rows,
                                                                       "pooled_combined": TC._rate(k, n)}
        sens = {}
        for name, mm, kinds in (("noise_x0.5", TC.scaled_noise(m, 0.5), TC.ATTACKS),
                                ("noise_x2", TC.scaled_noise(m, 2.0), TC.ATTACKS),
                                ("idle_capacity_0.3_pdyn_1000", TC.replace(m, rho_v=0.7, p_dyn_w=1000.0),
                                 ("mimic_overlap",)),
                                ("k_power_3.5", TC.replace(m, k_power=3.5), ("mimic_overlap",)),
                                ("k_power_2.0", TC.replace(m, k_power=2.0), ("mimic_overlap",))):
            sens[name] = {"model": TC.model_dict(mm)}
            for locked in (False, True):
                for kind in kinds:
                    sw = TC.sweep(kind, sseeds, mm, locked)
                    sens[name][f"{'locked' if locked else 'unlocked'}/{kind}"] = {"headline": headline(sw),
                                                                                  "sweep": strip(sw)}
                    print(f"[sens {name} {'locked' if locked else 'unlocked'}] {kind}: "
                          f"{sw['H1.4_per_seed']}", flush=True)
        out["sensitivity"] = sens
    except Exception:  # noqa: BLE001
        code = 1
        out["error"] = traceback.format_exc()
        print(out["error"], file=sys.stderr)
    head["utc_end"] = dt.datetime.now(dt.timezone.utc).isoformat()
    head["wall_s"] = round(time.perf_counter() - t0, 3)
    head["exit"] = code
    p = Path(a.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    print(f"wrote {p} (exit {code}, {head['wall_s']} s)")
    return code


if __name__ == "__main__":
    sys.exit(main())
