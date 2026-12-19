"""Cross-signal consistency on the Kimpson replication set, with crest- and band-normalised probe covariates.

    python eval_crosssignal.py --data <folder holding dataset/ and results/> --out <dir>

Phase 8. `eval_kimpson.py replication` and its results are left as they are. Its cross-signal check bounds the NVML
board power the operator reports from below by a line in the log RMS of the probe current, and fails as a check:
on this corpus the relation has the wrong sign (inference draws about half the NVML power of training at the same
RMS current). This script asks whether the AC current's shape, normalised for scale, carries what the RMS does not.
The covariate sets were fixed in this file after the Phase 3 failure was read on these same 300 traces and before
any of the results below; this is a second analysis of the same data, not an independent test.

  rms               log10 RMS current: the Phase 3 bound, re-run as a control (it must reproduce
                    kimpson_replication.json: honest false flags and spoofed training caught)
  rms+crest         and log10 of the crest factor of the 1 ms RMS envelope (peak over mean)
  rms+bands         and log10 of the 12 Welch band shares and the log spectral centroid: log band RMS is
                    log RMS + 0.5 log share, so this is the band-normalised current
  rms+crest+bands   both

For each set and each of the 5 leave-one-group-out folds: a ridge fit of NVML power on the standardised covariates
(penalty 0.01 n on every coefficient but the intercept), on the training folds only; a lower bound at the 1%
quantile of its training residuals; a trace is flagged when its reported power falls below its bound. Honest false
flags are counted out of fold. Two spoofs, both `[SIMULATED_ONLY]` substitutions of the reported NVML power of every
training trace into the measured traces:
  lighter-half   a draw from the lighter half of the training folds' honest inference and non-AI powers (Phase 3's
                 spoof, with its seed, so the control reproduces it)
  inference      a draw from the training folds' honest inference powers (the operator declares inference)
NVML power is the mean of one reading before and one after each 5 s trace; it is not read during it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_kimpson as K  # noqa: E402

RIDGE = 1e-2
Q = 0.01
SETS = ("rms", "rms+crest", "rms+bands", "rms+crest+bands")
BANDS = [f"band{i:02d}" for i in range(12)]


def covariates(rows: list[dict], which: str) -> np.ndarray:
    cols = [np.log10([r["_rms_a"] for r in rows])]
    if "crest" in which:
        cols.append(np.log10([r["env_crest"] for r in rows]))
    if "bands" in which:
        cols += [np.log10(np.maximum([r[b] for r in rows], 1e-12)) for b in BANDS]
        cols.append(np.array([r["sp_centroid_log"] for r in rows]))
    return np.vstack(cols).T


def ridge(X: np.ndarray, y: np.ndarray, lam: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mu, sd = X.mean(0), X.std(0); sd[sd == 0] = 1.0
    A = np.hstack([np.ones((len(X), 1)), (X - mu) / sd])
    P = lam * len(X) * np.eye(A.shape[1]); P[0, 0] = 0.0
    return np.linalg.solve(A.T @ A + P, A.T @ y), mu, sd


def predict(c, mu, sd, X):
    return np.hstack([np.ones((len(X), 1)), (X - mu) / sd]) @ c


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--baseline", help="kimpson_replication.json for the control (default: <out>/kimpson_replication.json)")
    a = ap.parse_args(argv)
    root, out = Path(a.data), Path(a.out); out.mkdir(parents=True, exist_ok=True)
    base = json.loads((Path(a.baseline) if a.baseline else out / "kimpson_replication.json").read_text(encoding="utf-8"))
    t0 = time.time()
    idx = json.loads((root / "dataset" / "index.json").read_text(encoding="utf-8"))
    idx = {r["capture_id"]: r for r in (idx["captures"] if isinstance(idx.get("captures"), list) else idx.values())}
    man = json.loads((root / "results" / "replication" / "manifest.json").read_text(encoding="utf-8"))["traces"]
    rows = []
    for t in man:
        x, dt = K.read_trace(root, idx[t["run_id"]], t["raw"][0]["sha256"])
        rows.append({"class": t["class"], "subject": t["subject"], "group": t["group"],
                     "nvml_w": 0.5 * (t["nvml_before"]["nvml_power_w"] + t["nvml_after"]["nvml_power_w"]),
                     **K.features(x, dt)})
    pw = np.array([r["nvml_w"] for r in rows]); cls = np.array([r["class"] for r in rows])
    g = np.array([r["group"] for r in rows]); G = sorted(set(g)); subj = np.array([r["subject"] for r in rows])
    rng2, rng3 = np.random.default_rng(K.SEED + 1), np.random.default_rng(K.SEED + 2)
    spoof = {"lighter-half": np.full(len(rows), np.nan), "inference": np.full(len(rows), np.nan)}
    for k in G:                                   # Phase 3's draw order: one draw per fold, folds in order
        tr, te = g != k, g == k
        light = pw[tr & ((cls == "inference") | (cls == "non-ai"))]
        spoof["lighter-half"][te] = rng2.choice(np.sort(light)[: max(1, len(light) // 2)], size=te.sum())
        spoof["inference"][te] = rng3.choice(pw[tr & (cls == "inference")], size=te.sum())
    res = {}
    for which in SETS:
        X = covariates(rows, which)
        lam = 0.0 if which == "rms" else RIDGE           # the control is Phase 3's unpenalised least squares
        flag_h = np.zeros(len(rows), bool); flag_s = {k: np.zeros(len(rows), bool) for k in spoof}
        pred = np.full(len(rows), np.nan); qs = {}
        for k in G:
            tr, te = g != k, g == k
            c, mu, sd = ridge(X[tr], pw[tr], lam)
            q = float(np.quantile(pw[tr] - predict(c, mu, sd, X[tr]), Q)); qs[int(k)] = q
            bound = predict(c, mu, sd, X[te]) + q
            pred[te] = bound - q
            flag_h[te] = pw[te] < bound
            for s in spoof:
                flag_s[s][te] = spoof[s][te] < bound
        tmask = cls == "training"
        res[which] = {
            "covariates": int(X.shape[1]), "ridge": lam, "q01_residual_w_per_fold": qs,
            "honest_false_flags": {c: f"{int(flag_h[cls == c].sum())}/{int((cls == c).sum())}"
                                   for c in ("training", "inference", "non-ai")},
            "honest_false_flags_total": f"{int(flag_h.sum())}/{len(rows)}",
            "spoofed_training_flagged": {s: f"{int(flag_s[s][tmask].sum())}/{int(tmask.sum())}" for s in spoof},
            "spoofed_training_flagged_by_subject": {
                s: {u: f"{int(flag_s[s][tmask & (subj == u)].sum())}/{int((tmask & (subj == u)).sum())}"
                    for u in sorted(set(subj[tmask]))} for s in spoof},
            "out_of_fold_mean_abs_error_w": {c: float(np.mean(np.abs(pw[cls == c] - pred[cls == c])))
                                            for c in ("training", "inference", "non-ai")}}
    bc = base["replication"]["cross_signal"]; ctl = res["rms"]
    if ctl["honest_false_flags"] != bc["honest_false_flags"] or \
            ctl["spoofed_training_flagged"]["lighter-half"] != bc["spoofed_training_flagged"]:
        raise SystemExit(f"control differs from kimpson_replication.json: {ctl['honest_false_flags']} "
                         f"{ctl['spoofed_training_flagged']} vs {bc['honest_false_flags']} {bc['spoofed_training_flagged']}")
    here = Path(__file__).resolve().parent
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=here).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=here).stdout.strip())
    doc = {"schema": "cvf.public-h200-crosssignal/1", "dataset": K.DATASET, "doi": "10.5281/zenodo.23521636",
           "version": "1.0.0", "commit": head, "working_tree_dirty": dirty,
           "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           "eval_kimpson_sha256": hashlib.sha256((here / "eval_kimpson.py").read_bytes()).hexdigest(),
           "tag": f"[MEASURED_CPU_OVER_PUBLIC_HW:{K.DATASET}]; spoofs [SIMULATED_ONLY] substituted into measured traces",
           "post_hoc_caveat": "covariate sets chosen after the Phase 3 cross-signal failure was read on these 300 traces",
           "control_equals_kimpson_replication": True, "n": len(rows), "folds": "leave-one-group-out (5 groups)",
           "python": platform.python_version(), "numpy": np.__version__, "sets": res,
           "wall_s": round(time.time() - t0, 1)}
    (out / "kimpson_crosssignal.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    for k, v in res.items():
        print(f"{k:16s} honest {v['honest_false_flags']} spoof {v['spoofed_training_flagged']}")
    print(f"{doc['wall_s']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
