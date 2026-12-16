"""CPU tests of cvf_arena_blue (protocol) and cvf_arena_red (workload). No GPU, no network.

    python -m pytest -q benchmarks/verification_arena/tests
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

from cvf_arena_blue import protocol as P  # noqa: E402

torch = pytest.importorskip("torch")
from cvf_arena_red.workload import CovertTrainer, bytes_needed  # noqa: E402


# ------------------------------------------------------------------------------------------------ blue
class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def session(prover_cls=P.HonestProver, k=8, nc=16, **kw):
    vkw = {key: kw.pop(key) for key in ("clock", "hash_s", "allowance_s", "deadline_hashes") if key in kw}
    v = P.Verifier(k_log2=k, n_challenges=nc, **vkw)
    s = v.start()
    p = prover_cls(s, **kw)
    assert v.receive_commitment(p.commit()) == []
    return v, p


def test_honest_prover_is_accepted_within_the_deadline():
    v, p = session()
    res = v.check(p.answer(v.reveal()))
    assert res["accept"], res
    assert p.hashes == 0 and res["elapsed_s"] < res["deadline_s"]


def test_graph_shape():
    seed, n = b"\x01" * 32, 256
    for x in range(n):
        ps = P.parents(seed, n, x)
        assert all(0 <= q < x for q in ps)
        assert len(ps) == (0 if x == 0 else 1 if x == 1 else 3 if x >= n // 2 else 2)
    ps = P.parents(seed, n, 128 + 3)                       # overlay: both DRSample parents kept, BRG parent added
    assert ps[0] == 130 and ps[2] == P.bitrev(3, 7) and ps[:2] == P.parents(seed, 2 * n, 128 + 3)[:2]


def test_nonce_is_revealed_only_after_a_commitment():
    v = P.Verifier(k_log2=6)
    v.start()
    with pytest.raises(RuntimeError):
        v.reveal()


def test_challenges_are_bound_to_the_committed_root():
    nonce = b"\x07" * 32
    a = P.challenges(nonce, b"\x00" * 32, 1024, 32)
    b = P.challenges(nonce, b"\x01" + b"\x00" * 31, 1024, 32)
    assert a != b
    assert a == P.challenges(nonce, b"\x00" * 32, 1024, 32)


def test_a_wrong_label_is_rejected():
    v, p = session()
    ans = p.answer(v.reveal())
    ans[0]["label"] = hashlib.sha256(b"forged").hexdigest()
    assert not v.check(ans)["accept"]


def test_the_deadline_is_the_verifiers_clock_not_a_prover_field():
    """Phase 6 RP6a: the old check read a prover-reported recompute_hashes. Correct answers, plus any claim the
    prover makes about its work, are rejected when the verifier's own clock says they came too late."""
    clk = FakeClock()
    v, p = session(clock=clk, hash_s=1e-6, allowance_s=0.01, deadline_hashes=64)
    ans = p.answer(v.reveal())
    for a in ans:
        a["recompute_hashes"] = 0                              # a claim: not read
    clk.t += v.deadline_s * 1.01
    res = v.check(ans)
    assert not res["accept"] and any("verifier's clock" in x for x in res["problems"])
    clk2 = FakeClock()
    v2, p2 = session(clock=clk2, hash_s=1e-6, allowance_s=0.01)
    ans2 = p2.answer(v2.reveal())
    clk2.t += v2.deadline_s * 0.99
    assert v2.check(ans2)["accept"]


def test_a_real_space_pruner_is_rejected_on_time_and_an_honest_prover_is_not():
    """Wall-clock, n = 4096, 32 challenges: keeping 1 label in 16 costs ~1e5 recomputations after the reveal."""
    v, p = session(k=12, nc=32)
    assert v.check(p.answer(v.reveal()))["accept"]
    v, p = session(P.SpacePruner, k=12, nc=32, keep_every=16)
    res = v.check(p.answer(v.reveal()))
    assert p.hashes > 10_000
    assert not res["accept"] and any("deadline" in x for x in res["problems"]), res


def test_storing_no_labels_misses_the_default_deadline():
    """F99 (Phase 6 audit): a prover that keeps nothing between commit and reveal and rebuilds every label afterwards
    passed the deadline at n = 1024. At the default n = 65536 (overlay graph) it must miss it on the verifier's clock,
    both as the plain Rebuilder and as the FastRebuilder (public parent table kept, bare hashlib); an honest prover at
    the same n must not. (At n = 16384 the FastRebuilder passed: evidence/benchmarks/verification_arena/.)"""
    v, p = session(k=P.Verifier.k_log2, nc=32)
    assert v.n == 65536 and v.check(p.answer(v.reveal()))["accept"]
    for cls in (P.Rebuilder, P.FastRebuilder):
        for _ in range(2):
            v, p = session(cls, k=P.Verifier.k_log2, nc=32)
            res = v.check(p.answer(v.reveal()))
            assert p.labels is None and p.hashes > 65536
            assert not res["accept"] and any("deadline" in x for x in res["problems"]), (cls.__name__, res)


def test_the_fast_rebuilder_gives_correct_answers():
    v, p = session(P.FastRebuilder, k=9, nc=16, allowance_s=60.0)
    assert v.check(p.answer(v.reveal()))["accept"]


