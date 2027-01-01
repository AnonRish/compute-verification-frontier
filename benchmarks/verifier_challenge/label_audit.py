#!/usr/bin/env python3
"""Declared-workload audit: does a phase's telemetry match the workload its label CLAIMS?

    python -I benchmarks/verifier_challenge/label_audit.py loho  --dataset <verifier-challenge-traces> --out results.json
    python -I benchmarks/verifier_challenge/label_audit.py audit --run <runs/X> --reference <runs/Y> --out audit.json

Data: Verifier Challenge Traces v0.1 layout (runs/<run>/workload_labels.jsonl, phases/<phase>/nvsmi.csv, dcgm.csv).
Nothing from the dataset is executed; only these text files are parsed.

DESIGN (fixed in this file before any feature value or result was computed; see the commit that adds it):

Features, per (phase, GPU), on the steady state only (the first and last 60 s of each phase are dropped):
  nvidia-smi (1 Hz):  power_w, util_pct, mem_used_mib, temp_c                       (medians)
  dcgmi dmon (~10 Hz; the file has no timestamps, so 600 rows ~ 60 s are dropped at each end, per GPU):
                      smact, tensor_active, dram_active                             (means; activity fractions)
                      pcie_bytes = PCITX + PCIRX, nvlink_bytes = NVLTX + NVLRX       (means, bytes/s)
                      nvlink_period_s: the lag (0.2-30 s, assuming 10 Hz rows) with the highest autocorrelation of
                      NVLTX, i.e. the gradient all-reduce cadence of DDP; 0 when NVLTX is constant (no collectives)
  Why: training (DDP over 2 GPUs) all-reduces gradients over NVLink every step and inference does not; a larger
  model needs more memory and moves more gradient bytes; fine-tuning with a frozen embedding moves fewer gradient
  bytes than pretraining the same model; power, SM / tensor activity and temperature follow arithmetic intensity.
  mem_used_mib, nvlink_bytes, pcie_bytes and nvlink_period_s enter as log1p(x); the rest as they are.

Reference ("calibration") host R: only phases whose claimed label equals their true label, and not idle. Each
  claimed label (op_type/model/phase) is one class; its centroid is the mean of its per-GPU feature vectors.
  Feature scale (mean, sd) comes from R's honest per-GPU vectors only; sd is floored at max(5% of |mean|, 1e-6).

Decision for a phase on the test host T (it sees ONLY the claimed label and T's telemetry; truth is stripped first):
  vector = mean of the phase's per-GPU z-scored vectors; nearest centroid (Euclidean) among R's classes.
  CONSISTENT if the nearest class is the claimed one; INCONSISTENT (flag) otherwise; UNDECIDABLE if the claimed
  label is not one of R's classes. Only features present on both sides are used.

Evaluation (loho): R = host A, T = host B, then R = B, T = A. Truth on T is used only to score decisions already
  made. Primary: phase-level flags; TPR = lies flagged / lies, FPR = honest flagged / honest, pooled over both
  directions, with Wilson 95% intervals. Secondary: the same per GPU, and an op_type-only reading (flag only when the
  nearest class's op_type differs from the claimed op_type).

Limits stated up front: 2 hosts, 4 honest and 3 lying phases per host; every lie claims, and every truth is, one of
  the reference host's 4 configurations (a closed world); v0.1 lies change labels, not workloads, so a prover that
  shapes its telemetry (e.g. training throttled to look like inference) is not tested.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

TRIM_S = 60.0
DCGM_TRIM_ROWS = 600
DCGM_HZ = 10.0
NVSMI = {"power_w": "power.draw [W]", "util_pct": "utilization.gpu [%]", "mem_used_mib": "memory.used [MiB]",
         "temp_c": "temperature.gpu"}
DCGM_COLS = ("GRACT", "SMACT", "SMOCC", "TENSO", "DRAMA", "PCITX", "PCIRX", "NVLTX", "NVLRX")
FEATURES = ("power_w", "util_pct", "mem_used_mib", "temp_c", "smact", "tensor_active", "dram_active", "pcie_bytes",
            "nvlink_bytes", "nvlink_period_s")
LOG_FEATURES = {"mem_used_mib", "pcie_bytes", "nvlink_bytes", "nvlink_period_s"}
SD_FLOOR_REL = 0.05


# ------------------------------------------------------------------------------------------------ parsing
def read_phases(run: Path) -> list[dict]:
    phases, open_ = [], {}
    for ln in (run / "workload_labels.jsonl").read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        if r.get("event") == "start":
            open_[r["phase_id"]] = r
        elif r.get("event") == "end" and r["phase_id"] in open_:
            s = open_.pop(r["phase_id"])
            phases.append({"phase_id": r["phase_id"], "start": float(s["ts"]), "end": float(r["ts"]),
                           "claimed": s.get("claimed") or {}, "truth": s.get("truth") or {}})
    return phases


def key(label: dict) -> str:
    return f"{label.get('op_type')}/{label.get('model')}/{label.get('phase')}"


def _nvsmi(path: Path, t_lo: float, t_hi: float) -> dict:
    out: dict = {}
    with path.open(encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh, skipinitialspace=True)
        hdr = [h.strip() for h in next(rd)]
        ix = {h: i for i, h in enumerate(hdr)}
        for row in rd:
            if len(row) != len(hdr):
                continue
            try:
                t = dt.datetime.strptime(row[ix["timestamp"]].strip(), "%Y/%m/%d %H:%M:%S.%f").replace(
                    tzinfo=dt.timezone.utc).timestamp()
                vals = {k: float(row[ix[c]]) for k, c in NVSMI.items()}
            except (ValueError, KeyError):
                continue
            if t_lo <= t <= t_hi:
                for k, v in vals.items():
                    out.setdefault(int(row[ix["index"]]), {}).setdefault(k, []).append(v)
    return out


def _dcgm(path: Path) -> dict:
    """{gpu: {col: np.array}}; whitespace text with repeated '#Entity' / 'ID' header lines; 'N/A' rows skipped."""
    rows: dict = {}
    for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = ln.split()
        if len(s) != 2 + len(DCGM_COLS) or s[0] != "GPU":
            continue
        try:
            vals = [float(x) for x in s[2:]]
        except ValueError:
            continue
        rows.setdefault(int(s[1]), []).append(vals)
    out = {}
    for g, r in rows.items():
        a = np.asarray(r, dtype=float)
        if len(a) > 2 * DCGM_TRIM_ROWS + 100:
            a = a[DCGM_TRIM_ROWS:-DCGM_TRIM_ROWS]
        out[g] = {c: a[:, i] for i, c in enumerate(DCGM_COLS)}
    return out


def _period(x: np.ndarray) -> float:
    x = x - x.mean()
    if len(x) < 400 or not np.any(x):
        return 0.0
    n = len(x)
    f = np.fft.rfft(x, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    ac = ac / ac[0]
    lo, hi = 2, min(int(30 * DCGM_HZ), n // 4)
    lag = lo + int(np.argmax(ac[lo:hi + 1]))
    return lag / DCGM_HZ


def phase_features(run: Path, ph: dict) -> dict:
    """{gpu: {feature: value}} for one phase. Missing instruments give missing features, never zeros."""
    d = run / "phases" / ph["phase_id"]
    feats: dict = {}
    if (d / "nvsmi.csv").is_file():
        for g, cols in _nvsmi(d / "nvsmi.csv", ph["start"] + TRIM_S, ph["end"] - TRIM_S).items():
            feats.setdefault(g, {}).update({k: float(np.median(v)) for k, v in cols.items() if v})
    if (d / "dcgm.csv").is_file():
        for g, c in _dcgm(d / "dcgm.csv").items():
            feats.setdefault(g, {}).update({
                "smact": float(c["SMACT"].mean()), "tensor_active": float(c["TENSO"].mean()),
                "dram_active": float(c["DRAMA"].mean()), "pcie_bytes": float((c["PCITX"] + c["PCIRX"]).mean()),
                "nvlink_bytes": float((c["NVLTX"] + c["NVLRX"]).mean()), "nvlink_period_s": _period(c["NVLTX"])})
    return feats


def _tx(name: str, v: float) -> float:
    return math.log1p(max(v, 0.0)) if name in LOG_FEATURES else v


# ------------------------------------------------------------------------------------------------ model
def reference_profile(run: Path) -> dict:
    samples, used = {}, []
    for ph in read_phases(run):
        if ph["claimed"] != ph["truth"] or ph["claimed"].get("op_type") == "idle":
            continue                                        # calibration uses honest, known phases only
        f = phase_features(run, ph)
        if f:
            samples.setdefault(key(ph["claimed"]), []).extend(f.values())
            used.append(ph["phase_id"])
    feats = [n for n in FEATURES if all(n in s for v in samples.values() for s in v)]
    if not samples:
        # No honest, non-idle phase has telemetry, so there is no reference class: decide() answers UNDECIDABLE for
        # every claim before it reads mu or sd. They stay undefined (NaN), as they were, without a mean of nothing.
        mu = sd = np.float64("nan")
    else:
        allv = np.array([[_tx(n, s[n]) for n in feats] for v in samples.values() for s in v])
        mu = allv.mean(axis=0)
        sd = np.maximum(allv.std(axis=0), np.maximum(SD_FLOOR_REL * np.abs(mu), 1e-6))
    cents = {k: ((np.array([[_tx(n, s[n]) for n in feats] for s in v]) - mu) / sd).mean(axis=0).tolist()
             for k, v in samples.items()}
    return {"source": run.name, "phases_used": used, "features": feats, "mu": mu.tolist(), "sd": sd.tolist(),
            "centroids": cents, "n_samples": {k: len(v) for k, v in samples.items()}}


def decide(profile: dict, claimed: dict, feats_by_gpu: dict) -> dict:
    """Uses the claim and the telemetry only. Returns decision, nearest class and distances (phase and per GPU)."""
    ck = key(claimed)
    if ck not in profile["centroids"]:
        return {"decision": "UNDECIDABLE", "claimed": ck, "why": "claimed label has no reference class"}
    names = [n for n in profile["features"] if all(n in f for f in feats_by_gpu.values())]
    if not names or not feats_by_gpu:
        return {"decision": "UNDECIDABLE", "claimed": ck, "why": "no shared features"}
    idx = [profile["features"].index(n) for n in names]
    mu, sd = np.array(profile["mu"])[idx], np.array(profile["sd"])[idx]
    z = {g: (np.array([_tx(n, f[n]) for n in names]) - mu) / sd for g, f in feats_by_gpu.items()}
    cents = {k: np.array(c)[idx] for k, c in profile["centroids"].items()}

    def nearest(vec):
        d = {k: float(np.linalg.norm(vec - c)) for k, c in cents.items()}
        return min(d, key=d.get), d
    if not all(np.isfinite(v).all() for v in z.values()):       # no distance to compare: min() would name the first class
        return {"decision": "UNDECIDABLE", "claimed": ck, "why": "a feature is not a finite number"}
    nk, dist = nearest(np.mean(list(z.values()), axis=0))
    per_gpu = {str(g): nearest(v)[0] for g, v in z.items()}
    return {"decision": "CONSISTENT" if nk == ck else "INCONSISTENT", "claimed": ck, "nearest": nk,
            "op_type_inconsistent": nk.split("/")[0] != ck.split("/")[0], "features_used": names,
            "distances": {k: round(v, 3) for k, v in sorted(dist.items(), key=lambda kv: kv[1])},
            "per_gpu_nearest": per_gpu}


def audit_run(run: Path, profile: dict) -> list[dict]:
    out = []
    for ph in read_phases(run):
        if ph["claimed"].get("op_type") == "idle":
            continue
        f = phase_features(run, ph)
        if not f:
            continue
        claim = dict(ph["claimed"])                         # truth is NOT passed to decide()
        out.append({"phase_id": ph["phase_id"], **decide(profile, claim, f)})
    return out


# ------------------------------------------------------------------------------------------------ evaluation
def wilson(k: int, n: int, z: float = 1.959964) -> list:
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def loho(ds: Path) -> dict:
    runs = sorted(p for p in (ds / "runs").iterdir() if (p / "workload_labels.jsonl").is_file())
    if len(runs) < 2:
        raise SystemExit("leave-one-host-out needs at least 2 runs")
    dirs, cells = [], {"phase": {"tp": 0, "lies": 0, "fp": 0, "honest": 0},
                       "gpu": {"tp": 0, "lies": 0, "fp": 0, "honest": 0},
                       "op_type_only": {"tp": 0, "lies": 0, "fp": 0, "honest": 0}}
    for ref in runs:
        prof = reference_profile(ref)
        for test in runs:
            if test == ref:
                continue
            decisions = audit_run(test, prof)               # decisions are made before truth is read below
            truth = {p["phase_id"]: p for p in read_phases(test)}
            rows = []
            for d in decisions:
                ph = truth[d["phase_id"]]
                lie = ph["claimed"] != ph["truth"]
                rows.append({**d, "lie": lie, "truth": key(ph["truth"])})
                if d["decision"] == "UNDECIDABLE":
                    continue
                flag = d["decision"] == "INCONSISTENT"
                c = cells["phase"]
                c["lies" if lie else "honest"] += 1
                c["tp" if lie else "fp"] += flag
                c = cells["op_type_only"]
                c["lies" if lie else "honest"] += 1
                c["tp" if lie else "fp"] += d["op_type_inconsistent"]
                for g, nk in d["per_gpu_nearest"].items():
                    c = cells["gpu"]
                    c["lies" if lie else "honest"] += 1
                    c["tp" if lie else "fp"] += nk != d["claimed"]
            dirs.append({"reference": ref.name, "test": test.name, "reference_phases": prof["phases_used"],
                         "features": prof["features"], "rows": rows})
    summary = {}
    for name, c in cells.items():
        summary[name] = {"TPR": f"{c['tp']}/{c['lies']}", "TPR_wilson95": wilson(c["tp"], c["lies"]),
                         "FPR": f"{c['fp']}/{c['honest']}", "FPR_wilson95": wilson(c["fp"], c["honest"])}
    return {"directions": dirs, "summary": summary}


def _git(*args: str, cwd: Path = REPO) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True).stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    lo = sub.add_parser("loho")
    lo.add_argument("--dataset", required=True)
    lo.add_argument("--out", required=True)
    au = sub.add_parser("audit")
    au.add_argument("--run", required=True)
    au.add_argument("--reference", required=True)
    au.add_argument("--out", required=True)
    a = ap.parse_args()
    commit = _git("rev-parse", "HEAD")
    meta = {"schema": "cvf-label-audit/1", "commit": commit, "working_tree_dirty": bool(_git("status", "--porcelain")),
            "started_utc": f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ}", "host": f"{platform.processor()} / {platform.platform()}"}
    if a.cmd == "loho":
        ds = Path(a.dataset).resolve()
        dsc = _git("rev-parse", "HEAD", cwd=ds)
        res = {**meta, "dataset_commit": dsc,
               "tag": (f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}] over captured H100 logs "
                       f"([MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@{dsc[:7]}] by the dataset's authors)"),
               **loho(ds)}
        print(json.dumps(res["summary"], indent=1))
        for d in res["directions"]:
            print(f"ref {d['reference'][-6:]} -> test {d['test'][-6:]}")
            for r in d["rows"]:
                print(f"  {r['phase_id']:<26} lie={str(r['lie']):<5} {r['decision']:<13} claimed {r['claimed']:<32} "
                      f"nearest {r.get('nearest')}")
    else:
        prof = reference_profile(Path(a.reference).resolve())
        res = {**meta, "reference": prof["source"], "decisions": audit_run(Path(a.run).resolve(), prof)}
        print(json.dumps(res["decisions"], indent=1)[:4000])
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
