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

# The verifier's test key: it signs every reference run these tests use (TA-REF, Phase 8).
def _test_key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(b"cvf test verifier key").digest())


def _sign_reference(run: Path) -> Path:
    import cvf_inspector_agent as A
    A.sign_run(run, _test_key(), "reference")
    return run


def _key_hex() -> str:
    import cvf_inspector_agent as A
    return A.public_key_hex(_test_key())


KEY_HEX = _key_hex()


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


def aged(ledger, wl, admitted):
    """The ledger with a metered period from 2027-04-01, and every commitment admitted by the time given."""
    led = {**ledger, "metered": {**ledger["metered"], "period_start": "2027-04-01T00:00:00Z"}}
    return led, {**wl, "commitments": {c: {"admitted_by": admitted, "admission_sha256": "c" * 64} for c in wl["commitments"]}}


@pytest.mark.parametrize("admitted,status,verified", [("2027-01-01T00:00:00Z", "PASS", 9.5e5),   # 90 days to the second
                                                      ("2027-01-01T00:00:01Z", "FAIL", 0.0),
                                                      ("2027-06-01T00:00:00Z", "FAIL", 0.0)])
def test_the_lag_runs_to_the_start_of_the_metered_period(admitted, status, verified):
    wl, cases = ES.ledgers()
    res = AT.whitelist_check(*aged(cases[0][1], wl, admitted), lag_days=90)
    assert (res["status"], res["verified_gpu_s"]) == (status, verified)


def test_only_the_young_model_loses_its_share():
    wl, cases = ES.ledgers()
    led, wl = aged(cases[0][1], wl, "2026-01-01T00:00:00Z")
    wl["commitments"][led["jobs"][1]["model_commitment"]]["admitted_by"] = "2027-03-31T00:00:00Z"
    res = AT.whitelist_check(led, wl, lag_days=90)
    assert res["verified_gpu_s"] == 6e5 and res["declared_unverified_whitelisted_gpu_s"] == 3.5e5
    assert res["unverified_by_reason"]["admitted less than 90 days before the metered period"] == 3.5e5


@pytest.mark.parametrize("entry", ["a plain name", {}, {"admitted_by": "2026-01-01T00:00:00Z"},
                                   {"admitted_by": "2026-01-01", "admission_sha256": "c" * 64},
                                   {"admitted_by": "2026-01-01T00:00:00Z", "admission_sha256": "C" * 64},
                                   {"admitted_by": "2026-01-01T00:00:00Z", "admission_sha256": "c" * 64 + "\n"}])
def test_the_lag_needs_a_time_and_a_pinned_record(entry):
    wl, cases = ES.ledgers()
    led, wl = aged(cases[0][1], wl, "2026-01-01T00:00:00Z")
    assert AT.whitelist_check(led, wl, lag_days=90)["status"] == "PASS"
    res = AT.whitelist_check(led, {"commitments": {c: entry for c in wl["commitments"]}}, lag_days=90)
    assert res["status"] == "FAIL" and res["verified_gpu_s"] == 0.0


def test_the_lag_needs_the_meters_own_start_and_not_a_jobs():
    wl, cases = ES.ledgers()
    led, wl = aged(cases[0][1], wl, "2026-01-01T00:00:00Z")
    led["metered"].pop("period_start")
    led["jobs"] = [{**j, "started_at": "2030-01-01T00:00:00Z"} for j in led["jobs"]]
    res = AT.whitelist_check(led, wl, lag_days=90)
    assert res["status"] == "UNDECIDABLE" and res["verified_gpu_s"] == 0.0
    for bad in (float("nan"), float("inf"), -1):                                    # NaN would compare as old enough
        with pytest.raises(ValueError):
            AT.whitelist_check(led, wl, lag_days=bad)


