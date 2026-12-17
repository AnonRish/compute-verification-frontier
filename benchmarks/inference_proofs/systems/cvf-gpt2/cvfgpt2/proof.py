"""Commit, prove and verify for cvf-gpt2-q (see ../README.md for the statement and what it does not hide).

A proof for one request (prompt tokens, reply tokens) is two parts:
  acts.bin  every value the verifier cannot compute without the weights, in a fixed order: the int8
            embedding rows E (wte at each token) and P (wpe at each position), the integer result of every
            weight product of every layer at every position, and the logits product at every reply
            position. Its length is fixed by the request and reply lengths.
  pcs.bin   for each committed matrix: the answers to its queries, the opened columns, their Merkle paths.
The verifier recomputes the whole forward pass from acts.bin (attention, softmax, LayerNorm, GELU, the
residual stream, every quantization), checks that each reply token is the argmax at its position, checks
that every value in acts.bin is in its range, and checks every weight product with random linear checks
(Freivalds) answered by the commitment.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import field as F
from . import model as Mdl
from . import pcs

SCHEME = "cvf-gpt2 transparent v1"
SIGMA_F = 5  # independent Freivalds repetitions per product: error <= (2/p)^5 < 2^-149
VK_FILE, PARAMS_FILE, PK_FILE = "vk.json", "vk_params.bin", "pk.json"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


STOP_WEIGHTS = "weights-not-committed"  # system.yaml p1_refusals: the prover's stop for weights W' != W


def file_digests(model_dir: Path) -> list[list[str]]:
    """[relative path, sha256] of every file under model_dir, sorted by the UTF-8 bytes of the path (RFC-0012)."""
    files = [(p.relative_to(model_dir).as_posix(), p) for p in model_dir.rglob("*") if p.is_file()]
    out = []
    for rel, p in sorted(files, key=lambda x: x[0].encode()):
        h = hashlib.sha256()
        with p.open("rb") as f:
            for block in iter(lambda: f.read(1 << 22), b""):
                h.update(block)
        out.append([rel, h.hexdigest()])
    return out


def model_digest(model_dir: Path) -> str:
    """RFC-0012's model digest: sha256 over the lines <relative path> TAB <file sha256> LF."""
    text = "".join(f"{rel}\t{d}\n" for rel, d in file_digests(model_dir))
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()


def load_model(model_dir: Path):
    cfg = Mdl.Config.from_json(json.loads((model_dir / "config.json").read_text()))
    w = {}
    for f in sorted(model_dir.glob("*.safetensors")):
        w.update(Mdl.read_safetensors(f))
    qm, params = Mdl.quantize(cfg, w)
    return cfg, qm, params


def qweights_digest(cfg: Mdl.Config, qm: dict) -> str:
    h = hashlib.sha256()
    for name in Mdl.matrix_names(cfg):
        h.update(name.encode() + b"\0" + np.ascontiguousarray(qm[name], dtype="<i1").tobytes())
    return h.hexdigest()


def shapes(cfg: Mdl.Config) -> list[pcs.Shape]:
    out = []
    for i, name in enumerate(Mdl.matrix_names(cfg)):
        rows, width, _ = Mdl.committed_layout(cfg, name)
        out.append(pcs.Shape(i, name, rows, width))
    return out


# ------------------------------------------------------------------------------------------ commit
def commit(model_dir: Path, state: Path) -> dict:
    cfg, qm, params = load_model(model_dir)
    state.mkdir(parents=True, exist_ok=True)
    mats = []
    for sh in shapes(cfg):
        _, _, m = Mdl.committed_layout(cfg, sh.name, qm[sh.name])
        root = pcs.commit_matrix(sh, m, state)
        mats.append({"index": sh.index, "name": sh.name, "rows": sh.rows, "width": sh.width, "root": root.hex()})
    praw = Mdl.params_bytes(cfg, params)
    (state / PARAMS_FILE).write_bytes(praw)
    vk = {"scheme": SCHEME, "config": cfg.as_dict(), "files": file_digests(model_dir), "params_sha256": sha(praw),
          "matrices": mats, "pcs": {"log_rate": pcs.LOG_RATE, "n_cols": pcs.N_COLS, "sigma_code": pcs.SIGMA_CODE},
          "sigma_f": SIGMA_F, "act_bits": 12, "weight_bits": 8}
    raw = (json.dumps(vk, sort_keys=True, separators=(",", ":")) + "\n").encode()
    (state / VK_FILE).write_bytes(raw)
    pk = {"vk_sha256": sha(raw), "qweights_sha256": qweights_digest(cfg, qm)}
    (state / PK_FILE).write_text(json.dumps(pk, sort_keys=True) + "\n")
    return {"commitment_id": "cvf-gpt2-" + sha(raw), "vk": vk}


