"""Independent Python reference for the bf16 exp and sigmoid tables (Phase 4, Priority A). Stdlib only.

    python -I expsig_reference.py OUT_JSON [EXP_TABLE SIGMOID_TABLE]

1. An exact-integer port of the Lean definitions (`ZkResearch.Bf16.expEnclV`, `sigEncl`, `expTable`,
   `sigTable`, with `expEncl`, `numK` and `rnMag` from `Bf16.lean`). It writes the canonical table
   files in `cvf-bf16 dump-table-fn`'s format and reports their SHA-256. If the two table files that
   `cvf-bf16 dump-table-fn` wrote are given, they are compared entry by entry.
2. A numeric check that does not use the Lean enclosure: exp and sigmoid of every finite code in
   `decimal` arithmetic at 80 significant digits, the error of each table entry against it, and the
   largest error / bound ratio, with bound = 2^-8 v + 2^-120. It also checks that every +Inf entry of
   the exp table has a true value at or above 2^128 - 2^119. This is `[SIMULATED_ONLY]`, not a proof:
   the proof is `ZkReal.expTable_correct` / `sigTable_correct`.
"""
from __future__ import annotations

import decimal
import hashlib
import json
import sys
import time
from pathlib import Path

CODES, DEG = 65536, 11
POSINF, NEGINF, CANON = 0x7F80, 0xFF80, 0x7FC0


def sgn(c): return c // 32768 % 2
def ef(c): return c // 128 % 256
def mf(c): return c % 128
def is_nan(c): return ef(c) == 255 and mf(c) != 0
def is_fin(c): return ef(c) != 255
def mag_u(c): return mf(c) if ef(c) == 0 else (128 + mf(c)) * 2 ** (ef(c) - 1)


def taylor(a, b, n):
    p, q = 1, 1
    for m in range(n):
        p, q = p * b * (m + 1) + a ** (m + 1), q * b * (m + 1)
    return p, q


def exp_bounds(a, b):
    p, q = taylor(a, b, DEG)
    return p, q, p * b * (DEG + 1) * (DEG + 1) + a ** (DEG + 1) * (DEG + 2), q * b * (DEG + 1) * (DEG + 1)


def exp_encl(a, k):
    s = max(9 - k, 0)
    lp, lq, hp, hq = exp_bounds(a, 2 ** (k + s))
    e = 2 ** s
    return lp ** e, lq ** e, hp ** e, hq ** e


def num_k(c): return (mf(c), 133) if ef(c) == 0 else (128 + mf(c), 134 - ef(c))


def rne(p, q):
    r = p % q
    return p // q + 1 if (2 * r > q or (2 * r == q and (p // q) % 2 == 1)) else p // q


def rn_mag(p, q):
    v = p * 2 ** 133 // q
    if v < 256:
        return rne(p * 2 ** 133, q)
    L = v.bit_length() - 1
    return (L - 7) * 128 + rne(p * 2 ** 133, q * 2 ** (L - 7))


def exp_encl_v(c):
    if mag_u(c) == 0:
        return (1, 1, 1, 1)
    if ef(c) <= 133:
        lp, lq, hp, hq = exp_encl(*num_k(c))
        return (lp, lq, hp, hq) if sgn(c) == 0 else (hq, hp, lq, lp)
    return (2 ** 128, 1, 2 ** 128, 1) if sgn(c) == 0 else (0, 1, 1, 2 ** 128)


def sig_encl(c):
    if mag_u(c) == 0:
        return (1, 2, 1, 2)
    if ef(c) <= 133:
        lp, lq, hp, hq = exp_encl(*num_k(c))
        return (lp, lp + lq, hp, hp + hq) if sgn(c) == 0 else (hq, hq + hp, lq, lq + lp)
    return (2 ** 128 - 1, 2 ** 128, 1, 1) if sgn(c) == 0 else (0, 1, 1, 2 ** 128)


def table(fn, c):
    if is_nan(c):
        return CANON
    if c == POSINF:
        return POSINF if fn == "exp" else 0x3F80
    if c == NEGINF:
        return 0
    p, q, _, _ = (exp_encl_v if fn == "exp" else sig_encl)(c)
    return min(rn_mag(p, q), 0x7F80)


def table_bytes(entries):
    hdr = b'{"table":{"dtype":"BF16","shape":[65536],"data_offsets":[0,131072]}}'
    hdr += b" " * ((8 - len(hdr) % 8) % 8)
    return len(hdr).to_bytes(8, "little") + hdr + b"".join(v.to_bytes(2, "little") for v in entries)


def read_entries(path: Path):
    b = path.read_bytes()
    n = int.from_bytes(b[:8], "little")
    data = b[8 + n:]
    return [int.from_bytes(data[2 * i:2 * i + 2], "little") for i in range(CODES)]


def main() -> int:
    out = Path(sys.argv[1])
    given = [Path(x) for x in sys.argv[2:4]]
    t0 = time.time()
    D = decimal.getcontext()
    D.prec, D.Emax, D.Emin = 80, 10 ** 9, -10 ** 9
    two = decimal.Decimal(2)
    eta = two ** -120
    ovf = decimal.Decimal(511) * two ** 119
    big = decimal.Decimal(1000)
    doc = {"schema": "cvf-bf16-expsig-reference/1", "tag": "[SIMULATED_ONLY]", "decimal_digits": 80, "tables": {}}
    for i, fn in enumerate(("exp", "sigmoid")):
        ent = [table(fn, c) for c in range(CODES)]
        blob = table_bytes(ent)
        rec = {"port_sha256": hashlib.sha256(blob).hexdigest()}
        if given:
            lean = read_entries(given[i])
            rec["lean_file_sha256"] = hashlib.sha256(given[i].read_bytes()).hexdigest()
            rec["entries_differing_from_lean"] = sum(a != b for a, b in zip(ent, lean))
        worst, arg, over, inf_ok, n_inf, n_fin = decimal.Decimal(0), None, 0, True, 0, 0
        for c in range(CODES):
            if not is_fin(c):
                continue
            x = decimal.Decimal(mag_u(c)) / decimal.Decimal(2 ** 133)
            x = x if sgn(c) == 0 else -x
            t = ent[c]
            if t == POSINF:  # exp is increasing: exp x >= exp (min x 1000)
                n_inf += 1
                inf_ok &= fn == "exp" and min(x, big).exp() >= ovf
                continue
            if fn == "exp":
                v = x.exp()
            else:  # 1 / (1 + e^-x) for x >= 0, e^x / (1 + e^x) for x < 0
                v = 1 / (1 + (-x).exp()) if x >= 0 else x.exp() / (1 + x.exp())
            n_fin += 1
            tv = D.create_decimal(mag_u(t)) / D.power(two, 133)
            r = abs(tv - v) / (v / 256 + eta)
            over += r > 1
            if r > worst:
                worst, arg = r, c
        rec.update({"finite_codes_with_finite_entry": n_fin, "finite_codes_with_inf_entry": n_inf,
                    "every_inf_entry_is_at_or_above_2^128-2^119": inf_ok, "codes_over_the_bound": over,
                    "max_error_over_bound": f"{worst:.20f}",
                    "argmax_code": hex(arg), "argmax_entry": hex(ent[arg])})
        doc["tables"][fn] = rec
    doc["wall_s"] = round(time.time() - t0, 1)
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(doc, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