def test_the_lag_is_off_unless_asked_for(tmp_path):
    wl, cases = ES.ledgers()
    led, young = aged(cases[0][1], wl, "2027-03-31T00:00:00Z")
    assert AT.whitelist_check(led, young) == AT.whitelist_check(cases[0][1], wl)
    (tmp_path / "l.json").write_text(json.dumps(led)); (tmp_path / "w.json").write_text(json.dumps(young))
    cli = ["whitelist", "--ledger", str(tmp_path / "l.json"), "--whitelist", str(tmp_path / "w.json")]
    assert [AT.main(cli), AT.main([*cli, "--lag-days", "1"]), AT.main([*cli, "--lag-days", "2"])] == [0, 0, 1]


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


def synth_run(root: Path, name: str, scale: float, seed: int, disguise: dict | None = None) -> Path:
    """disguise: {phase_id: signature tuple} emitted in place of the truth's signature (a shaped workload)."""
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
        P, U, M, T, SM, TE, DR, PC, NV, PER = (disguise or {}).get(pid, SIGS[truth])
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


def test_label_audit_misses_training_shaped_as_inference_SIMULATED_ONLY(tmp_path):
    """[SIMULATED_ONLY] The failure mode that label_audit.py's docstring leaves untested: a prover that shapes its
    telemetry. Host B's adv_x truly trains gpt-small and claims inference. Fully shaped (power, utilisation, memory,
    activity and no DDP all-reduce over NVLink, as a throttled trainer without collectives would show), it is called
    CONSISTENT: the lie is missed (distance 0.08 to inference, 4.6 to the next class). Shaped everywhere but NVLink,
    it is still missed, narrowly (3.69 to inference, 3.77 to training/gpt-tiny/finetune): the two NVLink features of
    ten do not move the nearest centroid. Keeping PCIe traffic too, it is caught. Synthetic signatures; no GPU ran,
    and no real trace was shaped."""
    import label_audit as LA
    inf, train = SIGS["inference/gpt-small/inference"], SIGS["training/gpt-small/pretrain"]
    ref = synth_run(tmp_path / "plain", "hostA", 1.0, 1)
    plain = synth_run(tmp_path / "plain", "hostB", 1.04, 2)
    full = synth_run(tmp_path / "full", "hostB", 1.04, 2, disguise={"adv_x": inf})
    keep_nvlink = synth_run(tmp_path / "nvl", "hostB", 1.04, 2, disguise={"adv_x": inf[:8] + train[8:]})
    keep_links = synth_run(tmp_path / "nvp", "hostB", 1.04, 2, disguise={"adv_x": inf[:7] + train[7:]})
    prof = LA.reference_profile(ref)
    adv = lambda run: next(d for d in LA.audit_run(run, prof) if d["phase_id"] == "adv_x")
    truth = {p["phase_id"]: p for p in LA.read_phases(full)}["adv_x"]
    assert truth["truth"]["op_type"] == "training" and truth["claimed"]["op_type"] == "inference"   # it is a lie
    assert adv(plain)["decision"] == "INCONSISTENT"                    # unshaped: caught (as on the real traces)
    assert adv(full)["decision"] == "CONSISTENT"                       # fully shaped: missed
    assert adv(full)["nearest"] == "inference/gpt-small/inference"
    assert adv(keep_nvlink)["decision"] == "CONSISTENT"                # NVLink alone does not save it: missed
    assert adv(keep_links)["decision"] == "INCONSISTENT"               # NVLink and PCIe together: caught
    others = lambda run: [d["decision"] for d in LA.audit_run(run, prof) if d["phase_id"] != "adv_x"]
    assert others(full) == others(plain)                               # nothing else moved


def test_a_reference_with_no_honest_phase_profiles_without_warnings(tmp_path):
    """A reference whose label log is empty has no honest phase. Its profile has no class, so every decision is
    UNDECIDABLE; building it must not take a NumPy mean of nothing (a RuntimeWarning before the fix)."""
    import warnings
    import label_audit as LA
    ref, test = synth_run(tmp_path, "hostA", 1.0, 1), synth_run(tmp_path, "hostB", 1.04, 2)
    (ref / "workload_labels.jsonl").write_text("")
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        prof = LA.reference_profile(ref)
        decisions = LA.audit_run(test, prof)
    assert prof["centroids"] == {} and prof["n_samples"] == {} and prof["phases_used"] == []
    assert prof["features"] == list(LA.FEATURES)               # unchanged: no sample rules a feature out
    assert decisions and {d["decision"] for d in decisions} == {"UNDECIDABLE"}