def read_vk(vk_path: Path, params_path: Path, commitment_id: str) -> tuple[dict, bytes, Mdl.Config, dict]:
    raw = vk_path.read_bytes()
    if commitment_id != "cvf-gpt2-" + sha(raw):
        raise Reject("the verifier file is not the commitment's")
    vk = json.loads(raw)
    if vk.get("scheme") != SCHEME:
        raise Reject("unknown scheme")
    cfg = Mdl.Config.from_json(vk["config"])
    praw = params_path.read_bytes()
    if sha(praw) != vk["params_sha256"]:
        raise Reject("public parameters are not the commitment's")
    if (vk["pcs"] != {"log_rate": pcs.LOG_RATE, "n_cols": pcs.N_COLS, "sigma_code": pcs.SIGMA_CODE}
            or vk["sigma_f"] != SIGMA_F):
        raise Reject("parameters differ from this verifier's")
    return vk, raw, cfg, Mdl.params_from_bytes(cfg, praw)


class Reject(Exception):
    """The proof does not show the claim."""


# ------------------------------------------------------------------------------------------ layout
@dataclass
class Layout:
    cfg: Mdl.Config
    n_prompt: int
    n_reply: int

    @property
    def T(self) -> int:
        return self.n_prompt + self.n_reply - 1

    def products(self) -> list[tuple[str, int, int]]:
        """(name, d_in, d_out) of each weight product, in the order of acts.bin."""
        d = self.cfg.n_embd
        out = []
        for layer in range(self.cfg.n_layer):
            pre = f"h.{layer}."
            out += [(pre + "attn", d, 3 * d), (pre + "proj", d, d), (pre + "fc", d, 4 * d), (pre + "mproj", 4 * d, d)]
        return out

    def acts_bytes(self) -> int:
        d, T = self.cfg.n_embd, self.T
        return 2 * T * d + 4 * T * sum(o for _, _, o in self.products()) + 4 * self.n_reply * self.cfg.vocab

    def queries(self, name: str) -> int:
        return SIGMA_F * (2 if name == "wte" else 1) + pcs.SIGMA_CODE


def acc_bound(d_in: int) -> int:
    return d_in * Mdl.ACT_B * Mdl.W_B


# ------------------------------------------------------------------------------------------ transcript
def seed0(commitment_id: str, vk_raw: bytes, prompt: list[int], reply: list[int], acts: bytes) -> bytes:
    h = hashlib.sha256(b"cvf-gpt2 transcript v1")
    h.update(commitment_id.encode() + b"\0")
    h.update(bytes.fromhex(sha(vk_raw)))
    for seq in (prompt, reply):
        h.update(len(seq).to_bytes(4, "little"))
        h.update(np.asarray(seq, dtype="<u4").tobytes())
    h.update(bytes.fromhex(sha(acts)))
    return h.digest()


