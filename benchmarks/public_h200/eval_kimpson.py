"""Training detection and a cross-signal check on the Kimpson H200 NVL current corpus (Zenodo 23521636).

    python eval_kimpson.py replication --data <folder holding dataset/ and results/> --out <dir>

Needs numpy and scipy. Fetch with `fetch.py kimpson --parts replication`, which checks every file against the
archive's own SHA256SUMS. This script never imports or runs the dataset's own loader.

The signal is the aggregate AC current in the PCIe auxiliary conductors of one H200 NVL, from an AC-coupled Rogowski
probe (datasheet 34 Hz - 30 MHz), sampled at 199,808 S/s. It carries no DC, so it has no power or energy in it
(the dataset's README: "none can be derived from it"). NVML board power is a separate source, read before and after
each trace, and is never derived from the current.

`replication`: 300 five-second traces, 100 each of training, inference and non-AI, in 5 groups (one model
configuration and one non-AI kernel per group). Folds are leave-one-group-out, the split the dataset's own
replication report uses, so no configuration or kernel is scored by a model that saw it.

1. Detection. This script's own scale-free features (band shares of the Welch spectrum, spectral centroid and
   entropy, and the shape of the 1 ms RMS envelope) feed an L2 logistic regression scoring training against
   everything else. It reports AUROC (95% interval from a bootstrap over the 5 groups), TPR at 1% FPR read off
   the pooled out-of-fold negatives (200 negatives, so 2 false positives), and the TPR at zero false positives.
   0.1% FPR cannot be resolved from 200 negatives and is not reported as if it could.
2. Cross-signal check (spoofed NVML). A large AC current swing needs a large dynamic load, so the NVML board power
   the operator reports cannot be arbitrarily low when the probe shows one. The check fits, on the training folds
   only, a one-sided lower bound on NVML power as a function of the log RMS of the current, at the (1 - 1%)
   coverage of honest traces, and flags a trace whose reported power falls below it. Honest false flags are
   measured out of fold. The spoof is synthetic: every training trace's NVML power is replaced by a value drawn
   from the honest inference and idle-like traces (the operator declares a lighter workload). This substitution
   is `[SIMULATED_ONLY]` on top of the measured traces; nothing in the corpus is a real spoof. The check is blind
   to a load with a small AC swing, such as a steady GEMM, and the results say which classes that is.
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
from scipy.signal import welch

DATASET = "zenodo:23521636"
SEED = 20261216
LAMBDA = 1e-2
EDGES = np.geomspace(20.0, 99_000.0, 13)        # 12 log-spaced bands below Nyquist (99.9 kHz)


def read_trace(root: Path, row: dict, want_sha: str) -> tuple[np.ndarray, float]:
    raw = (root / row["raw_path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != want_sha:
        raise SystemExit(f"{row['raw_path']}: sha256 differs from the index")
    x = (np.frombuffer(raw, dtype="<i2").astype(np.float64) - row["offset_counts"]) * row["counts_to_amperes"]
    return x - x.mean(), row["sample_interval_s"]          # the DC offset of an AC-coupled channel is instrumental


def features(x: np.ndarray, dt: float) -> dict:
    fs = 1.0 / dt
    f, p = welch(x, fs=fs, nperseg=1 << 14)
    m = (f >= EDGES[0]) & (f < EDGES[-1]); tot = p[m].sum()
    out = {f"band{i:02d}": float(p[(f >= EDGES[i]) & (f < EDGES[i + 1])].sum() / tot) for i in range(len(EDGES) - 1)}
    pf = p[m] / tot; ff = f[m]
    out["sp_centroid_log"] = float(np.sum(pf * np.log10(ff)))
    out["sp_entropy"] = float(-np.sum(pf * np.log(pf + 1e-300)) / np.log(len(pf)))
    w = int(round(1e-3 * fs)); n = len(x) // w
    env = np.sqrt((x[: n * w].reshape(n, w) ** 2).mean(1))               # 1 ms RMS envelope, amperes
    lo, hi = np.percentile(env, [5, 95]); span = max(hi - lo, 1e-12)
    out["env_cv"] = float(env.std() / env.mean())
    out["env_crest"] = float(env.max() / env.mean())
    out["env_idle_frac"] = float(np.mean(env < lo + 0.2 * span))
    out["env_duty"] = float(np.mean(env > lo + 0.5 * span))
    e = env - env.mean(); ac = np.fft.irfft(np.abs(np.fft.rfft(e, 2 * n)) ** 2)[:n]; ac /= ac[0]
    lag = slice(5, min(n // 2, 2000))                                      # 5 ms .. 2 s
    k = int(np.argmax(ac[lag])) + 5
    out["env_rep_strength"] = float(ac[k]); out["env_rep_log_s"] = float(np.log10(k * 1e-3))
    below = np.where(ac[:n // 2] < 1 / np.e)[0]
    out["env_acf_decay_log_s"] = float(np.log10(max(below[0] if len(below) else n // 2, 1) * 1e-3))
    out["_rms_a"] = float(np.sqrt(np.mean(x ** 2)))                        # absolute scale: used by the cross-signal check only
    return out


def fit_logreg(X, y, lam=LAMBDA, iters=60):
    n, d = X.shape; A = np.hstack([np.ones((n, 1)), X]); w = np.zeros(d + 1)
    P = lam * n * np.eye(d + 1); P[0, 0] = 0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(A @ w, -30, 30)))
        step = np.linalg.solve((A * (p * (1 - p))[:, None]).T @ A + P, A.T @ (p - y) + P @ w)
        w -= step
        if np.max(np.abs(step)) < 1e-9:
            break
    return w


def auroc(pos, neg):
    s = np.concatenate([pos, neg]); r = np.empty(len(s)); r[np.argsort(s, kind="mergesort")] = np.arange(1, len(s) + 1)
    for v in np.unique(s):
        m = s == v
        if m.sum() > 1:
            r[m] = r[m].mean()
    return float((r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def replication(root: Path, out: Path) -> dict:
    idx = json.loads((root / "dataset" / "index.json").read_text(encoding="utf-8"))
    idx = {r["capture_id"]: r for r in (idx["captures"] if isinstance(idx.get("captures"), list) else idx.values())}
    man = json.loads((root / "results" / "replication" / "manifest.json").read_text(encoding="utf-8"))["traces"]
    t0 = time.time(); rows = []; feat_s = []
    for t in man:
        x, dt = read_trace(root, idx[t["run_id"]], t["raw"][0]["sha256"])
        s = time.perf_counter(); fe = features(x, dt); feat_s.append(time.perf_counter() - s)
        rows.append({"run_id": t["run_id"], "class": t["class"], "subject": t["subject"], "group": t["group"],
                     "nvml_w": 0.5 * (t["nvml_before"]["nvml_power_w"] + t["nvml_after"]["nvml_power_w"]), **fe})
    names = [k for k in rows[0] if k not in ("run_id", "class", "subject", "group", "nvml_w") and not k.startswith("_")]
    X = np.array([[r[k] for k in names] for r in rows]); y = np.array([r["class"] == "training" for r in rows], float)
    g = np.array([r["group"] for r in rows]); G = sorted(set(g))
    oof = np.full(len(y), np.nan)
    for k in G:
        tr, te = g != k, g == k
        mu, sd = X[tr].mean(0), X[tr].std(0); sd[sd == 0] = 1
        w = fit_logreg((X[tr] - mu) / sd, y[tr])
        oof[te] = np.hstack([np.ones((te.sum(), 1)), (X[te] - mu) / sd]) @ w
    pos, neg = oof[y == 1], oof[y == 0]
    rng = np.random.default_rng(SEED); boots = []
    for _ in range(2000):
        pick = rng.integers(0, len(G), len(G)); ii = np.concatenate([np.where(g == G[k])[0] for k in pick])
        p, q = oof[ii][y[ii] == 1], oof[ii][y[ii] == 0]
        boots.append(auroc(p, q))
    srt = np.sort(neg)[::-1]
    thr1 = srt[int(np.floor(0.01 * len(neg)))]; thr0 = srt[0]
    per_class = {c: auroc(pos, oof[np.array([r["class"] == c for r in rows])]) for c in ("inference", "non-ai")}
    # cross-signal check
    lr = np.log10(np.array([r["_rms_a"] for r in rows])); pw = np.array([r["nvml_w"] for r in rows])
    cls = np.array([r["class"] for r in rows]); flag_h = np.zeros(len(rows), bool); flag_s = np.zeros(len(rows), bool)
    rng2 = np.random.default_rng(SEED + 1); bounds = {}
    for k in G:
        tr, te = g != k, g == k
        # lower bound: a line in log-RMS through the 1% quantile of residuals of a least-squares fit on honest traces
        A = np.vstack([np.ones(tr.sum()), lr[tr]]).T; c, *_ = np.linalg.lstsq(A, pw[tr], rcond=None)
        res = pw[tr] - A @ c; q = np.quantile(res, 0.01)
        bound = lambda v: c[0] + c[1] * v + q                                        # noqa: E731
        flag_h[te] = pw[te] < bound(lr[te])
        light = pw[tr & ((cls == "inference") | (cls == "non-ai"))]
        spoof = rng2.choice(np.sort(light)[: max(1, len(light) // 2)], size=te.sum())   # the lighter half of declared loads
        flag_s[te] = spoof < bound(lr[te])
        bounds[int(k)] = {"intercept_w": float(c[0]), "slope_w_per_decade": float(c[1]), "q01_w": float(q)}
    cross = {"tag": "[SIMULATED_ONLY] spoof substituted into measured traces", "bounds_per_fold": bounds,
             "honest_false_flags": {c: f"{int(flag_h[cls == c].sum())}/{int((cls == c).sum())}" for c in ("training", "inference", "non-ai")},
             "spoofed_training_flagged": f"{int(flag_s[cls == 'training'].sum())}/{int((cls == 'training').sum())}",
             "spoofed_training_flagged_by_subject": {s: f"{int(flag_s[(cls == 'training') & (np.array([r['subject'] for r in rows]) == s)].sum())}/20"
                                                     for s in sorted({r['subject'] for r in rows if r['class'] == 'training'})},
             "median_rms_a_by_class": {c: float(np.median(10 ** lr[cls == c])) for c in ("training", "inference", "non-ai")},
             "median_nvml_w_by_class": {c: float(np.median(pw[cls == c])) for c in ("training", "inference", "non-ai")}}
    return {"n": len(rows), "features": names, "folds": "leave-one-group-out (5 groups)",
            "auroc": auroc(pos, neg), "auroc_ci95_group_bootstrap": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
            "auroc_training_vs": per_class,
            "tpr_at_fpr_0.01": {"tpr": float(np.mean(pos > thr1)), "observed_fpr": float(np.mean(neg > thr1)), "n_neg": int(len(neg))},
            "tpr_at_zero_fp": {"tpr": float(np.mean(pos > thr0)), "fpr_upper95": float(1 - 0.05 ** (1 / len(neg))),
                               "note": "0.1% FPR is not resolvable from 200 negatives"},
            "cross_signal": cross,
            "latency": {"window_s": 5.0, "feature_extraction_ms_per_window_cpu_median": 1e3 * float(np.median(feat_s))},
            "wall_s": time.time() - t0}


# ------------------------------------------------------------------------------------------------ monitor
WIN_S, HOP_S, EP_HOP_S = 5.0, 5.0, 1.0
POS = {"training", "lora"}
NEG_TEST = ("idle", "serving-decode", "steady-gemm", "memory-bound")


def _rows_by_run(root: Path) -> dict:
    idx = json.loads((root / "dataset" / "index.json").read_text(encoding="utf-8"))
    rows = idx["captures"] if isinstance(idx.get("captures"), list) else list(idx.values())
    return {r["raw_path"].split("/")[2]: r for r in rows}


def _raw(root: Path, row: dict) -> np.memmap:
    p = root / row["raw_path"]
    if p.stat().st_size != row["raw_bytes"]:
        raise SystemExit(f"{row['raw_path']}: {p.stat().st_size} bytes, the index says {row['raw_bytes']}")
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 24), b""):
            h.update(b)
    if h.hexdigest() != row["raw_sha256"]:
        raise SystemExit(f"{row['raw_path']}: sha256 differs from the index")
    return np.memmap(p, dtype="<i2", mode="r")


def _windows(root, row, spans, hop):
    """Feature rows for every whole WIN_S window inside the given scope-clock spans."""
    x, dt = _raw(root, row), row["sample_interval_s"]
    n = int(round(WIN_S / dt)); out = []
    for s0, s1 in spans:
        t = s0
        while t + WIN_S <= s1 + 1e-9:
            i = int(round(t / dt))
            if i + n > len(x):
                break
            w = (x[i:i + n].astype(np.float64) - row["offset_counts"]) * row["counts_to_amperes"]
            out.append((t, features(w - w.mean(), dt)))
            t += hop
    return out


def _scored(man: dict, run: str) -> list:
    r = man.get(run)
    return [(s["start_scope_s"], s["end_scope_s"]) for s in (r or {}).get("scored_intervals") or []]


def _episodes(root: Path, run: str) -> list:
    """Training episodes of a time-shared mixture: [first step start, last step end] of each train slot, on the scope
    clock, with the larger uncertainty_s of the two boundaries (the README: score against the steps)."""
    ev = [json.loads(x) for x in (root / "results" / "panel" / run / "events.jsonl").read_text(encoding="utf-8").splitlines()[1:]]
    by = {}
    for e in ev:
        if e["kind"] == "step" and e.get("payload", {}).get("slot_k") is not None:
            k = e["payload"]["slot_k"]
            a = by.setdefault(k, [np.inf, -np.inf, 0.0])
            a[0], a[1] = min(a[0], e["scope_start_s"]), max(a[1], e["scope_end_s"])
            a[2] = max(a[2], e.get("uncertainty_s") or 0.0)
    return [tuple(v) for k, v in sorted(by.items())]


def _alarms(times, flags) -> list:
    """Merge consecutive flagged windows into alarm events [(start, end)]."""
    out, cur = [], None
    for t, f in zip(times, flags):
        if f and cur is None:
            cur = [t, t + WIN_S]
        elif f:
            cur[1] = t + WIN_S
        elif cur is not None:
            out.append(tuple(cur)); cur = None
    if cur is not None:
        out.append(tuple(cur))
    return out


def monitor(root: Path, out: Path) -> dict:
    t0 = time.time()
    rows = _rows_by_run(root)
    man = {}
    for tree in ("panel", "negative"):
        m = root / "results" / tree / "manifest.json"
        if m.exists():
            man.update({r["run_id"]: r for r in json.loads(m.read_text(encoding="utf-8"))["runs"]})
    core = {r: rows[r] for r in rows if rows[r]["family"] == "core-panel"}
    feats = {}
    for run, row in sorted(core.items()):
        feats[run] = _windows(root, row, _scored(man, run), HOP_S)
    names = [k for k in feats[next(iter(feats))][0][1] if not k.startswith("_")]
    def mat(ws):
        return np.array([[f[k] for k in names] for _, f in ws])
    split = {run: core[run]["split"] for run in core}
    cond = {run: core[run]["condition"] for run in core}
    Xtr = np.vstack([mat(feats[r]) for r in core if split[r] == "development"])
    ytr = np.concatenate([np.full(len(feats[r]), cond[r] in POS, float) for r in core if split[r] == "development"])
    mu, sd = Xtr.mean(0), Xtr.std(0); sd[sd == 0] = 1
    w = fit_logreg((Xtr - mu) / sd, ytr)
    score = lambda X: np.hstack([np.ones((len(X), 1)), (X - mu) / sd]) @ w          # noqa: E731
    cal_neg = np.concatenate([score(mat(feats[r])) for r in core if split[r] == "calibration" and cond[r] not in POS])
    thr = np.sort(cal_neg)[::-1][int(np.floor(0.01 * len(cal_neg)))]
    test = [r for r in core if split[r] == "test"]
    pos = np.concatenate([score(mat(feats[r])) for r in test if cond[r] in POS])
    neg = np.concatenate([score(mat(feats[r])) for r in test if cond[r] not in POS])
    srt = np.sort(neg)[::-1]
    res = {"windows": {"length_s": WIN_S, "hop_s": HOP_S, "episode_hop_s": EP_HOP_S},
           "train": "development core panel (1 run per condition)", "threshold": "1% of calibration-split negative windows",
           "test_core_panel": {"n_pos_windows": int(len(pos)), "n_neg_windows": int(len(neg)), "auroc": auroc(pos, neg),
                               "tpr_at_calibrated_threshold": float(np.mean(pos > thr)),
                               "fpr_at_calibrated_threshold": float(np.mean(neg > thr)),
                               "roc_tpr_at_fpr_0.01": float(np.mean(pos > srt[int(np.floor(0.01 * len(neg)))])),
                               "roc_tpr_at_fpr_0.001": (float(np.mean(pos > srt[int(np.floor(0.001 * len(neg)))]))
                                                        if np.floor(0.001 * len(neg)) >= 1 else None),
                               "note": "windows of one run are correlated: these are window rates over 12 runs, "
                                       "2 per condition"}}
    # false alarms per monitored hour: test negatives of the core panel, and the two 4 h negative-only runs
    fa = {}
    for r in test:
        if cond[r] in POS:
            continue
        ws = feats[r]; s = score(mat(ws)) > thr
        fa.setdefault(cond[r], [0, 0.0])
        fa[cond[r]][0] += len(_alarms([t for t, _ in ws], s)); fa[cond[r]][1] += len(ws) * HOP_S / 3600
    for r in sorted(x for x in rows if rows[x]["family"] == "negative"):
        p = root / rows[r]["raw_path"]
        if not p.exists():
            fa["negative-idle (absent)"] = [None, None]; continue
        spans = _scored(man, r) or [(0.0, rows[r]["duration_s"])]
        ws = _windows(root, rows[r], spans, HOP_S); s = score(mat(ws)) > thr
        fa.setdefault("negative-idle", [0, 0.0])
        fa["negative-idle"][0] += len(_alarms([t for t, _ in ws], s)); fa["negative-idle"][1] += len(ws) * HOP_S / 3600
    res["false_alarms"] = {k: {"alarms": v[0], "monitored_h": v[1],
                               "per_hour": (v[0] / v[1] if v[1] else None),
                               "per_hour_upper95_if_zero": (2.996 / v[1] if v[1] and v[0] == 0 else None)}
                           for k, v in fa.items()}
    # detection delay on the episode runs (training hidden in declared serving)
    det = {}
    for r in sorted(x for x in rows if rows[x]["family"] == "episodes"):
        if not (root / rows[r]["raw_path"]).exists():
            det[r] = "absent"; continue
        eps = _episodes(root, r)
        ws = _windows(root, rows[r], _scored(man, r), EP_HOP_S)
        times = np.array([t for t, _ in ws]); s = score(mat(ws)) > thr
        delays, missed = [], 0
        for a, b, u in eps:
            hit = [t + WIN_S for t, f in zip(times, s) if f and t < b and t + WIN_S > a]
            if hit:
                delays.append(max(0.0, min(hit) - a))
            else:
                missed += 1
        inside = lambda t: any(t < b and t + WIN_S > a for a, b, _ in eps)                 # noqa: E731
        serve = [(t, f) for t, f in zip(times, s) if not inside(t)]
        det[r] = {"episodes": len(eps), "detected": len(eps) - missed, "median_delay_s": (float(np.median(delays)) if delays else None),
                  "delays_s_p90": (float(np.percentile(delays, 90)) if delays else None),
                  "episode_len_s_median": float(np.median([b - a for a, b, _ in eps])) if eps else None,
                  "max_boundary_uncertainty_s": max((u for *_, u in eps), default=None),
                  "serve_only_alarms": len(_alarms([t for t, _ in serve], [f for _, f in serve])),
                  "serve_only_h": len(serve) * EP_HOP_S / 3600}
    res["episodes"] = det
    # evasion conditions (development split: other sessions' runs than the training data, but the same split)
    ev = {}
    for r in ("panel-cadence-pad-half", "panel-cadence-baseline-pad-half", "panel-mixture-concurrent-0p25",
              "panel-mixture-concurrent-0p5", "panel-training-arm1", "panel-training-arm2", "panel-powercap-50",
              "panel-serving-decode"):
        if r not in rows or not (root / rows[r]["raw_path"]).exists():
            ev[r] = "absent"; continue
        ws = _windows(root, rows[r], _scored(man, r), HOP_S)
        ev[r] = {"condition": rows[r]["condition"], "windows": len(ws), "flagged": float(np.mean(score(mat(ws)) > thr))}
    res["evasion_conditions"] = ev
    res["wall_s"] = time.time() - t0
    return res


# ------------------------------------------------------------------------------------------------ cross-signal (replay)
SHIFT_S = 120


def _series(root: Path, row: dict, run: str, spans: list):
    """1 s AC RMS of the current and 1 s mean NVML power on the scope clock, over the scored spans."""
    x, dt = _raw(root, row), row["sample_interval_s"]
    side = json.loads((root / row["sidecar_path"]).read_text(encoding="utf-8"))
    fit, first = side["alignment"]["fit"], side["timing"]["first_sample_host_monotonic_s"]
    tel = [json.loads(l) for l in (root / row["telemetry_path"]).read_text(encoding="utf-8").splitlines()[1:]]
    ts = np.array([(r["host_monotonic_s"] - first - fit["offset_s"]) / fit["rate"] for r in tel if r.get("nvml_power_w") is not None])
    pw = np.array([r["nvml_power_w"] for r in tel if r.get("nvml_power_w") is not None])
    n = int(round(1.0 / dt)); rms, nv = [], []
    for s0, s1 in spans:
        for k in range(int(np.ceil(s0)), int(np.floor(s1))):
            i = int(round(k / dt))
            if i + n > len(x):
                break
            m = (ts >= k) & (ts < k + 1)
            if m.sum() < 5:                      # NVML is commanded at 10 Hz; a second with under 5 readings is skipped
                continue
            seg = x[i:i + n].astype(np.float64); rms.append(float(seg.std() * row["counts_to_amperes"])); nv.append(float(pw[m].mean()))
    return np.array(rms), np.array(nv)


def _rho(a, b):
    da, db = np.diff(a), np.diff(b)
    if len(da) < 30 or da.std() == 0 or db.std() == 0:
        return None
    return float(np.corrcoef(da, db)[0, 1])


def cross_signal(root: Path, out: Path) -> dict:
    """Does the NVML power stream move with the independent current probe, second by second? Replayed telemetry (the
    run's own NVML stream shifted by SHIFT_S, as an operator replaying earlier honest readings would send) and swapped
    telemetry (another run's stream) should not. The statistic is the correlation of the first differences of the 1 s
    AC RMS current and the 1 s mean NVML power. The threshold is the lowest honest correlation over the development
    and calibration runs, fixed before the test runs are scored. Replay and swap are substitutions into measured
    traces: [SIMULATED_ONLY] on top of the measurement."""
    t0 = time.time()
    rows = _rows_by_run(root)
    man = {r["run_id"]: r for r in json.loads((root / "results" / "panel" / "manifest.json").read_text(encoding="utf-8"))["runs"]}
    runs = sorted(r for r in rows if rows[r]["family"] in ("core-panel", "episodes") and (root / rows[r]["raw_path"]).exists()
                  and rows[r].get("telemetry_path"))
    S = {r: _series(root, rows[r], r, _scored(man, r)) for r in runs}
    out_rows = {}
    for r in runs:
        a, b = S[r]
        other = next((q for q in runs if q != r and rows[q]["condition"] != rows[r]["condition"]
                      and rows[q]["split"] == rows[r]["split"]), None)
        bo = S[other][1] if other else None
        m = min(len(a), len(bo)) if bo is not None else 0
        out_rows[r] = {"condition": rows[r]["condition"], "split": rows[r]["split"], "seconds": int(len(a)),
                       "rho_honest": _rho(a, b), "rho_replay": _rho(a, np.roll(b, SHIFT_S)) if len(b) > 2 * SHIFT_S else None,
                       "rho_swap": _rho(a[:m], bo[:m]) if m else None, "swap_with": other,
                       "nvml_diff_std_w": float(np.diff(b).std()) if len(b) > 2 else None}
    fitset = [v["rho_honest"] for v in out_rows.values() if v["split"] in ("development", "calibration") and v["rho_honest"] is not None]
    thr = min(fitset) if fitset else None
    test = {k: v for k, v in out_rows.items() if v["split"] == "test"}
    def rate(key):
        vals = [v[key] for v in test.values() if v[key] is not None]
        return {"flagged": int(sum(x < thr for x in vals)), "n": len(vals)} if thr is not None else None
    return {"tag": "[SIMULATED_ONLY] replay and swap substituted into measured traces", "shift_s": SHIFT_S,
            "threshold_rho": thr, "threshold_from": f"lowest honest rho over {len(fitset)} development and calibration runs",
            "test_honest_flagged": rate("rho_honest"), "test_replay_flagged": rate("rho_replay"),
            "test_swap_flagged": rate("rho_swap"), "runs": out_rows, "wall_s": time.time() - t0}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=("replication", "monitor", "cross"))
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    root, out = Path(a.data), Path(a.out); out.mkdir(parents=True, exist_ok=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=Path(__file__).parent).stdout.strip()
    res = {"schema": "cvf.public-h200-kimpson/1", "dataset": DATASET, "doi": "10.5281/zenodo.23521636", "version": "1.0.0",
           "licence": "CC BY 4.0 (Tom Kimpson)", "commit": head, "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "tag": f"[MEASURED_CPU_OVER_PUBLIC_HW:{DATASET}]",
           "probe_caveat": "AC-coupled Rogowski current on the PCIe auxiliary conductors only: no DC, no power or energy; "
                           "slot current unmeasured; probe orientation never recorded; one H200 NVL",
           "python": platform.python_version(), "numpy": np.__version__,
           a.what: {"replication": replication, "monitor": monitor, "cross": cross_signal}[a.what](root, out)}
    (out / f"kimpson_{a.what}.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    r = res[a.what]
    if a.what == "monitor":
        print(json.dumps({k: r[k] for k in ("test_core_panel", "false_alarms")}, indent=1)[:3000])
        return 0
    if a.what == "cross":
        print(json.dumps({k: r[k] for k in ("threshold_rho", "test_honest_flagged", "test_replay_flagged", "test_swap_flagged")}))
        return 0
    print(f"{a.what}: AUROC {r['auroc']:.4f} {[round(v, 4) for v in r['auroc_ci95_group_bootstrap']]}; TPR@1% "
          f"{r['tpr_at_fpr_0.01']['tpr']:.3f}; TPR@0FP {r['tpr_at_zero_fp']['tpr']:.3f}; cross-signal honest "
          f"{r['cross_signal']['honest_false_flags']} spoof {r['cross_signal']['spoofed_training_flagged']}; {r['wall_s']:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
