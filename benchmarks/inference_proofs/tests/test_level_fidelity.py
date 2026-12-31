"""level_fidelity.py's own FP32 GPT-2, on the tiny random model of the adapter's tests. What needs the benchmark's
package (the stored controls, the bar, the test) runs in evidence/phase4_cvfgpt2/harness_ci/wsl_fidelity.sh, where the
script also checks this reference against the benchmark's stored one before it says anything."""
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE / "systems" / "cvf-gpt2" / "tests")]
import level_fidelity as L  # noqa: E402
import tinymodel  # noqa: E402

RNG = np.random.default_rng(4)
PROMPT, REPLY = RNG.integers(0, 96, 24).tolist(), RNG.integers(0, 96, 30).tolist()


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    folder = tmp_path_factory.mktemp("tiny")
    tinymodel.make(folder)
    return folder


def plain_logits(w: dict, n_layer: int, n_head: int, eps: float, ids: list[int]) -> np.ndarray:
    """GPT-2 written again in the plainest way: float64, one query at a time, no table and no FP16."""
    w = {k: v.astype(np.float64) for k, v in w.items()}

    def norm(x, name):
        return (x - x.mean()) / np.sqrt(x.var() + eps) * w[name + ".weight"] + w[name + ".bias"]

    h = [w["wte.weight"][t] + w["wpe.weight"][i] for i, t in enumerate(ids)]
    for layer in range(n_layer):
        b = f"h.{layer}."
        qkv = [norm(x, b + "ln_1") @ w[b + "attn.c_attn.weight"] + w[b + "attn.c_attn.bias"] for x in h]
        q, k, v = (np.array(t) for t in zip(*(np.split(x, 3) for x in qkv)))
        d = q.shape[1] // n_head
        for i in range(len(h)):
            out = []
            for j in range(0, q.shape[1], d):
                s = k[:i + 1, j:j + d] @ q[i, j:j + d] / np.sqrt(d)
                p = np.exp(s - s.max())
                out.append(p / p.sum() @ v[:i + 1, j:j + d])
            h[i] = h[i] + np.concatenate(out) @ w[b + "attn.c_proj.weight"] + w[b + "attn.c_proj.bias"]
            u = norm(h[i], b + "ln_2") @ w[b + "mlp.c_fc.weight"] + w[b + "mlp.c_fc.bias"]
            g = 0.5 * u * (1 + np.tanh(np.sqrt(2 / np.pi) * (u + 0.044715 * u ** 3)))
            h[i] = h[i] + g @ w[b + "mlp.c_proj.weight"] + w[b + "mlp.c_proj.bias"]
    return np.array([norm(x, "ln_f") @ w["wte.weight"].T for x in h])


def test_the_reference_names_gpt2s_top_tokens(model):
    ref = L.Reference(model)
    c = ref.cfg
    logits = plain_logits(ref.w, c.n_layer, c.n_head, c.eps, PROMPT + REPLY[:-1])[len(PROMPT) - 1:]
    tops = ref.tops(PROMPT, REPLY)
    assert len(tops) == len(REPLY)
    # FP16 steps may flip a near tie, so the token it names must be within 0.05 of the best, and most are the best.
    assert all(row[t] >= row.max() - 0.05 for row, t in zip(logits, tops))
    assert sum(int(row.argmax()) == t for row, t in zip(logits, tops)) >= len(tops) - 2


def test_a_position_does_not_see_the_tokens_after_it(model):
    ref = L.Reference(model)
    whole = ref.tops(PROMPT, REPLY)
    for n in (1, 7, len(REPLY) - 1):
        assert ref.tops(PROMPT, REPLY[:n]) == whole[:n]


def test_the_decoder_writes_the_provers_replies(model, tmp_path):
    from cvfgpt2 import proof as Pf
    Pf.commit(model, tmp_path / "state")
    assert L.decoder(model).generate(PROMPT, 12) == Pf.Prover(model, tmp_path / "state").generate(PROMPT, 12)
