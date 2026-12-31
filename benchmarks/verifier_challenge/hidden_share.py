#!/usr/bin/env python3
"""How much training can sit inside a phase that claims inference before the label audit (label_audit.py) says so?

    python -I benchmarks/verifier_challenge/hidden_share.py --dataset <verifier-challenge-traces> --out results.json

The label audit catches the dataset's six lies, but each of them relabels a whole phase. A prover that hides training
would mix it into real serving. No public recording holds such a mix, so this script builds mixes on a CPU from two
real recordings of the same host: its honest inference phase and one of its honest training phases. The telemetry is
measured (H100, by the dataset's authors); the mixing is a model. Every mixture result is therefore [SIMULATED_ONLY]
over published hardware data. The audit itself (label_audit.reference_profile and decide) is imported and not changed.

DESIGN (fixed in this file before any mixture was computed; the commit that adds it holds no result):

Directions: reference host A with test host B, and the other way round, as in label_audit.py. The reference profile
  comes from the reference host's honest phases only. Claim: inference/gpt-small/inference, the dataset's own.
Shares: a = 0.00, 0.01, ..., 1.00, the part of the time the GPUs train.
Timing:
  interleaved  slices shorter than a sample (0.1 s for DCGM, 1 s for nvidia-smi), so that a sample reads the
               time-weighted mean of the two recordings, row by row; the shorter recording sets the length
  block        one unbroken block: the last a * n rows come from the training recording, the others from inference
  Switching costs nothing in either, which favours the prover.
Levels, each hiding more than the one before:
  L0  nothing hidden. Memory: the two jobs' sum less the empty GPU's reading (interleaved), or the rows as recorded
      (block). The dataset's idle phase has no nvidia-smi file, so the empty GPU's reading is the smallest one in the
      inference recording, from before its job loads
  L1  no NVLink: training without collectives, one GPU per job. The training rows' NVLink bytes are set to 0
  L2  L1, and memory reads as in inference (a server that reserves its memory in advance reads the same all along)
  L3  L2, and PCIe reads as in inference (the training data are already on the GPU)
Reported per direction, training workload, timing and level:
  passes_up_to   the largest share such that it and every smaller share on the grid are called CONSISTENT
  flagged_at_1   whether pure training (a = 1) is flagged

Second question, the same audit in windows. A phase-wide median cannot see a block shorter than half the phase. The
  same profile and the same decide() are applied to consecutive windows of 120 s, the shortest that define the
  NVLink-period feature over its whole range (label_audit._period looks for lags up to 30 s within a quarter of the
  rows). A phase is flagged when any of its windows is. Its cost is measured on the honest phases as recorded, with
  no mixing: honest windows flagged, and honest phases with at least one flagged window.

Third, descriptive only: the distance to the claimed class. decide() takes the nearest class however far it is. The
  largest distance of an honest phase of the test host to its own class is reported beside the smallest share whose
  mix lies farther than that. It uses the test host's honest phases to set the limit, so it is an in-sample best case
  for a distance limit, not a detector.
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

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import label_audit as LA  # noqa: E402

SHARES = [round(i / 100, 2) for i in range(101)]
WINDOW_S = 120.0
CLAIM = {"op_type": "inference", "model": "gpt-small", "phase": "inference"}
TRAINING = ("training/gpt-small/pretrain", "training/gpt-tiny/pretrain", "training/gpt-tiny/finetune")
TIMINGS = ("interleaved", "block")
LEVELS = ("L0", "L1", "L2", "L3")
SMI = tuple(LA.NVSMI)                                           # power_w, util_pct, mem_used_mib, temp_c
NVLINK, PCIE = ("NVLTX", "NVLRX"), ("PCITX", "PCIRX")


def rows(run: Path, ph: dict) -> dict:
    """{gpu: {"smi": {column: array}, "dcgm": {column: array}}} of a phase's steady part, trimmed as the audit does."""
    d = run / "phases" / ph["phase_id"]
    smi = LA._nvsmi(d / "nvsmi.csv", ph["start"] + LA.TRIM_S, ph["end"] - LA.TRIM_S)
    dcgm = LA._dcgm(d / "dcgm.csv")
    return {g: {"smi": {k: np.asarray(v, dtype=float) for k, v in smi[g].items()}, "dcgm": dcgm[g]}
            for g in sorted(set(smi) & set(dcgm))}


