"""A finished trial is read only as the signed bundle it is (AUDIT_REPORT F76, and F70's R04 path).

The chain signs per-array digests of raw.npz (ref_digest, audit_digest) and, for trials since the F76 fix, the file's
SHA-256. Every command that re-reads a finished trial checks the folder against them first (cli._bundle): `verify`
reports raw_digest_ok and fails on it; `reanalyze`, `dcbus-analyze`, `criteria` and `drift` refuse (SystemExit);
`pool` refuses (exit 2) and binds any --results file other than the signed results.json by re-deriving it.
The six legacy T4 pre-registrations without busy_idle_floor are exempt only with their exact bundle
(cli.LEGACY_FITTED_FLOOR: prereg, raw.npz, results, key).
"""
import json
import shutil

import numpy as np
import pytest

from closure import cli, tier0
from closure.cli import main
from closure.evidence import Chain, Signer, canonical, sha256_hex

from test_runs_on_record import RECORD, RESULTS, SHA256

LEGACY = ("run3", "run8")                   # one of the earliest (sequential calibration) and the R04 vehicle


@pytest.fixture(scope="module")
def pristine(tmp_path_factory):
    out = {}
    for name in LEGACY:
        folder, trial, tgz, _ = RECORD[name]
        out[name] = tier0.unpack(RESULTS / folder / tgz, tmp_path_factory.mktemp(name), SHA256[name]) / trial
    fresh = tmp_path_factory.mktemp("fresh") / "t"
    assert main(["sim-trial", "--profile", "smoke", "--seed", "13", "--out", str(fresh)]) == 0
    out["fresh"] = fresh
    return out


def _copy(pristine, name, tmp_path):
    dst = tmp_path / name
    shutil.copytree(pristine[name], dst)
    return dst


def _poison(run, key="ref_B", delta=1.0):
    p = run / "raw.npz"
    z = dict(np.load(p, allow_pickle=False))
    z[key] = z[key] + delta
    np.savez(p, **z)


def _rewrite_npz(run, edit):
    p = run / "raw.npz"
    z = dict(np.load(p, allow_pickle=False))
    edit(z)
    np.savez(p, **z)


def _rechain(run, edit=lambda recs: None, signer=None):
    """Rebuild the chain after `edit` changes its records, and sign its head: with the trial's own key (a fresh
    sim-trial keeps signing_key.bin in its folder) or with `signer`, a foreign key."""
    recs = [json.loads(line)["record"] for line in open(run / "chain.jsonl", encoding="utf-8")]
    edit(recs)
    (run / "chain.jsonl").unlink()
    ch = Chain(run / "chain.jsonl")
    head = None
    for r in recs:
        head = ch.append(r)
    s = signer or Signer.load(run / "signing_key.bin")
    (run / "signature.json").write_text(json.dumps({"chain_head": head, "public_key": s.public_hex(),
                                                    "signature": s.sign_hex(head.encode())}))


def _rebind_raw(recs, run, add_file_hash=False):
    """Point every signed digest (and the signed file hash, where there is one) at raw.npz as it now is. add_file_hash
    also writes a signed file hash into a chain that has none (a legacy chain): the attacker then forges a complete,
    self-consistent bundle, so only the legacy exemption's pinned bundle can refuse it."""
    from closure.trial import _digest
    z = dict(np.load(run / "raw.npz", allow_pickle=False))
    for r in recs:
        for field, prefix in (("ref_digest", "ref_"), ("audit_digest", "aud_")):
            if field in r:
                keys = set(r[field])
                r[field] = {k: v for k, v in _digest({k[len(prefix):]: z[k] for k in z if k.startswith(prefix)},
                                                     "lev" in keys).items()}
        if r.get("phase") == "results" and ("raw_npz_sha256" in r or add_file_hash):
            r["raw_npz_sha256"] = sha256_hex((run / "raw.npz").read_bytes())


def _verify(run, capsys):
    capsys.readouterr()
    code = main(["verify", str(run)])
    return code, json.loads(capsys.readouterr().out.strip().splitlines()[-1])


