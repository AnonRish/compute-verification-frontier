"""Training-vs-not detection on the published H200 probe-feature tables (Gargiulo and Kulp, Hugging Face).

    python eval_features.py --data <folder with features_930.parquet and features_adv_680.parquet> --out <dir>

Needs numpy and pyarrow (requirements.txt). Fetch the tables with fetch.py, which checks their LFS SHA-256.

What it measures
----------------
A plain L2 logistic regression on the 30 published scale-free features scores each 5 s window as training (full
fine-tuning, LoRA, gradient accumulation) against not-training (inference and the 25 non-AI kernels). It is this
repository's own baseline detector, not the paper's classifier. Every score is out of fold: a fold holds out one
of the 17 model families (all of its genuine and adversarial labels) plus every 17th non-AI kernel, so no family or
kernel is ever scored by a model that saw it.

* AUROC, with a 95% interval from a bootstrap over the 17 folds (families), at the native 9.766 MS/s and at every
  published lower rate.
* TPR at a fixed FPR, two ways. "ROC point": the threshold read off the pooled out-of-fold negatives (the usual ROC
  reading, which picks the threshold on the test negatives). "Deployed": the threshold is the (1 - FPR) quantile of
  inner out-of-fold negative scores computed inside the training folds only, then applied once to the held-out fold;
  its realised FPR is reported beside its TPR. 0.1% FPR cannot be resolved with 420 negative windows: the smallest
  non-zero FPR step is 1/420 = 0.24%. The script reports the TPR at zero observed false positives and the
  Clopper-Pearson 95% upper bound on the FPR that zero of 420 allows, and says so instead of a 0.1% figure.
* Evasion: the 680 adversarial windows (four strategies, each a training workload reshaped to look like something
  else) are scored by (a) the detector trained on genuine data only and (b) an adversary-aware detector that also
  trains on the adversarial windows of the other 16 families. The held-out family's adversarial windows are never
  seen. Detection rate is reported at the deployed 1% threshold.
* False alarms per hour are NOT measured here: the windows are separate 5 s captures, not a continuous recording.
  The figure printed is FPR x 720 windows per hour, labelled as derived. The measured rate comes from the
  continuous negative recordings of the Kimpson corpus (eval_kimpson.py).
* Latency: the decision needs one whole 5 s window. The script times the scoring of one window on this CPU; feature
  extraction from the raw trace is not timed, because the raw traces (157 GB) are not downloaded.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

FEATURES = [f"band{b:02d}" for b in range(14)] + [
    "sp_centroid", "sp_spread", "sp_skew", "sp_entropy", "sp_roll85", "sp_roll95",
    "frac_below_2k", "frac_above_200k",
    "env_cv", "env_crest", "env_rep_hz", "env_rep_strength", "env_acf_decay",
    "env_idle_frac", "env_duty", "env_trans_hz",
]  # the 30 usable features; band14 is all-NaN by construction (README of the dataset)
DATASET = "hf:simgar/h200-power-workload-traces-10MHz_5s"
REVISION = "bcd3f8dd7873e481d0467cccfb09fb8e6ce89568"
SHA256 = {"features_930.parquet": "ccdb5e92b3d8bdeb535438fe1fda9d4e8a567bf215872da32c6ae2b6f02803dc",
          "features_adv_680.parquet": "9842ed3a5eb4370dc18a01f415a5ce4ecf2164acf48e6cdc95e8a6f3c4a69e65"}
LAMBDA = 1e-2            # L2 penalty on standardised features, fixed before looking at any result
FPRS = (0.01, 0.001)
BOOT = 2000
SEED = 20261216


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load(data: Path) -> dict:
    import pyarrow.parquet as pq
    out = {}
    for name, want in SHA256.items():
        got = sha256(data / name)
        if got != want:
            raise SystemExit(f"{name}: sha256 {got} is not the pinned {want}; re-run fetch.py")
        out[name] = pq.read_table(data / name).to_pydict()
    return out


def fit_logreg(X: np.ndarray, y: np.ndarray, lam: float = LAMBDA, iters: int = 50) -> np.ndarray:
    """L2 logistic regression by Newton's method; the intercept is not penalised. X already standardised."""
    n, d = X.shape
    A = np.hstack([np.ones((n, 1)), X])
    w = np.zeros(d + 1)
    P = lam * n * np.eye(d + 1); P[0, 0] = 0.0
    for _ in range(iters):
        z = np.clip(A @ w, -30, 30); p = 1 / (1 + np.exp(-z))
        g = A.T @ (p - y) + P @ w
        H = (A * (p * (1 - p))[:, None]).T @ A + P
        step = np.linalg.solve(H, g)
        w -= step
        if np.max(np.abs(step)) < 1e-9:
            break
    return w