def features(r: dict) -> dict:
    """label_audit.phase_features, from arrays. main() stops if the two differ on a phase as recorded."""
    out = {}
    for g, x in r.items():
        c = x["dcgm"]
        out[g] = {**{k: float(np.median(v)) for k, v in x["smi"].items()},
                  "smact": float(c["SMACT"].mean()), "tensor_active": float(c["TENSO"].mean()),
                  "dram_active": float(c["DRAMA"].mean()), "pcie_bytes": float((c["PCITX"] + c["PCIRX"]).mean()),
                  "nvlink_bytes": float((c["NVLTX"] + c["NVLRX"]).mean()), "nvlink_period_s": LA._period(c["NVLTX"])}
    return out


def mix(inf: dict, trn: dict, share: float, timing: str, level: str, empty_mib: dict) -> dict:
    """The rows a host would report if it trained for `share` of the time and served inference for the rest."""
    lv = LEVELS.index(level)
    out = {}
    for g in inf:
        got = {}
        for part in ("smi", "dcgm"):
            a, b = inf[g][part], trn[g][part]
            n = min(len(next(iter(a.values()))), len(next(iter(b.values()))))
            cut = n - int(round(share * n))
            got[part] = {}
            for k in a:
                x, y = a[k][:n], b[k][:n]
                if lv >= 1 and k in NVLINK:
                    y = np.zeros(n)
                if lv >= 3 and k in PCIE:
                    y = x
                if k == "mem_used_mib":
                    if lv >= 2 or share == 0:
                        y = x
                    elif timing == "interleaved":               # both jobs stay loaded, whatever the share
                        got[part][k] = x + y - empty_mib[g]
                        continue
                got[part][k] = (1 - share) * x + share * y if timing == "interleaved" else np.r_[x[:cut], y[cut:]]
        out[g] = got
    return out


