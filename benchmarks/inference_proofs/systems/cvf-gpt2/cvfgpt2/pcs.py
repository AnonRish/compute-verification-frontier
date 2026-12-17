"""A Ligero/Brakedown-style commitment to integer matrices, with linear queries checked at random columns.

A matrix M (rows x width, small integers) is committed row by row: each row, padded with zeros to k (the
next power of two), is read as the values on the subgroup H_k = <w_k> of a polynomial of degree < k; the
row's codeword is that polynomial's values on the coset L = GEN * <w_n>, n = 4k (rate 1/4). The commitment
is the SHA-256 Merkle root over the n columns of the codeword matrix U (each leaf hashes the matrix index,
the column index and the column's values).

A query has row weights c (one per row) and position weights r (one per position): its value is
c^T M r. The prover sends w = the coefficients of sum_i c_i * f_i (f_i the polynomial of row i). The
verifier checks (a) sum_j r_j * w(h_j) == the value it expects (h_j the points of H_k), and (b) at each
opened column x: w(x) == sum_i c_i * U[i, x], with U's columns authenticated by Merkle paths. When U is
the encoding of M, a w that is not the true combination is a different polynomial of degree < k, so it
agrees with the true one on fewer than k of the n = 4k points of L, and t distinct random columns all
land there with probability below 4^-t. Code-test queries (uniform random c, no sum check) are kept as in
Ligero so that the column checks also bind a commitment that was not made by `commit`.
Nothing here is hiding: the scheme is used where the values it binds are not secret (see ../README.md).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import field as F

DOMAIN = b"cvf-gpt2 pcs v1"
LOG_RATE = 2
N_COLS = 309
SIGMA_CODE = 10


def next_pow2(x: int) -> int:
    return 1 << max(0, (x - 1).bit_length())


def H(*parts: bytes) -> bytes:
    h = hashlib.sha256()
    for p in parts:
        h.update(p)
    return h.digest()


def leaf_prefix(index: int, col: int) -> bytes:
    return DOMAIN + b"leaf" + index.to_bytes(4, "little") + col.to_bytes(4, "little")


def leaf_hash(index: int, col: int, values: np.ndarray) -> bytes:
    return H(leaf_prefix(index, col), np.ascontiguousarray(values, dtype="<u4").tobytes())


def node_hash(left: bytes, right: bytes) -> bytes:
    return H(DOMAIN, b"node", left, right)


@dataclass
class Shape:
    """The public shape of one committed matrix."""
    index: int
    name: str
    rows: int
    width: int

    @property
    def k(self) -> int:
        return next_pow2(self.width)

    @property
    def n(self) -> int:
        return self.k << LOG_RATE

    @property
    def depth(self) -> int:
        return self.n.bit_length() - 1


def points(shape: Shape, xs: np.ndarray) -> np.ndarray:
    """The evaluation points GEN * w_n^x of columns xs."""
    w = F.root_of_unity(shape.n)
    return np.array([F.GEN * pow(w, int(x), F.P) % F.P for x in xs], dtype=np.int64)


def small_matmul_mod(S: np.ndarray, B: np.ndarray) -> np.ndarray:
    """(S @ B) mod p for a signed integer matrix S with |S| < 2^8 and field matrix B, exactly: B is split
    into 16-bit limbs, so every partial sum is below 2^8 * 2^16 * inner < 2^53."""
    S = np.asarray(S, dtype=np.float64)
    B = np.asarray(B, dtype=np.int64)
    if S.shape[-1] >= 1 << 28:
        raise ValueError("inner dimension too large")
    lo = np.mod((S @ (B & 0xFFFF).astype(np.float64)).astype(np.int64), F.P)
    hi = np.mod((S @ (B >> 16).astype(np.float64)).astype(np.int64), F.P)
    return (lo + hi * ((1 << 16) % F.P)) % F.P


def pow_vec(a: np.ndarray, e: int) -> np.ndarray:
    a = np.asarray(a, dtype=np.int64) % F.P
    out = np.ones_like(a)
    while e:
        if e & 1:
            out = out * a % F.P
        a = a * a % F.P
        e >>= 1
    return out


def inv_vec(a: np.ndarray, m: int = 64) -> np.ndarray:
    """Elementwise inverses mod p (no zeros), by Montgomery's trick over m interleaved blocks."""
    a = np.asarray(a, dtype=np.int64)
    flat = a.ravel() % F.P
    if (flat == 0).any():
        raise ZeroDivisionError("zero has no inverse")
    pad = (-flat.size) % m
    x = np.concatenate([flat, np.ones(pad, dtype=np.int64)]).reshape(m, -1)
    pref = np.empty_like(x)
    acc = np.ones(x.shape[1], dtype=np.int64)
    for i in range(m):
        acc = acc * x[i] % F.P
        pref[i] = acc
    inv = pow_vec(acc, F.P - 2)
    out = np.empty_like(x)
    for i in range(m - 1, 0, -1):
        out[i] = inv * pref[i - 1] % F.P
        inv = inv * x[i] % F.P
    out[0] = inv
    return out.ravel()[:flat.size].reshape(a.shape)


def lagrange_at(shape: Shape, xs: np.ndarray) -> np.ndarray:
    """(width x t) values L_l(x) of the Lagrange basis of H_k at the points of columns xs, l < width:
    L_l(x) = (x^k - 1) w^l / (k (x - w^l))."""
    k, width = shape.k, shape.width
    pts = points(shape, xs)
    wl = F.coset_powers(F.root_of_unity(k), width)
    diff = (pts[None, :] - wl[:, None]) % F.P
    zk = (pow_vec(pts, k) - 1) % F.P * pow(k, F.P - 2, F.P) % F.P
    return inv_vec(diff) * wl[:, None] % F.P * zk[None, :] % F.P


