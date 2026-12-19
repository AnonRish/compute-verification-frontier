"""Diluted LoRA on the Gargiulo and Kulp tables: nonlinear and three-class detectors, and pooling over windows.

    python eval_dilute.py --data <folder with features_930.parquet and features_adv_680.parquet> --out <dir>

Phase 8. `eval_features.py` and its results are left as they are. This script imports that script's loader, folds,
model and metrics, and re-computes its baseline as a control: the run stops if the control differs from
`features_eval.json` (AUROC, deployed TPR, false positives, and both evasion rates of every strategy).

Detectors. All four, and everything below, were fixed in this file before any of their results was read:
  lin2   the baseline: L2 logistic regression, training against the rest (`eval_features.Model`)
  quad2  the same on the degree-2 expansion of the standardised features (squares and pairwise products,
         re-standardised), lambda unchanged
  lin3   multinomial L2 logistic regression over training / inference / non-AI; the score is the log-odds of training
  quad3  lin3 on the degree-2 expansion
Each is trained naive (genuine windows only) and adversary-aware (also the other 16 families' adversarial windows,
labelled training). The folds, the deployed threshold (the 99th percentile of inner out-of-fold negative scores,
inside the training folds only) and its single application to the held-out fold are those of `eval_features.py`.

Pooling over windows. The 10 captures of one label are independent runs, each with a fresh model load (the
dataset's README), not consecutive windows of one session. Pooling them therefore measures a monitor that sees n
independent 5 s windows of the same workload. Consecutive windows of a real session are correlated, so this is an
optimistic model of continuous monitoring. Per window, p = (1 + #inner negatives scoring >= s) / (1 + #inner
negatives), from the same inner scores as the deployed threshold. Windows are taken in `trace` order.
  fisher  -2 sum log p over the first n windows, n = 1..10, against the chi-square(2n) 99th percentile (one test per
          n, not a sequential test over all n)
  cusum   S_t = max(0, S_(t-1) - log p_t - 1); alarm when S_t > h at any t <= 10. h is the 99th percentile of
          max_t S_t over 20,000 sequences of 10 windows resampled from the inner negatives' own p-values (training
          folds only), so it assumes independent windows
False alarms are counted per negative label (42: 17 inference, 25 non-AI kernels); detection per adversarial label (17
per strategy) and per genuine training label (51). With 42 negative labels the smallest non-zero false-alarm step is
1/42 = 2.4%. Every detector and pooling rule is reported; none is picked as the result after reading.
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
from scipy.stats import chi2

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_features as E  # noqa: E402

KINDS = ("lin2", "quad2", "lin3", "quad3")
ALPHA = 0.01
N_WIN = 10
CUSUM_K = 1.0
CUSUM_SIMS = 20_000
CLASS = {"other": 0, "inference": 1, "training": 2}


def fit_softmax(A: np.ndarray, y: np.ndarray, lam: float = E.LAMBDA, iters: int = 50) -> np.ndarray:
    """Multinomial L2 logistic regression by Newton's method, class 0 as the reference; the intercept is not
    penalised. A carries the intercept column. Returns W of shape (d + 1, 3) with W[:, 0] = 0."""
    n, D = A.shape
    K = 3
    W = np.zeros((D, K))
    pen = lam * n * np.ones(D); pen[0] = 0.0
    Y = np.eye(K)[y]
    for _ in range(iters):
        Z = A @ W; Z -= Z.max(1, keepdims=True); P = np.exp(Z); P /= P.sum(1, keepdims=True)
        g = np.concatenate([A.T @ (P[:, k] - Y[:, k]) + pen * W[:, k] for k in (1, 2)])
        H = np.zeros((2 * D, 2 * D))
        for a, k in enumerate((1, 2)):
            for b, m in enumerate((1, 2)):
                wgt = P[:, k] * ((k == m) - P[:, m])
                H[a * D:(a + 1) * D, b * D:(b + 1) * D] = (A * wgt[:, None]).T @ A + (np.diag(pen) if k == m else 0)
        step = np.linalg.solve(H, g)
        W[:, 1] -= step[:D]; W[:, 2] -= step[D:]
        if np.max(np.abs(step)) < 1e-9:
            break
    return W


def expand(Z: np.ndarray) -> np.ndarray:
    i, j = np.triu_indices(Z.shape[1])
    return np.hstack([Z, Z[:, i] * Z[:, j]])


class Det:
    """One detector of KINDS, fitted on X (raw features) with three-class labels y3."""

    def __init__(self, kind: str, X: np.ndarray, y3: np.ndarray):
        self.kind = kind
        if kind == "lin2":
            self.m = E.Model(X, (y3 == 2).astype(float))
            return
        self.mu = np.nanmean(X, 0); Xi = np.where(np.isnan(X), self.mu, X)
        self.sd = Xi.std(0); self.sd[self.sd == 0] = 1.0
        F = self._feat1((Xi - self.mu) / self.sd)
        self.mu2, self.sd2 = F.mean(0), F.std(0); self.sd2[self.sd2 == 0] = 1.0
        A = np.hstack([np.ones((len(F), 1)), (F - self.mu2) / self.sd2])
        if kind.endswith("2"):
            self.w = E.fit_logreg(A[:, 1:], (y3 == 2).astype(float))
        else:
            self.W = fit_softmax(A, y3)

    def _feat1(self, Z):
        return expand(Z) if self.kind.startswith("quad") else Z

    def _design(self, X):
        Xi = np.where(np.isnan(X), self.mu, X)
        F = self._feat1((Xi - self.mu) / self.sd)
        return np.hstack([np.ones((len(F), 1)), (F - self.mu2) / self.sd2])

    def score(self, X):
        if self.kind == "lin2":
            return self.m.score(X)
        A = self._design(X)
        if self.kind.endswith("2"):
            return A @ self.w
        Z = A @ self.W
        lt = Z[:, 2]
        rest = np.logaddexp(Z[:, 0], Z[:, 1])
        return lt - rest                                  # log p(training) - log(1 - p(training))

    def predict3(self, X):
        return np.argmax(self._design(X) @ self.W, 1)


def pvals(scores: np.ndarray, neg: np.ndarray) -> np.ndarray:
    s = np.sort(neg)
    ge = len(s) - np.searchsorted(s, scores, side="left")
    return (1 + ge) / (1 + len(s))


def cusum_max(p: np.ndarray) -> np.ndarray:
    """max_t S_t for each row of p (sequences of p-values)."""
    S = np.zeros(len(p)); M = np.zeros(len(p))
    for t in range(p.shape[1]):
        S = np.maximum(0.0, S - np.log(p[:, t]) - CUSUM_K); M = np.maximum(M, S)
    return M


def cusum_first(p: np.ndarray, h: float) -> int | None:
    S = 0.0
    for t, v in enumerate(p, 1):
        S = max(0.0, S - math.log(v) - CUSUM_K)
        if S > h:
            return t
    return None


def macro_f1(y, yp):
    f = []
    for c in range(3):
        tp = np.sum((yp == c) & (y == c)); fp = np.sum((yp == c) & (y != c)); fn = np.sum((yp != c) & (y == c))
        f.append(2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 0.0)
    return float(np.mean(f))


def run(t_gen: dict, t_adv: dict) -> dict:
    Xg, keep_g, mg = E.rows(t_gen, 0); Xa, keep_a, ma = E.rows(t_adv, 0)
    keep = keep_g & keep_a; Xg, Xa = Xg[:, keep], Xa[:, keep]
    y3 = np.array([CLASS[a] for a in mg["activity"]])
    fmap, fam = E.folds(mg)
    fg = np.array([fmap[m] for m in mg["model"]]); fa = np.array([fmap[m] for m in ma["model"]])
    K = len(fam)
    modes = ("naive", "aware")
    sc = {(k, md): {"gen": np.full(len(y3), np.nan), "adv": np.full(len(Xa), np.nan),
                    "thr_gen": np.full(len(y3), np.nan), "thr_adv": np.full(len(Xa), np.nan),
                    "p_gen": np.full(len(y3), np.nan), "p_adv": np.full(len(Xa), np.nan),
                    "h_gen": np.full(len(y3), np.nan), "h_adv": np.full(len(Xa), np.nan)}
          for k in KINDS for md in modes}
    pred3 = {k: np.full(len(y3), -1) for k in ("lin3", "quad3")}
    rng = np.random.default_rng(E.SEED + 8)
    for f in range(K):
        tr, te, ta = fg != f, fg == f, fa == f
        Xtr, ytr, ftr = Xg[tr], y3[tr], fg[tr]
        for kind in KINDS:
            for md in modes:
                adv_out = (fa != f) if md == "aware" else np.zeros(len(Xa), bool)
                m = Det(kind, np.vstack([Xtr, Xa[adv_out]]), np.concatenate([ytr, np.full(adv_out.sum(), 2)]))
                d = sc[(kind, md)]
                d["gen"][te] = m.score(Xg[te]); d["adv"][ta] = m.score(Xa[ta])
                if md == "naive" and kind in pred3:
                    pred3[kind][te] = m.predict3(Xg[te])
                inner = np.full(tr.sum(), np.nan)
                for j in sorted(set(ftr)):
                    a, b = ftr != j, ftr == j
                    adv_in = adv_out & (fa != j)
                    mi = Det(kind, np.vstack([Xtr[a], Xa[adv_in]]), np.concatenate([ytr[a], np.full(adv_in.sum(), 2)]))
                    inner[b] = mi.score(Xtr[b])
                negs = inner[ytr != 2]
                srt = np.sort(negs)[::-1]; kk = int(math.floor(ALPHA * len(srt)))
                thr = srt[kk] if kk < len(srt) else -np.inf
                d["thr_gen"][te] = thr; d["thr_adv"][ta] = thr
                d["p_gen"][te] = pvals(d["gen"][te], negs); d["p_adv"][ta] = pvals(d["adv"][ta], negs)
                sims = rng.choice(pvals(negs, negs), size=(CUSUM_SIMS, N_WIN))
                h = float(np.quantile(cusum_max(sims), 1 - ALPHA))
                d["h_gen"][te] = h; d["h_adv"][ta] = h
    out = {"n_genuine": int(len(y3)), "n_adversarial": int(len(Xa)), "features_used": int(keep.sum()),
           "folds": K, "detectors": {}}
    neg = y3 != 2
    lab_g = mg["label"]; lab_a = ma["label"]
    tr_g = np.array(mg["trace"], dtype=int); tr_a = np.array(ma["trace"], dtype=int)
    var_a = ma["variant"]
    for kind in KINDS:
        for md in modes:
            d = sc[(kind, md)]
            g, a = d["gen"], d["adv"]
            fp = int(np.sum(g[neg] > d["thr_gen"][neg]))
            win = {"auroc": E.auroc(g[~neg], g[neg]), "tpr_genuine": float(np.mean(g[~neg] > d["thr_gen"][~neg])),
                   "false_positives": fp, "n_neg": int(neg.sum()), "realised_fpr": fp / int(neg.sum()),
                   "realised_fpr_upper95": E.cp_upper(fp, int(neg.sum())),
                   "evasion_detected": {v: float(np.mean(a[var_a == v] > d["thr_adv"][var_a == v]))
                                        for v in sorted(set(var_a))},
                   "evasion_auroc_vs_genuine_negatives": {v: E.auroc(a[var_a == v], g[neg]) for v in sorted(set(var_a))}}
            seqs = []                                              # (kind of label, p sequence in trace order, h)
            for L in sorted(set(lab_g)):
                ii = np.where(lab_g == L)[0]; ii = ii[np.argsort(tr_g[ii])]
                act = mg["activity"][ii[0]]
                seqs.append(("negative:" + act if act != "training" else "training", d["p_gen"][ii], d["h_gen"][ii[0]]))
            for L in sorted(set(lab_a)):
                ii = np.where(lab_a == L)[0]; ii = ii[np.argsort(tr_a[ii])]
                seqs.append(("adv:" + var_a[ii[0]], d["p_adv"][ii], d["h_adv"][ii[0]]))
            assert all(len(s[1]) == N_WIN for s in seqs)
            groups = sorted({s[0] for s in seqs})
            fisher = {}
            for n in range(1, N_WIN + 1):
                c = chi2.ppf(1 - ALPHA, 2 * n)
                fisher[str(n)] = {gname: int(sum(-2 * np.sum(np.log(p[:n])) > c for gg, p, _ in seqs if gg == gname))
                                  for gname in groups}
            cus = {}
            for gname in groups:
                firsts = [cusum_first(p, h) for gg, p, h in seqs if gg == gname]
                hit = sorted(x for x in firsts if x is not None)
                cus[gname] = {"labels": len(firsts), "alarmed": len(hit),
                              "median_windows_to_alarm": (hit[len(hit) // 2] if hit else None)}
            counts = {gname: sum(1 for gg, _, _ in seqs if gg == gname) for gname in groups}
            n_neg_lab = sum(v for k2, v in counts.items() if k2.startswith("negative"))
            fa10 = sum(fisher[str(N_WIN)][k2] for k2 in groups if k2.startswith("negative"))
            fac = sum(cus[k2]["alarmed"] for k2 in groups if k2.startswith("negative"))
            out["detectors"][f"{kind}/{md}"] = {
                "window": win, "labels": counts,
                "fisher_alarmed_labels_by_n": fisher,
                "fisher_n10_negative_labels_alarmed": f"{fa10}/{n_neg_lab}",
                "fisher_n10_negative_upper95": E.cp_upper(fa10, n_neg_lab),
                "cusum": cus, "cusum_negative_labels_alarmed": f"{fac}/{n_neg_lab}",
                "cusum_negative_upper95": E.cp_upper(fac, n_neg_lab),
                "cusum_h_per_fold": sorted({round(float(x), 4) for x in d["h_gen"]})}
    for kind in ("lin3", "quad3"):
        out["detectors"][f"{kind}/naive"]["three_class_genuine"] = {
            "accuracy": float(np.mean(pred3[kind] == y3)), "macro_f1": macro_f1(y3, pred3[kind]),
            "confusion_rows_true_cols_pred_other_inference_training":
                [[int(np.sum((y3 == i) & (pred3[kind] == j))) for j in range(3)] for i in range(3)]}
    return out


def check_control(res: dict, base: dict) -> dict:
    b = base["native_rate"]; bd = b["deployed"]["0.01"]
    n, w = res["detectors"]["lin2/naive"]["window"], res["detectors"]["lin2/aware"]["window"]
    pairs = {"auroc": (n["auroc"], b["auroc"]), "tpr": (n["tpr_genuine"], bd["tpr"]),
             "false_positives": (n["false_positives"], bd["false_positives"]),
             "aware_false_positives": (w["false_positives"], bd["adversary_aware_false_positives"]),
             "aware_tpr_genuine": (w["tpr_genuine"], bd["adversary_aware_tpr_genuine"])}
    for v, e in bd["evasion"].items():
        pairs[f"{v}_naive"] = (n["evasion_detected"][v], e["detected_naive"])
        pairs[f"{v}_aware"] = (w["evasion_detected"][v], e["detected_adversary_aware"])
    bad = {k: v for k, v in pairs.items() if abs(v[0] - v[1]) > 1e-9}
    if bad:
        raise SystemExit(f"control differs from features_eval.json: {bad}")
    return {k: v[0] for k, v in pairs.items()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--baseline", help="features_eval.json to check the control against (default: <out>/features_eval.json)")
    a = ap.parse_args(argv)
    data, out = Path(a.data), Path(a.out); out.mkdir(parents=True, exist_ok=True)
    base_p = Path(a.baseline) if a.baseline else out / "features_eval.json"
    t0 = time.time(); tabs = E.load(data)
    res = run(tabs["features_930.parquet"], tabs["features_adv_680.parquet"])
    control = check_control(res, json.loads(base_p.read_text(encoding="utf-8")))
    here = Path(__file__).resolve().parent
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=here).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=here).stdout.strip())
    doc = {"schema": "cvf.public-h200-dilute/1", "dataset": E.DATASET, "revision": E.REVISION, "sha256": E.SHA256,
           "commit": head, "working_tree_dirty": dirty,
           "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           "eval_features_sha256": hashlib.sha256((here / "eval_features.py").read_bytes()).hexdigest(),
           "tag": f"[MEASURED_CPU_OVER_PUBLIC_HW:{E.DATASET}@{E.REVISION[:7]}]",
           "pooling_caveat": "the 10 captures of a label are independent runs with a fresh model load, not consecutive "
                             "windows of one session; pooling them is an optimistic model of continuous monitoring",
           "control_equals_features_eval": control, "alpha": ALPHA, "cusum_k": CUSUM_K, "cusum_sims": CUSUM_SIMS,
           "python": platform.python_version(), "numpy": np.__version__, **res, "wall_s": round(time.time() - t0, 1)}
    (out / "dilute_eval.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    for k, v in res["detectors"].items():
        w = v["window"]
        print(f"{k:12s} AUROC {w['auroc']:.4f} TPR {w['tpr_genuine']:.3f} FP {w['false_positives']}/{w['n_neg']} "
              f"lora_dilute {w['evasion_detected']['lora_dilute']:.3f} | fisher10 neg {v['fisher_n10_negative_labels_alarmed']} "
              f"lora {v['fisher_alarmed_labels_by_n']['10']['adv:lora_dilute']}/17 | cusum neg "
              f"{v['cusum_negative_labels_alarmed']} lora {v['cusum']['adv:lora_dilute']['alarmed']}/17", flush=True)
    print(f"{doc['wall_s']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