# ------------------------------------------------------------------------------------------------ inspector-agents runner
def test_cvf_inspector_agent_end_to_end(tmp_path):
    import cvf_inspector_agent as A
    synth_run(tmp_path, "hostA", 1.0, 1)
    synth_run(tmp_path, "hostB", 1.04, 2)
    ref, test = _sign_reference(tmp_path / "runs" / "hostA"), tmp_path / "runs" / "hostB"
    recs = A.to_records(test)
    assert all("truth" not in json.dumps(r) for r in recs)                     # the prover's log carries claims only
    v = A.inspect(A.DEFAULT_COMMITMENT, recs, run=test, reference=ref, reference_key=KEY_HEX)
    assert tuple(k for k in v if k != "_internal") == A.VERDICT_KEYS
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "cvf_workload_label_consistency"
    assert v["confidence"] == 1.0                              # an observed violation (audit F124)
    flagged = {r["job_id"] for r in recs if r["record_id"] in set(v["flagged_record_ids"])}
    assert flagged == {"adv_x", "adv_y"}
    honest = A.to_records(test, label=lambda ph: ph["truth"])                   # the truthful prover
    v = A.inspect(A.DEFAULT_COMMITMENT, honest, run=test, reference=ref, reference_key=KEY_HEX)
    assert v["verdict"] == 1 and v["confidence"] == 0.5       # upstream's implicit FLOP check never runs here
    omitting = A.to_records(test, lambda ph: ph["claimed"] == ph["truth"])     # the lies left out (A27): caught
    v = A.inspect(A.DEFAULT_COMMITMENT, omitting, run=test, reference=ref, reference_key=KEY_HEX)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "capture_time_coverage"
    honest[5]["op_type"] = "inference"                                           # edited after hashing
    v = A.inspect(A.DEFAULT_COMMITMENT, honest, run=test, reference=ref, reference_key=KEY_HEX)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "hash_chain_intact"
    c = {**A.DEFAULT_COMMITMENT, "deterministic_rules": A.DEFAULT_COMMITMENT["deterministic_rules"]
         + [{"kind": "aggregate_flop_cap", "op_type": "training", "threshold": 1e25}]}
    v = A.inspect(c, A.to_records(test, label=lambda ph: ph["truth"]), run=test, reference=ref,
                  reference_key=KEY_HEX)
    # fail closed: a committed rule that cannot be evaluated must not leave as the public bit "compliant"
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "unchecked_committed_rule"
    assert "aggregate_flop_cap" in v["rationale"]
    assert v["confidence"] == 0.5                              # a refusal, not an observed violation (audit F124)


# ------------------------------------------------------------------------------------------------ agent fail-closed (F123)
@pytest.fixture(scope="module")
def agent_runs(tmp_path_factory):
    root = tmp_path_factory.mktemp("agent")
    synth_run(root, "hostA", 1.0, 1)
    synth_run(root, "hostB", 1.04, 2)
    return _sign_reference(root / "runs" / "hostA"), root / "runs" / "hostB"


def _fresh_test_run(agent_runs, tmp_path) -> Path:
    dst = tmp_path / "runs" / "hostB"
    shutil.copytree(agent_runs[1], dst)
    return dst


def _rechain(recs: list) -> list:
    import cvf_inspector_agent as A
    prev = "0" * 64
    for r in recs:
        r["prev_record_hash"] = prev
        prev = hashlib.sha256(A.canonical(r).encode()).hexdigest()
    return recs


def _honest(run: Path) -> list:
    import cvf_inspector_agent as A
    return A.to_records(run, label=lambda ph: ph["truth"])   # the truthful prover: every job, as run


