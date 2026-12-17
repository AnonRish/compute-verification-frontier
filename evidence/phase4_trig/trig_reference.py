"""Reference for the bf16 cos and sin tables of `ZkResearch.Bf16Trig` (Phase 4, Priority B). `[SIMULATED_ONLY]`.

Two independent things for each finite code: (1) the table entry and the entry checker computed exactly as the Lean
definitions compute them (integer arithmetic, ported line by line: trigK, trigRed, gtay, trigEncl, cosEnclOf and
sinEnclOf as `encl`, rnMag, okAt), and (2) cos x and sin x to 300 digits (Decimal; pi by Machin's formula). From
them: the largest error ratio |entry - value| / (2^-8 |value| + 2^-120) over all codes (the constant rho of the
tables' bound, rounded up to a multiple of 10^-6, and the code where it is attained), whether the checker passes at
that rho for every code, and the SHA-256 of each table (65,536 little-endian u16 entries).

    python -I trig_reference.py OUT_JSON
"""
import decimal
import hashlib
import json
import sys
from fractions import Fraction

PIB, RB, TDEG = 180, 314, 15
PIL = 4814476732843393203709993497126042209829944058884299168
PIH = 4814476732843393203709993497126042209829944058884299425
POS_INF, NEG_INF, NAN = 0x7F80, 0xFF80, 0x7FC0


def sgn(c): return c // 32768 % 2
def ef(c): return c // 128 % 256
def mf(c): return c % 128
def is_nan(c): return ef(c) == 255 and mf(c) != 0
def is_fin(c): return ef(c) != 255
def mag_u(c): return mf(c) if ef(c) == 0 else (128 + mf(c)) * 2 ** (ef(c) - 1)


def rne(p, q):
    r = p % q
    return p // q + 1 if (2 * r > q or (2 * r == q and (p // q) % 2 == 1)) else p // q


def rn_mag(p, q):
    v = p * 2 ** 133 // q
    if v < 256:
        return rne(p * 2 ** 133, q)
    L = v.bit_length() - 1
    return (L - 7) * 128 + rne(p * 2 ** 133, q * 2 ** (L - 7))


def ok_at(rn, rd, tm, p, q):
    d = p * 2 ** 133 - tm * q if tm * q <= p * 2 ** 133 else tm * q - p * 2 ** 133
    return rd * d <= rn * (p * 2 ** 125 + q * 2 ** 13)


def trig_k(M): return (M * 2 ** (PIB + 2) + 2 ** 133 * PIL) // (2 ** 134 * PIL)


def trig_red(M, k):
    X, YL, YH = M * 2 ** (PIB + 1), k * PIL * 2 ** 133, k * PIH * 2 ** 133
    if YH <= X:
        return (False, X - YH, X - YL)
    if X <= YL:
        return (True, YL - X, YH - X)
    return None


def gtay(a, b, n):
    pc, nc, ps, ns, q = 1, 0, 0, 0, 1
    for m in range(1, n + 1):
        s, t = b * m, a ** m
        pc, nc, ps, ns, q = pc * s, nc * s, ps * s, ns * s, q * s
        if m % 4 == 0: pc += t
        elif m % 4 == 1: ps += t
        elif m % 4 == 2: nc += t
        else: ns += t
    return pc, nc, ps, ns, q


def trig_encl(RL, RH):
    b = 2 ** RB
    pc, nc, ps, ns, q = gtay(RL, b, TDEG)
    k = b * (TDEG + 1) * (TDEG + 1)
    R = RL ** (TDEG + 1) * (TDEG + 2) + (RH - RL) * q * (TDEG + 1) * (TDEG + 1)
    if nc * k + R < pc * k and ns * k + R < ps * k and RL <= b:
        return (pc * k - nc * k - R, pc * k + R - nc * k, ps * k - ns * k - R, ps * k + R - ns * k, q * k)
    return None


def encl(c, fn):
    M = mag_u(c)
    k = trig_k(M)
    red = trig_red(M, k)
    if red is None:
        return None
    sr, RL, RH = red
    e = trig_encl(RL, RH)
    if e is None:
        return None
    cl, ch, sl, sh, W = e
    s = k % 4
    if fn == "cos":
        return [(False, cl, ch, W), (not sr, sl, sh, W), (True, cl, ch, W), (sr, sl, sh, W)][s]
    neg, lo, hi, W = [(sr, sl, sh, W), (False, cl, ch, W), (not sr, sl, sh, W), (True, cl, ch, W)][s]
    return (neg != (sgn(c) == 1), lo, hi, W)


