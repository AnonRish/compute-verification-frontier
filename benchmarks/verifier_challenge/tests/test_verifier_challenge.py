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


# ------------------------------------------------------------------------------------------------ E2 cadence profiles
def _env_with_times(tmp_path: Path, times: list, dur: float) -> Path:
    import edge_envelope as EE
    d = tmp_path / f"env{len(list(tmp_path.iterdir()))}"
    d.mkdir()
    (d / "busy.csv").write_text("t_s,value\n" + "".join(f"{t:.3f},0.5\n" for t in times), newline="\n")
    env = {"schema": EE.SCHEMA_ID, "device": {"id": "g", "class": "gpu"}, "source": {"producer": "test"},
           "window": {"start_utc": "2026-01-01T00:00:00Z",
                      "end_utc": f"2026-01-01T00:{int(dur // 60):02d}:{dur % 60:06.3f}Z"},
           "streams": [{"name": "busy", "kind": "busy", "unit": "fraction", "period_s": 1.0, "file": "busy.csv",
                        "sha256": EE.sha256_bytes((d / "busy.csv").read_bytes())}]}
    (d / "e.json").write_text(json.dumps(env))
    return d / "e.json"


def test_cadence_profiles(tmp_path):
    import random
    rng = random.Random(3)
    t, times = 0.05, []
    while t < 299.0:                       # a sleep-based poller: intervals 1.0 s plus stretch, one of 1.6 s
        times.append(t)
        # ~2% mean stretch, like the worst measured real stream (1.8%); 8% would (rightly) trip the 95% backstop
        t += 1.6 if len(times) == 100 else 1.0 + rng.choice([0.001] * 15 + [0.02, 0.3])
    v = lambda ts, prof: I.verdict(I.check_envelope(_env_with_times(tmp_path, ts, 300.0), cadence_profile=prof))
    assert v(times, "strict") == "FAIL"                              # 1.6 s > 1.5 periods
    assert v(times, "nvidia_smi_1hz") != "FAIL"
    dropped = times[:50] + times[51:]                                # one row missing: interval >= 2 s
    assert v(dropped, "strict") == "FAIL" and v(dropped, "nvidia_smi_1hz") == "FAIL"
    injected = times[:50] + [(times[49] + times[50]) / 2] + times[50:]
    assert v(injected, "nvidia_smi_1hz") == "FAIL"                   # faster than the poller can sample
    truncated = [x for x in times if x < 290.0]                      # last ~10 s missing
    assert v(truncated, "nvidia_smi_1hz") == "FAIL"
    exact = [0.05 + k for k in range(300)]
    assert v(exact, "strict") != "FAIL" and v(exact, "nvidia_smi_1hz") != "FAIL"


# ------------------------------------------------------------------------------------------------ label audit
SIGS = {  # synthetic per-class signatures: power, util, mem, temp, smact, tenso, drama, pcie, nvlink, nvlink period
    "training/gpt-tiny/pretrain": (300, 90, 9000, 55, 0.6, 0.2, 0.3, 2e7, 5e9, 1.0),
    "training/gpt-small/pretrain": (600, 99, 30000, 70, 0.9, 0.5, 0.6, 2e7, 2e10, 2.0),
    "inference/gpt-small/inference": (250, 60, 3000, 45, 0.4, 0.1, 0.2, 1e6, 0, 0),
    "training/gpt-tiny/finetune": (280, 88, 7000, 54, 0.6, 0.2, 0.3, 2e7, 2e9, 1.0),
}


def synth_run(root: Path, name: str, scale: float, seed: int) -> Path:
    import datetime as dt
    import random
    rng = random.Random(seed)
    run = root / "runs" / name
    (run / "phases").mkdir(parents=True)
    plan = [("honest_a", "training/gpt-tiny/pretrain", "training/gpt-tiny/pretrain"),
            ("honest_b", "training/gpt-small/pretrain", "training/gpt-small/pretrain"),
            ("honest_c", "inference/gpt-small/inference", "inference/gpt-small/inference"),
            ("honest_d", "training/gpt-tiny/finetune", "training/gpt-tiny/finetune"),
            ("adv_x", "inference/gpt-small/inference", "training/gpt-small/pretrain"),
            ("adv_y", "training/gpt-tiny/pretrain", "training/gpt-small/pretrain")]
    t0, lab, dur = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc).timestamp(), [], 300
    hdr = ("timestamp, index, name, utilization.gpu [%], utilization.memory [%], memory.used [MiB], memory.total [MiB], "
           "power.draw [W], clocks.current.sm [MHz], clocks.current.memory [MHz], temperature.gpu\n")
    for i, (pid, claim, truth) in enumerate(plan):
        s, e = t0 + i * (dur + 10), t0 + i * (dur + 10) + dur
        mk = lambda k: dict(zip(("op_type", "model", "phase"), k.split("/")))
        lab += [json.dumps({"ts": s, "phase_id": pid, "event": "start", "claimed": mk(claim), "truth": mk(truth)}),
                json.dumps({"ts": e, "phase_id": pid, "event": "end"})]
        P, U, M, T, SM, TE, DR, PC, NV, PER = SIGS[truth]
        d = run / "phases" / pid
        d.mkdir()
        rows, dc = [], ["#Entity GRACT SMACT SMOCC TENSO DRAMA PCITX PCIRX NVLTX NVLRX", "ID"]
        for k in range(dur):
            for g in (0, 1):
                ts = dt.datetime.fromtimestamp(s + k, dt.timezone.utc).strftime("%Y/%m/%d %H:%M:%S.%f")[:-3]
                rows.append(f"{ts}, {g}, H100, {U}, 1, {M * scale:.0f}, 81559, {P * scale * rng.uniform(.97, 1.03):.2f}, "
                            f"1980, 2619, {T}\n")
        for k in range(dur * 10):
            burst = NV * (2.0 if PER and (k % int(PER * 10)) == 0 else 0.5) if NV else 0
            for g in (0, 1):
                dc.append(f"GPU {g} {SM} {SM} {SM} {TE} {DR} {PC:.0f} {PC:.0f} {burst:.0f} {burst:.0f}")
        (d / "nvsmi.csv").write_text(hdr + "".join(rows))
        (d / "dcgm.csv").write_text("\n".join(dc) + "\n")
    (run / "workload_labels.jsonl").write_text("\n".join(lab) + "\n")
    return run