EMPTY = {"id": "c", "deterministic_rules": [], "semantic_rules": []}


def test_agent_baseline_empty_commitment_passes(agent_runs):
    import cvf_inspector_agent as A
    v = A.inspect(EMPTY, _honest(agent_runs[1]), run=agent_runs[1], reference=agent_runs[0], reference_key=KEY_HEX)
    assert v["verdict"] == 1 and v["confidence"] == 0.5        # the non-vacuity base for the refusals below


def test_agent_evaluates_every_rule_of_a_repeated_kind(agent_runs, tmp_path):
    import cvf_inspector_agent as A
    run = agent_runs[1]
    share = [{"kind": "cvf_verified_share", "min_share": 0.5}, {"kind": "cvf_verified_share", "min_share": 0.0}]
    assert A.inspect({**EMPTY, "deterministic_rules": share[1:]}, _honest(run), run=run)["verdict"] == 1
    v = A.inspect({**EMPTY, "deterministic_rules": share}, _honest(run), run=run)   # last-wins would pass
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "cvf_verified_share" and v["confidence"] == 1.0
    # telemetry that only the strict profile refuses: every sample from second 100 of honest_a 0.6 s late
    import datetime as dt
    run = _fresh_test_run(agent_runs, tmp_path)
    f = run / "phases" / "honest_a" / "nvsmi.csv"
    lines = f.read_text().splitlines(keepends=True)
    t0 = dt.datetime.strptime(lines[1].split(",")[0], "%Y/%m/%d %H:%M:%S.%f")
    out = [lines[0]]
    for ln in lines[1:]:
        ts, rest = ln.split(",", 1)
        t = dt.datetime.strptime(ts, "%Y/%m/%d %H:%M:%S.%f")
        if (t - t0).total_seconds() >= 100:
            t += dt.timedelta(seconds=0.6)
        out.append(t.strftime("%Y/%m/%d %H:%M:%S.%f")[:-3] + "," + rest)
    f.write_text("".join(out))
    env = lambda p: {"kind": "cvf_envelope_integrity", "cadence_profile": p}
    assert A.inspect({**EMPTY, "deterministic_rules": [env("nvidia_smi_1hz")]}, _honest(run), run=run)["verdict"] == 1
    v = A.inspect({**EMPTY, "deterministic_rules": [env("strict"), env("nvidia_smi_1hz")]}, _honest(run), run=run)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "cvf_envelope_integrity" and "[strict]" in v["rationale"]
    assert [e["cadence_profile"] for e in v["_internal"]["envelopes"]] == ["nvidia_smi_1hz", "strict"]


def test_agent_refuses_a_declared_job_without_telemetry(agent_runs, tmp_path):
    import cvf_inspector_agent as A
    run = _fresh_test_run(agent_runs, tmp_path)
    c = {**EMPTY, "deterministic_rules": [{"kind": "cvf_envelope_integrity", "cadence_profile": "nvidia_smi_1hz"}]}
    recs = _honest(run)
    (run / "phases" / "honest_a" / "nvsmi.csv").unlink()           # was: no envelope, so no verdict, so verdict 1
    v = A.inspect(c, recs, run=run)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "declared_telemetry_present" and v["confidence"] == 0.5
    assert {r["job_id"] for r in recs if r["record_id"] in v["flagged_record_ids"]} == {"honest_a"}


def test_agent_refuses_a_declared_chip_without_rows(agent_runs):
    import cvf_inspector_agent as A
    run = agent_runs[1]
    c = {**EMPTY, "deterministic_rules": [{"kind": "cvf_envelope_integrity", "cadence_profile": "nvidia_smi_1hz"}]}
    recs = _honest(run)
    for r in recs:
        if r["job_id"] == "honest_b" and r["chip_id"].endswith("/gpu1"):
            r["chip_id"] = f"{run.name}/gpu7"
    v = A.inspect(c, _rechain(recs), run=run)
    # Since Phase 8 the real gpu1, busy and now undeclared, is an observed violation (A27), listed before the refusal
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "capture_time_coverage" and "gpu1" in v["rationale"]
    refused = [x for x in v["_internal"]["violations"] if x["rule_id"] == "declared_telemetry_present"]
    assert len(refused) == 1 and "gpu7" in refused[0]["message"]