# --- the four commands refuse a tampered raw.npz: legacy run 8, legacy run 3, and a fresh sim-trial --------------

@pytest.mark.parametrize("name", LEGACY + ("fresh",))
def test_verify_fails_a_tampered_raw_npz(pristine, name, tmp_path, capsys):
    run = _copy(pristine, name, tmp_path)
    _poison(run)
    code, checks = _verify(run, capsys)
    assert code == 1 and checks["raw_digest_ok"] is False and "ref_B does not match" in checks["raw_digest"]
    assert checks["signature_ok"] and checks["prereg_hash_ok"] and checks["results_hash_ok"]   # only the data moved
    if name in LEGACY:                      # and the legacy exemption no longer holds: the raw data are not run N's
        assert checks["busy_idle_floor_ok"] is False and "raw.npz" in checks["busy_idle_floor_basis"]


@pytest.mark.parametrize("name", LEGACY + ("fresh",))
def test_reanalyze_refuses_a_tampered_raw_npz(pristine, name, tmp_path):
    run = _copy(pristine, name, tmp_path)
    _poison(run)
    with pytest.raises(SystemExit, match=r"refusing: .* fails `closure verify` \(.*raw_digest_ok"):
        main(["reanalyze", "--run", str(run), "--analysis", "link", "--out", str(tmp_path / "re.json")])
    assert not (tmp_path / "re.json").exists()


@pytest.mark.parametrize("name", LEGACY + ("fresh",))
def test_dcbus_analyze_refuses_a_tampered_raw_npz(pristine, name, tmp_path):
    run = _copy(pristine, name, tmp_path)
    _poison(run, "aud_E", -5.0)
    with pytest.raises(SystemExit, match=r"fails `closure verify` \(.*raw_digest_ok"):
        main(["dcbus-analyze", "--run", str(run), "--csv", str(tmp_path / "never_read.csv")])
    assert not (run / "results_dcbus.json").exists()


@pytest.mark.parametrize("name", LEGACY + ("fresh",))
def test_pool_refuses_a_tampered_raw_npz(pristine, name, tmp_path, capsys):
    run = _copy(pristine, name, tmp_path)
    _poison(run, "aud_B", -0.5)
    capsys.readouterr()
    out = tmp_path / "pooled.json"
    assert main(["pool", "--runs", str(run), "--allow-partial", "--out", str(out)]) == 2
    text = capsys.readouterr().out
    assert "fails `closure verify`" in text and "raw_digest_ok" in text and not out.exists()


def test_criteria_and_drift_refuse_a_tampered_raw_npz_and_physics_warns(pristine, tmp_path, capsys):
    run = _copy(pristine, "fresh", tmp_path)
    _poison(run, "aud_B", -0.5)
    for cmd in (["criteria", "--run", str(run)], ["drift", "--run", str(run)]):
        with pytest.raises(SystemExit, match="raw_digest_ok"):
            main(cmd)
    capsys.readouterr()
    main(["physics", "--run", str(run)])                    # a diagnostic: read, with a warning
    assert "WARNING" in capsys.readouterr().err


# --- what else is refused ------------------------------------------------------------------------------------------

def test_a_missing_raw_npz_is_refused(pristine, tmp_path, capsys):
    run = _copy(pristine, "fresh", tmp_path)
    (run / "raw.npz").unlink()
    code, checks = _verify(run, capsys)
    assert code == 1 and not checks["raw_digest_ok"] and "missing" in checks["raw_digest"]
    with pytest.raises(SystemExit, match="raw_digest_ok"):
        main(["reanalyze", "--run", str(run), "--out", str(tmp_path / "re.json")])


