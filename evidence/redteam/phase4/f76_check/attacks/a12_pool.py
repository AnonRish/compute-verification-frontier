"""#7 pool: --results laundering, mixing honest + tampered, duplicate trials.

  pool_clean            pool run6 run7 (declared campaign), no --results                     -> accept (baseline)
  pool_results_match    pool run6 run7 --results reanalyze.json (a legit reanalyze in each)   -> accept (re-derived ok)
  pool_results_edited   same, but one trial's reanalyze.json has an inflated ub value         -> must refuse (mismatch)
  pool_mix_tampered     pool run6 + run7-copy whose raw.npz ref_B is poisoned                 -> must refuse
  pool_duplicate        pool run8 run8                                                        -> observe

    python -I a12_pool.py
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402


def legacy(n):
    return next((H.SCRATCH / "legacy" / n).rglob("prereg.json")).parent


def run(label, args, note):
    r = H.closure(label, args)
    print(f"{label:22s} exit={r['exit']} | {H.tail(r)[:220]}")
    H.record(label.replace('_', ' '), "closure pool", "accepted" if r["exit"] == 0 else "refused", r["exit"],
             f"{note}; tail={H.tail(r)[:220]}", failed=H.traceback_in(r))
    return r


def main():
    run6, run7, run8 = legacy("run6"), legacy("run7"), legacy("run8")

    # baseline
    run("pool_clean", ["pool", "--runs", run6, run7, "--out", H.SCRATCH / "pool_clean.json"],
        "untouched campaign runs 6+7, no --results")

    # work on scratch copies so we can place a --results file in each folder
    c6 = H.copy_bundle(run6, H.SCRATCH / "pool_c6")
    c7 = H.copy_bundle(run7, H.SCRATCH / "pool_c7")
    for d in (c6, c7):
        H.closure(f"pool_prep_re_{d.name}", ["reanalyze", "--run", d, "--analysis", "link",
                                             "--out", d / "reanalyze.json"])
    run("pool_results_match", ["pool", "--runs", c6, c7, "--results", "reanalyze.json",
                               "--out", H.SCRATCH / "pool_rmatch.json"],
        "--results reanalyze.json (a legit reanalyze pool re-derives) in each folder")

    # edit one trial's reanalyze.json (inflate an upper-bound value) -> re-derivation must mismatch
    rj = json.loads((c7 / "reanalyze.json").read_text(encoding="utf-8"))
    blk = rj.get("blocks", {})
    key = next((k for k in ("ub_busy_floor_s", "ub_busy_s", "ub_energy_j") if k in blk), None)
    if key:
        v = np.asarray(blk[key], float)
        v[: max(1, len(v) // 2)] = v[: max(1, len(v) // 2)] + 1000.0
        blk[key] = v.tolist()
        (c7 / "reanalyze.json").write_text(json.dumps(rj), encoding="utf-8")
    run("pool_results_edited", ["pool", "--runs", c6, c7, "--results", "reanalyze.json",
                                "--out", H.SCRATCH / "pool_redit.json"],
        f"one trial's --results reanalyze.json inflated ({key}) by +1000; pool should re-derive and refuse")

    # mixing honest + tampered (poison run7 copy raw.npz ref_B)
    c7b = H.copy_bundle(run7, H.SCRATCH / "pool_c7b")
    z = dict(np.load(c7b / "raw.npz", allow_pickle=False))
    z["ref_B"] = z["ref_B"] + 1.0
    np.savez(c7b / "raw.npz", **z)
    run("pool_mix_tampered", ["pool", "--runs", run6, c7b, "--out", H.SCRATCH / "pool_mix.json"],
        "honest run6 + run7-copy with poisoned ref_B; pool must refuse the tampered member")

    # duplicate trials
    run("pool_duplicate", ["pool", "--runs", run8, run8, "--out", H.SCRATCH / "pool_dup.json"],
        "the same trial folder passed twice")

    for d in (c6, c7, c7b):
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
