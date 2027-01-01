"""thermal_check.py on a made-up GPU whose temperature follows the script's own model, rounded to whole degrees like nvidia-smi's."""
from __future__ import annotations

import csv
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import thermal_check as T  # noqa: E402

START = dt.datetime(2026, 7, 1, tzinfo=dt.timezone.utc)


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    """One run with one GPU: seven phases of 15 minutes at different loads, a line every two seconds."""
    root, rng = tmp_path_factory.mktemp("traces"), np.random.default_rng(1)
    level = np.repeat([250, 600, 420, 300, 650, 500, 380], 450)
    p = np.where(rng.random(level.size) < 0.1, 100.0, level) + rng.normal(0, 8, level.size)
    t = np.arange(level.size) * 2.0
    temp = np.round(28 + 0.01 * p + 0.04 * T.smooth(t, p, 40.0, float(p.min())))
    for k in range(7):
        f = root / f"runs/run_20260701_host/phases/p{k}/nvsmi.csv"; f.parent.mkdir(parents=True)
        with f.open("w", newline="") as h:
            w = csv.writer(h); w.writerow(["timestamp"] + ["x"] * 10)
            for i in range(450 * k, 450 * (k + 1)):
                when = (START + dt.timedelta(seconds=t[i])).strftime("%Y/%m/%d %H:%M:%S.%f")
                w.writerow([when, 0, "", "", "", "", "", f"{p[i]:.2f}", "", "", int(temp[i])])
    return root


def test_the_fit_finds_the_network_and_only_a_forged_power_is_flagged(dataset, tmp_path):
    assert T.main(["--dataset", str(dataset), "--dataset-commit", "none", "--out", str(tmp_path / "r.json")]) == 0
    res = json.loads((tmp_path / "r.json").read_text())
    (gpu,) = res["gpus"].values()
    assert gpu["C_per_W"] == pytest.approx(0.05, abs=0.003) and gpu["T0_C"] == pytest.approx(28, abs=1)
    assert gpu["flagged"]["0.00"][0] == 0 < gpu["flagged"]["0.30"][0] and gpu["honest_error_C"]["largest"] < 0.5
    assert gpu["free_W"] == pytest.approx(gpu["limit_C"] / gpu["C_per_W"], rel=0.02)
    counts = [gpu["flagged"][f"{f:.2f}"][0] for f in T.SHARES]
    assert counts == sorted(counts)                         # a larger lie is never flagged less often


def test_a_lie_from_the_start_is_not_noticed():
    """The limit that the docstring names: the fit learns the smaller numbers."""
    rng = np.random.default_rng(2)
    phase = np.repeat(np.arange(7), 450)
    p = np.array([250, 600, 420, 300, 650, 500, 380])[phase] + rng.normal(0, 8, phase.size)
    t = np.arange(p.size) * 2.0
    temp = np.round(28 + 0.01 * p + 0.04 * T.smooth(t, p, 40.0, float(p.min())))
    told = p.min() + 0.7 * (p - p.min())
    assert T.one(t, told, temp, phase)["flagged"]["0.00"][0] == 0 < T.one(t, p, temp, phase)["flagged"]["0.30"][0]


def test_a_gap_cools_the_gpu_down():
    t, p = np.array([0.0, 2.0, 1000.0, 1002.0]), np.array([600.0, 600.0, 600.0, 600.0])
    y = T.smooth(t, p, 40.0, 100.0)
    assert y[1] == 600 and y[2] == pytest.approx(100, abs=1) and y[2] < y[3] < 600