@pytest.mark.parametrize("drop", ["B", "all"])
def test_a_missing_signed_digest_is_refused_even_when_the_chain_is_re_signed(pristine, drop, tmp_path, capsys):
    run = _copy(pristine, "fresh", tmp_path)

    def edit(recs):
        for r in recs:
            if "audit_digest" in r:
                if drop == "all":
                    del r["audit_digest"]
                else:
                    del r["audit_digest"][drop]
    _rechain(run, edit)                                     # a valid chain and signature, one digest short
    code, checks = _verify(run, capsys)
    assert checks["chain_ok"] and checks["signature_ok"] and checks["results_hash_ok"]
    assert code == 1 and not checks["raw_digest_ok"]
    assert ("no digest for aud_B" if drop == "B" else "no audit_digest") in checks["raw_digest"]
    with pytest.raises(SystemExit, match="raw_digest_ok"):
        main(["reanalyze", "--run", str(run), "--out", str(tmp_path / "re.json")])


def test_an_extra_array_is_refused_even_with_every_digest_rebound(pristine, tmp_path, capsys):
    run = _copy(pristine, "fresh", tmp_path)
    _rewrite_npz(run, lambda z: z.update(aud_shadow=np.zeros(3)))
    _rechain(run, lambda recs: _rebind_raw(recs, run))      # the signed file hash now matches the edited file
    code, checks = _verify(run, capsys)
    assert checks["signature_ok"] and code == 1 and "aud_shadow" in checks["raw_digest"]
    with pytest.raises(SystemExit, match="raw_digest_ok"):
        main(["dcbus-analyze", "--run", str(run), "--csv", str(tmp_path / "never_read.csv")])


def test_a_missing_signed_array_is_refused(pristine, tmp_path, capsys):
    run = _copy(pristine, "fresh", tmp_path)
    _rewrite_npz(run, lambda z: z.pop("aud_B"))
    code, checks = _verify(run, capsys)
    assert code == 1 and "has no aud_B" in checks["raw_digest"]


def test_unsigned_arrays_are_bound_by_the_signed_file_hash(pristine, tmp_path, capsys):
    """hs (the counted hidden seconds, ground truth for H1.4) is not in the per-array digests; a new trial's results
    record signs the file, so an edit to it is refused too."""
    run = _copy(pristine, "fresh", tmp_path)
    _rewrite_npz(run, lambda z: z.update(aud_hs=np.zeros_like(z["aud_hs"])))
    code, checks = _verify(run, capsys)
    assert code == 1 and "not the signed file" in checks["raw_digest"]


def test_a_legacy_pre_registration_on_foreign_raw_data_is_not_exempt(pristine, tmp_path, capsys):
    """Run 8's pre-registration with run 3's raw data, the chain rebuilt over them and signed by a new key: chain,
    signature, digests and hashes all hold, and the omitted floor is still refused, because the exemption is the
    exact legacy bundle."""
    run = _copy(pristine, "run8", tmp_path)
    shutil.copyfile(pristine["run3"] / "raw.npz", run / "raw.npz")
    _rechain(run, lambda recs: _rebind_raw(recs, run, add_file_hash=True), signer=Signer())
    code, checks = _verify(run, capsys)
    assert checks["chain_ok"] and checks["signature_ok"] and checks["raw_digest_ok"] and checks["prereg_hash_ok"]
    assert code == 1 and checks["busy_idle_floor_ok"] is False
    assert "legacy T4 run8" in checks["busy_idle_floor_basis"] and "raw.npz" in checks["busy_idle_floor_basis"]
    with pytest.raises(SystemExit, match="busy_idle_floor_ok"):
        main(["reanalyze", "--run", str(run), "--analysis", "link", "--out", str(tmp_path / "re.json")])
    pre = json.loads((run / "prereg.json").read_text())
    assert cli.busy_floor_problem(pre) is not None          # no bundle given: a legacy prereg alone is never exempt