class Model:
    def __init__(self, X, y):
        self.mu = np.nanmean(X, 0); Xi = np.where(np.isnan(X), self.mu, X)
        self.sd = Xi.std(0); self.sd[self.sd == 0] = 1.0
        self.w = fit_logreg((Xi - self.mu) / self.sd, y)

    def score(self, X):
        Xi = np.where(np.isnan(X), self.mu, X)
        return np.hstack([np.ones((len(X), 1)), (Xi - self.mu) / self.sd]) @ self.w   # log-odds


def auroc(pos: np.ndarray, neg: np.ndarray) -> float:
    s = np.concatenate([pos, neg]); r = np.empty(len(s))
    order = np.argsort(s, kind="mergesort"); r[order] = np.arange(1, len(s) + 1)
    for v in np.unique(s):                          # average ranks over ties
        m = s == v
        if m.sum() > 1:
            r[m] = r[m].mean()
    return float((r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def tpr_at(pos, neg, fpr):
    """Largest TPR whose threshold keeps the observed FPR <= fpr (strict '>' decision)."""
    k = int(math.floor(fpr * len(neg)))            # false positives allowed
    thr = np.sort(neg)[::-1][k] if k < len(neg) else -np.inf
    return float(np.mean(pos > thr)), float(np.mean(neg > thr)), k


def cp_upper(k: int, n: int, a: float = 0.05) -> float:
    """One-sided Clopper-Pearson upper bound on a rate from k events in n trials."""
    if k == 0:
        return 1 - a ** (1 / n)
    from scipy.stats import beta
    return float(beta.ppf(1 - a, k + 1, n - k))


def rows(t: dict, halvings: int):
    m = np.array(t["halvings"]) == halvings
    X = np.array([t[c] for c in FEATURES], dtype=float).T[m]
    keep = ~np.all(np.isnan(X), 0)
    meta = {k: np.array(t[k], dtype=object)[m] for k in ("label", "activity", "model", "variant", "trace")}
    return X, keep, meta


def folds(gen_meta):
    fam = sorted({m for a, m in zip(gen_meta["activity"], gen_meta["model"]) if a != "other"})
    ker = sorted({m for a, m in zip(gen_meta["activity"], gen_meta["model"]) if a == "other"})
    f = {m: i for i, m in enumerate(fam)}
    f.update({m: i % len(fam) for i, m in enumerate(ker)})
    return f, fam


def run_rate(t_gen, t_adv, h, with_adv_detail):
    Xg, keep_g, mg = rows(t_gen, h); Xa, keep_a, ma = rows(t_adv, h)
    keep = keep_g & keep_a; Xg, Xa = Xg[:, keep], Xa[:, keep]
    yg = (mg["activity"] == "training").astype(float)
    fmap, fam = folds(mg)
    fg = np.array([fmap[m] for m in mg["model"]]); fa = np.array([fmap[m] for m in ma["model"]])
    K = len(fam)
    oof = np.full(len(yg), np.nan); oof_adv = np.full(len(Xa), np.nan); oof_adv_aware = np.full(len(Xa), np.nan)
    oof_aware_gen = np.full(len(yg), np.nan)
    dep = {fpr: {"thr": np.full(K, np.nan), "thr_aware": np.full(K, np.nan)} for fpr in FPRS}
    for k in range(K):
        tr, te = fg != k, fg == k
        m = Model(Xg[tr], yg[tr]); oof[te] = m.score(Xg[te]); oof_adv[fa == k] = m.score(Xa[fa == k])
        if with_adv_detail:
            Xaw = np.vstack([Xg[tr], Xa[fa != k]]); yaw = np.concatenate([yg[tr], np.ones((fa != k).sum())])
            maw = Model(Xaw, yaw); oof_adv_aware[fa == k] = maw.score(Xa[fa == k]); oof_aware_gen[te] = maw.score(Xg[te])
            inner = np.full(tr.sum(), np.nan); inner_aw = np.full(tr.sum(), np.nan)
            ftr = fg[tr]; Xtr, ytr = Xg[tr], yg[tr]
            for j in sorted(set(ftr)):              # inner leave-one-fold-out inside the training folds only
                a, b = ftr != j, ftr == j
                inner[b] = Model(Xtr[a], ytr[a]).score(Xtr[b])
                adv_in = (fa != k) & (fa != j)      # each model sets its own threshold from its own inner scores
                inner_aw[b] = Model(np.vstack([Xtr[a], Xa[adv_in]]),
                                    np.concatenate([ytr[a], np.ones(adv_in.sum())])).score(Xtr[b])
            for key, sc in (("thr", inner), ("thr_aware", inner_aw)):
                negs = np.sort(sc[ytr == 0])[::-1]
                for fpr in FPRS:
                    kk = int(math.floor(fpr * len(negs)))
                    dep[fpr][key][k] = negs[kk] if kk < len(negs) else -np.inf
    pos, neg = oof[yg == 1], oof[yg == 0]
    rng = np.random.default_rng(SEED + h)
    boots = []
    for _ in range(BOOT if with_adv_detail else 400):
        pick = rng.integers(0, K, K)
        idx = np.concatenate([np.where(fg == k)[0] for k in pick])
        p, q = oof[idx][yg[idx] == 1], oof[idx][yg[idx] == 0]
        if len(p) and len(q):
            boots.append(auroc(p, q))
    res = {"halvings": h, "rate_hz": float(np.array(t_gen["rate_hz"])[np.array(t_gen["halvings"]) == h][0]),
           "features_used": int(keep.sum()), "n_pos": int(len(pos)), "n_neg": int(len(neg)),
           "auroc": auroc(pos, neg), "auroc_ci95_family_bootstrap": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]}
    if not with_adv_detail:
        return res
    roc = {}
    for fpr in FPRS:
        tp, fp, k = tpr_at(pos, neg, fpr)
        resolvable = math.floor(fpr * len(neg)) >= 1
        roc[str(fpr)] = {"resolvable": resolvable, "tpr": tp, "observed_fpr": fp, "false_positives_allowed": k,
                         **({} if resolvable else {"note": f"{len(neg)} negatives: the smallest non-zero FPR is 1/{len(neg)} = "
                             f"{1/len(neg):.4f}; this is the TPR at zero observed false positives, whose one-sided 95% "
                             f"upper bound on the FPR is {cp_upper(0, len(neg)):.4f}"})}
    deployed = {}
    for fpr in FPRS:
        thr = dep[fpr]["thr"][fg]; thr_a = dep[fpr]["thr"][fa]
        thr_w = dep[fpr]["thr_aware"][fg]; thr_wa = dep[fpr]["thr_aware"][fa]
        tp = float(np.mean(oof[yg == 1] > thr[yg == 1])); fp_n = int(np.sum(oof[yg == 0] > thr[yg == 0]))
        adv = {}
        for v in sorted(set(ma["variant"])):
            mv = ma["variant"] == v
            adv[v] = {"n": int(mv.sum()), "detected_naive": float(np.mean(oof_adv[mv] > thr_a[mv])),
                      "detected_adversary_aware": float(np.mean(oof_adv_aware[mv] > thr_wa[mv]))}
        fp_aware = int(np.sum(oof_aware_gen[yg == 0] > thr_w[yg == 0]))
        deployed[str(fpr)] = {"tpr": tp, "false_positives": fp_n, "n_neg": int(len(neg)), "realised_fpr": fp_n / len(neg),
                              "realised_fpr_upper95": cp_upper(fp_n, len(neg)),
                              "adversary_aware_false_positives": fp_aware,
                              "adversary_aware_tpr_genuine": float(np.mean(oof_aware_gen[yg == 1] > thr_w[yg == 1])),
                              "evasion": adv,
                              "derived_false_alarms_per_hour": {"value": fp_n / len(neg) * 720,
                                  "basis": "realised FPR x 720 five-second windows per hour; NOT a measured continuous rate"}}
    per_variant = {}
    for v in sorted(set(mg["variant"][yg == 1])):
        mv = (mg["variant"] == v) & (yg == 1)
        per_variant[v] = {"n": int(mv.sum()), "auroc_vs_all_negatives": auroc(oof[mv], neg)}
    per_neg = {}
    for a in ("inference", "other"):
        mv = mg["activity"] == a
        per_neg[a] = {"n": int(mv.sum()), "auroc_training_vs_this": auroc(pos, oof[mv])}
    adv_auroc = {v: {"naive": auroc(oof_adv[ma["variant"] == v], neg)} for v in sorted(set(ma["variant"]))}
    res.update({"roc_point": roc, "deployed": deployed, "training_variants": per_variant, "by_negative_class": per_neg,
                "adversarial_auroc_vs_genuine_negatives": adv_auroc})
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    data, out = Path(a.data), Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time(); tabs = load(data)
    gen, adv = tabs["features_930.parquet"], tabs["features_adv_680.parquet"]
    native = run_rate(gen, adv, 0, True)
    sweep = [run_rate(gen, adv, h, False) for h in range(1, 9)]
    Xg, keep, mg = rows(gen, 0); m = Model(Xg[:, keep], (mg["activity"] == "training").astype(float))
    one = Xg[:1, keep]; n = 2000; s = time.perf_counter()
    for _ in range(n):
        m.score(one)
    score_us = (time.perf_counter() - s) / n * 1e6
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=Path(__file__).parent).stdout.strip()
    res = {"schema": "cvf.public-h200-features/1", "dataset": DATASET, "revision": REVISION, "sha256": SHA256,
           "licence": "CC BY 4.0 (Gargiulo and Kulp, arXiv:2609.00309)", "commit": head, "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           "tag": f"[MEASURED_CPU_OVER_PUBLIC_HW:{DATASET}@{REVISION[:7]}]",
           "probe_caveat": "AC-coupled Rogowski current on the PCIe auxiliary conductors: no DC, so no power or energy; "
                           "the features are scale-free shape features; one H200 NVL",
           "detector": f"L2 logistic regression (lambda={LAMBDA}) on standardised features; leave-one-family-out (17 folds)",
           "python": platform.python_version(), "numpy": np.__version__,
           "native_rate": native, "rate_sweep": sweep,
           "latency": {"window_s": 5.0, "scoring_us_per_window_cpu": score_us,
                       "feature_extraction": "not timed: needs the raw traces, not downloaded"},
           "wall_s": time.time() - t0}
    (out / "features_eval.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    d1 = native["deployed"]["0.01"]
    print(f"native AUROC {native['auroc']:.4f} {native['auroc_ci95_family_bootstrap']}; deployed 1%: TPR {d1['tpr']:.3f} "
          f"FP {d1['false_positives']}/{d1['n_neg']}; evasion naive "
          + " ".join(f"{v}={x['detected_naive']:.2f}" for v, x in d1["evasion"].items()) + "; aware "
          + " ".join(f"{v}={x['detected_adversary_aware']:.2f}" for v, x in d1["evasion"].items())
          + f"; {res['wall_s']:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