def build_checks(lay: Layout, s0: bytes, prompt_reply: list[int], xq: dict, acc: dict, E, Pq):
    """For each matrix name: (C rows weights (Q x rows), sums [(q, pos weights over k, expected)]).
    xq and acc map a product name ('h.L.attn', ..., 'logits') to its integer arrays."""
    cfg = lay.cfg
    sh = {s.name: s for s in shapes(cfg)}
    T = lay.T
    out = {}

    def code_rows(name):
        return [F.challenges(s0, f"code/{name}/{i}".encode(), sh[name].rows) for i in range(pcs.SIGMA_CODE)]

    def pad(v, k):
        z = np.zeros(k, dtype=np.int64)
        z[:v.shape[0]] = v
        return z

    def product(name, mat, X, A, case_b):
        rows_w, sums = [], []
        k = sh[mat].k
        Xf, Af = F.to_field(X), F.to_field(A)
        for rep in range(SIGMA_F):
            rho = F.challenges(s0, f"rho/{name}/{rep}".encode(), X.shape[0])
            r = F.challenges(s0, f"r/{name}/{rep}".encode(), A.shape[1])
            expected = int(F.matmul_mod(rho[None, :], F.matmul_mod(Af, r[:, None]))[0, 0])
            a = F.matmul_mod(Xf.T, rho[:, None])[:, 0]  # X^T rho, over d_in
            if case_b:  # committed W^T: rows are d_out
                rows_w.append(r)
                sums.append((rep, pad(a, k), expected))
            else:
                rows_w.append(a)
                sums.append((rep, pad(r, k), expected))
        return rows_w, sums

    for layer in range(cfg.n_layer):
        for short in ("attn", "proj", "fc", "mproj"):
            name = f"h.{layer}.{short}"
            rows_w, sums = product(name, name, xq[name], acc[name], short == "mproj")
            out[name] = (np.stack(rows_w + code_rows(name)), sums)
    # logits: X_q (reply rows x d) times wte_q^T, committed as wte_q^T (d x vocab): case A
    rows_w, sums = product("logits", "wte", xq["logits"], acc["logits"], False)
    # embedding rows: sum_t rho_t <E_t, r> = sum_i r_i sum_v b_v wte_q^T[i, v], b_v = sum over t with token v
    tok = np.asarray(prompt_reply[:T], dtype=np.int64)
    for rep in range(SIGMA_F):
        rho = F.challenges(s0, f"rho/emb/{rep}".encode(), T)
        r = F.challenges(s0, f"r/emb/{rep}".encode(), cfg.n_embd)
        expected = int(F.matmul_mod(rho[None, :], F.matmul_mod(F.to_field(E), r[:, None]))[0, 0])
        b = np.zeros(sh["wte"].k, dtype=np.int64)
        np.add.at(b, tok, rho)
        b %= F.P
        rows_w.append(r)
        sums.append((SIGMA_F + rep, b, expected))
    out["wte"] = (np.stack(rows_w + code_rows("wte")), sums)
    rows_w, sums = [], []
    for rep in range(SIGMA_F):
        rho = F.challenges(s0, f"rho/pos/{rep}".encode(), T)
        r = F.challenges(s0, f"r/pos/{rep}".encode(), cfg.n_embd)
        expected = int(F.matmul_mod(rho[None, :], F.matmul_mod(F.to_field(Pq), r[:, None]))[0, 0])
        rows_w.append(r)
        sums.append((rep, pad(rho, sh["wpe"].k), expected))
    out["wpe"] = (np.stack(rows_w + code_rows("wpe")), sums)
    return out


def column_sets(cfg: Mdl.Config, s1: bytes) -> dict[str, np.ndarray]:
    return {s.name: F.distinct_indices(s1, f"cols/{s.index}".encode(), s.n, min(pcs.N_COLS, s.n))
            for s in shapes(cfg)}