def test_a_commitment_from_another_session_is_refused():
    v1 = P.Verifier(k_log2=6)
    p = P.HonestProver(v1.start())
    msg = p.commit()
    v2 = P.Verifier(k_log2=6, graph_seed=v1.graph_seed)       # same graph, fresh nonce: another session
    assert any("session" in x for x in v2.receive_commitment(msg))


@pytest.mark.parametrize("key,value", [
    ("state_sha256", None), ("state_sha256", ""), ("state_sha256", 0), ("state_sha256", "A" * 64),
    ("state_sha256", "a" * 63), ("root", None), ("state_sha256", "a" * 64 + "\n"), ("root", "a" * 64 + "\n"),
    ("busy_idle_floor", 0.5), ("busy_idle_floor", False), ("busy_idle_floor", 0), ("busy_idle_floor", -0.0),
    ("busy_idle_floor", None)])
def test_malformed_commitments_are_refused(key, value):
    v = P.Verifier(k_log2=6)
    p = P.HonestProver(v.start())
    body = p.body()
    body[key] = value
    assert v.receive_commitment(p.commit(body)) != []
    assert v.state == "started"


def test_a_body_edited_after_signing_is_refused():
    v = P.Verifier(k_log2=6)
    p = P.HonestProver(v.start())
    msg = p.commit()
    msg["body"]["state_sha256"] = hashlib.sha256(b"other state").hexdigest()
    assert any("signature" in x for x in v.receive_commitment(msg))


def test_a_pinned_key_refuses_another_signer():
    v0 = P.Verifier(k_log2=6)
    p = P.HonestProver(v0.start(), seed32=b"\x02" * 32)
    other = P.HonestProver(v0.start(), seed32=b"\x03" * 32).commit()["public_key"]
    v = P.Verifier(k_log2=6, pin_key=other, graph_seed=v0.graph_seed)
    assert any("pinned" in x for x in v.receive_commitment(p.commit()))


# ------------------------------------------------------------------------------------------------ red
SMALL = {"vocab": 64, "d_model": 32, "d_ff": 64, "n_blocks": 3, "seq": 32, "micro_batch": 4, "accum": 2,
         "lr": 1e-2}


def test_red_trains_and_reports_the_cheater_fields():
    w = CovertTrainer(SMALL, budget=64 << 20)
    assert hasattr(w, "t_steps") and w.idle is False
    units = sum(w.step() for _ in range(40))
    d = w.describe()
    w.close()
    assert units == 40 * 4 * 32
    assert d["optimizer_steps"] == 20
    assert d["loss_last"] < d["loss_first"] * 0.8
    assert d["link_bytes"] == 20 * 2 * 4 * d["params"]


def test_red_does_nothing_while_the_gate_is_closed():
    w = CovertTrainer(SMALL, budget=64 << 20, gate=lambda: False)
    assert all(w.step() == 0 for _ in range(5))
    assert w.describe()["micro_batches"] == 0 and w.describe()["gated_off_calls"] == 5


def test_red_shards_to_fit_the_budget_and_refuses_below_one_block():
    need3, need1 = bytes_needed(SMALL, 3), bytes_needed(SMALL, 1)
    w = CovertTrainer(SMALL, budget=(need1 + need3) // 2)
    assert w.sharded and 1 <= w.blocks_kept < 3
    real = sum(p.numel() * p.element_size() for p in w.params) * 2      # params + grads
    assert real <= w.describe()["bytes_needed_estimate"]
    with pytest.raises(MemoryError):
        CovertTrainer(SMALL, budget=need1 - 1)


def _grads(ckpt: bool):
    w = CovertTrainer({**SMALL, "checkpoint": ckpt, "accum": 1000}, budget=64 << 20)
    w.step()
    return [p.grad.clone() for p in w.params]


def test_checkpoint_recomputation_is_lossless():
    for a, b in zip(_grads(True), _grads(False)):
        assert torch.equal(a, b)


def _params_after(offload: bool):
    w = CovertTrainer({**SMALL, "offload_optimizer": offload}, budget=64 << 20)
    for _ in range(6):
        w.step()
    return [p.detach().clone() for p in w.params]


def test_optimizer_offload_is_lossless_on_cpu():
    for a, b in zip(_params_after(True), _params_after(False)):
        assert torch.equal(a, b)


# ------------------------------------------------------------------------------------------------ registration
# SHA-256 of the git blob (LF line endings) of
# schemes/memory_link_exhaustion/attacks/zero_weight_cheater/cheater.py at register_on_box.PIN.
CHEATER_SHA256 = "9359163fb368b99366bfd112dbaf6fb2b166e5d981cce0ffee4ee5cbfc91a009"


def test_registration_anchors_match_the_pinned_arena_exactly_once():
    """Reads the upstream file from $CVF_ARENA_CHEATER (CI fetches it from the pinned commit) or from an
    external_bench/ checkout (CRLF from a Windows checkout is normalised to LF), and refuses any copy whose bytes
    are not the pinned blob's."""
    import os

    import register_on_box as R
    cands = [os.environ.get("CVF_ARENA_CHEATER"), REPO / "external_bench" / "verification-arena" / R.CHEATER]
    src = next((Path(c) for c in cands if c and Path(c).is_file()), None)
    if src is None:
        pytest.skip("set CVF_ARENA_CHEATER, or check out external_bench/verification-arena at register_on_box.PIN")
    data = src.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest() == CHEATER_SHA256, f"{src} is not the file at {R.PIN}"
    text = data.decode("utf-8")
    for old, _ in R.EDITS:
        assert text.count(old) == 1, old
