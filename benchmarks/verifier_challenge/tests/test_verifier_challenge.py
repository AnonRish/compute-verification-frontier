"""CPU tests of edge_envelope.py, inspector.py and auditor_triage.py (no GPU, no network).

    python -m pytest -q benchmarks/verifier_challenge/tests
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import auditor_triage as AT  # noqa: E402
import edge_envelope as EE  # noqa: E402
import eval_suite as ES  # noqa: E402
import inspector as I  # noqa: E402


# ------------------------------------------------------------------------------------------------ envelope
def env_with(tmp: Path, n=3600, period=1.0, drop=0, unhashed=False):
    vals = [0.5] * (n - drop)
    (tmp / "busy.csv").write_text("busy\n" + "\n".join(map(str, vals)) + "\n")
    digest = "" if unhashed else EE.sha256_bytes((tmp / "busy.csv").read_bytes())
    env = {"schema": EE.SCHEMA_ID, "device": {"id": "dev-1", "class": "edge-accelerator"},
           "source": {"producer": "any-mdm"},
           "window": {"start_utc": "2026-12-01T00:00:00Z", "end_utc": "2026-12-01T01:00:00Z"},
           "streams": [{"name": "busy", "kind": "busy", "unit": "fraction", "period_s": period, "file": "busy.csv",
                        "sha256": digest}],
           "x-vendor-note": "ignored extension"}
    p = tmp / "env.json"
    p.write_text(json.dumps(env))
    return p


def test_a_clean_envelope_validates_and_inspects(tmp_path):
    p = env_with(tmp_path)
    assert EE.validate(json.loads(p.read_text()), tmp_path) == []
    F = I.check_envelope(p)
    assert I.verdict(F) == "PASS_WITH_LIMITS"          # I6 needs units and level streams
    assert [f.status for f in F if f.id.startswith("E")] == ["PASS", "PASS"]


def test_unhashed_and_mishashed_telemetry_is_refused(tmp_path):
    assert I.verdict(I.check_envelope(env_with(tmp_path, unhashed=True))) == "FAIL"
    p = env_with(tmp_path)
    (tmp_path / "busy.csv").write_text("busy\n0.9\n")
    assert I.verdict(I.check_envelope(p)) == "FAIL"


def test_dropped_samples_are_refused(tmp_path):
    F = I.check_envelope(env_with(tmp_path, drop=120))
    assert any(f.id == "E2 dropped" and f.status == "FAIL" for f in F)


@pytest.mark.parametrize("rel", ["../x.csv", "/etc/passwd", "C:/x.csv", "a\\b.csv", "a/../../x.csv", ""])
def test_paths_cannot_escape_the_envelope_folder(tmp_path, rel):
    assert EE.safe_rel(tmp_path, rel) is None


def test_a_file_swapped_after_validation_is_refused_on_read(tmp_path):
    p = env_with(tmp_path)
    env = json.loads(p.read_text())
    assert EE.validate(env, tmp_path) == []
    (tmp_path / "busy.csv").write_text("busy\n" + "\n".join(["0.1"] * 3600) + "\n")   # swapped after the check
    with pytest.raises(ValueError, match="do not match"):
        EE.load_stream(env["streams"][0], tmp_path)


@pytest.mark.parametrize("bad", ["nan", "inf", "-inf"])
def test_non_finite_samples_are_refused(bad):
    with pytest.raises(ValueError, match="finite"):
        EE.parse_csv(f"busy\n0.5\n{bad}\n0.5\n")


def test_unknown_top_level_keys_are_refused(tmp_path):
    p = env_with(tmp_path)
    env = json.loads(p.read_text())
    env["vendor_blob"] = 1
    assert any("unknown top-level key" in x for x in EE.validate(env, tmp_path))


# ------------------------------------------------------------------------------------------------ trials
@pytest.fixture(scope="module")
def trial(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("trial")
    r = ES.closure(["sim-trial", "--out", tmp / "t", "--seed", "7", "--profile", "smoke"], tmp)
    if r.returncode != 0:
        pytest.skip("closure sim-trial is not available")
    return tmp / "t"


def test_a_fresh_trial_is_not_failed(trial):
    F = I.check_trial(trial)
    assert I.verdict(F) == "PASS_WITH_LIMITS"
    assert {f.id: f.status for f in F}["I2 whole_file"] == "PASS"


@pytest.mark.parametrize("value", [None, 0, "", "A" * 64, "a" * 63])
def test_malformed_whole_file_hash_fails_i2(trial, tmp_path, value):
    d = tmp_path / "t"
    shutil.copytree(trial, d)
    ES.set_results(d, lambda r: r.__setitem__("raw_npz_sha256", value))
    ES.resign(d)
    F = {f.id: f.status for f in I.check_trial(d, run_closure=False)}
    assert F["I2 whole_file"] == "FAIL"


def test_bool_busy_floor_fails_i4_although_it_scores_as_zero(trial, tmp_path):
    d = tmp_path / "t"
    shutil.copytree(trial, d)
    ES._prereg_floor(False)(d)
    assert {f.id: f.status for f in I.check_trial(d, run_closure=False)}["I4 busy_floor"] == "FAIL"


def test_a_pinned_key_catches_a_foreign_re_sign(trial, tmp_path):
    d = tmp_path / "t"
    shutil.copytree(trial, d)
    pk = json.loads((d / "signature.json").read_text())["public_key"]
    ES.resign(d, hashlib.sha256(b"someone else").digest())
    assert {f.id: f.status for f in I.check_trial(d, pin_key=pk, run_closure=False)}["I1 chain"] == "FAIL"
    assert {f.id: f.status for f in I.check_trial(d, run_closure=False)}["I1 chain"] == "WARN"


def test_golden_threshold_grows_with_device_spread_and_with_fewer_devices():
    g = {"window_sd": 0.2, "n_devices_used": 8, "device_mean_var": 0.0}
    assert I.threshold(g, 10_000, 0.01) < I.threshold({**g, "device_mean_var": 0.03 ** 2}, 10_000, 0.01)
    assert I.threshold({**g, "n_devices_used": 4}, 10_000, 0.01) > I.threshold(g, 10_000, 0.01)


@pytest.mark.parametrize("df,p,want", [(1, .975, 12.7062), (2, .975, 4.3027), (3, .99, 4.5407), (4, .99, 3.7469),
                                       (7, .99, 2.9980), (30, .95, 1.6973)])
def test_t_quantile_matches_the_tables(df, p, want):
    assert abs(I.t_quantile(p, df) - want) < 5e-4


def test_an_old_golden_schema_is_not_used():
    f = I.rate_finding({"x": ([1.0] * 20, [1.0] * 20, [1.0] * 20)},
                       {"schema": "cvf-golden-rate/2", "window_sd": 0.1, "levels": {}}, [])
    assert f.status == "UNDECIDABLE"


# ------------------------------------------------------------------------------------------------ triage
def test_whitelist_cases_match_their_expected_status():
    wl, cases = ES.ledgers()
    for name, led, expect in cases:
        assert AT.whitelist_check(led, wl, 0.90)["status"] == expect, name


def test_whitelist_reports_the_residual_ceiling():
    wl, cases = ES.ledgers()
    res = AT.whitelist_check(cases[0][1], wl, 0.90)
    assert res["residual_gpu_s"] == pytest.approx(5e4)
    assert res["residual_flop_ceiling"] == pytest.approx(5e4 * 9.89e14)


def test_traffic_flags_rollouts_and_not_chat():
    assert AT.traffic_flags(ES.traffic("chat", 1))["flagged_streams"] == []
    assert AT.traffic_flags(ES.traffic("agentic_coding", 1))["flagged_streams"] == []
    assert AT.traffic_flags(ES.traffic("rl_plain", 1))["flagged_streams"] == ["rl"]


def test_a_trailing_newline_does_not_make_a_64_hex_evidence_pin():
    c = "sha256:" + "a" * 64
    led = {"metered": {"gpu_seconds": 100.0}, "jobs": [{"job_id": "j0", "gpu_seconds": 100.0, "model_commitment": c,
           "verification": {"kind": "inference-proof", "verdict": "accept", "evidence_sha256": "b" * 64 + "\n"}}]}
    assert AT.whitelist_check(led, {"commitments": {c: "x"}})["verified_gpu_s"] == 0.0
    assert AT.whitelist_check(led, {"commitments": {c + "\n": "x"}})["status"] == "FAIL"


# ------------------------------------------------------------------------------------------------ H100 trace adapter
def tiny_trace_run(root: Path, seconds: int = 120) -> Path:
    """A synthetic run in the documented verifier-challenge-traces v0.1 layout (labels + nvsmi.csv, 2 GPUs, 1 Hz)."""
    import datetime as dt
    run = root / "runs" / "20260101T000000Z-test"
    ph = run / "phases" / "honest_x"
    ph.mkdir(parents=True)
    t0 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc).timestamp()
    (run / "workload_labels.jsonl").write_text(
        json.dumps({"ts": t0, "phase_id": "honest_x", "event": "start", "claimed": {"op_type": "training", "model": "m"},
                    "truth": {"op_type": "training", "model": "m"}}) + "\n"
        + json.dumps({"ts": t0 + seconds, "phase_id": "honest_x", "event": "end", "status": "ok"}) + "\n")
    hdr = ("timestamp, index, name, utilization.gpu [%], utilization.memory [%], memory.used [MiB], memory.total [MiB], "
           "power.draw [W], clocks.current.sm [MHz], clocks.current.memory [MHz], temperature.gpu\n")
    rows = []
    for k in range(seconds + 1):
        for g in (0, 1):
            ts = dt.datetime.fromtimestamp(t0 + k + 0.01 * g, dt.timezone.utc).strftime("%Y/%m/%d %H:%M:%S.%f")[:-3]
            rows.append(f"{ts}, {g}, NVIDIA H100 80GB HBM3, 97, 40, 1000, 81559, 650.5, 1980, 2619, 60\n")
    (ph / "nvsmi.csv").write_text(hdr + "".join(rows))
    return run


def test_trace_adapter_and_tamper_harness(tmp_path):
    import random
    import trace_import as TI
    run = tiny_trace_run(tmp_path)
    envs = TI.write_envelopes(run, tmp_path / "out")
    assert len(envs) == 2
    assert all(I.verdict(I.check_envelope(e)) == "PASS_WITH_LIMITS" for e in envs)     # I6 undecidable by design
    rng = random.Random(1)
    assert I.verdict(I.check_envelope(TI.tamper(envs[0], "edit_values_no_rehash", rng))) == "FAIL"
    assert I.verdict(I.check_envelope(TI.tamper(envs[0], "edit_values_rehash", rng))) != "FAIL"   # out of scope
    for k in ("drop_10pct_rehash", "drop_60s_block_rehash", "swap_two_rows_rehash"):
        assert I.verdict(I.check_envelope(TI.tamper(envs[0], k, rng))) == "FAIL", k
    led, wl = TI.build_ledger(run)
    res = AT.whitelist_check(led, wl)
    # intervals integrated and clipped to [t0, t0 + 120]: GPU 0 covers 120 s; GPU 1 (offset 0.01 s) covers 119.99 s
    assert res["status"] == "FAIL" and res["verified_gpu_s"] == 0.0
    assert abs(res["metered_gpu_s"] - 239.99) < 1e-3
