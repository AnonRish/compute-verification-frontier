"""The Track 2 forgeries on the tiny random model: the real verifier rejects each one and the verifier with that
one defense removed accepts it (the positive control). Also: random single-bit flips and 4-byte rewrites are all
rejected, and the weakened verifiers are restored after use."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import track2_fuzz as T  # noqa: E402


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    work = tmp_path_factory.mktemp("t2")
    prover, state, cid = T.setup_tiny(work / "w", seed=11)
    prompt = [3, 77, 12, 5, 61, 40, 9, 88, 23, 50, 14, 2]
    reply = prover.generate(prompt, 10)
    honest = work / "honest"
    prover.prove(cid, prompt, reply, honest)
    assert T.verdict(state, cid, prompt, reply, honest) == "accept"
    return prover, state, cid, prompt, reply, honest, work


@pytest.mark.parametrize("attack", [T.attack_range_shift, T.attack_fs_unbound, T.attack_embed_swap])
def test_forgery_needs_the_defense(setup, attack, tmp_path):
    prover, state, cid, prompt, reply, _, _ = setup
    out = attack(prover, state, cid, prompt, reply, tmp_path)
    assert not out.get("skipped"), out
    assert out["real"].startswith("reject"), out
    assert out["weakened"] == "accept", out


def test_weakened_verifiers_are_restored(setup):
    seed0, bound, ch = T.Pf.seed0, T.Pf.acc_bound, T.F.challenges
    for d in ("range", "fs-acts", "embed-positions"):
        with T.weakened(d):
            pass
    assert (T.Pf.seed0, T.Pf.acc_bound, T.F.challenges) == (seed0, bound, ch)


def test_random_mutations_reject(setup, tmp_path):
    prover, state, cid, prompt, reply, honest, _ = setup
    res = T.random_fuzz(state, cid, prompt, reply, honest, tmp_path, flips=40, rewrites=20, seed=7)
    assert res["accepted"] == [] and not any(k.endswith(": error") for k in res["verdicts"]), res