def test_r04_re_signed_by_a_foreign_key_is_refused(pristine, tmp_path, capsys):
    """R04's poison (1 s on every reference busy reading of run 8), with every digest rebound and the chain re-signed
    by a new key. The legacy key and raw.npz hash are pinned, so the exemption fails and the trial is not scored."""
    run = _copy(pristine, "run8", tmp_path)
    _poison(run)
    _rechain(run, lambda recs: _rebind_raw(recs, run, add_file_hash=True), signer=Signer())
    code, checks = _verify(run, capsys)
    assert checks["signature_ok"] and checks["raw_digest_ok"] and code == 1 and not checks["busy_idle_floor_ok"]
    assert "signing key" in checks["busy_idle_floor_basis"]
    for cmd in (["reanalyze", "--run", str(run), "--analysis", "link", "--out", str(tmp_path / "re.json")],
                ["dcbus-analyze", "--run", str(run), "--csv", str(tmp_path / "x.csv")],
                ["criteria", "--run", str(run)]):
        with pytest.raises(SystemExit, match="busy_idle_floor_ok"):
            main(cmd)
    capsys.readouterr()
    assert main(["pool", "--runs", str(run), "--allow-partial", "--out", str(tmp_path / "p.json")]) == 2


def test_a_signature_that_does_not_verify_is_refused_and_an_absent_one_is_only_warned(pristine, tmp_path, capsys):
    run = _copy(pristine, "fresh", tmp_path)
    sig = json.loads((run / "signature.json").read_text())
    sig["signature"] = ("0" if sig["signature"][0] != "0" else "1") + sig["signature"][1:]
    (run / "signature.json").write_text(json.dumps(sig))
    with pytest.raises(SystemExit, match="signature_ok"):
        main(["reanalyze", "--run", str(run), "--out", str(tmp_path / "re.json")])
    (run / "signature.json").unlink()
    capsys.readouterr()
    assert main(["reanalyze", "--run", str(run), "--out", str(tmp_path / "re.json")]) == 0
    assert "UNSIGNED" in capsys.readouterr().err
    _poison(run)                                            # unsigned is no licence to edit the data
    with pytest.raises(SystemExit, match="raw_digest_ok"):
        main(["reanalyze", "--run", str(run), "--out", str(tmp_path / "re2.json")])
    out = tmp_path / "p.json"
    shutil.rmtree(run)
    run = _copy(pristine, "fresh", tmp_path)
    (run / "signature.json").unlink()
    assert main(["pool", "--runs", str(run), "--allow-partial", "--out", str(out)]) == 2    # pool needs a signature