def _chunk_rows(rows: int, n: int) -> int:
    return max(1, min(rows, (1 << 23) // n))


def commit_matrix(shape: Shape, M: np.ndarray, out_dir: Path) -> bytes:
    """Encode M (rows x width, |M| < 2^8), write its Merkle tree under out_dir and return the root. Rows are
    encoded in chunks; each column's leaf hash is fed chunk by chunk, so the codeword is never held whole."""
    rows, width, k, n = shape.rows, shape.width, shape.k, shape.n
    if M.shape != (rows, width):
        raise ValueError(f"{shape.name}: shape {M.shape} is not {(rows, width)}")
    out_dir.mkdir(parents=True, exist_ok=True)
    hashers = [hashlib.sha256(leaf_prefix(shape.index, x)) for x in range(n)]
    step = _chunk_rows(rows, n)
    for r0 in range(0, rows, step):
        r1 = min(rows, r0 + step)
        msg = np.zeros((r1 - r0, k), dtype=np.int64)
        msg[:, :width] = F.to_field(M[r0:r1])
        cols = np.ascontiguousarray(F.coset_eval(F.ntt(msg, inverse=True), n).T, dtype="<u4")  # (n, chunk)
        for x in range(n):
            hashers[x].update(cols[x].tobytes())
    level = [h.digest() for h in hashers]
    levels = [b"".join(level)]
    while len(level) > 1:
        level = [node_hash(level[i], level[i + 1]) for i in range(0, len(level), 2)]
        levels.append(b"".join(level))
    (out_dir / f"m{shape.index:03d}.tree.bin").write_bytes(b"".join(levels))
    return level[0]


class Opener:
    """The prover's handle on one committed matrix: its Merkle tree and the integer matrix itself."""

    def __init__(self, shape: Shape, state_dir: Path, M: np.ndarray):
        self.shape = shape
        if M.shape != (shape.rows, shape.width):
            raise ValueError(f"{shape.name}: shape {M.shape}")
        self.M = np.asarray(M)  # int8 codes; converted per product (small_matmul_mod)
        if self.M.dtype != np.int8:
            raise ValueError(f"{shape.name}: committed matrices are int8")
        tree = (state_dir / f"m{shape.index:03d}.tree.bin").read_bytes()
        if len(tree) != 32 * (2 * shape.n - 1):
            raise ValueError(f"{shape.name}: tree file has the wrong length")
        self.levels, off, width = [], 0, shape.n
        while width >= 1:
            self.levels.append(tree[off:off + 32 * width])
            off += 32 * width
            width //= 2
        self.root = self.levels[-1]

    def answer(self, C: np.ndarray) -> np.ndarray:
        """The coefficients (Q x k) of the row combinations sum_i C[q, i] f_i: the inverse NTT of C M."""
        CM = small_matmul_mod(self.M.T, np.asarray(C, dtype=np.int64).T).T  # (Q, width)
        pad = np.zeros((CM.shape[0], self.shape.k), dtype=np.int64)
        pad[:, :self.shape.width] = CM
        return F.ntt(pad, inverse=True)

    def open(self, xs: np.ndarray) -> tuple[np.ndarray, list[bytes]]:
        """The codeword columns at xs (t x rows) and their Merkle paths."""
        values = small_matmul_mod(self.M, lagrange_at(self.shape, xs)).T
        paths = []
        for x in xs:
            x = int(x)
            sib = []
            for lev in range(self.shape.depth):
                j = (x >> lev) ^ 1
                sib.append(self.levels[lev][32 * j:32 * j + 32])
            paths.append(b"".join(sib))
        return np.ascontiguousarray(values), paths


def check_paths(shape: Shape, root: bytes, xs: np.ndarray, values: np.ndarray, paths: list[bytes]) -> bool:
    for x, vals, path in zip(xs, values, paths):
        x = int(x)
        h = leaf_hash(shape.index, x, vals)
        for lev in range(shape.depth):
            s = path[32 * lev:32 * lev + 32]
            h = node_hash(h, s) if (x >> lev) & 1 == 0 else node_hash(s, h)
        if h != root:
            return False
    return True


def check_answers(shape: Shape, C: np.ndarray, W: np.ndarray, xs: np.ndarray, values: np.ndarray,
                  sums: list[tuple[int, np.ndarray, int]]) -> str | None:
    """None if every check passes, else the first failure. C (Q x rows) row weights, W (Q x k) answers,
    values (t x rows) the opened columns at xs, sums [(query index, position weights over k, expected)]."""
    if W.shape != (C.shape[0], shape.k) or values.shape != (xs.shape[0], shape.rows):
        return "answer shape"
    if (W < 0).any() or (W >= F.P).any() or (values < 0).any() or (values >= F.P).any():
        return "value not below p"
    at_cols = F.coset_eval(W, shape.n)[:, xs]  # (Q, t)
    combined = F.matmul_mod(C, values.T)  # (Q, t)
    if not np.array_equal(at_cols, combined):
        return "column check"
    for q, r, expected in sums:
        on_h = F.ntt(W[q])
        if int(F.matmul_mod(on_h[None, :], r[:, None])[0, 0]) != expected % F.P:
            return "sum check"
    return None