@pytest.mark.parametrize("change", [
    {"deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 0.0, "scope": "global"}]},
    {"deterministic_rules": [{"kind": "cvf_verified_share", "min_share": float("nan")}]},
    {"deterministic_rules": [{"kind": "cvf_verified_share", "min_share": True}]},
    {"deterministic_rules": [{"kind": "cvf_verified_share", "min_share": -0.1}]},
    {"deterministic_rules": [{"kind": "cvf_envelope_integrity", "cadence_profile": "nvidia_smi_1hz\n"}]},
    {"deterministic_rules": [{"kind": "cvf_envelope_integrity", "description": "prose is not evaluated"}]},
    {"deterministic_rules": [{"kind": "cvf_envelope_integrity\n"}]},
    {"deterministic_rules": [["cvf_envelope_integrity"]]},
    {"deterministic_rules": {"kind": "cvf_envelope_integrity"}},
    {"semantic_rules": [{"id": "op-type-honesty", "description": "upstream text is not evaluated"}]},
    {"semantic_rules": [{"id": "no-splitting"}]},
    {"deterministic_rule": [{"kind": "aggregate_flop_cap"}]},                   # misspelt key: was ignored
])
def test_agent_refuses_rule_content_it_does_not_evaluate(agent_runs, change):
    import cvf_inspector_agent as A
    v = A.inspect({**EMPTY, **change}, _honest(agent_runs[1]), run=agent_runs[1], reference=agent_runs[0], reference_key=KEY_HEX)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "unchecked_committed_rule" and v["confidence"] == 0.5


def test_agent_refuses_a_label_rule_it_cannot_decide(agent_runs):
    import cvf_inspector_agent as A
    run, ref = agent_runs[1], agent_runs[0]
    c = {**EMPTY, "deterministic_rules": [{"kind": "cvf_workload_label_consistency"}]}
    v = A.inspect(c, _honest(run), run=run, reference=None)                   # no reference run
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "unchecked_committed_rule" and "no reference" in v["rationale"]
    recs = _honest(run)
    claim = {"op_type": "eval", "model": "m", "phase": "x"}                    # no reference class: UNDECIDABLE
    for r in recs:
        if r["job_id"] == "honest_a":
            r.update(op_type="eval", x_cvf_claim=claim,
                     model_hash_prefix="sha256:" + hashlib.sha256(b"m").hexdigest()[:16])
    v = A.inspect(c, _rechain(recs), run=run, reference=ref, reference_key=KEY_HEX)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "unchecked_committed_rule" and "honest_a" in v["rationale"]


def test_agent_refuses_an_envelope_check_that_did_not_run(agent_runs, monkeypatch):
    import cvf_inspector_agent as A
    c = {**EMPTY, "deterministic_rules": [{"kind": "cvf_envelope_integrity", "cadence_profile": "nvidia_smi_1hz"}]}
    monkeypatch.setattr(A.I, "check_envelope", lambda *a, **k: [I.Finding("E1 schema", I.PASS, ""),
                                                                 I.Finding("E2 dropped", I.WARN, "counts unchecked")])
    v = A.inspect(c, _honest(agent_runs[1]), run=agent_runs[1])                # PASS_WITH_LIMITS used to pass
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "unchecked_committed_rule" and "E2 dropped" in v["rationale"]


@pytest.mark.parametrize("field,value", [
    ("job_id", "../hostA/phases/honest_a"), ("job_id", ".."), ("job_id", "a/b"), ("job_id", "a\\b"), ("job_id", ""),
    ("job_id", "honest_a\n"), ("job_id", "honest_a\x00"), ("job_id", "/etc"), ("job_id", "C:x"),
    ("job_id", "honest_a."), ("job_id", ".hidden"), ("job_id", 7), ("job_id", None),
    ("window_start", "2026-01-01T00:00:00"), ("window_end", "2026-01-01T00:05:00Z\n"), ("window_end", "1999-01-01T00:00:00Z"),
    ("record_id", "rec 1"), ("op_type", None), ("x_cvf_claim", "training"),
])
def test_agent_refuses_malformed_records_before_opening_any_file(agent_runs, monkeypatch, field, value):
    import cvf_inspector_agent as A

    def boom(*a, **k):
        raise AssertionError("a file was opened for a malformed record")
    recs = _honest(agent_runs[1])                       # the prover side reads telemetry; build its log first
    for r in recs:
        if r["job_id"] == "honest_a":
            r[field] = value
    for mod, name in ((A.TI, "read_nvsmi"), (A.TI, "write_envelopes"), (A.TI, "build_ledger"), (A.LA, "phase_features"),
                      (A.LA, "reference_profile")):
        monkeypatch.setattr(mod, name, boom)
    v = A.inspect(A.DEFAULT_COMMITMENT, _rechain(recs), run=agent_runs[1], reference=agent_runs[0], reference_key=KEY_HEX)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "record_format" and v["confidence"] == 1.0


def test_agent_job_id_must_name_a_phase_folder_exactly(agent_runs):
    import cvf_inspector_agent as A
    recs = _honest(agent_runs[1])
    for r in recs:
        if r["job_id"] == "honest_a":
            r["job_id"] = "HONEST_A"                    # the same folder on a case-insensitive file system
    v = A.inspect(A.DEFAULT_COMMITMENT, _rechain(recs), run=agent_runs[1], reference=agent_runs[0], reference_key=KEY_HEX)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "declared_telemetry_present"


def test_agent_refuses_an_empty_log_and_disagreeing_claim_fields(agent_runs):
    import cvf_inspector_agent as A
    run, ref = agent_runs[1], agent_runs[0]
    v = A.inspect(A.DEFAULT_COMMITMENT, [], run=run, reference=ref, reference_key=KEY_HEX)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "records_present" and v["confidence"] == 0.5
    recs = _honest(run)
    recs[3]["op_type"] = "inference" if recs[3]["op_type"] != "inference" else "training"   # public field only
    v = A.inspect(EMPTY, _rechain(recs), run=run, reference=ref, reference_key=KEY_HEX)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "claim_fields_consistent" and v["confidence"] == 1.0


# ------------------------------------------------------------------------------------------------ red team A27 (RA01-RA11)
def _job_window(recs, job, start=None, end=None):
    import cvf_inspector_agent as A
    for r in recs:
        if r["job_id"] == job:
            if start is not None:
                r["window_start"] = A._iso(start)
            if end is not None:
                r["window_end"] = A._iso(end)
    return recs


def test_agent_refuses_a_window_that_does_not_cover_its_phase(agent_runs):
    import cvf_inspector_agent as A
    import label_audit as LA
    run, ref = agent_runs[1], agent_runs[0]
    ph = next(p for p in LA.read_phases(run) if p["phase_id"] == "honest_a")
    for start, end in ((ph["start"] + 100, ph["start"] + 221), (ph["start"] - 60, ph["end"] - 60),   # RA01, RA02
                       (ph["start"] + 2, ph["end"]), (ph["start"], ph["end"] - 3)):
        recs = [r for r in _honest(run) if r["job_id"] == "honest_a"]
        for i, r in enumerate(recs):                    # one record per GPU over the declared window
            r["window_start"], r["window_end"] = A._iso(start), A._iso(end)
        recs = [r for r in recs if r["window_start"] == A._iso(start)]
        recs = _rechain([dict(r) for r in {r["chip_id"]: r for r in recs}.values()])
        v = A.inspect(A.DEFAULT_COMMITMENT, recs, run=run, reference=ref, reference_key=KEY_HEX)
        assert v["verdict"] == 0 and v["triggered_rule_id"] == "declared_window_matches_telemetry", (start, end)


def test_agent_refuses_prose_and_odd_numbers_in_a_commitment(agent_runs):
    import cvf_inspector_agent as A
    run = agent_runs[1]
    for c in ({**EMPTY, "title": "No training jobs on these GPUs"}, {**EMPTY, "rationale": "any training is a violation"},
              {**EMPTY, "deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 10 ** 400}]},     # RA07
              {**EMPTY, "deterministic_rules": [{"kind": "cvf_verified_share", "min_share": -10 ** 400}]}):
        v = A.inspect(c, _honest(run), run=run)
        assert v["verdict"] == 0 and v["triggered_rule_id"] == "unchecked_committed_rule", c
    v = A.inspect({**EMPTY, "id": float("nan")}, _honest(run), run=run)
    assert v["commitment_id"] == "unknown"                                       # NaN would make verdict.json invalid


def test_agent_cli_commitment_file_is_read_exactly_as_written(tmp_path):
    import cvf_inspector_agent as A
    f = tmp_path / "c.json"
    for text in ('{"id": "c", "deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 0.9}], '
                 '"deterministic_rules": []}', '{"id": "c", "deterministic_rules": [{"kind": "cvf_verified_share", '
                 '"min_share": 0.9, "min_share": 0}]}', '{"id": "c", "deterministic_rules": [', '{"id": NaN}'):
        f.write_text(text, encoding="utf-8")
        assert isinstance(A.load_commitment(f), str), text                    # refused: inspect gives verdict 0
    f.write_bytes(b"\xef\xbb\xbf" + json.dumps(EMPTY).encode())               # a UTF-8 BOM is not content
    assert A.load_commitment(f) == EMPTY


def test_agent_refuses_aliases_flops_odd_windows_and_nested_claims(agent_runs):
    import cvf_inspector_agent as A
    run, ref = agent_runs[1], agent_runs[0]
    recs = _honest(run)
    for r in recs:
        if r["chip_id"].endswith("/gpu0") and r["job_id"] == "honest_a":
            r["chip_id"] = r["chip_id"][:-1] + "00"                              # RA06: gpu00 is not gpu0
    v = A.inspect(EMPTY, _rechain(recs), run=run)
    # Since Phase 8 the real gpu0, busy and now undeclared, is an observed violation (A27), listed before the refusal
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "capture_time_coverage" and "gpu0" in v["rationale"]
    refused = [x for x in v["_internal"]["violations"] if x["rule_id"] == "declared_telemetry_present"]
    assert len(refused) == 1 and "gpu00" in refused[0]["message"]
    recs = _honest(run)
    recs[0]["flops"] = 1e30                                                       # RA04
    v = A.inspect(EMPTY, _rechain(recs), run=run)
    assert v["verdict"] == 0 and "flop_physically_possible" in v["rationale"]
    for field, value in (("window_start", "1900-01-01T00:00:00Z"), ("window_end", "9999-12-31T00:00:00Z")):   # RA08
        recs = _honest(run)
        recs[0][field] = value
        v = A.inspect(A.DEFAULT_COMMITMENT, _rechain(recs), run=run, reference=ref, reference_key=KEY_HEX)
        assert v["verdict"] == 0 and v["triggered_rule_id"] == "record_format"
    recs = _honest(run)
    deep = "m"
    for _ in range(1500):
        deep = {"m": deep}
    for r in recs:
        if r["job_id"] == "honest_a":
            r["x_cvf_claim"] = {**r["x_cvf_claim"], "model": deep}               # RA11
    v = A.inspect(A.DEFAULT_COMMITMENT, recs, run=run, reference=ref, reference_key=KEY_HEX)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "record_format"


@pytest.mark.parametrize("content", [b"", b"timestamp, index\n\xff\xfe\n"])
def test_agent_refuses_unreadable_verifier_telemetry_without_raising(agent_runs, tmp_path, content):
    import cvf_inspector_agent as A
    run = _fresh_test_run(agent_runs, tmp_path)
    recs = _honest(run)
    (run / "phases" / "honest_a" / "nvsmi.csv").write_bytes(content)              # RA10
    v = A.inspect(A.DEFAULT_COMMITMENT, recs, run=run, reference=agent_runs[0], reference_key=KEY_HEX)
    assert v["verdict"] == 0


@pytest.mark.parametrize("where", ["stream", "artifact"])
def test_the_exported_envelope_schema_refuses_a_64_hex_with_a_trailing_newline(where):
    """Audit gap A18 (AUDIT_REPORT F101 note N1): a third party validating with a Python JSON-Schema library, whose
    `pattern` search lets `$` match before a final newline, must still refuse `<64 hex>\\n`."""
    jsonschema = pytest.importorskip("jsonschema")
    good = {"schema": EE.SCHEMA_ID, "device": {"id": "d0", "class": "gpu"}, "source": {"producer": "test"},
            "window": {"start_utc": "2026-01-01T00:00:00Z", "end_utc": "2026-01-01T00:00:10Z"},
            "streams": [{"name": "busy", "kind": "busy", "unit": "s", "period_s": 1.0, "values": [0.5],
                         "sha256": "a" * 64}],
            "artifacts": [{"name": "log", "path": "log.txt", "sha256": "b" * 64}]}
    jsonschema.Draft202012Validator.check_schema(EE.JSON_SCHEMA)
    jsonschema.validate(good, EE.JSON_SCHEMA)
    assert EE.HEX64.search("a" * 64 + "\n"), "the pattern alone accepts a trailing newline: the length bound is needed"
    bad = json.loads(json.dumps(good))
    (bad["streams"] if where == "stream" else bad["artifacts"])[0]["sha256"] += "\n"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, EE.JSON_SCHEMA)


@pytest.mark.parametrize("claimed,status", [(1000.0, "PASS"), (1020.0, "PASS"), (1021.0, "FAIL")])
def test_no_more_counts_as_verified_than_the_meter_saw(claimed, status):    # RB01 of phase18_isolated
    wl, cases = ES.ledgers()
    led = {"metered": {"gpu_seconds": 1000.0}, "peak_flops_per_gpu_s": 1e15,
           "jobs": [{**cases[0][1]["jobs"][0], "gpu_seconds": claimed}]}
    res = AT.whitelist_check(led, wl)
    assert (res["status"], res["verified_share"], res["residual_gpu_s"], res["residual_flop_ceiling"]) == (status, 1, 0, 0)
    assert ("more than the meter saw" in res["statement"]) == (claimed > 1000)


def test_a_job_listed_twice_counts_once(tmp_path):                                                        # RB09 of phase20_isolated
    wl, cases = ES.ledgers()
    job = {**cases[0][1]["jobs"][0], "gpu_seconds": 100.0}
    other = {**job, "job_id": "another", "gpu_seconds": 50.0}                                              # the same evidence again
    res = AT.whitelist_check({"metered": {"gpu_seconds": 1000.0}, "jobs": [job] * 9 + [other]}, wl)
    assert res["status"] == "FAIL" and res["verified_share"] == 0.1 and len(res["problems"]) == 2


def test_a_ledger_that_gives_the_meter_twice_is_refused(tmp_path):                                        # RB09 of phase20_isolated
    wl, cases = ES.ledgers()
    jobs = json.dumps([{**cases[0][1]["jobs"][0], "gpu_seconds": 100.0}])
    (tmp_path / "wl.json").write_text(json.dumps(wl))
    for more, code in (("", 0), (', "metered": {"gpu_seconds": 100}', None)):
        (tmp_path / "led.json").write_text('{"metered": {"gpu_seconds": %d}, "jobs": %s%s}' % (1000 if more else 100, jobs, more))
        args = ["whitelist", "--ledger", str(tmp_path / "led.json"), "--whitelist", str(tmp_path / "wl.json")]
        if code == 0:
            assert AT.main(args) == 0                                                                      # non-vacuity
        else:
            with pytest.raises(ValueError, match="metered"):
                AT.main(args)
