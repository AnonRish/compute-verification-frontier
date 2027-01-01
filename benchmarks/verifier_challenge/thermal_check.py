"""Does a GPU's temperature fit the power that it reports? A second look at telemetry that an operator could have changed.

    python -I benchmarks/verifier_challenge/thermal_check.py --dataset <verifier-challenge-traces clone> --dataset-commit <its commit> --out <json>

The model is a small thermal network: temperature = T0 + R1 x power + R2 x power smoothed over tau seconds. It is fitted on the first three phases of a
GPU's recording (75 minutes) and then has to predict the temperature of the four later phases from the reported power alone. The recordings are real:
four H100 SXM on two hosts, once a second. The forgery is not: the reported power is made smaller here, by a fixed share of what lies above idle, while the
temperature stays as recorded. A window of five minutes is flagged when its mean temperature is further from the prediction than any window of the
fitted part was, plus one degree.

What it can't show. Whoever knows the rule can always leave out as many watts as fit under its limit (`free_W`). The phases of the fit have to be honest: a GPU
that leaves out the same share from the start is never flagged. A room that cools down hides power that is left out. Both sensors sit on the same chip and
reach the verifier through the same software: an operator who knows this model can change both so that they agree. It raises the price of a forged power
reading, and it doesn't replace a meter. The rule was made after a look at these recordings, so its result on them is no blind test.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

FIT, WINDOW = 3, 300                                       # phases in the fit; seconds in a window
SHARES = (0.0, 0.05, 0.1, 0.15, 0.2, 0.3)
TAUS = np.exp(np.linspace(np.log(3), np.log(300), 60))


def recording(run: Path) -> dict:
    """{gpu: (seconds, watts, degrees, phase number)} in time order."""
    rows: dict = {}
    for f in run.glob("phases/*/nvsmi.csv"):
        for r in csv.reader(f.open(encoding="utf-8")):
            try:
                t = dt.datetime.strptime(r[0].strip(), "%Y/%m/%d %H:%M:%S.%f").replace(tzinfo=dt.timezone.utc).timestamp()
                rows.setdefault(int(r[1]), []).append((t, float(r[7]), float(r[10]), f.parent.name))
            except (ValueError, IndexError):
                continue                                   # the header, or a line cut short
    out = {}
    for gpu, v in rows.items():
        v.sort()
        names = list(dict.fromkeys(x[3] for x in v))
        out[gpu] = (np.array([x[0] - v[0][0] for x in v]), np.array([x[1] for x in v]), np.array([x[2] for x in v]),
                    np.array([names.index(x[3]) for x in v]))
    return out


def smooth(t: np.ndarray, p: np.ndarray, tau: float, idle: float) -> np.ndarray:
    """First-order lag. Through a gap in the recording (the idle phase has no file) the GPU is taken to sit at idle power."""
    y, s = np.empty_like(p), p[0]
    for i, d in enumerate(np.diff(t, prepend=t[0])):
        to = p[i] if d < 30 else idle
        s = to + (s - to) * np.exp(-d / tau)
        y[i] = s
    return y


def fit(t, p, temp, idle) -> tuple:
    """(T0, R1, R2, tau) with the least squared error over a grid of tau."""
    best = None
    for tau in TAUS:
        x = np.column_stack([np.ones_like(p), p, smooth(t, p, tau, idle)])
        c, *_ = np.linalg.lstsq(x, temp, rcond=None)
        err = float(((x @ c - temp) ** 2).mean())
        if best is None or err < best[0]:
            best = (err, *c, tau)
    return best[1:]


def predict(m: tuple, t, p, idle) -> np.ndarray:
    return m[0] + m[1] * p + m[2] * smooth(t, p, m[3], idle)


def windows(t, phase, e) -> np.ndarray:
    """Mean error of every full window, never across two phases and never in the first minute of one."""
    out = []
    for k in np.unique(phase):
        at = np.flatnonzero(phase == k)
        start = t[at[0]] + 60
        while start + WINDOW <= t[at[-1]]:
            out.append(e[at][(t[at] >= start) & (t[at] < start + WINDOW)].mean()); start += WINDOW
    return np.array(out)


def one(t, p, temp, phase) -> dict:
    a, b, idle = phase < FIT, phase >= FIT, float(p.min())
    m = fit(t[a], p[a], temp[a], idle)
    limit = float(np.abs(windows(t[a], phase[a], predict(m, t[a], p[a], idle) - temp[a])).max()) + 1.0
    res = {"T0_C": round(float(m[0]), 1), "C_per_W": round(float(m[1] + m[2]), 4), "tau_s": round(float(m[3]), 1), "limit_C": round(limit, 2),
           "free_W": round(limit / float(m[1] + m[2])), "flagged": {}}
    for f in SHARES:
        told = idle + (1 - f) * (p - idle)                 # what the operator reports; the fit used honest numbers
        e = windows(t[b], phase[b], (predict(m, t, told, idle) - temp)[b])
        res["flagged"][f"{f:.2f}"] = [int((np.abs(e) > limit).sum()), len(e)]
        if f == 0:
            res["honest_error_C"] = {"mean": round(float(e.mean()), 2), "largest": round(float(np.abs(e).max()), 2)}
    return res


def git(cwd, *a) -> str:
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True).stdout.strip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--dataset-commit", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    res = {"schema": "cvf-thermal/1", "commit": git(Path(__file__).resolve().parent, "rev-parse", "HEAD"),
           "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "dataset_commit": a.dataset_commit, "what": "real power and temperature; the forgery is simulated", "window_s": WINDOW, "gpus": {}}
    for run in sorted((a.dataset / "runs").iterdir()):
        for gpu, rec in sorted(recording(run).items()):
            res["gpus"][f"{run.name[-14:]}/{gpu}"] = one(*rec)
    res["pooled"] = {f"{f:.2f}": [sum(g["flagged"][f"{f:.2f}"][i] for g in res["gpus"].values()) for i in (0, 1)] for f in SHARES}
    a.out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
