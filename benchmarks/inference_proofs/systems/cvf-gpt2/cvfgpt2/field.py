"""Arithmetic in the BabyBear field F_p, p = 15 * 2^27 + 1, on numpy int64 arrays.

Values are kept in [0, p). A product of two values is below 2^62, so it fits int64 before reduction.
`ntt` is a radix-2 transform along the last axis; `matmul_mod` multiplies matrices mod p exactly with
float64 BLAS on 16-bit limbs (every partial sum stays below 2^53).
"""
from __future__ import annotations

import hashlib

import numpy as np

P = 2013265921  # 15 * 2^27 + 1
GEN = 31  # a generator of the multiplicative group of F_p
TWO_ADICITY = 27
HALF = (P - 1) // 2


def root_of_unity(n: int) -> int:
    """A primitive n-th root of unity, n a power of two not above 2^27."""
    if n < 1 or n & (n - 1) or n > 1 << TWO_ADICITY:
        raise ValueError(f"no root of unity of order {n}")
    return pow(GEN, (P - 1) // n, P)


def to_field(a) -> np.ndarray:
    """Signed integers (any int or integer-valued float array) to [0, p)."""
    return np.mod(np.asarray(a, dtype=np.int64), P)


def to_signed(a: np.ndarray) -> np.ndarray:
    """[0, p) to the representative in [-(p-1)/2, (p-1)/2]."""
    a = np.asarray(a, dtype=np.int64)
    return np.where(a > HALF, a - P, a)


_BITREV: dict[int, np.ndarray] = {}
_TW: dict[tuple[int, bool], list[np.ndarray]] = {}


def _bitrev(n: int) -> np.ndarray:
    if n not in _BITREV:
        bits = n.bit_length() - 1
        idx = np.arange(n, dtype=np.int64)
        rev = np.zeros(n, dtype=np.int64)
        for b in range(bits):
            rev |= ((idx >> b) & 1) << (bits - 1 - b)
        _BITREV[n] = rev
    return _BITREV[n]


def _powers(w: int, m: int) -> np.ndarray:
    out = np.empty(m, dtype=np.int64)
    x = 1
    for i in range(m):
        out[i] = x
        x = x * w % P
    return out


def _twiddles(n: int, inverse: bool) -> list[np.ndarray]:
    key = (n, inverse)
    if key not in _TW:
        stages, m = [], 1
        while m < n:
            w = root_of_unity(2 * m)
            if inverse:
                w = pow(w, P - 2, P)
            stages.append(_powers(w, m))
            m *= 2
        _TW[key] = stages
    return _TW[key]


def ntt(a: np.ndarray, inverse: bool = False) -> np.ndarray:
    """Evaluations at w^0..w^(n-1) of the polynomials whose coefficients are the last axis (forward), or
    the coefficients from such evaluations (inverse). n is the length of the last axis, a power of two."""
    a = np.asarray(a, dtype=np.int64)
    shape = a.shape
    n = shape[-1]
    if n == 1:
        return a.copy()
    x = a.reshape(-1, n)[:, _bitrev(n)]
    m = 1
    for tw in _twiddles(n, inverse):
        x = x.reshape(x.shape[0], n // (2 * m), 2, m)
        u = x[:, :, 0, :]
        v = x[:, :, 1, :] * tw % P
        s = u + v
        s -= P * (s >= P)
        d = u - v
        d += P * (d < 0)
        x = np.stack((s, d), axis=2).reshape(-1, n)
        m *= 2
    if inverse:
        x = x * pow(n, P - 2, P) % P
    return x.reshape(shape)


def coset_powers(shift: int, k: int) -> np.ndarray:
    return _powers(shift % P, k)


def coset_eval(coef: np.ndarray, n: int, shift: int = GEN) -> np.ndarray:
    """Evaluations at shift * w_n^j (j < n) of polynomials with k <= n coefficients (last axis)."""
    coef = np.asarray(coef, dtype=np.int64)
    k = coef.shape[-1]
    scaled = coef * coset_powers(shift, k) % P
    pad = np.zeros(coef.shape[:-1] + (n,), dtype=np.int64)
    pad[..., :k] = scaled
    return ntt(pad)


def matmul_mod(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """(a @ b) mod p for field matrices a (m, r) and b (r, n), r below 2^20, exactly."""
    a = np.asarray(a, dtype=np.int64)
    b = np.asarray(b, dtype=np.int64)
    r = a.shape[-1]
    if r >= 1 << 20:
        raise ValueError("inner dimension too large for exact float64 limbs")
    # 16-bit limbs: a limb product is below 2^32 and a sum of r of them below 2^52.
    a0 = (a & 0xFFFF).astype(np.float64)
    a1 = (a >> 16).astype(np.float64)
    b0 = (b & 0xFFFF).astype(np.float64)
    b1 = (b >> 16).astype(np.float64)

    def part(x, y):
        return np.mod((x @ y).astype(np.int64), P)

    c00, c01, c10, c11 = part(a0, b0), part(a0, b1), part(a1, b0), part(a1, b1)
    s16 = (1 << 16) % P
    s32 = (1 << 32) % P
    return (c00 + (c01 + c10) % P * s16 + c11 * s32) % P


def challenge_stream(seed: bytes, label: bytes):
    """An unbounded stream of uniform field elements from SHA-256 in counter mode (rejection sampling on
    31-bit words)."""
    counter = 0
    while True:
        block = hashlib.sha256(b"cvf-gpt2 fs stream v1" + seed + label + counter.to_bytes(8, "little")).digest()
        counter += 1
        for i in range(0, 32, 4):
            x = int.from_bytes(block[i:i + 4], "little") & 0x7FFFFFFF
            if x < P:
                yield x


def challenges(seed: bytes, label: bytes, count: int) -> np.ndarray:
    out = np.empty(count, dtype=np.int64)
    it = challenge_stream(seed, label)
    for i in range(count):
        out[i] = next(it)
    return out


def distinct_indices(seed: bytes, label: bytes, n: int, t: int) -> np.ndarray:
    """t distinct indices in [0, n), n a power of two, sampled from the stream without replacement."""
    if t > n:
        raise ValueError("more indices than columns")
    seen: set[int] = set()
    order: list[int] = []
    counter = 0
    mask = n - 1
    while len(order) < t:
        block = hashlib.sha256(b"cvf-gpt2 fs index v1" + seed + label + counter.to_bytes(8, "little")).digest()
        counter += 1
        for i in range(0, 32, 4):
            x = int.from_bytes(block[i:i + 4], "little") & mask
            if x not in seen:
                seen.add(x)
                order.append(x)
                if len(order) == t:
                    break
    return np.array(sorted(order), dtype=np.int64)
