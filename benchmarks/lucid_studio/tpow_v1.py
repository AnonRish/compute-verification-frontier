"""TPoW-v1 on a CPU, written from Lucid Computing's SPEC.md alone (autoresearch-challenge-tpow `7a440d1`).

No upstream code is copied or imported: the PRG, requantisation, model generation, rows, units and digests below
are restated from the specification's text (sections 2-5). The upstream known-answer vectors, vendored in
`vectors/` with their SHA-256 (recorded in `vectors/pins.json`), are the check: `python -I tpow_v1.py check` must match
every field of `tpow-v1.json` and `tpow-tiny.json` bit for bit.

Integer exactness. Products of two int8 values are at most 2^14 in size, and SPEC section 2 bounds every
accumulator by max(e, d) * 128^2 < 2^31. Every partial sum is an integer below 2^53 in size, so a float64 matrix
product is exact whatever order the BLAS library sums in; the result is converted back to int64 and checked to be
integral. This is a verifier's reference, not a fast solver.
"""
from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

TAG_PRG, TAG_DIGEST = b"tpow/v1P", b"tpow/v1D"
K_MUL = 0x9E3779B1
STREAM_W, STREAM_B, STREAM_X = 0x57000000, 0x42000000, 0x58000000
HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Params:
    name: str
    d: int
    L: int
    e: int
    h: int
    m: int

    def __post_init__(self):
        ok = (self.d > 0 and self.e > 0 and self.h > 0 and self.m > 0 and self.e % 32 == 0 and self.d % 64 == 0
              and self.e % 64 == 0 and self.h % 16 == 0 and max(self.e, self.d) < 1 << 17 and self.L + 2 <= 1 << 24)
        if not ok:
            raise ValueError(f"invalid TPoW parameters: {self}")

    def shape(self, l: int) -> tuple[int, int]:
        if l == 0:
            return self.d, self.e
        if 1 <= l <= self.L:
            return self.d, self.d
        if l == self.L + 1:
            return self.h, self.d
        raise ValueError(f"no layer {l}")

    @property
    def ops_row(self) -> int:
        return 2 * (self.d * self.e + self.L * self.d * self.d + self.h * self.d)

    @property
    def ops_unit(self) -> int:
        return self.m * self.ops_row

    @property
    def blocks_per_unit(self) -> int:
        return self.m * (self.e // 32)

    @property
    def u_max(self) -> int:
        return (1 << 64) // self.blocks_per_unit


TPOW_V1 = Params("tpow-v1", 4096, 4, 64, 32, 16)
TPOW_TINY = Params("tpow-tiny", 256, 2, 64, 32, 4)


def le32(x: int) -> bytes:
    return x.to_bytes(4, "little")


def le64(x: int) -> bytes:
    return x.to_bytes(8, "little")


def block(seed: bytes, stream: int, ctr: int) -> bytes:
    """SPEC 3.1: H("tpow/v1P" || seed || le32(stream) || le64(ctr)), a 52-byte message."""
    if len(seed) != 32 or not 0 <= ctr < 1 << 64 or not 0 <= stream < 1 << 32:
        raise ValueError("bad PRG input")
    return hashlib.sha256(TAG_PRG + seed + le32(stream) + le64(ctr)).digest()


def stream_bytes(seed: bytes, stream: int, start: int, n: int) -> bytes:
    """Bytes [start, start + n) of S(seed, stream)."""
    b0, b1 = start // 32, (start + n + 31) // 32
    base = hashlib.sha256(TAG_PRG + seed + le32(stream))
    out = bytearray()
    for c in range(b0, b1):
        h = base.copy(); h.update(le64(c)); out += h.digest()
    off = start - 32 * b0
    return bytes(out[off: off + n])


def int8(buf: bytes) -> np.ndarray:
    return np.frombuffer(buf, dtype=np.int8)


def q(c: np.ndarray, b: np.ndarray) -> np.ndarray:
    """SPEC 3.2: int8(((u32(c) + b) * K mod 2^32) >> 24)."""
    v = (c.astype(np.int64) & 0xFFFFFFFF).astype(np.uint64)
    v = (v + b.astype(np.uint64)) & np.uint64(0xFFFFFFFF)
    v = (v * np.uint64(K_MUL)) & np.uint64(0xFFFFFFFF)
    return (v >> np.uint64(24)).astype(np.uint8).view(np.int8)


class Model:
    """SPEC 4: weights and biases of every layer for one seed."""

    def __init__(self, p: Params, seed: bytes):
        self.p, self.seed = p, seed
        self.W, self.b = [], []
        for l in range(p.L + 2):
            out, inn = p.shape(l)
            self.W.append(int8(stream_bytes(seed, STREAM_W | l, 0, out * inn)).reshape(out, inn))
            braw = stream_bytes(seed, STREAM_B | l, 0, 4 * out)
            self.b.append(np.frombuffer(braw, dtype="<u4").astype(np.uint32))

    def inputs(self, g0: int, rows: int) -> np.ndarray:
        e = self.p.e
        return int8(stream_bytes(self.seed, STREAM_X, g0 * e, rows * e)).reshape(rows, e)

    def forward(self, x0: np.ndarray, keep: bool = False):
        x, acts = x0, []
        for l in range(self.p.L + 2):
            c = x.astype(np.float64) @ self.W[l].astype(np.float64).T
            ci = np.rint(c).astype(np.int64)
            if not np.array_equal(ci.astype(np.float64), c) or np.abs(ci).max(initial=0) >= 1 << 31:
                raise ArithmeticError("accumulator not exact or out of int32 range")
            x = q(ci, self.b[l][None, :])
            if keep:
                acts.append(x)
        return x, acts

    def digest(self, u: int, y: np.ndarray | None = None) -> bytes:
        """SPEC 5: D_u = H("tpow/v1D" || seed || le64(u) || enc(y_um) || ... )[0..16)."""
        p = self.p
        if not 0 <= u < p.u_max:
            raise ValueError(f"unit {u} is not below U_max = {p.u_max}")
        if y is None:
            y, _ = self.forward(self.inputs(u * p.m, p.m))
        return hashlib.sha256(TAG_DIGEST + self.seed + le64(u) + y.astype(np.int8).tobytes()).digest()[:16]

    def digests(self, units: list[int]) -> dict[int, bytes]:
        """Several units at once: one matrix product per layer over all their rows."""
        p = self.p
        for u in units:
            if not 0 <= u < p.u_max:
                raise ValueError(f"unit {u} is not below U_max = {p.u_max}")
        x0 = np.vstack([self.inputs(u * p.m, p.m) for u in units])
        y, _ = self.forward(x0)
        return {u: self.digest(u, y[i * p.m:(i + 1) * p.m]) for i, u in enumerate(units)}


def params_of(vec: dict) -> Params:
    v = vec["params"]
    p = Params(vec["function"], v["d"], v["hidden_layers"], v["e"], v["h"], v["m"])
    return p


def check_vector(vec: dict) -> dict:
    """Every field of one upstream vector file against this implementation. Returns {field: bool}."""
    p = params_of(vec)
    seed = bytes.fromhex(vec["seed"])
    M = Model(p, seed)
    res = {"params": p.ops_unit == vec["ops_per_unit"]}
    for lay in vec["layers"]:
        l = lay["layer"]
        out, inn = p.shape(l)
        W, b = M.W[l], M.b[l]
        res[f"layer{l}"] = all([
            (out, inn) == (lay["out"], lay["in"]),
            block(seed, STREAM_W | l, 0).hex() == lay["w_prg_block0"],
            block(seed, STREAM_B | l, 0).hex() == lay["b_prg_block0"],
            W.reshape(-1)[:16].astype(np.uint8).tobytes().hex() == lay["w_first16"],
            int(W[0].astype(np.int64).sum()) == lay["w_row0_sum"],
            [int(x) for x in b[:4]] == lay["b_first4"]])
    res["x_prg_block0"] = block(seed, STREAM_X, 0).hex() == vec["x_prg_block0"]
    x0 = M.inputs(0, p.m)
    res["unit0_row0_x0"] = x0[0].astype(np.uint8).tobytes().hex() == vec["unit0_row0_x0"]
    y, acts = M.forward(x0, keep=True)
    res["unit0_row0_activations_first16"] = (
        [a[0, :16].astype(np.uint8).tobytes().hex() for a in acts] == vec["unit0_row0_activations_first16"])
    res["unit0_y"] = y.astype(np.uint8).tobytes().hex() == vec["unit0_y"]
    got = M.digests([x["unit"] for x in vec["digests"]])
    res["digests"] = all(got[x["unit"]].hex() == x["digest"] for x in vec["digests"])
    res["digest_count"] = len(vec["digests"])
    bad = [u for u in (p.u_max, p.u_max + 1)]
    try:
        M.digest(bad[0]); res["rejects_u_max"] = False
    except ValueError:
        res["rejects_u_max"] = True
    return res


def vector_pins() -> dict:
    return json.loads((HERE / "vectors" / "pins.json").read_text(encoding="utf-8"))


def load_vector(name: str) -> dict:
    raw = (HERE / "vectors" / name).read_bytes()
    want = vector_pins()["files"][name]["sha256"]
    got = hashlib.sha256(raw).hexdigest()
    if got != want:
        raise SystemExit(f"vectors/{name}: sha256 {got} is not the pinned {want}")
    return json.loads(raw)


def main(argv: list[str]) -> int:
    if argv[:1] != ["check"]:
        print(__doc__.split("\n\n")[0]); print("usage: python -I tpow_v1.py check [--out JSON]"); return 2
    out = None
    if "--out" in argv:
        out = Path(argv[argv.index("--out") + 1])
    import platform
    import time
    t0 = time.time()
    doc = {"schema": "cvf.lucid-studio.tpow-vectors/1", "pins": vector_pins(), "results": {}}
    ok = True
    for name in ("tpow-tiny.json", "tpow-v1.json"):
        r = check_vector(load_vector(name))
        doc["results"][name] = r
        ok &= all(v for k, v in r.items() if k != "digest_count")
        print(name, "PASS" if all(v for k, v in r.items() if k != "digest_count") else f"FAIL {r}", flush=True)
    import subprocess
    def git(*a):
        try:
            return subprocess.run(["git", "-C", str(HERE), *a], capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    commit = git("rev-parse", "HEAD") or "unavailable"
    doc.update({"commit": commit, "working_tree_dirty": bool(git("status", "--porcelain")),
                "tag": f"[MEASURED_CPU:{platform.processor() or platform.machine()}:{commit[:7]}]"})
    doc.update({"all_bit_exact": ok, "platform": platform.platform(), "processor": platform.processor(),
                "python": platform.python_version(), "numpy": np.__version__,
                "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "wall_s": round(time.time() - t0, 1)})
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