# ------------------------------------------------------------------------------------------ prove
class Prover:
    def __init__(self, model_dir: Path, state: Path):
        self.cfg, self.qm, self.params = load_model(model_dir)
        pk = json.loads((state / PK_FILE).read_text())
        self.vk_raw = (state / VK_FILE).read_bytes()
        if sha(self.vk_raw) != pk["vk_sha256"]:
            raise SystemExit("cvf-gpt2: prover state is not this commitment's")
        if qweights_digest(self.cfg, self.qm) != pk["qweights_sha256"] or \
                file_digests(model_dir) != json.loads(self.vk_raw)["files"]:
            raise SystemExit(f"cvf-gpt2: {STOP_WEIGHTS}: the weights under the model directory are not the "
                             "committed ones")
        self.state = state
        self.wq = {k: v.astype(np.float64) for k, v in self.qm.items()}  # exact in BLAS: see model.py

    def _mm(self, record):
        def mm(name, xq):
            w = self.wq["wte"].T if name == "logits" else self.wq[name]  # a view: BLAS reads it transposed
            acc = xq @ w
            if record is not None:  # compact copies: |x_q| <= 2047, |acc| < 2^31
                record.setdefault(name, []).append((xq.astype(np.int16), acc.astype(np.int32)))
            return acc
        return mm

    def _emb(self, tokens, positions):
        return self.wq["wte"][tokens], self.wq["wpe"][positions]

    def generate(self, prompt: list[int], n_out: int) -> list[int]:
        fw = Mdl.Forward(self.cfg, self.params, self._mm(None), self._emb)
        acc, sx = fw.run(list(prompt), [len(prompt) - 1])
        out = Mdl.argmax_tokens(acc, sx, self.params["wte.s"])
        while len(out) < n_out:
            acc, sx = fw.run([out[-1]], [0])
            out += Mdl.argmax_tokens(acc, sx, self.params["wte.s"])
        return out

    def trace(self, prompt: list[int], reply: list[int]) -> dict:
        """The honest values of one request: E and P rows, and every product's input x_q and result acc."""
        cfg = self.cfg
        lay = Layout(cfg, len(prompt), len(reply))
        seq = list(prompt) + list(reply)
        rec: dict = {}
        fw = Mdl.Forward(cfg, self.params, self._mm(rec), self._emb)
        acc_l, sx = fw.run(seq[:lay.T], list(range(lay.n_prompt - 1, lay.T)))
        if Mdl.argmax_tokens(acc_l, sx, self.params["wte.s"]) != list(reply):
            raise SystemExit("cvf-gpt2: the reply is not this model's greedy reply (batch and step disagree)")
        tok = np.asarray(seq[:lay.T])
        return {"E": self.qm["wte"][tok].astype(np.int8), "P": self.qm["wpe"][np.arange(lay.T)].astype(np.int8),
                "xq": {n: v[0][0] for n, v in rec.items()}, "acc": {n: v[0][1] for n, v in rec.items()}}

    def finish(self, commitment_id: str, prompt: list[int], reply: list[int], tr: dict, out_dir: Path) -> dict:
        """Write acts.bin from the values in `tr` and pcs.bin: the commitment's answers to the checks those
        values call for (honest answers about the committed weights, whatever the values are)."""
        cfg = self.cfg
        lay = Layout(cfg, len(prompt), len(reply))
        seq = list(prompt) + list(reply)
        E, Pq, xq, acc = tr["E"], tr["P"], tr["xq"], tr["acc"]
        parts = [E.astype("<i1").tobytes(), Pq.astype("<i1").tobytes()]
        for name, _, _ in lay.products():
            parts.append(acc[name].astype("<i4").tobytes())
        parts.append(acc["logits"].astype("<i4").tobytes())
        acts = b"".join(parts)
        assert len(acts) == lay.acts_bytes()
        s0 = seed0(commitment_id, self.vk_raw, list(prompt), list(reply), acts)
        checks = build_checks(lay, s0, seq, xq, acc, E, Pq)
        answers, blobs = {}, []
        openers = {s.name: pcs.Opener(s, self.state, Mdl.committed_layout(cfg, s.name, self.qm[s.name])[2])
                   for s in shapes(cfg)}
        for s in shapes(cfg):
            answers[s.name] = openers[s.name].answer(checks[s.name][0])
            blobs.append(answers[s.name].astype("<u4").tobytes())
        s1 = hashlib.sha256(s0 + b"".join(blobs)).digest()
        cols = column_sets(cfg, s1)
        body = []
        for s in shapes(cfg):
            vals, paths = openers[s.name].open(cols[s.name])
            body += [answers[s.name].astype("<u4").tobytes(), vals.astype("<u4").tobytes(), b"".join(paths)]
        out_dir.mkdir(parents=True, exist_ok=False)
        (out_dir / "acts.bin").write_bytes(acts)
        (out_dir / "pcs.bin").write_bytes(b"".join(body))
        return {"parts": ["acts.bin", "pcs.bin"], "acts_bytes": len(acts),
                "pcs_bytes": (out_dir / "pcs.bin").stat().st_size}

    def prove(self, commitment_id: str, prompt: list[int], reply: list[int], out_dir: Path) -> dict:
        return self.finish(commitment_id, prompt, reply, self.trace(prompt, reply), out_dir)