def test_criteria_applies_the_busy_floor_gate_and_prints_the_value(pristine, tmp_path, capsys):
    run = _copy(pristine, "fresh", tmp_path)
    capsys.readouterr()
    assert main(["criteria", "--run", str(run)]) == 0
    assert "busy_idle_floor = 0.0 (the a-priori anchor" in capsys.readouterr().out
    assert main(["criteria", "--run", str(run), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["busy_idle_floor"] == 0.0
    pre = json.loads((run / "prereg.json").read_text())
    pre["cfg"]["busy_idle_floor"] = 0.2
    (run / "prereg.json").write_text(json.dumps(pre, indent=2, sort_keys=True))

    def edit(recs):
        for r in recs:
            if r.get("phase") == "prereg":
                r["prereg_sha256"] = sha256_hex(canonical(pre))
    _rechain(run, edit)                                     # re-signed with the trial's own key: only the floor is off
    code, checks = _verify(run, capsys)
    assert code == 1 and checks["prereg_hash_ok"] and checks["busy_idle_floor_ok"] is False
    assert checks["busy_idle_floor"] == 0.2
    with pytest.raises(SystemExit, match="busy_idle_floor_ok"):
        main(["criteria", "--run", str(run)])


def test_pool_binds_a_results_file_to_the_verified_trial(pristine, tmp_path, capsys):
    run = _copy(pristine, "fresh", tmp_path)
    assert main(["reanalyze", "--run", str(run), "--analysis", "link-full"]) == 0
    name = "results_comparison_link-full.json"             # smoke declares link-full as its comparison
    assert (run / name).exists()
    out = tmp_path / "p.json"
    assert main(["pool", "--runs", str(run), "--allow-partial", "--results", name, "--out", str(out)]) == 0
    res = json.loads((run / name).read_text())
    res["blocks"]["flag_combined"] = [False] * len(res["blocks"]["flag_combined"])    # edited afterwards
    (run / name).write_text(json.dumps(res, indent=2, sort_keys=True))
    capsys.readouterr()
    assert main(["pool", "--runs", str(run), "--allow-partial", "--results", name, "--out", str(tmp_path / "q.json")]) == 2
    assert "is not what `closure reanalyze --analysis link-full` gives" in capsys.readouterr().out
    hand = {k: v for k, v in res.items() if k != "reanalysis"}                       # no claim to be a reading
    (run / "mine.json").write_text(json.dumps(hand))
    assert main(["pool", "--runs", str(run), "--allow-partial", "--results", "mine.json", "--out", str(tmp_path / "r.json")]) == 2
    assert "nothing binds it" in capsys.readouterr().out


# --- honest bundles still pass ------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", LEGACY + ("fresh",))
def test_honest_bundles_pass_and_report_the_floor(pristine, name, tmp_path, capsys):
    run = _copy(pristine, name, tmp_path)
    code, checks = _verify(run, capsys)
    assert code == 0 and checks["raw_digest_ok"] and checks["busy_idle_floor_ok"]
    if name in LEGACY:
        assert checks["busy_idle_floor"] == "omitted" and f"legacy T4 {name}" in checks["busy_idle_floor_basis"]
    else:
        assert checks["busy_idle_floor"] == 0.0
    if name == "run3":                                      # calibrated first: the prereg names the calibration record
        assert checks["calibration_head_ok"]
    assert main(["reanalyze", "--run", str(run), "--out", str(tmp_path / "re.json")]) == 0
    assert main(["criteria", "--run", str(run)]) == 0
    if name == "fresh":
        assert main(["drift", "--run", str(run)]) == 0
        assert main(["pool", "--runs", str(run), "--allow-partial", "--out", str(tmp_path / "p.json")]) == 0


def test_the_legacy_table_is_the_committed_bundles():
    """Every row of LEGACY_FITTED_FLOOR, re-derived from the committed bundles (test_runs_on_record pins their
    SHA-256): canonical prereg and results hashes, raw.npz file hash, and the signing key."""
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        for name, row in cli.LEGACY_FITTED_FLOOR.items():
            folder, trial, tgz, _ = RECORD[name]
            t = tier0.unpack(RESULTS / folder / tgz, Path(d) / name, SHA256[name]) / trial
            pre = json.loads((t / "prereg.json").read_text())
            assert "busy_idle_floor" not in pre["cfg"]
            got = (sha256_hex(canonical(pre)), sha256_hex((t / "raw.npz").read_bytes()),
                   sha256_hex(canonical(json.loads((t / "results.json").read_text()))),
                   json.loads((t / "signature.json").read_text())["public_key"])
            assert got == row, name
    assert set(cli.LEGACY_FITTED_FLOOR) == {"run3", "run4", "run5", "run6", "run7", "run8"}


# --- red-team F76 check B1 (R05): the signed file hash is required, not optional ------------------------------------

@pytest.mark.parametrize("mutate", [False, True])
def test_a_chain_without_the_signed_file_hash_is_refused(pristine, mutate, tmp_path, capsys):
    """A new trial's results record must carry raw_npz_sha256: it alone binds hid, hs and warm_*. Dropping it and
    re-signing with the trial's own key (with or without then editing an unsigned array) is refused everywhere."""
    run = _copy(pristine, "fresh", tmp_path)

    def edit(recs):
        for r in recs:
            if r.get("phase") == "results":
                r.pop("raw_npz_sha256", None)
    if mutate:
        _rewrite_npz(run, lambda z: z.update(aud_hid=np.zeros_like(z["aud_hid"])))
    _rechain(run, edit)
    code, checks = _verify(run, capsys)
    assert checks["chain_ok"] and checks["signature_ok"] and checks["results_hash_ok"]
    assert code == 1 and not checks["raw_digest_ok"] and "no raw_npz_sha256" in checks["raw_digest"]
    with pytest.raises(SystemExit, match="raw_digest_ok"):
        main(["reanalyze", "--run", str(run), "--out", str(tmp_path / "re.json")])
    with pytest.raises(SystemExit, match="raw_digest_ok"):
        main(["dcbus-analyze", "--run", str(run), "--csv", str(tmp_path / "never_read.csv")])
    capsys.readouterr()
    assert main(["pool", "--runs", str(run), "--allow-partial", "--out", str(tmp_path / "p.json")]) == 2


@pytest.mark.parametrize("name", LEGACY)
def test_the_exact_legacy_bundles_need_no_signed_file_hash(pristine, name, tmp_path, capsys):
    """Runs 3-8 predate raw_npz_sha256; their exact file hash is pinned in LEGACY_FITTED_FLOOR instead."""
    run = _copy(pristine, name, tmp_path)
    code, checks = _verify(run, capsys)
    assert code == 0 and checks["raw_digest_ok"]

# --- AUDIT_REPORT F89 (R06): a signed file hash that is present must be a real SHA-256 equal to raw.npz's ----------

def _set_file_hash(value):
    def edit(recs):
        for r in recs:
            if r.get("phase") == "results":
                r["raw_npz_sha256"] = value
    return edit


@pytest.mark.parametrize("value", [None, 0, "", [], "UPPER", "short", "nonhex", "other-file"])
def test_a_malformed_signed_file_hash_is_refused(pristine, value, tmp_path, capsys):
    """null, a non-string, an empty or short string, upper case, non-hex characters, or a well-formed hash of another
    file: each, re-signed with the trial's own key, fails raw_digest_ok (the F89 bypass accepted null)."""
    run = _copy(pristine, "fresh", tmp_path)
    real = sha256_hex((run / "raw.npz").read_bytes())
    value = {"UPPER": real.upper(), "short": real[:63], "nonhex": "g" * 64,
             "other-file": sha256_hex(b"not raw.npz")}.get(value, value) if isinstance(value, str) else value
    _rechain(run, _set_file_hash(value))
    code, checks = _verify(run, capsys)
    assert checks["chain_ok"] and checks["signature_ok"] and checks["results_hash_ok"]
    assert code == 1 and not checks["raw_digest_ok"]


def test_a_null_signed_file_hash_is_refused_on_every_scoring_path(pristine, tmp_path, capsys):
    """The F89 attack: aud_hs (H1.4's ground truth, bound only by the file hash) edited, the hash set to null, the chain
    re-signed with the trial's own key. verify, reanalyze, dcbus-analyze, criteria and pool all refuse."""
    run = _copy(pristine, "fresh", tmp_path)
    _rewrite_npz(run, lambda z: z.update(aud_hs=z["aud_hs"] * 3.0))
    _rechain(run, _set_file_hash(None))
    code, checks = _verify(run, capsys)
    assert code == 1 and not checks["raw_digest_ok"] and "not a SHA-256" in checks["raw_digest"]
    for cmd in (["reanalyze", "--run", str(run), "--analysis", "link", "--out", str(tmp_path / "re.json")],
                ["dcbus-analyze", "--run", str(run), "--csv", str(tmp_path / "never_read.csv")],
                ["criteria", "--run", str(run)]):
        with pytest.raises(SystemExit, match="raw_digest_ok"):
            main(cmd)
    capsys.readouterr()
    assert main(["pool", "--runs", str(run), "--allow-partial", "--out", str(tmp_path / "p.json")]) == 2
    assert not (tmp_path / "re.json").exists()


def test_a_correct_re_signed_file_hash_still_verifies(pristine, tmp_path, capsys):
    """Control: re-chaining with the true file hash and re-signing with the trial's own key still passes."""
    run = _copy(pristine, "fresh", tmp_path)
    _rechain(run, _set_file_hash(sha256_hex((run / "raw.npz").read_bytes())))
    code, checks = _verify(run, capsys)
    assert code == 0 and checks["raw_digest_ok"]