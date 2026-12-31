"""hidden_share.py on synthetic runs: the mixing itself, and that its two ends are the audit's own answers."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import hidden_share as H  # noqa: E402
import label_audit as LA  # noqa: E402
from test_verifier_challenge import synth_run  # noqa: E402


@pytest.fixture(scope="module")
def hosts(tmp_path_factory):
    d = tmp_path_factory.mktemp("hs")
    return synth_run(d, "hostA", 1.0, 1), synth_run(d, "hostB", 1.04, 2)


def _phase(run, name):
    return next(p for p in LA.read_phases(run) if p["phase_id"] == name)


def test_features_from_arrays_are_the_audits(hosts):
    for run in hosts:
        for name in ("honest_a", "honest_b", "honest_c", "honest_d", "adv_x"):
            p = _phase(run, name)
            assert H.features(H.rows(run, p)) == LA.phase_features(run, p)


@pytest.mark.parametrize("timing", H.TIMINGS)
@pytest.mark.parametrize("level", H.LEVELS)
def test_no_share_is_the_inference_phase_and_full_share_is_training(hosts, timing, level):
    inf, trn = (H.rows(hosts[1], _phase(hosts[1], n)) for n in ("honest_c", "honest_b"))
    empty = {g: 0.0 for g in inf}
    assert H.features(H.mix(inf, trn, 0.0, timing, level, empty)) == H.features(inf)
    full = H.features(H.mix(inf, trn, 1.0, timing, "L0", empty))
    for g, f in H.features(trn).items():
        for k in set(f) - {"mem_used_mib"}:
            assert full[g][k] == pytest.approx(f[k])


def test_each_level_hides_what_it_says(hosts):
    inf, trn = (H.rows(hosts[1], _phase(hosts[1], n)) for n in ("honest_c", "honest_b"))
    empty = {g: 0.0 for g in inf}
    f = {lv: H.features(H.mix(inf, trn, 0.4, "interleaved", lv, empty))[0] for lv in H.LEVELS}
    base = H.features(inf)[0]
    assert f["L0"]["nvlink_bytes"] > 0 and f["L0"]["nvlink_period_s"] > 0
    assert f["L1"]["nvlink_bytes"] == 0 and f["L1"]["nvlink_period_s"] == 0
    assert f["L1"]["mem_used_mib"] > base["mem_used_mib"] == f["L2"]["mem_used_mib"]
    assert f["L2"]["pcie_bytes"] != base["pcie_bytes"] == pytest.approx(f["L3"]["pcie_bytes"])
    for lv in H.LEVELS:                                         # the arithmetic itself is never hidden
        assert f[lv]["smact"] == pytest.approx(0.6 * base["smact"] + 0.4 * H.features(trn)[0]["smact"])


def test_a_block_is_contiguous_and_has_the_right_length(hosts):
    inf, trn = (H.rows(hosts[1], _phase(hosts[1], n)) for n in ("honest_c", "honest_b"))
    x = H.mix(inf, trn, 0.25, "block", "L0", {g: 0.0 for g in inf})[0]["dcgm"]["SMACT"]
    n = len(x)
    assert np.array_equal(x[: n - round(0.25 * n)], inf[0]["dcgm"]["SMACT"][: n - round(0.25 * n)])
    assert np.array_equal(x[n - round(0.25 * n):], trn[0]["dcgm"]["SMACT"][n - round(0.25 * n): n])


def test_windows_partition_the_rows(hosts):
    r = H.rows(hosts[0], _phase(hosts[0], "honest_a"))
    w = H.windows(r, 400.0)
    assert len(w) == 3
    assert np.array_equal(np.concatenate([x[0]["dcgm"]["SMACT"] for x in w]), r[0]["dcgm"]["SMACT"])


def test_passes_up_to_stops_at_the_first_flag():
    n = len(H.SHARES)
    assert H.passes_up_to([False] * n) == 1.0
    assert H.passes_up_to([True] + [False] * (n - 1)) is None
    assert H.passes_up_to([False] * 11 + [True] + [False] * (n - 12)) == 0.10


def test_a_direction_end_to_end(hosts, monkeypatch):
    monkeypatch.setattr(H, "SHARES", [0.0, 0.5, 1.0])
    d = H.direction(*hosts)
    assert len(d["cells"]) == len(H.TRAINING) * len(H.TIMINGS) * len(H.LEVELS)
    for c in d["cells"]:
        assert c["whole_phase"]["passes_up_to"] is not None     # a = 0 is the honest phase, which the audit accepts
    s = H.summarise([d])
    assert s["honest_as_recorded"]["phases_with_a_flag"] == "0/4"