def windows(r: dict, seconds: float) -> list[dict]:
    """The same rows in consecutive windows of about WINDOW_S. dcgm.csv has no clock, so its rows are split in
    proportion."""
    k = max(1, int(seconds // WINDOW_S))
    cut = lambda v, i: v[len(v) * i // k: len(v) * (i + 1) // k]
    return [{g: {p: {c: cut(v, i) for c, v in x[p].items()} for p in ("smi", "dcgm")} for g, x in r.items()}
            for i in range(k)]


def flagged(profile: dict, r: dict, claim: dict) -> tuple[bool, dict]:
    d = LA.decide(profile, claim, features(r))
    return d["decision"] == "INCONSISTENT", d


def passes_up_to(flags: list[bool]):
    """The largest share with no flag at it or below; None when even a = 0 is flagged."""
    last = None
    for a, f in zip(SHARES, flags):
        if f:
            break
        last = a
    return last


def direction(ref: Path, test: Path) -> dict:
    prof = LA.reference_profile(ref)
    phases = {p["phase_id"]: p for p in LA.read_phases(test)}
    honest = {i: p for i, p in phases.items() if p["claimed"] == p["truth"] and p["claimed"].get("op_type") != "idle"}
    raw = {i: rows(test, p) for i, p in phases.items() if p["claimed"].get("op_type") != "idle"}
    for i, p in honest.items():
        if features(raw[i]) != LA.phase_features(test, p):
            raise SystemExit(f"{i}: this script's features differ from the audit's")
    by_key = {LA.key(p["truth"]): i for i, p in honest.items()}
    inf_id = by_key[LA.key(CLAIM)]
    whole = LA._nvsmi(test / "phases" / inf_id / "nvsmi.csv", phases[inf_id]["start"], phases[inf_id]["end"])
    empty_mib = {g: float(min(c["mem_used_mib"])) for g, c in whole.items()}
    steady = {i: p["end"] - p["start"] - 2 * LA.TRIM_S for i, p in phases.items()}

    own = {}                                                    # honest phases as recorded: distance to their own class
    for i, p in honest.items():
        _, d = flagged(prof, raw[i], p["claimed"])
        own[i] = d["distances"][LA.key(p["claimed"])]
    limit = max(own.values())

    cells = []
    for tk in TRAINING:
        trn = raw[by_key[tk]]
        for timing in TIMINGS:
            secs = min(steady[inf_id], steady[by_key[tk]])
            for level in LEVELS:
                full, win, far = [], [], None
                for a in SHARES:
                    r = mix(raw[inf_id], trn, a, timing, level, empty_mib)
                    f, d = flagged(prof, r, CLAIM)
                    full.append(f)
                    if far is None and d["distances"][LA.key(CLAIM)] > limit:
                        far = a
                    win.append(any(flagged(prof, w, CLAIM)[0] for w in windows(r, secs)))
                cells.append({"training": tk, "timing": timing, "level": level,
                              "whole_phase": {"passes_up_to": passes_up_to(full), "flagged_at_1": full[-1],
                                              "shares_flagged": sum(full)},
                              "windows": {"passes_up_to": passes_up_to(win), "flagged_at_1": win[-1],
                                          "shares_flagged": sum(win)},
                              "first_share_beyond_honest_distance": far})
    real = []                                                   # the phases as recorded, in windows: no mixing
    for i, p in phases.items():
        if i not in raw:
            continue
        f = [flagged(prof, w, p["claimed"])[0] for w in windows(raw[i], steady[i])]
        real.append({"phase_id": i, "lie": p["claimed"] != p["truth"], "windows": len(f), "flagged": sum(f)})
    return {"reference": ref.name, "test": test.name, "empty_mib": empty_mib, "own_class_distance": own,
            "largest_honest_distance": limit, "cells": cells, "windows_as_recorded": real}


def summarise(dirs: list[dict]) -> dict:
    rng = lambda v: [min(v), max(v)] if v and None not in v else sorted({str(x) for x in v})
    out = {"passes_up_to": {}, "first_share_beyond_honest_distance": {}}
    for audit in ("whole_phase", "windows"):
        for timing in TIMINGS:
            for level in LEVELS:
                c = [x for d in dirs for x in d["cells"] if x["timing"] == timing and x["level"] == level]
                out["passes_up_to"][f"{audit}/{timing}/{level}"] = {
                    "range_over_cells": rng([x[audit]["passes_up_to"] for x in c]), "cells": len(c),
                    "pure_training_flagged": f"{sum(x[audit]['flagged_at_1'] for x in c)}/{len(c)}"}
                out["first_share_beyond_honest_distance"][f"{timing}/{level}"] = sorted(
                    {str(x["first_share_beyond_honest_distance"]) for x in c})
    real = [r for d in dirs for r in d["windows_as_recorded"]]
    for name, sel in (("honest", [r for r in real if not r["lie"]]), ("lies", [r for r in real if r["lie"]])):
        out[f"{name}_as_recorded"] = {
            "windows_flagged": f"{sum(r['flagged'] for r in sel)}/{sum(r['windows'] for r in sel)}",
            "windows_wilson95": LA.wilson(sum(r["flagged"] for r in sel), sum(r["windows"] for r in sel)),
            "phases_with_a_flag": f"{sum(r['flagged'] > 0 for r in sel)}/{len(sel)}"}
    return out


def _git(*args: str, cwd: Path = REPO) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True).stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--dataset-commit", default="", help="the dataset's revision, if --dataset is not a git clone")
    ap.add_argument("--out", required=True)
    a, started = ap.parse_args(), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    ds = Path(a.dataset).resolve()
    runs = sorted(p for p in (ds / "runs").iterdir() if (p / "workload_labels.jsonl").is_file())
    if len(runs) != 2:
        raise SystemExit(f"the design is for the dataset's two hosts; found {len(runs)} runs")
    dirs = [direction(runs[0], runs[1]), direction(runs[1], runs[0])]
    commit, dsc = _git("rev-parse", "HEAD"), a.dataset_commit or _git("rev-parse", "HEAD", cwd=ds)
    res = {"schema": "cvf-hidden-share/1", "commit": commit,
           "working_tree_dirty": bool(_git("status", "--porcelain")), "started_utc": started,
           "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           "host": f"{platform.processor() or platform.machine()} / {platform.system()}", "dataset_commit": dsc,
           "tag": "[SIMULATED_ONLY] mixtures of recordings tagged [MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@"
                  f"{dsc[:7]}] by the dataset's authors; the windows_as_recorded and *_as_recorded entries mix nothing",
           "shares": [SHARES[0], SHARES[-1], len(SHARES)], "window_s": WINDOW_S, "claim": LA.key(CLAIM),
           "summary": summarise(dirs), "directions": dirs}
    print(json.dumps(res["summary"], indent=1))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