# ------------------------------------------------------------------------------------------ verify
def verify(vk_path: Path, params_path: Path, commitment_id: str, prompt: list[int], reply: list[int],
           proof_dir: Path) -> str:
    """'ACCEPT' or raises Reject with the reason. Reads the two verifier files and the proof's two parts only."""
    vk, vk_raw, cfg, params = read_vk(vk_path, params_path, commitment_id)
    if not prompt or not reply:
        raise Reject("empty request or reply")
    if max(prompt + reply) >= cfg.vocab:
        raise Reject("token id outside the vocabulary")
    lay = Layout(cfg, len(prompt), len(reply))
    if lay.T > cfg.n_ctx:
        raise Reject("longer than the context window")
    acts_p, pcs_p = proof_dir / "acts.bin", proof_dir / "pcs.bin"
    if not acts_p.is_file() or not pcs_p.is_file():
        raise Reject("a part is missing")
    acts = acts_p.read_bytes()
    if len(acts) != lay.acts_bytes():
        raise Reject("acts.bin has the wrong length")
    d, T = cfg.n_embd, lay.T
    off = 0

    def take(count, dtype, width):
        nonlocal off
        a = np.frombuffer(acts, dtype=dtype, count=count, offset=off).reshape(-1, width)
        off += np.dtype(dtype).itemsize * count
        return a

    def in_range(a, bound):  # min and max, not abs: abs(-2^31) overflows int32 (a value -2^31 is a p-shift)
        return int(a.min()) >= -bound and int(a.max()) <= bound

    E, Pq = take(T * d, "<i1", d), take(T * d, "<i1", d)
    if not (in_range(E, Mdl.W_B) and in_range(Pq, Mdl.W_B)):
        raise Reject("an embedding value is out of range")
    acc = {}
    for name, d_in, d_out in lay.products():
        a = take(T * d_out, "<i4", d_out)
        if not in_range(a, acc_bound(d_in)):
            raise Reject(f"{name}: a product is out of range")
        acc[name] = a
    a = take(lay.n_reply * cfg.vocab, "<i4", cfg.vocab)
    if not in_range(a, acc_bound(d)):
        raise Reject("logits: a product is out of range")
    acc["logits"] = a
    xq: dict = {}

    def mm(name, x):
        xq[name] = x.astype(np.int16)  # |x| <= 2047 (quant_act clips)
        return acc[name].astype(np.float64)

    seq = list(prompt) + list(reply)
    fw = Mdl.Forward(cfg, params, mm, lambda tokens, positions: (E.astype(np.float64), Pq.astype(np.float64)))
    try:
        acc_l, sx = fw.run(seq[:T], list(range(lay.n_prompt - 1, T)))
    except Mdl.Inexact as e:
        raise Reject(f"recomputation left the exact range: {e}") from e
    got = Mdl.argmax_tokens(acc_l, sx, params["wte.s"])
    for i, (g, c) in enumerate(zip(got, reply)):
        if g != c:
            raise Reject(f"reply token {i} is not the greedy token")
    s0 = seed0(commitment_id, vk_raw, list(prompt), list(reply), acts)
    checks = build_checks(lay, s0, seq, xq, acc, E, Pq)
    body = pcs_p.read_bytes()
    pos, answers, opened = 0, {}, {}
    for s in shapes(cfg):
        q = lay.queries(s.name)
        t = min(pcs.N_COLS, s.n)
        sizes = (4 * q * s.k, 4 * t * s.rows, 32 * t * s.depth)
        if pos + sum(sizes) > len(body):
            raise Reject("pcs.bin is too short")
        W = np.frombuffer(body, dtype="<u4", count=q * s.k, offset=pos).astype(np.int64).reshape(q, s.k)
        pos += sizes[0]
        vals = np.frombuffer(body, dtype="<u4", count=t * s.rows, offset=pos).astype(np.int64).reshape(t, s.rows)
        pos += sizes[1]
        paths = [body[pos + 32 * s.depth * i: pos + 32 * s.depth * (i + 1)] for i in range(t)]
        pos += sizes[2]
        answers[s.name] = W
        opened[s.name] = (vals, paths)
    if pos != len(body):
        raise Reject("pcs.bin has the wrong length")
    s1 = hashlib.sha256(s0 + b"".join(answers[s.name].astype("<u4").tobytes() for s in shapes(cfg))).digest()
    cols = column_sets(cfg, s1)
    roots = {m["name"]: bytes.fromhex(m["root"]) for m in vk["matrices"]}
    for s in shapes(cfg):
        vals, paths = opened[s.name]
        if not pcs.check_paths(s, roots[s.name], cols[s.name], vals, paths):
            raise Reject(f"{s.name}: a column is not the committed one")
        C, sums = checks[s.name]
        why = pcs.check_answers(s, C, answers[s.name], cols[s.name], vals, sums)
        if why:
            raise Reject(f"{s.name}: {why}")
    return "ACCEPT"