def table(c, fn):
    if is_nan(c) or c in (POS_INF, NEG_INF):
        return NAN
    if mag_u(c) == 0:
        return 0x3F80 if fn == "cos" else c
    e = encl(c, fn)
    if e is None:
        return NAN
    neg, lo, _, W = e
    return (32768 if neg else 0) + min(rn_mag(lo, W), 0x7F80)


def check(c, fn, rn, rd, t):
    if not is_fin(c) or mag_u(c) == 0:
        return True
    e = encl(c, fn)
    if e is None:
        return False
    neg, lo, hi, W = e
    return (W > 0 and is_fin(t) and sgn(t) == (1 if neg else 0) and ok_at(rn, rd, mag_u(t), lo, W)
            and ok_at(rn, rd, mag_u(t), hi, W))


# --------------------------------------------------------------------------- 300-digit cos and sin
decimal.getcontext().prec = 320
D = decimal.Decimal


def arctan_inv(n, digits):
    one = 10 ** (digits + 10)
    x = total = one // n
    k, sign, n2 = 1, 1, n * n
    while x:
        x //= n2
        k += 2
        sign = -sign
        total += sign * (x // k)
    return total


PI = D(4 * (4 * arctan_inv(5, 310) - arctan_inv(239, 310))) / D(10 ** 320)
HALF_PI = PI / 2


def cos_sin(x: D):
    k = int((x / HALF_PI).to_integral_value(rounding=decimal.ROUND_HALF_EVEN))
    r = x - k * HALF_PI
    r2, term, c, s, n = r * r, D(1), D(0), D(0), 0
    tc, ts = D(1), r
    while True:                       # Taylor series of cos r and sin r, |r| <= pi/4
        c += tc
        s += ts
        n += 2
        tc = -tc * r2 / (n * (n - 1))
        ts = -ts * r2 / ((n + 1) * n)
        if abs(tc) < D(10) ** -310 and abs(ts) < D(10) ** -310:
            break
    q = k % 4
    cs = [(c, s), (-s, c), (-c, -s), (s, -c)][q]
    return cs  # (cos x, sin x)


def main() -> int:
    out = sys.argv[1]
    two133 = D(2) ** 133
    eta = D(2) ** -120
    res = {"tag": "[SIMULATED_ONLY]"}
    entries = {"cos": [], "sin": []}
    worst = {"cos": (D(0), None), "sin": (D(0), None)}
    unsettled = {"cos": 0, "sin": 0}
    for c in range(65536):
        for fn in ("cos", "sin"):
            t = table(c, fn)
            entries[fn].append(t)
            if not is_fin(c) or mag_u(c) == 0:
                continue
            if encl(c, fn) is None:
                unsettled[fn] += 1
                continue
            x = D(mag_u(c)) / two133 * (1 if sgn(c) == 0 else -1)
            cv, sv = cos_sin(x)
            v = cv if fn == "cos" else sv
            tv = D(mag_u(t)) / two133 * (1 if sgn(t) == 0 else -1)
            ratio = abs(tv - v) / (abs(v) / 256 + eta)
            if ratio > worst[fn][0]:
                worst[fn] = (ratio, c)
    for fn in ("cos", "sin"):
        ratio, wc = worst[fn]
        rd = 10 ** 6
        rn = int((ratio * rd).to_integral_value(rounding=decimal.ROUND_CEILING))
        att = int((ratio * rd).to_integral_value(rounding=decimal.ROUND_FLOOR))
        fails = [c for c in range(65536) if not check(c, fn, rn, rd, entries[fn][c])]
        blob = b"".join(t.to_bytes(2, "little") for t in entries[fn])
        res[fn] = {"worst_ratio": str(ratio)[:24], "worst_code": hex(wc), "worst_entry": hex(entries[fn][wc]),
                   "rn": rn, "rd": rd, "attained_rn": att, "checker_failures_at_rn": len(fails),
                   "first_failures": [hex(c) for c in fails[:8]], "unsettled_reductions": unsettled[fn],
                   "table_sha256": hashlib.sha256(blob).hexdigest()}
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
