"""Lucid studio: TPoW-v1 against the upstream vectors, the joint profile's checks, the attestation map's coverage.

Synthetic epochs throughout ([SIMULATED_ONLY]); the vectors are Lucid Computing's own known answers.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import joint_profile as J  # noqa: E402
import tpow_v1 as T  # noqa: E402

UPSTREAM = REPO / "data_cache" / "upstream" / "autoresearch-challenge-tpow"


def test_vendored_vectors_are_the_pinned_upstream_files():
    pins = T.vector_pins()
    assert pins["commit"] == "7a440d132bea5e488c805c4e508d90baf5c7266e"
    for name, rec in pins["files"].items():
        assert hashlib.sha256((HERE / "vectors" / name).read_bytes()).hexdigest() == rec["sha256"]
        if UPSTREAM.exists():
            assert (UPSTREAM / rec["upstream_path"]).read_bytes() == (HERE / "vectors" / name).read_bytes()


@pytest.mark.parametrize("name", ["tpow-tiny.json", "tpow-v1.json"])
def test_tpow_is_bit_exact_against_the_upstream_vectors(name):
    r = T.check_vector(T.load_vector(name))
    assert r["digest_count"] == 8
    assert all(v for k, v in r.items() if k != "digest_count"), r


def test_requantisation_spot_values_of_the_spec():
    import numpy as np
    z = np.zeros(1, dtype=np.uint32)
    assert int(T.q(np.array([0]), z)[0]) == 0
    assert int(T.q(np.array([1]), z)[0]) == -98 and int(T.q(np.array([0]), np.array([1], np.uint32))[0]) == -98
    assert int(T.q(np.array([-1]), z)[0]) == 97


def test_units_at_or_above_u_max_are_refused():
    M = T.Model(T.TPOW_TINY, bytes(range(32)))
    with pytest.raises(ValueError):
        M.digest(T.TPOW_TINY.u_max)
    with pytest.raises(ValueError):
        M.digests([0, T.TPOW_TINY.u_max])
    assert T.TPOW_V1.u_max == 1 << 59


def test_new_tags_are_disjoint_from_tpow_tags():
    ours = {J.TAG_MEM, J.TAG_MEM_CHAL}
    theirs = {T.TAG_PRG, T.TAG_DIGEST, b"tpow/v1S", J.TAG_EPOCH, J.TAG_CHAL}
    assert not any(a.startswith(b) or b.startswith(a) for a in ours for b in theirs)


@pytest.mark.parametrize("n", list(range(1, 20)) + [31, 32, 33, 100])
def test_rfc6962_paths_verify_and_reject_tampering(n):
    hs = [J.rfc6962_leaf(i.to_bytes(4, "little")) for i in range(n)]
    root = J.mth(hs)
    for m in range(n):
        p = J.rfc6962_path(m, hs)
        assert J.rfc6962_verify(m, n, hs[m], p, root)
        assert not J.rfc6962_verify(m, n, J.rfc6962_leaf(b"other"), p, root)
        assert not J.rfc6962_verify(m + n, n, hs[m], p, root)               # an index outside the tree
        if p:
            bad = list(p); bad[0] = bytes(32)
            assert not J.rfc6962_verify(m, n, hs[m], bad, root)


def test_rfc6962_small_trees_by_the_definition():
    a, b, c = (J.rfc6962_leaf(x) for x in (b"a", b"b", b"c"))
    assert J.mth([]) == hashlib.sha256(b"").digest()
    assert J.mth([a]) == a
    assert J.mth([a, b, c]) == J.rfc6962_node(J.rfc6962_node(a, b), c)      # the split is at 2 for n = 3


# ------------------------------------------------------------------------------------------------ joint epochs
B_E, B_M, B_C = b"\x11" * 32, b"\x22" * 32, b"\x33" * 32


def _key(tag=b"cvf lucid test key"):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(tag).digest())


def _prof(**kw):
    base = dict(params=T.TPOW_TINY, k_open=16, k_mem_open=16, r_max=1000.0, mem_k_log2=8, hbm_bytes=10 ** 6)
    return J.Profile(**{**base, **kw})


def _epoch(prover=None, n=40, instances=4):
    prof = _prof()
    P = prover or J.Prover(prof, _key())
    s = P.run_epoch(B_E, 100, n, B_M, 90, instances)
    return prof, P, s, P.open(s, B_C)


def _pub(k):
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    return k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def test_an_honest_epoch_is_credited():
    prof, P, s, op = _epoch()
    v = J.verify(prof, s, B_E, B_M, B_C, op, 60.0, pinned_public=_pub(_key()))
    assert v["accept"], v["problems"]
    assert v["rho_compute"] == pytest.approx(40 / (1000.0 * 60.0))
    assert v["attested_bytes"] == 4 * 256 * 32                      # labels only, since Phase 16 (trees: 511 more each)


def test_the_seed_is_bound_to_the_beacon_and_the_chip():
    g = J.gpu_id(b"\x01" * 32)
    assert J.epoch_seed(B_E, 1, g) != J.epoch_seed(B_E, 2, g) != J.epoch_seed(B_M, 1, g)
    assert J.epoch_seed(B_E, 1, g) != J.epoch_seed(B_E, 1, J.gpu_id(b"\x02" * 32))


def test_a_claim_signed_by_another_key_is_refused_when_the_key_is_pinned():
    prof = _prof()
    P = J.Prover(prof, _key(b"someone else"))
    s = P.run_epoch(B_E, 100, 20, B_M, 90, 2)
    v = J.verify(prof, s, B_E, B_M, B_C, P.open(s, B_C), 60.0, pinned_public=_pub(_key()))
    assert not v["accept"] and v["rho_compute"] == 0 and v["rho_memory"] == 0


def test_an_edited_claim_is_refused():
    prof, P, s, op = _epoch()
    s2 = copy.deepcopy(s); s2["claim"]["n"] = 41
    v = J.verify(prof, s2, B_E, B_M, B_C, op, 60.0)
    assert not v["accept"] and any("signature" in p for p in v["problems"])


def test_faked_units_are_caught_when_opened():
    prof = _prof()
    fakes = set(range(0, 40, 2))                                    # half the units, 16 openings: escape 2^-16
    P = J.Prover(prof, _key(), fake_units=fakes)
    s = P.run_epoch(B_E, 100, 40, B_M, 90, 2)
    v = J.verify(prof, s, B_E, B_M, B_C, P.open(s, B_C), 60.0)
    hit = set(J.tpow_indices(B_C, bytes.fromhex(s["claim"]["root"]), 40, prof.k_open)) & fakes
    assert hit and not v["accept"]
    assert any("does not recompute" in p for p in v["problems"])


def test_a_dropped_memory_instance_is_caught_when_opened():
    prof = _prof()
    P = J.Prover(prof, _key(), drop_instances={0, 1, 2, 3})
    s = P.run_epoch(B_E, 100, 20, B_M, 90, 4)
    v = J.verify(prof, s, B_E, B_M, B_C, P.open(s, B_C), 60.0)
    assert not v["accept"] and v["rho_memory"] == 0


@pytest.mark.parametrize("edit", ["label", "parent", "path", "instance_root", "node"])
def test_any_edited_memory_opening_is_refused(edit):
    prof, P, s, op = _epoch()
    op = copy.deepcopy(op); o = op["mem"][0]
    if edit == "label":
        o["label"] = "00" * 32
    elif edit == "parent":
        o["parents"][0]["label"] = "00" * 32
    elif edit == "path":
        o["path"][0] = "00" * 32
    elif edit == "instance_root":
        o["instance_root"] = "00" * 32
    else:
        o["node"] = (o["node"] + 1) % 256
    assert not J.verify(prof, s, B_E, B_M, B_C, op, 60.0)["accept"]


def test_memory_from_another_memory_epoch_does_not_check():
    prof, P, s, op = _epoch()
    v = J.verify(prof, s, B_E, b"\x44" * 32, B_C, op, 60.0)       # the verifier's beacon for r_m differs
    assert not v["accept"] and any("label does not recompute" in p for p in v["problems"])


def test_rfc6962_paths_do_not_bind_the_tree_size():
    """An inclusion path does not authenticate n (here, leaf 0 of 10 also checks as leaf 0 of 11 against the same
    root), so n must come from the signed claim: test_an_edited_claim_is_refused covers that."""
    hs = [J.rfc6962_leaf(bytes([i])) for i in range(10)]
    assert J.rfc6962_verify(0, 11, hs[0], J.rfc6962_path(0, hs), J.mth(hs))


@pytest.mark.parametrize("bad", [{"tpow": [{"u": 10 ** 6, "digest": "00" * 16, "path": []}], "mem": []},
                                 {"tpow": [{"digest": "00"}], "mem": []}, {"mem": []}, {}])
def test_malformed_openings_are_refused_not_raised(bad):
    prof, P, s, op = _epoch()
    v = J.verify(prof, s, B_E, B_M, B_C, bad, 60.0)
    assert not v["accept"] and v["rho_compute"] == 0 and v["rho_memory"] == 0


def test_openings_for_other_indices_are_refused():
    prof, P, s, op = _epoch()
    other = P.open(s, b"\x55" * 32)
    assert not J.verify(prof, s, B_E, B_M, B_C, other, 60.0)["accept"]


def test_escape_probability_matches_integration_md_table():
    assert J.escape_probability(0.01, 32) == pytest.approx(0.72, abs=0.005)
    assert J.escape_probability(0.01, 1024) == pytest.approx(3.4e-5, rel=0.02)
    assert J.escape_probability(0.001, 32, 60) == pytest.approx(0.15, abs=0.005)


def test_fill_plan_leaves_the_reserve_out():
    prof = J.Profile(hbm_bytes=80 * 10 ** 9, mem_k_log2=24)
    plan = J.fill_for(prof, reserve_bytes=100 * 2 ** 20)
    assert plan["attested_bytes"] <= 80 * 10 ** 9 - 100 * 2 ** 20
    assert plan["left_over_bytes"] < plan["bytes_per_instance"]


# ------------------------------------------------------------------------------------------------ attestation map
def test_attestation_map_covers_every_rcp1_field_and_annex_a_claim():
    m = json.loads((HERE / "attestation_map.json").read_text(encoding="utf-8"))
    layout = json.loads((REPO / "packages/contracts/schemas/vcad_hw_telemetry/rcp1_layout.json").read_text("utf-8"))
    env = json.loads((REPO / "packages/contracts/schemas/vcad_hw_telemetry/rcp1_receipt.schema.json").read_text("utf-8"))
    assert set(m["rcp1_fields"]) == {f["name"] for f in layout["message"]["fields"]}
    assert set(m["rcp1_envelope"]) == set(env["properties"]) - {"schema", "message"}
    annex_a = {"eat_profile", "ueid", "bootseed", "platform_quote", "ephemeral_pub_key", "location_receipts",
               "location_claim", "policy_ids", "iss", "iat", "exp"}
    assert set(m["sc_claims"]) == annex_a
    spec = REPO / "data_cache/upstream/sovereignty-certificate-specification/spec/sovereignty-certificates.md"
    if spec.exists():
        text = spec.read_text(encoding="utf-8").replace("\\_", "_")
        for c in annex_a:
            assert f"| {c} |" in text, c
    claim = J.Prover(_prof(), _key()).run_epoch(B_E, 1, 4, B_M, 1, 1)["claim"]
    assert set(m["joint_claim_fields"]) == set(claim) | {"attestation_nonce"}
