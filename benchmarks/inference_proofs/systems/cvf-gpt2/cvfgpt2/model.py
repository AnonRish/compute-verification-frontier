"""cvf-gpt2-q: GPT-2 with int8 weights, computed so that every result is bit-for-bit reproducible.

Prover and verifier run this same code. What makes it reproducible across machines:
- every matrix product is between integer-valued float64 arrays whose partial sums stay below 2^53, so
  BLAS returns the exact integer whatever its summation order;
- every sum outside a matrix product is a sum of integers (fixed-point values), exact in any order;
- everything else is elementwise IEEE-754 arithmetic (+, -, *, /, sqrt, rint, ldexp), and exp is this
  file's own polynomial (`exp_det`), never a library's.

The model: each weight matrix W (GPT-2 Conv1D, y = x W + b) is quantized per output column to int8,
W_q = rint(W / s), s = max|W column| / 127; wte and wpe per row. Biases, LayerNorm parameters and the scales
stay float (they are public in the verifier file). Every input of a weight product is quantized per
position to 12 bits, x_q = rint(x / s_x), s_x = max|x| / 2047, so that |x_q W_q| < 3072 * 2047 * 127 < p/2.
Attention uses fixed-point q, k, v and probabilities (2^12, 2^12, 2^16). GELU is GPT-2's tanh form.
"""
from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ACT_B = 2047
W_B = 127
QK_FP = 2.0 ** 12
PR_FP = 2.0 ** 16
V_FP = 2.0 ** 12
LN_MEAN_FP = 2.0 ** 32
LN_VAR_FP = 2.0 ** 16
LIMIT = 2.0 ** 52  # integer-valued floats are exact below 2^53


class Inexact(ValueError):
    """An intermediate left the range in which this model is exact; prover and verifier both stop."""


@dataclass(frozen=True)
class Config:
    n_layer: int
    n_head: int
    n_embd: int
    vocab: int
    n_ctx: int
    eps: float

    @staticmethod
    def from_json(d: dict) -> "Config":
        return Config(int(d["n_layer"]), int(d["n_head"]), int(d["n_embd"]), int(d["vocab_size"]),
                      int(d.get("n_positions", d.get("n_ctx"))), float(d.get("layer_norm_epsilon", 1e-5)))

    def as_dict(self) -> dict:
        return {"n_layer": self.n_layer, "n_head": self.n_head, "n_embd": self.n_embd, "vocab_size": self.vocab,
                "n_positions": self.n_ctx, "layer_norm_epsilon": self.eps}


