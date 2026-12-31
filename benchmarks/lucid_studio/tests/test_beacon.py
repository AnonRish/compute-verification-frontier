"""The beacon check (INTEGRATION.md 5.4 step 2) and the RFC 6962 tree, both against published known answers.

The three quicknet rounds of the epoch below are real: 1000 starts it, 1021 is its challenge round, and 980 seeds the
memory. The epoch itself is synthetic ([SIMULATED_ONLY]).
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(HERE / "tests")]
import beacon as B  # noqa: E402
import joint_profile as J  # noqa: E402
from test_lucid_studio import _key, _prof, _pub  # noqa: E402

KA = B.known_answers()
ROUND = {r["round"]: r for r in KA["rounds"]}
CHAIN = {"quicknet": B.QUICKNET, **KA["chains"]}
UPSTREAM = REPO / "data_cache" / "upstream" / "autoresearch-challenge-tpow"


# ------------------------------------------------------------------------------------------------ RFC 6962
RFC = json.loads((HERE / "vectors" / "rfc6962.json").read_text(encoding="utf-8"))
raw = bytes.fromhex


def test_rfc6962_roots_match_the_published_ones():
    hs = [J.rfc6962_leaf(raw(x)) for x in RFC["leaves"]]
    assert [J.mth(hs[:n]).hex() for n in range(9)] == RFC["roots"]


def test_rfc6962_inclusion_agrees_with_every_published_case():
    assert len(RFC["inclusion"]) == 98 and sum(c["refuse"] for c in RFC["inclusion"]) == 92
    for c in RFC["inclusion"]:
        got = J.rfc6962_verify(c["leaf_index"], c["tree_size"], raw(c["leaf_hash"] or ""), [raw(p) for p in c["proof"]],
                               raw(c["root"] or ""))
        assert got is not c["refuse"], c["file"]


def test_rfc6962_refuses_a_hash_of_another_length():
    """The case the published files found: an empty leaf hash equalled an empty root in a tree of one leaf."""
    leaf = J.rfc6962_leaf(b"x")
    assert J.rfc6962_verify(0, 1, leaf, [], leaf)
    assert not J.rfc6962_verify(0, 1, b"", [], b"")
    assert not J.rfc6962_verify(0, 1, leaf[:31], [], leaf[:31])


# ------------------------------------------------------------------------------------------------ the beacon
def test_the_chain_is_the_one_upstream_pins():
    assert B.chain_hash(B.QUICKNET) == B.QUICKNET["hash"]
    assert B.QUICKNET["hash"] == "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
    script = UPSTREAM / "benchmark.sh"
    if script.exists():
        assert re.search(r'DRAND_CHAIN="([0-9a-f]{64})"', script.read_text(encoding="utf-8"))[1] == B.QUICKNET["hash"]


def test_a_change_to_any_field_of_the_chain_changes_its_hash():
    for k, v in (("period", 30), ("genesis_time", 1692803368), ("name", "default"), ("genesis_seed", "00" * 32),
                 ("public_key", KA["chains"]["walkthrough"]["public_key"])):
        with pytest.raises(B.BeaconError):
            B.check_chain({**B.QUICKNET, k: v})
    with pytest.raises(B.BeaconError):
        B.check_chain({**B.QUICKNET, "scheme": "bls-unchained-on-g1"})     # the older scheme, with the wrong DST


def test_round_times():
    assert B.round_time(B.QUICKNET, 1) == 1692803367
    assert B.round_time(B.QUICKNET, 1021) - B.round_time(B.QUICKNET, 1000) == 63


@pytest.fixture(scope="session")
def curve():
    return pytest.importorskip("py_ecc", reason="the signature check needs py_ecc")


@pytest.mark.parametrize("r", KA["rounds"], ids=lambda r: f"{r['chain']}-{r['round']}")
def test_published_rounds_verify(curve, r):
    out = B.verify_round(CHAIN[r["chain"]], r["round"], r["signature"], r.get("randomness"))
    assert r.get("randomness") in (None, out.hex())


def test_a_signature_counts_for_its_own_round_and_chain_only(curve):
    sig = ROUND[1000]["signature"]
    for chain, n, s in ((B.QUICKNET, 1001, sig), (B.QUICKNET, 1000, ROUND[1021]["signature"]),
                        (CHAIN["walkthrough"], 1000, sig)):
        with pytest.raises(B.BeaconError, match="not this chain's"):
            B.verify_round(chain, n, s)


def test_randomness_that_is_not_the_signatures_hash_is_refused(curve):
    with pytest.raises(B.BeaconError, match="randomness"):
        B.verify_round(B.QUICKNET, 1000, ROUND[1000]["signature"], "11" * 32)


def _point_outside_the_group():
    """An x whose point is on the curve but not in the group that signatures live in."""
    from py_ecc import optimized_bls12_381 as E
    from py_ecc.bls import point_compression as pc
    x = 1
    while True:
        try:
            p = pc.decompress_G1((1 << 383) | x)
        except ValueError:
            x += 1
            continue
        if not E.is_inf(E.multiply(p, E.curve_order)):
            return f"{(1 << 383) | x:096x}"
        x += 1


P_BLS = 0x1a0111ea397fe69a4b1ba7b6434bacd764774b84f38512bf6730d2a0f6b0f6241eabfffeb153ffffb9feffffffffaaab
GOOD = ROUND[1000]["signature"]


@pytest.mark.parametrize("sig, why", [
    ("c0" + "00" * 47, "nonzero point"),                                  # the point at infinity
    (f"{(1 << 383) | 1:096x}", "not on G1"),                              # no point has x = 1
    (f"{(1 << 383) | P_BLS:096x}", "less than field modulus"),            # x = p, another name for x = 0
    (f"{int(GOOD, 16) ^ (1 << 383):096x}", "c_flag"),                     # not marked as compressed
    (f"{int(GOOD, 16) ^ (1 << 381):096x}", "not this chain's"),           # the same x, the other y
    (GOOD[2:], "48 bytes"), (GOOD.upper(), "lowercase"), ("zz" + GOOD[2:], "not hex"), (None, "48 bytes")])
def test_signatures_that_are_no_valid_point_are_refused(curve, sig, why):
    with pytest.raises(B.BeaconError, match=why):
        B.verify_round(B.QUICKNET, 1000, sig)


def test_a_point_outside_the_signature_group_is_refused(curve):
    with pytest.raises(B.BeaconError, match="right group"):
        B.verify_round(B.QUICKNET, 1000, _point_outside_the_group())


@pytest.mark.parametrize("rnd", [0, -1, 1 << 64, True, "1000", 1000.0, None])
def test_rounds_that_are_no_round_are_refused(curve, rnd):
    with pytest.raises(B.BeaconError):
        B.verify_round(B.QUICKNET, rnd, ROUND[1000]["signature"])


def test_a_saved_check_says_what_ran_and_when(curve, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["beacon.py", "check", "--out", str(tmp_path / "b.json")])
    assert B.main() == 0
    d = json.loads((tmp_path / "b.json").read_text(encoding="utf-8"))
    assert d["ok"] and "commit" in d and re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ", d["started_utc"])
    assert d["script_sha256"] == hashlib.sha256((HERE / "beacon.py").read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------------------ in the joint epoch
@pytest.fixture(scope="module")
def epoch():
    pytest.importorskip("py_ecc", reason="the signature check needs py_ecc")
    prof, rand = _prof(), {n: raw(ROUND[n]["randomness"]) for n in (980, 1000, 1021)}
    P = J.Prover(prof, _key())
    s = P.run_epoch(rand[1000], 1000, 40, rand[980], 980, 4)
    return prof, s, P.open(s, rand[1021]), {"r_e": ROUND[1000], "r_m": ROUND[980], "r_c": ROUND[1021]}, P


def test_the_challenge_round_follows_the_profile():
    assert J.challenge_round(_prof(), 1000) == 1021                       # E = 60 s, delta = 3 s: 20 + 1 rounds


def test_an_epoch_on_real_rounds_is_credited(epoch):
    prof, s, op, rounds, _ = epoch
    v = J.verify_rounds(prof, s, rounds, op, 60.0, pinned_public=_pub(_key()))
    assert v["accept"], v["problems"]


def test_a_prover_that_writes_its_own_randomness_is_refused(epoch):
    """What the check is for. The prover picks the challenge "randomness" and answers it; verify() alone, given that
    value, accepts. The signature does not follow."""
    prof, s, _, rounds, P = epoch
    mine = b"\x07" * 32
    op = P.open(s, mine)
    assert J.verify(prof, s, raw(ROUND[1000]["randomness"]), raw(ROUND[980]["randomness"]), mine, op, 60.0)["accept"]
    forged = {**rounds, "r_c": {**rounds["r_c"], "randomness": mine.hex()}}
    v = J.verify_rounds(prof, s, forged, op, 60.0)
    assert not v["accept"] and v["rho_compute"] == 0 and v["rho_memory"] == 0


@pytest.mark.parametrize("swap", [{"r_c": 1000}, {"r_c": 12040883}, {"r_e": 1021}, {"r_m": 1000}])
def test_a_genuine_round_in_the_wrong_place_is_refused(epoch, swap):
    prof, s, op, rounds, _ = epoch
    v = J.verify_rounds(prof, s, {**rounds, **{k: ROUND[n] for k, n in swap.items()}}, op, 60.0)
    assert not v["accept"] and "is round" in v["problems"][0]


@pytest.mark.parametrize("bad", [{}, None, {"r_e": None}, {"r_e": {"round": 1000}}])
def test_unreadable_rounds_are_refused_not_raised(epoch, bad):
    prof, s, op, _, _ = epoch
    v = J.verify_rounds(prof, s, bad, op, 60.0)
    assert not v["accept"] and v["rho_compute"] == 0


def test_a_claim_edited_after_signing_is_still_refused(epoch):
    prof, s, op, rounds, _ = epoch
    s2 = copy.deepcopy(s); s2["claim"]["n"] = 41
    assert not J.verify_rounds(prof, s2, rounds, op, 60.0)["accept"]
