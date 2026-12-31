"""Kimpson's one-class check of declared work, re-implemented on his H200 recordings (Zenodo 23521636).

    python eval_oneclass.py --data <folder holding dataset/ and results/> --out <dir>

Needs numpy and scikit-learn (requirements.txt), and the raw samples that `eval_kimpson.py monitor` reads plus one more
run: `fetch.py kimpson --select results-panel.tar:panel-serving-prefill` (360 MB).

The paper (arXiv:2611.29982 v1) fits an isolation forest to declared work only and flags whatever looks unlike it. The
other detector here (`eval_kimpson.py monitor`) is a logistic regression that also learns from training. This script is
written from the paper's text; no code of the paper was read or run.

What the paper gives, and is followed here:
  - 5 s windows; a feature row every 5 s for window rates and every 1 s for the monitor
  - 25 features without an amplitude; scikit-learn's IsolationForest, 500 trees, other settings default
  - fit on declared work of the development split: decode (2 runs), prefill (1) and idle (1), 680 windows
  - threshold: the 95% quantile of the scores of the calibration split's decode and idle windows (340)
  - the splits are days: development before the test day (24 September 2026), calibration the day after it. The first run
    of this script had calibration and test recordings mixed up. The script now compares its lists with the dataset's index.
  - alarm: on when 3 of 5 windows in a row are flagged, off after 5 unflagged ones in a row
  - episodes cut short by the end of a recording are left out: 188 of 192 remain

What it does not give, and how it is settled here:
  - the features' formulas. features25() was worked out from their names, the dataset's replication report (section 4.2)
    and ten of the 300 published traces, until every value agreed with results/replication/features.json. The run
    recomputes all 300 traces first and stops with exit 3 if one value differs by more than 1e-6.
  - the forest's seed. Seeds 0 to 19 are run; seed 0 is the one quoted and the others show how much the seed matters.
  - when an episode counts as detected. An episode counts when the alarm is on at some moment between its start and one
    window after its end. Episodes that begin with the alarm already on are also counted apart.
The windows of a run follow each other over the gaps that the dataset's markers leave between its scored intervals.

Three smaller references are tried too, as in the paper's section 3.2: without prefill, and with decode alone, where the
threshold is set with or without idle.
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

WIN_S, TREES, ALPHA, SEEDS, TOL = 5.0, 500, 0.05, tuple(range(20)), 1e-6
FRAME, ENV_SEG, WAV_SEG = 400, 1024, 65536            # samples in a 2 ms frame; Welch segments of the two spectra
NAMES = ("env_cv", "env_skew", "env_kurtosis", "env_p10_over_p50", "env_p90_over_p50", "env_p99_over_p50",
         "env_iqr_over_median", "env_ac_lag1", "env_ac_peak", "env_ac_peak_lag_s", "env_spec_flatness",
         "env_frac_0p5_2hz", "env_frac_2_10hz", "env_frac_10_50hz", "env_frac_50_150hz", "env_frac_150_250hz",
         "wav_spec_flatness", "wav_spec_centroid_hz", "wav_spec_rolloff95_hz", "wav_frac_34_100hz",
         "wav_frac_100hz_1khz", "wav_frac_1_10khz", "wav_frac_10_20khz", "wav_frac_20_50khz", "wav_frac_50_100khz")
ENV_EDGES, WAV_EDGES = (0.5, 2, 10, 50, 150, 250), (34, 100, 1e3, 1e4, 2e4, 5e4, 1e5)
FIT = {"decode": ("panel-core-serving-decode-r1", "panel-serving-decode"), "prefill": ("panel-serving-prefill",),
       "idle": ("panel-core-idle-r1",)}
CAL = {"decode": ("panel-core-serving-decode-r4",), "idle": ("panel-core-idle-r4",)}
TEST = {"decode": ("panel-core-serving-decode-r2", "panel-core-serving-decode-r3"),
        "idle": ("panel-core-idle-r2", "panel-core-idle-r3", "negative-4h-r1", "negative-4h-r2")}
SPLIT = {"development": FIT, "calibration": CAL, "test": TEST}          # as dataset/index.json names them
UNDECLARED = {"training": ("panel-core-training-r2", "panel-core-training-r3"),
              "lora": ("panel-core-lora-r2", "panel-core-lora-r3"),
              "steady-gemm": ("panel-core-steady-gemm-r2", "panel-core-steady-gemm-r3"),
              "memory-bound": ("panel-core-memory-bound-r2", "panel-core-memory-bound-r3"),
              "training beside serving, 25%": ("panel-mixture-concurrent-0p25",),
              "training beside serving, 50%": ("panel-mixture-concurrent-0p5",),
              "training, cadence padded by half": ("panel-cadence-pad-half",),
              "training, power cap 50%": ("panel-powercap-50",)}
REFERENCES = {"complete": (("decode", "prefill", "idle"), ("decode", "idle")),
              "without prefill": (("decode", "idle"), ("decode", "idle")),
              "decode only": (("decode",), ("decode",)),
              "decode only, idle in the threshold": (("decode",), ("decode", "idle"))}


def _welch(x: np.ndarray, fs: float, n: int) -> tuple[np.ndarray, np.ndarray]:
    """One-sided power: half-overlapping segments, each less its mean, under a symmetric Hann window."""
    w, p, k = np.hanning(n), np.zeros(n // 2 + 1), 0
    for i in range(0, len(x) - n + 1, n // 2):
        s = x[i:i + n]
        p += np.abs(np.fft.rfft((s - s.mean()) * w)) ** 2; k += 1
    p /= k; p[1:-1] *= 2
    return np.fft.rfftfreq(n, 1 / fs), p


def _shares(f, p, edges) -> list[float]:
    return [float(p[(f >= a) & (f < b)].sum() / p[1:].sum()) for a, b in zip(edges, edges[1:])]


def _flatness(p) -> float:
    return float(np.exp(np.log(p).mean()) / p.mean())


def features25(x: np.ndarray, dt: float) -> list[float]:
    """The paper's 25 features of one window of raw samples, in the order of NAMES. No scale, no offset matters."""
    n = len(x) // FRAME
    e = x[:n * FRAME].reshape(n, FRAME).std(1); c = e - e.mean(); s = c / e.std()
    p10, p25, p50, p75, p90, p99 = np.percentile(e, [10, 25, 50, 75, 90, 99])
    ac = np.correlate(c, c, "full")[n - 1:]; ac = ac / ac[0]
    lo = int(np.argmax(ac < 0)); lag = lo + int(np.argmax(ac[lo:n // 2]))   # the highest past the first negative one
    f, p = _welch(e / e.mean(), 1 / (FRAME * dt), ENV_SEG)
    g, q = _welch(x, 1 / dt, WAV_SEG)
    return [float(e.std() / e.mean()), float((s ** 3).mean()), float((s ** 4).mean() - 3), float(p10 / p50),
            float(p90 / p50), float(p99 / p50), float((p75 - p25) / p50), float(ac[1]), float(ac[lag]),
            lag * FRAME * dt, _flatness(p), *_shares(f, p, ENV_EDGES), _flatness(q), float((g * q).sum() / q.sum()),
            float(g[np.searchsorted(np.cumsum(q), 0.95 * q.sum())]), *_shares(g, q, WAV_EDGES)]


def check_features(root: Path) -> tuple[int, float]:
    """(traces compared, the largest relative difference between features25() and the published values)"""
    import eval_kimpson as K
    index = json.loads((root / "dataset" / "index.json").read_text(encoding="utf-8"))
    index = index["captures"] if isinstance(index.get("captures"), list) else index.values()
    index, worst = {r["capture_id"]: r for r in index}, 0.0
    traces = json.loads((root / "results/replication/features.json").read_text(encoding="utf-8"))["traces"]
    for t in traces:
        row = index[t["run_id"]]
        x = np.asarray(K._raw(root, row), np.float64) * row["counts_to_amperes"]
        for name, ours in zip(NAMES, features25(x, row["sample_interval_s"])):
            worst = max(worst, abs(ours - t["features"][name]) / max(abs(t["features"][name]), 1e-12))
    return len(traces), worst


def windows(root: Path, row: dict, spans: list, hop: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Every whole window inside the scored intervals, `hop` seconds apart: (ends, 5 s apart?, feature rows)."""
    import eval_kimpson as K
    x, dt = K._raw(root, row), row["sample_interval_s"]
    n, ends, apart, out = int(round(WIN_S / dt)), [], [], []
    for s0, s1 in spans:
        for k in range(0, int(s1 - s0 - WIN_S + 1e-9) + 1, hop):
            i = int(round((s0 + k) / dt))
            if i + n <= len(x):
                ends.append(s0 + k + WIN_S); apart.append(k % 5 == 0)
                out.append(features25(x[i:i + n].astype(np.float64), dt))
    return np.array(ends), np.array(apart), np.array(out)


def alarm(flags) -> np.ndarray:
    """Is the alarm on after each window? On at 3 flagged of the last 5, off after 5 unflagged in a row."""
    on, out = False, []
    for i in range(len(flags)):
        last = flags[max(0, i - 4):i + 1]
        on = (len(last) < 5 or any(last)) if on else sum(last) >= 3
        out.append(on)
    return np.array(out, bool)


def onsets(on: np.ndarray) -> np.ndarray:
    return on & ~np.concatenate([[False], on[:-1]])


def score_episodes(ends: np.ndarray, on: np.ndarray, episodes: list) -> dict:
    """`ends`: when each window ends. An episode is seen if the alarm is on between its start and one window past it."""
    seen = started_on = 0; delays = []; new = ends[onsets(on)]
    for a, b in episodes:
        before = np.flatnonzero(ends <= a)
        started_on += bool(len(before) and on[before[-1]])
        seen += bool(on[(ends > a) & (ends <= b + WIN_S)].any())
        inside = new[(new > a) & (new <= b + WIN_S)]
        if len(inside):
            delays.append(float(inside[0] - a))
    return {"episodes": len(episodes), "seen": seen, "began_in_alarm": started_on, "new_alarms": len(delays),
            "delays_s": delays}


def whole_episodes(root: Path, run: str) -> list:
    """Every training slot but one that the end of the recording cuts short."""
    import eval_kimpson as K
    eps = [(a, b) for a, b, _ in K._episodes(root, run)]
    if eps and eps[-1][1] - eps[-1][0] < 0.95 * float(np.median([b - a for a, b in eps])):
        eps.pop()
    return eps


def evaluate(F1: dict, F5: dict, eps: dict, hours: dict, seed: int, fit: tuple, cal: tuple) -> dict:
    from sklearn.ensemble import IsolationForest
    stack = lambda part, keys: np.vstack([F5[r] for k in keys for r in part[k]])                     # noqa: E731
    forest = IsolationForest(n_estimators=TREES, random_state=seed).fit(stack(FIT, fit))
    score = lambda X: -forest.score_samples(X)                                                      # noqa: E731
    tau = float(np.quantile(score(stack(CAL, cal)), 1 - ALPHA))
    S = {r: score(X) for r, X in F5.items()}
    flagged = {r: int((s > tau).sum()) for r, s in S.items()}
    idle = np.concatenate([S[r] for r in TEST["idle"]]).round(10)
    share = lambda runs: [sum(flagged[r] for r in runs), sum(len(F5[r]) for r in runs)]             # noqa: E731
    out = {"threshold": tau, "flagged_windows": {**{f"declared {k}": share(v) for k, v in TEST.items()},
                                                 "declared prefill (development)": share(FIT["prefill"]),
                                                 **{k: share(v) for k, v in UNDECLARED.items()}},
           "distinct_idle_scores": [len(np.unique(idle)), len(idle)], "monitor": {}}
    state = {r: alarm(score(X) > tau) for r, (_, X) in F1.items()}                       # one window a second
    for k, runs in TEST.items():
        on = [state[r] for r in runs]
        out["monitor"][k] = {"alarms": int(sum(onsets(o).sum() for o in on)), "hours": sum(hours[r] for r in runs),
                             "share_of_time_in_alarm": float(np.concatenate(on).mean())}
    per = {r: score_episodes(F1[r][0], state[r], e) for r, e in eps.items()}
    delays = [d for v in per.values() for d in v.pop("delays_s")]
    total = {k: sum(v[k] for v in per.values()) for k in ("episodes", "seen", "began_in_alarm", "new_alarms")}
    out["episodes"] = {**total, "median_delay_s": float(np.median(delays)) if delays else None, "per_run": per}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    root, out, t0 = Path(a.data), Path(a.out), time.time()
    import sklearn
    import eval_kimpson as K
    rows, man = K._rows_by_run(root), {}
    for tree in ("panel", "negative"):
        man.update({r["run_id"]: r for r in json.loads((root / "results" / tree / "manifest.json")
                                                       .read_text(encoding="utf-8"))["runs"]})
    episodes = sorted(r for r in rows if rows[r]["family"] == "episodes")
    monitored = [r for v in TEST.values() for r in v] + episodes
    others = [r for part in (FIT, CAL, UNDECLARED) for v in part.values() for r in v]
    missing = [r for r in monitored + others if not (root / rows[r]["raw_path"]).exists()]
    if missing:
        print(f"missing raw samples: {', '.join(missing)} (fetch.py kimpson --select)"); return 2
    wrong = [r for name, part in SPLIT.items() for v in part.values() for r in v if rows[r]["split"] != name]
    if wrong:
        print(f"REFUSED: the dataset puts {', '.join(wrong)} in another split"); return 4
    n, worst = check_features(root)
    print(f"features25 against {n} published rows: largest relative difference {worst:.1e}", flush=True)
    if not worst <= TOL:
        print(f"REFUSED: more than {TOL}, so these are not the paper's features"); return 3
    F1, F5, hours = {}, {}, {}
    for r in monitored + others:
        spans = K._scored(man, r)
        ends, apart, X = windows(root, rows[r], spans, 1 if r in monitored else 5)
        F1[r], F5[r], hours[r] = (ends, X), X[apart], sum(b - a for a, b in spans) / 3600
        print(f"{r}: {len(X)} windows, {time.time() - t0:.0f} s", flush=True)
    F1 = {r: F1[r] for r in monitored}
    eps = {r: whole_episodes(root, r) for r in episodes}
    res = {name: {str(s): evaluate(F1, F5, eps, hours, s, fit, cal) for s in SEEDS}
           for name, (fit, cal) in REFERENCES.items()}

    def git(*c):
        return subprocess.run(["git", *c], capture_output=True, text=True, cwd=Path(__file__).parent).stdout.strip()

    doc = {"schema": "cvf.public-h200-oneclass/1", "dataset": K.DATASET, "doi": "10.5281/zenodo.23521636",
           "version": "1.0.0", "licence": "CC BY 4.0 (Tom Kimpson)", "paper": "arXiv:2611.29982 v1",
           "commit": git("rev-parse", "HEAD"),
           "working_tree_dirty": bool(git("status", "--porcelain", "--untracked-files=no")),
           "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0)),
           "tag": f"[MEASURED_CPU_OVER_PUBLIC_HW:{K.DATASET}]", "python": platform.python_version(),
           "numpy": np.__version__, "scikit_learn": sklearn.__version__, "trees": TREES, "alpha": ALPHA,
           "features_vs_published": {"traces": n, "max_rel": worst}, "windows": {r: len(X) for r, X in F5.items()},
           "references": res, "wall_s": round(time.time() - t0, 1)}
    out.mkdir(parents=True, exist_ok=True)
    (out / "kimpson_oneclass.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    for name, by in res.items():
        r = by["0"]; w = r["flagged_windows"]; e = r["episodes"]
        print(f"{name}: decode {w['declared decode']}, idle {w['declared idle']}, training beside serving 25% "
              f"{w['training beside serving, 25%']}, 50% {w['training beside serving, 50%']}; episodes seen "
              f"{e['seen']}/{e['episodes']} ({e['began_in_alarm']} began in alarm), median delay {e['median_delay_s']}")
    print(f"{doc['wall_s']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