# ------------------------------------------------------------------------------------------ weights
def read_safetensors(path: Path) -> dict[str, np.ndarray]:
    """F32 tensors of one safetensors file (names without a `transformer.` prefix)."""
    raw = path.read_bytes()
    (n,) = struct.unpack("<Q", raw[:8])
    if n > len(raw) - 8:
        raise ValueError(f"{path.name}: header length {n} is not valid")
    hdr = json.loads(raw[8:8 + n])
    hdr.pop("__metadata__", None)
    base = 8 + n
    out = {}
    for name, t in hdr.items():
        b, e = t["data_offsets"]
        if not 0 <= b <= e <= len(raw) - base:
            raise ValueError(f"{path.name}: tensor {name} overruns the file")
        if t["dtype"] != "F32":
            continue
        arr = np.frombuffer(raw, dtype="<f4", count=(e - b) // 4, offset=base + b).reshape(t["shape"])
        out[name[len("transformer."):] if name.startswith("transformer.") else name] = arr
    return out


def quant_cols(W: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    W = np.asarray(W, dtype=np.float64)
    s = np.abs(W).max(axis=0) / W_B
    s[s == 0] = 1.0
    return np.clip(np.rint(W / s[None, :]), -W_B, W_B).astype(np.int8), s


def quant_rows(W: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    q, s = quant_cols(np.asarray(W).T)
    return q.T.copy(), s


def matrix_names(cfg: Config) -> list[str]:
    names = []
    for layer in range(cfg.n_layer):
        names += [f"h.{layer}.attn", f"h.{layer}.proj", f"h.{layer}.fc", f"h.{layer}.mproj"]
    return names + ["wte", "wpe"]


def quantize(cfg: Config, w: dict[str, np.ndarray]) -> tuple[dict, dict]:
    """(qmats, params): qmats maps a matrix name to its int8 matrix in natural orientation (attn, proj, fc,
    mproj: (d_in, d_out); wte (vocab, d); wpe (n_ctx, d)); params holds the public float64 arrays."""
    q, p = {}, {}
    for layer in range(cfg.n_layer):
        h = f"h.{layer}."
        for short, name in (("attn", "attn.c_attn"), ("proj", "attn.c_proj"), ("fc", "mlp.c_fc"),
                            ("mproj", "mlp.c_proj")):
            q[h + short], p[h + short + ".s"] = quant_cols(w[h + name + ".weight"])
            p[h + short + ".b"] = np.asarray(w[h + name + ".bias"], dtype=np.float64)
        for ln in ("ln_1", "ln_2"):
            p[h + ln + ".g"] = np.asarray(w[h + ln + ".weight"], dtype=np.float64)
            p[h + ln + ".b"] = np.asarray(w[h + ln + ".bias"], dtype=np.float64)
    p["ln_f.g"] = np.asarray(w["ln_f.weight"], dtype=np.float64)
    p["ln_f.b"] = np.asarray(w["ln_f.bias"], dtype=np.float64)
    q["wte"], p["wte.s"] = quant_rows(w["wte.weight"])
    q["wpe"], p["wpe.s"] = quant_rows(w["wpe.weight"])
    return q, p


def committed_layout(cfg: Config, name: str, qm: np.ndarray | None = None):
    """The committed matrix for `name`: rows are the n_embd side. Returns (rows, width, matrix or None)."""
    short = name.split(".")[-1]
    if short == "mproj" or name in ("wte", "wpe"):  # stored transposed: (d, other)
        m = None if qm is None else np.ascontiguousarray(qm.T)
    else:
        m = qm
    d = cfg.n_embd
    width = {"attn": 3 * d, "proj": d, "fc": 4 * d, "mproj": 4 * d, "wte": cfg.vocab, "wpe": cfg.n_ctx}[short]
    return d, width, m


def param_names(cfg: Config) -> list[str]:
    names = []
    for layer in range(cfg.n_layer):
        h = f"h.{layer}."
        for s in ("attn", "proj", "fc", "mproj"):
            names += [h + s + ".s", h + s + ".b"]
        names += [h + "ln_1.g", h + "ln_1.b", h + "ln_2.g", h + "ln_2.b"]
    return names + ["ln_f.g", "ln_f.b", "wte.s", "wpe.s"]


def params_bytes(cfg: Config, p: dict) -> bytes:
    return b"".join(np.ascontiguousarray(p[n], dtype="<f8").tobytes() for n in param_names(cfg))


def params_from_bytes(cfg: Config, raw: bytes) -> dict:
    d, out, off = cfg.n_embd, {}, 0
    sizes = {"attn": 3 * d, "proj": d, "fc": 4 * d, "mproj": d}
    for n in param_names(cfg):
        part = n.split(".")
        if n == "wte.s":
            size = cfg.vocab
        elif n == "wpe.s":
            size = cfg.n_ctx
        elif part[-2] in sizes:
            size = sizes[part[-2]]
        else:
            size = d
        out[n] = np.frombuffer(raw, dtype="<f8", count=size, offset=off).copy()
        off += 8 * size
    if off != len(raw):
        raise ValueError("public parameters have the wrong length")
    return out


# ------------------------------------------------------------------------------------------ arithmetic
_LOG2E = 1.4426950408889634
_LN2_HI = 6.93147180369123816490e-01
_LN2_LO = 1.90821492927058770002e-10
_INV_FACT = [1.0 / float(np.prod(np.arange(1, i + 1, dtype=np.float64))) if i else 1.0 for i in range(14)]


def exp_det(x: np.ndarray) -> np.ndarray:
    """e^x from IEEE operations only (Cody-Waite reduction, degree-13 Taylor polynomial, ldexp)."""
    x = np.asarray(x, dtype=np.float64)
    hi = x > 709.0
    lo = x < -745.0
    xc = np.clip(x, -745.0, 709.0)
    k = np.rint(xc * _LOG2E)
    r = (xc - k * _LN2_HI) - k * _LN2_LO
    poly = np.full_like(r, _INV_FACT[13])
    for i in range(12, -1, -1):
        poly = poly * r + _INV_FACT[i]
    out = np.ldexp(poly, k.astype(np.int64))
    out[hi] = np.inf
    out[lo] = 0.0
    return out


def tanh_det(u: np.ndarray) -> np.ndarray:
    return 1.0 - 2.0 / (exp_det(2.0 * u) + 1.0)


def gelu(x: np.ndarray) -> np.ndarray:
    return 0.5 * x * (1.0 + tanh_det(0.7978845608028654 * (x + 0.044715 * (x * x * x))))


def _ints(a: np.ndarray, what: str) -> np.ndarray:
    if not np.all(np.abs(a) < LIMIT):
        raise Inexact(f"{what} out of the exact range")
    return a.astype(np.int64)


def layer_norm(x: np.ndarray, g: np.ndarray, b: np.ndarray, eps: float) -> np.ndarray:
    d = x.shape[-1]
    mean = _ints(np.rint(x * LN_MEAN_FP), "layer norm input").sum(axis=-1).astype(np.float64) / d / LN_MEAN_FP
    dx = x - mean[:, None]
    sq = _ints(np.rint(dx * dx * LN_VAR_FP), "layer norm variance")
    if sq.max(initial=0) > (1 << 62) // d:
        raise Inexact("layer norm variance too large")
    var = sq.sum(axis=-1).astype(np.float64) / d / LN_VAR_FP
    rstd = 1.0 / np.sqrt(var + eps)
    return (dx * rstd[:, None]) * g[None, :] + b[None, :]


def quant_act(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per-row 12-bit quantization: (integer-valued float64 x_q, float64 scale per row)."""
    if not np.isfinite(x).all():
        raise Inexact("a weight-product input is not finite")
    m = np.abs(x).max(axis=-1)
    s = np.where(m > 0, m / ACT_B, 1.0)
    return np.clip(np.rint(x / s[:, None]), -ACT_B, ACT_B), s


def attention(q: np.ndarray, K: np.ndarray, V: np.ndarray, pos0: int, n_head: int) -> np.ndarray:
    """Causal attention of the queries at positions pos0.. (rows of q) over keys 0..(pos0 + rows - 1)."""
    tq, d = q.shape
    tk = K.shape[0]
    hd = d // n_head
    scale = (1.0 / np.sqrt(float(hd))) / (QK_FP * QK_FP)
    qf = np.rint(q * QK_FP)
    kf = np.rint(K * QK_FP)
    vf = np.rint(V * V_FP)
    if max(np.abs(qf).max(initial=0), np.abs(kf).max(initial=0)) > 2.0 ** 20 or np.abs(vf).max(initial=0) > 2.0 ** 22:
        raise Inexact("attention operand too large")
    if tk > 1 << 14:
        raise Inexact("too many keys")
    allowed = np.arange(tk)[None, :] <= (pos0 + np.arange(tq))[:, None]
    out = np.empty((tq, d), dtype=np.float64)
    for h in range(n_head):
        sl = slice(h * hd, (h + 1) * hd)
        s = (qf[:, sl] @ kf[:, sl].T) * scale
        s = np.where(allowed, s, -np.inf)
        m = s.max(axis=-1)
        e = np.where(allowed, exp_det(s - m[:, None]), 0.0)
        ef = np.rint(e * PR_FP)
        den = ef.sum(axis=-1)
        num = ef @ vf[:, sl]
        out[:, sl] = num / den[:, None] / V_FP
    return out


# ------------------------------------------------------------------------------------------ forward
class Forward:
    """Runs positions in order. `mm(name, x_q) -> acc` supplies each weight product (the prover computes
    it, the verifier reads it from the proof); `emb(tokens, positions) -> (E, P)` the int8 embedding rows."""

    def __init__(self, cfg: Config, params: dict, mm, emb):
        self.cfg, self.p, self.mm, self.emb = cfg, params, mm, emb
        self.K = [np.zeros((0, cfg.n_embd)) for _ in range(cfg.n_layer)]
        self.V = [np.zeros((0, cfg.n_embd)) for _ in range(cfg.n_layer)]
        self.pos = 0

    def _linear(self, name: str, x: np.ndarray) -> np.ndarray:
        xq, sx = quant_act(x)
        acc = self.mm(name, xq)
        return acc * (sx[:, None] * self.p[name + ".s"][None, :]) + self.p[name + ".b"][None, :]

    def run(self, tokens: list[int], logits_rows: list[int]) -> tuple[np.ndarray, np.ndarray]:
        """Process `tokens` at the next positions. Returns (acc, s_x) for the chunk rows in `logits_rows`
        (indices into this chunk): the logits product (integer-valued float64, rows x vocab) and the
        per-row input scales."""
        cfg, p = self.cfg, self.p
        n = len(tokens)
        pos0 = self.pos
        if pos0 + n > cfg.n_ctx:
            raise ValueError("context window exceeded")
        positions = np.arange(pos0, pos0 + n)
        E, Pq = self.emb(np.asarray(tokens), positions)
        h = E * p["wte.s"][np.asarray(tokens)][:, None] + Pq * p["wpe.s"][positions][:, None]
        d = cfg.n_embd
        for layer in range(cfg.n_layer):
            pre = f"h.{layer}."
            a = layer_norm(h, p[pre + "ln_1.g"], p[pre + "ln_1.b"], cfg.eps)
            qkv = self._linear(pre + "attn", a)
            self.K[layer] = np.concatenate([self.K[layer], qkv[:, d:2 * d]])
            self.V[layer] = np.concatenate([self.V[layer], qkv[:, 2 * d:]])
            o = attention(qkv[:, :d], self.K[layer], self.V[layer], pos0, cfg.n_head)
            h = h + self._linear(pre + "proj", o)
            a = layer_norm(h, p[pre + "ln_2.g"], p[pre + "ln_2.b"], cfg.eps)
            f = gelu(self._linear(pre + "fc", a))
            h = h + self._linear(pre + "mproj", f)
        self.pos += n
        rows = np.asarray(logits_rows, dtype=np.int64)
        if rows.size == 0:
            return np.zeros((0, cfg.vocab)), np.zeros(0)
        a = layer_norm(h[rows], p["ln_f.g"], p["ln_f.b"], cfg.eps)
        xq, sx = quant_act(a)
        return self.mm("logits", xq), sx


def argmax_tokens(acc: np.ndarray, sx: np.ndarray, wte_s: np.ndarray) -> list[int]:
    """Greedy tokens from the logits product: argmax over v of acc[v] * s_x * wte_s[v] (lowest index on ties)."""
    return [int(i) for i in np.argmax(acc * (sx[:, None] * wte_s[None, :]), axis=-1)]
