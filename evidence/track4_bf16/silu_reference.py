"""Independent CPU model of the bf16 SiLU table (Step 4.1). [SIMULATED_ONLY]

    python silu_reference.py OUT_JSON [--table-bin DUMP]        (Windows Python 3.12, mpmath)

1. A Python port, in exact integers, of the Lean definitions in
   packages/zk-research/lean/ZkResearch/Bf16.lean (taylor, expBounds, expEncl, numK, encl, rne,
   rnMag, siluTable, okAt, checkCode). With --table-bin (the safetensors file that
   `cvf-bf16 dump-table` writes) the port is compared with the binary's table entry by entry.
2. An independent reference: silu(x) = x / (1 + exp(-x)) evaluated with mpmath at 400 bits for
   every finite bf16 input, rounded to the nearest bf16 value (ties to even, with the subnormal
   range), compared with the table (correct-rounding mismatches).
3. The ratio |t - silu(x)| / (2^-8 |silu(x)| + 2^-120) over all finite codes (mpmath, 400 bits):
   the maximum, where it is attained, and a histogram. This is the "tightness" the Lean theorem
   bounds by rho (`checkCode RHO_N RHO_D`).
Nothing here is a proof; the Lean kernel check is. This is a cross-check of the same numbers.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

import mpmath

CODES = 65536
DEG = 11


def sgn(c): return c // 32768 % 2
def ef(c): return c // 128 % 256
def mf(c): return c % 128
def is_nan(c): return ef(c) == 255 and mf(c) != 0
def is_fin(c): return ef(c) != 255
def mag_u(c): return mf(c) if ef(c) == 0 else (128 + mf(c)) * 2 ** (ef(c) - 1)


def taylor(a, b, n):
    p, q = 1, 1
    for i in range(n):
        p, q = p * b * (i + 1) + a ** (i + 1), q * b * (i + 1)
    return p, q


def exp_bounds(a, b):
    p, q = taylor(a, b, DEG)
    N = DEG + 1
    return p, q, p * b * N * N + a ** N * (N + 1), q * b * N * N


def exp_encl(a, k):
    s = max(0, 9 - k)
    lp, lq, hp, hq = exp_bounds(a, 2 ** (k + s))
    e = 2 ** s
    return lp ** e, lq ** e, hp ** e, hq ** e


def num_k(c):
    return (mf(c), 133) if ef(c) == 0 else (128 + mf(c), 134 - ef(c))


def encl(c):
    if mag_u(c) == 0:
        return 0, 1, 0, 1
    if ef(c) <= 133:
        a, k = num_k(c)
        lp, lq, hp, hq = exp_encl(a, k)
        if sgn(c) == 0:
            return a * lp, 2 ** k * (lp + lq), a * hp, 2 ** k * (hp + hq)
        return a * hq, 2 ** k * (hq + hp), a * lq, 2 ** k * (lq + lp)
    m = mag_u(c)
    if sgn(c) == 0:
        return m ** 4, 2 ** 133 * (m ** 3 + 6 * 2 ** 399), m, 2 ** 133
    return 0, 1, 1, 2 ** 130


def rne(p, q):
    f, r = divmod(p, q)
    return f + 1 if (2 * r > q or (2 * r == q and f % 2 == 1)) else f


def log2(n):
    return n.bit_length() - 1 if n > 0 else 0


def rn_mag(p, q):
    P = p * 2 ** 133
    f = P // q
    if f < 256:
        return rne(P, q)
    L = log2(f)
    return (L - 7) * 128 + rne(P, q * 2 ** (L - 7))


def silu_table(c):
    if is_nan(c):
        return 0x7FC0
    if c == 0x7F80:
        return 0x7F80
    if c == 0xFF80:
        return 0x8000
    p, q, _, _ = encl(c)
    return sgn(c) * 32768 + min(rn_mag(p, q), 0x7F80)


def ok_at(rn, rd, tm, p, q):
    L, R = tm * q, p * 2 ** 133
    return rd * abs(R - L) <= rn * (p * 2 ** 125 + q * 2 ** 13)


def check_code(rn, rd, c):
    if not is_fin(c):
        return True
    lp, lq, hp, hq = encl(c)
    t = silu_table(c)
    return (lq > 0 and hq > 0 and is_fin(t) and (mag_u(t) == 0 or sgn(t) == sgn(c))
            and ok_at(rn, rd, mag_u(t), lp, lq) and ok_at(rn, rd, mag_u(t), hp, hq))


# ---------------------------------------------------------------- mpmath reference

def val(c):
    """Exact value of a finite code as an mpmath number (exact: <= 8 significant bits)."""
    v = mpmath.mpf(mag_u(c)) * mpmath.mpf(2) ** -133
    return -v if sgn(c) else v


def silu_mp(x):
    return x / (1 + mpmath.exp(-x))


def rn_bf16_mag(v):
    """Nearest positive bf16 magnitude code to v >= 0 (ties to even), saturating at 0x7F80.
    v given as mpf at high precision; ties cannot occur for transcendental values."""
    if v == 0:
        return 0
    V = v * mpmath.mpf(2) ** 133          # units of 2^-133
    f = int(mpmath.floor(V))
    if f < 256:
        lo, frac = f, V - f
        code = lo + (1 if frac > mpmath.mpf("0.5") or (frac == mpmath.mpf("0.5") and lo % 2) else 0)
        return code
    L = f.bit_length() - 1
    unit = mpmath.mpf(2) ** (L - 7)
    W = V / unit
    w = int(mpmath.floor(W))
    frac = W - w
    r = w + (1 if frac > mpmath.mpf("0.5") or (frac == mpmath.mpf("0.5") and w % 2) else 0)
    return min((L - 7) * 128 + r, 0x7F80)


def read_dump(path: Path) -> list[int]:
    b = path.read_bytes()
    n = struct.unpack("<Q", b[:8])[0]
    header = json.loads(b[8:8 + n])
    data = b[8 + n:]
    info = header["table"]
    assert info["shape"] == [CODES] and len(data) == 2 * CODES, (info, len(data))
    return [int.from_bytes(data[2 * i:2 * i + 2], "little") for i in range(CODES)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--table-bin", type=Path)
    a = ap.parse_args()
    mpmath.mp.prec = 400
    port = [silu_table(c) for c in range(CODES)]
    doc: dict = {"tag": "[SIMULATED_ONLY] CPU model (exact-integer port of the Lean definitions + mpmath 400-bit "
                        "reference); not a proof and not a GPU measurement"}
    if a.table_bin:
        dump = read_dump(a.table_bin)
        diff = [c for c in range(CODES) if dump[c] != port[c]]
        doc["dump_table"] = {"path": str(a.table_bin), "sha256": hashlib.sha256(a.table_bin.read_bytes()).hexdigest(),
                             "entries_differing_from_python_port": len(diff), "first_diffs": diff[:20]}
    doc["checker_rho_1_python"] = sum(not check_code(1, 1, c) for c in range(CODES))
    # the rho the Lean kernel check uses (ZkReal: RHO_N / RHO_D = 996104 / 1000000)
    fails = [c for c in range(CODES) if not check_code(996104, 1000000, c)]
    doc["checker_rho_0.996104_python_failures"] = len(fails)
    doc["checker_rho_0.996104_python_first_failures"] = fails[:20]
    # the attained lower bracket at 0x3C00 (ZkReal: ratio >= 996103 / 1000000 at that code)
    lp, lq, _, _ = encl(0x3C00)
    tm = mag_u(silu_table(0x3C00))
    doc["lower_bracket_0x3C00_rho_0.996103_python"] = bool(
        tm * lq <= lp * 2 ** 133 and
        1000000 * (lp * 2 ** 133 - tm * lq) >= 996103 * (lp * 2 ** 125 + lq * 2 ** 13))
    ratios = []
    mism = []
    worst = (mpmath.mpf(0), None)
    hist = {}
    eta = mpmath.mpf(2) ** -120
    u = mpmath.mpf(2) ** -8
    for c in range(CODES):
        if not is_fin(c):
            continue
        x = val(c)
        s = silu_mp(x)
        ref = rn_bf16_mag(abs(s))
        ref_code = sgn(c) * 32768 + ref if s != 0 or sgn(c) else ref
        if s == 0:
            ref_code = c  # +-0 -> same signed zero
        t = port[c]
        if t != ref_code:
            mism.append({"code": c, "table": t, "rn_reference": ref_code})
        tv = val(t)
        r = abs(tv - s) / (u * abs(s) + eta)
        ratios.append(r)
        b = min(int(r * 20), 20)
        hist[b] = hist.get(b, 0) + 1
        if r > worst[0]:
            worst = (r, c)
    rmax, cmax = worst
    xs = val(cmax)
    doc["finite_codes"] = len(ratios)
    doc["correct_rounding_mismatches"] = len(mism)
    doc["mismatch_examples"] = mism[:20]
    doc["max_ratio"] = mpmath.nstr(rmax, 20)
    doc["max_ratio_at"] = {"code": cmax, "hex": hex(cmax), "x": mpmath.nstr(xs, 20),
                           "silu": mpmath.nstr(silu_mp(xs), 25), "table": port[cmax], "table_hex": hex(port[cmax]),
                           "table_value": mpmath.nstr(val(port[cmax]), 20)}
    top = sorted(((r, c) for r, c in zip(ratios, [c for c in range(CODES) if is_fin(c)])), reverse=True)[:10]
    doc["top10"] = [{"code": c, "hex": hex(c), "ratio": mpmath.nstr(r, 12)} for r, c in top]
    doc["ratio_histogram_bins_of_0.05"] = {f"[{k / 20:.2f},{(k + 1) / 20:.2f})": v for k, v in sorted(hist.items())}
    a.out.write_text(json.dumps(doc, indent=1))
    print(json.dumps({k: v for k, v in doc.items() if k not in ("ratio_histogram_bins_of_0.05",)}, indent=1))


if __name__ == "__main__":
    main()