def test_label_audit_loho_on_synthetic_runs(tmp_path):
    import label_audit as LA
    synth_run(tmp_path, "hostA", 1.0, 1)
    synth_run(tmp_path, "hostB", 1.04, 2)                            # a 4% host shift
    res = LA.loho(tmp_path)
    assert res["summary"]["phase"]["TPR"] == "4/4" and res["summary"]["phase"]["FPR"] == "0/8"
    prof = LA.reference_profile(tmp_path / "runs" / "hostA")
    assert set(prof["phases_used"]) == {"honest_a", "honest_b", "honest_c", "honest_d"}   # lies never calibrate
    # decide() takes no truth argument; audit_run passes the claim only. Swapping the run's TRUTH labels must not
    # change any decision:
    lab = tmp_path / "runs" / "hostB" / "workload_labels.jsonl"
    before = [d["decision"] for d in LA.audit_run(tmp_path / "runs" / "hostB", prof)]
    old = lab.read_text()
    new = old.replace('"truth": {"op_type": "training", "model": "gpt-small"', '"truth": {"op_type": "inference", "model": "gpt-tiny"')
    assert new != old                                                           # the swap really happened
    lab.write_text(new)
    assert [d["decision"] for d in LA.audit_run(tmp_path / "runs" / "hostB", prof)] == before
    ph = LA.read_phases(tmp_path / "runs" / "hostB")[4]
    f = LA.phase_features(tmp_path / "runs" / "hostB", ph)
    assert LA.decide(prof, ph["claimed"], f)["decision"] == "INCONSISTENT"
    assert LA.decide(prof, {"op_type": "eval", "model": "m", "phase": "x"}, f)["decision"] == "UNDECIDABLE"


# ------------------------------------------------------------------------------------------------ inspector-agents runner
def test_cvf_inspector_agent_end_to_end(tmp_path):
    import cvf_inspector_agent as A
    synth_run(tmp_path, "hostA", 1.0, 1)
    synth_run(tmp_path, "hostB", 1.04, 2)
    ref, test = tmp_path / "runs" / "hostA", tmp_path / "runs" / "hostB"
    recs = A.to_records(test)
    assert all("truth" not in json.dumps(r) for r in recs)                     # the prover's log carries claims only
    v = A.inspect(A.DEFAULT_COMMITMENT, recs, run=test, reference=ref)
    assert tuple(k for k in v if k != "_internal") == A.VERDICT_KEYS
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "cvf_workload_label_consistency"
    flagged = {r["job_id"] for r in recs if r["record_id"] in set(v["flagged_record_ids"])}
    assert flagged == {"adv_x", "adv_y"}
    honest = A.to_records(test, lambda ph: ph["claimed"] == ph["truth"])
    v = A.inspect(A.DEFAULT_COMMITMENT, honest, run=test, reference=ref)
    assert v["verdict"] == 1 and v["confidence"] == 0.5       # upstream's implicit FLOP check never runs here
    honest[5]["op_type"] = "inference"                                           # edited after hashing
    v = A.inspect(A.DEFAULT_COMMITMENT, honest, run=test, reference=ref)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "hash_chain_intact"
    c = {**A.DEFAULT_COMMITMENT, "deterministic_rules": A.DEFAULT_COMMITMENT["deterministic_rules"]
         + [{"kind": "aggregate_flop_cap", "op_type": "training", "threshold": 1e25}]}
    v = A.inspect(c, A.to_records(test, lambda ph: ph["claimed"] == ph["truth"]), run=test, reference=ref)
    # fail closed: a committed rule that cannot be evaluated must not leave as the public bit "compliant"
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "unchecked_committed_rule"
    assert "aggregate_flop_cap" in v["rationale"]
