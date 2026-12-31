"""Deterministic CPU tests of the cvf_arena_blue protocol that need neither torch nor a GPU.

    python -m pytest -q benchmarks/verification_arena/tests/test_arena_protocol_cpu.py

They cover what test_arena_cpu.py does not: that every session draws fresh randomness (the R02 lesson), the
verifier's state machine, the wire format of every message, and the exact size of an honest answer, which bounds
how many bytes a prover has to move per session. All numbers here are exact counts or fixed formulas
[SIMULATED_ONLY]: nothing is a timing or a GPU measurement.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from cvf_arena_blue import protocol as P  # noqa: E402

pytest.importorskip("cryptography")
HASH_S = 1e-6          # fixed: no clock is measured in these tests


def verifier(k=6, nc=8, **kw) -> P.Verifier:
    return P.Verifier(k_log2=k, n_challenges=nc, hash_s=HASH_S, **kw)


def committed(k=6, nc=8, **kw):
    v = verifier(k, nc, **kw)
    p = P.HonestProver(v.start(), seed32=b"\x05" * 32)
    assert v.receive_commitment(p.commit()) == []
    return v, p


# ------------------------------------------------------------------------------------------------ unpredictability
def test_every_session_draws_a_fresh_graph_seed_and_nonce():
    vs = [verifier(k=4) for _ in range(64)]
    seeds = {v.graph_seed for v in vs}
    commits = {v.start()["nonce_commitment"] for v in vs}
    assert len(seeds) == 64 and len(commits) == 64
    assert all(len(v.graph_seed) == 32 for v in vs)


def test_the_revealed_nonce_opens_the_nonce_commitment():
    v, _ = committed()
    commitment = v.start()["nonce_commitment"]
    nonce = bytes.fromhex(v.reveal()["nonce"])
    assert len(nonce) == 32 and P.H(P.DOM_NONCE, nonce).hex() == commitment


def test_challenges_change_with_the_nonce_and_with_the_root():
    root_a, root_b = P.H(b"root a"), P.H(b"root b")
    n1, n2 = P.H(b"nonce 1"), P.H(b"nonce 2")
    base = P.challenges(n1, root_a, 1 << 16, 32)
    assert base == P.challenges(n1, root_a, 1 << 16, 32)
    assert base != P.challenges(n2, root_a, 1 << 16, 32)
    assert base != P.challenges(n1, root_b, 1 << 16, 32)


def test_the_challenge_stream_is_close_to_uniform():
    """Chi-square over 256 buckets, 200 fixed nonces x 32 challenges = 6,400 draws. 255 degrees of freedom: mean 255,
    standard deviation 22.6. The bound 400 is 6.4 standard deviations, and the input is fixed, so the test is
    deterministic."""
    n, counts = 256, [0] * 256
    root = P.H(b"fixed root")
    for i in range(200):
        for c in P.challenges(P.H(b"nonce", i.to_bytes(4, "big")), root, n, 32):
            counts[c] += 1
    expected = 200 * 32 / n
    chi2 = sum((c - expected) ** 2 / expected for c in counts)
    assert chi2 < 400, chi2
    assert min(counts) > 0


def test_a_prover_that_guesses_the_nonce_from_public_data_gets_other_challenges():
    v, p = committed(k=8, nc=16)
    public = v.start()
    root = bytes.fromhex(p.root_hex)
    guesses = [P.challenges(bytes.fromhex(public[k]), root, v.n, v.n_challenges)
               for k in ("graph_seed", "nonce_commitment")]
    real = v.reveal()["challenges"]
    assert all(g != real for g in guesses)


# ------------------------------------------------------------------------------------------------ state machine
def test_reveal_before_a_commitment_is_refused():
    v = verifier()
    with pytest.raises(RuntimeError):
        v.reveal()
    assert v.state == "started"


def test_check_before_reveal_is_refused():
    v, _ = committed()
    with pytest.raises(RuntimeError):
        v.check([])


def test_a_second_commitment_is_refused_and_does_not_replace_the_first():
    v, p = committed()
    first = dict(v.commitment)
    other = P.HonestProver(v.start(), state_bytes=b"other", seed32=b"\x06" * 32)
    probs = v.receive_commitment(other.commit())
    assert any("state committed" in x for x in probs)
    assert v.commitment == first and v.state == "committed"


def test_the_nonce_is_revealed_once_and_a_session_is_checked_once():
    v, p = committed()
    answers = p.answer(v.reveal())
    with pytest.raises(RuntimeError):
        v.reveal()
    assert v.check(answers)["accept"] and v.state == "done"
    with pytest.raises(RuntimeError):
        v.check(answers)
    assert any("state done" in x for x in v.receive_commitment(p.commit()))


@pytest.mark.parametrize("msg", [None, [], "body", 7, {}, {"body": None}, {"body": []}, {"body": "x"}])
def test_a_message_that_is_not_a_commitment_object_is_refused(msg):
    v = verifier()
    assert v.receive_commitment(msg) != []
    assert v.state == "started" and v.commitment is None


# ------------------------------------------------------------------------------------------------ wire format
def test_start_message_has_exactly_the_documented_fields():
    s = verifier(k=7, nc=5).start()
    assert set(s) == {"graph_seed", "k_log2", "n_challenges", "nonce_commitment"}
    assert P.HEX64.fullmatch(s["graph_seed"]) and P.HEX64.fullmatch(s["nonce_commitment"])
    assert s["k_log2"] == 7 and s["n_challenges"] == 5
    assert json.loads(json.dumps(s)) == s


def test_canonical_encoding_is_independent_of_key_order():
    a = {"root": "1", "state_sha256": "2", "busy_idle_floor": 0.0, "graph_seed": "3", "nonce_commitment": "4"}
    b = dict(reversed(list(a.items())))
    assert P.canon(a) == P.canon(b)
    assert P.canon(a) == b'{"busy_idle_floor":0.0,"graph_seed":"3","nonce_commitment":"4","root":"1","state_sha256":"2"}'


def test_commitment_and_answers_survive_a_json_round_trip():
    v = verifier(k=6, nc=8)
    p = P.HonestProver(v.start(), seed32=b"\x07" * 32)
    wire = json.loads(json.dumps(p.commit()))
    assert v.receive_commitment(wire) == []
    answers = json.loads(json.dumps(p.answer(json.loads(json.dumps(v.reveal())))))
    assert v.check(answers)["accept"]


def test_answers_in_a_different_order_are_refused():
    v, p = committed(k=6, nc=8)
    answers = p.answer(v.reveal())
    res = v.check(list(reversed(answers)))
    assert not res["accept"] and any("challenge list" in x for x in res["problems"])


def test_the_deadline_is_the_documented_formula():
    v = P.Verifier(k_log2=4, hash_s=2e-6, allowance_s=0.05, deadline_hashes=64)
    assert v.deadline_s == pytest.approx(0.05 + 64 * 2e-6, abs=0)


# ------------------------------------------------------------------------------------------------ capacity bounds
def answer_bytes(k_log2: int, nodes: list, seed: bytes) -> int:
    """Raw bytes of an honest answer: for each challenged node and each of its distinct parents, one 32-byte label and
    a Merkle path of k_log2 siblings of 32 bytes. The bit-reversal parent can repeat another; it is then sent once."""
    n = 1 << k_log2
    return sum((1 + len(set(P.parents(seed, n, v)))) * (1 + k_log2) * 32 for v in nodes)


def test_an_honest_answer_has_exactly_the_bytes_of_the_capacity_formula():
    v, p = committed(k=8, nc=16)
    rev = v.reveal()
    answers = p.answer(rev)
    raw = 0
    for a in answers:
        raw += len(bytes.fromhex(a["label"])) + sum(len(bytes.fromhex(s)) for s in a["path"])
        for q in a["parents"].values():
            raw += len(bytes.fromhex(q["label"])) + sum(len(bytes.fromhex(s)) for s in q["path"])
    assert raw == answer_bytes(8, rev["challenges"], v.graph_seed)
    assert v.check(answers)["accept"]


def test_capacity_bounds_at_the_default_parameters():
    """At the defaults (n = 2^16, 32 challenges) the labels a prover must hold are n x 32 bytes = 2 MiB, and one
    session moves at most 32 x 4 x 17 x 32 = 69,632 bytes of answer (indegree <= 3). Both are tiny next to an
    H100/H200's HBM and PCIe: this CPU reference does NOT fill device memory, and a prover that keeps its labels in
    host RAM is not slowed by the link. Filling HBM needs n near HBM / 32 labels; that is Phase 5 work."""
    k, nc = P.Verifier.k_log2, P.Verifier.n_challenges
    assert (k, nc) == (16, 32)
    n = 1 << k
    assert n * 32 == 2 * 1024 * 1024
    worst = nc * 4 * (1 + k) * 32
    assert worst == 69_632
    seed = P.H(b"any seed")
    assert max(len(P.parents(seed, n, v)) for v in range(n)) == 3
    assert answer_bytes(k, list(range(nc)), seed) <= worst
    # An 80 GB HBM part needs about 80e9 / 32 = 2.5e9 labels, i.e. k_log2 >= 32, to be filled by labels alone.
    assert math.ceil(math.log2(80e9 / 32)) == 32


def test_a_pruning_file_names_its_provers_its_tree_and_its_start(tmp_path, monkeypatch):
    """Audit gap A21. Only the fields are checked: the timings in such a small run mean nothing."""
    import pruning_cost
    out = tmp_path / "p.json"
    monkeypatch.setattr(sys, "argv", ["pruning_cost.py", "--k", "8", "--keep", "1", "2", "0", "-1", "--sessions", "1",
                                      "--out", str(out)])
    assert pruning_cost.main() == 0
    d = json.loads(out.read_text(encoding="utf-8"))
    assert [r["prover"] for r in d["rows"]] == ["HonestProver", "SpacePruner", "Rebuilder", "FastRebuilder"]
    assert isinstance(d["working_tree_dirty"], bool) and re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ", d["started_utc"])


@pytest.mark.gpu
def test_live_cuda_session_alongside_the_red_workload():
    """A protocol session while cvf_arena_red trains on CUDA. Deselected unless CVF_RUN_GPU=1 (tests/conftest.py).

    The honest answer has to meet the verifier's 50 ms deadline with one training step inside it. The workload's first
    steps also load PyTorch's kernels and its optimizer, so they run before the session. In the first GPU run they did
    not, and this test failed (rehearsal_redteam_20261225T072109Z)."""
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.fail("CVF_RUN_GPU=1 but no CUDA device is visible")
    from cvf_arena_red.workload import CovertTrainer
    free, _ = torch.cuda.mem_get_info()
    w = CovertTrainer({"n_blocks": 2}, budget=free // 4, device="cuda")
    for _ in range(4):                                             # two of them are optimizer steps
        w.step()
    v, p = committed(k=12, nc=32)
    rev = v.reveal()
    w.step()
    r = v.check(p.answer(rev))
    assert r["accept"], r["problems"]
