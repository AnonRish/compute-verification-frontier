"""T2-SILU re-run for the bf16 table of `cvf-bf16` (Phase 4, Step 4.1). [SIMULATED_ONLY]

Phase 2A's T2 (evidence/redteam/poc/t2_silu_gap.py, result evidence/redteam/runs/t2-silu-gap.json)
measured how far the hard-SiLU Q8.8 table of `cvf-lookup` is from true SiLU under FlashProve-Next's
Elem_f contract |f^(x) - f(x)| <= u |f(x)| + eta with u = 2^-8 (bf16), eta = 2^-120: max excess
ratio 257.0, 36.4 % of the codes over the bound. This script measures the same ratio for the new
table, entry by entry over every finite bf16 code, in float64 (numpy) as T2 did, and in mpmath at
400 bits. The Lean theorem `ZkReal.siluTable_tight` bounds the ratio by 0.996104 for every finite
code [LEAN_PROVED]; this is an independent floating-point cross-check, not a proof.

    python t2_silu_gap_bf16.py --table-bin DUMP --out OUT_JSON      (Windows Python 3.12, numpy, mpmath)
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import mpmath
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import silu_reference as sr  # noqa: E402  (the exact-integer port of the Lean definitions)

CODES = 65536
U, ETA = 2.0 ** -8, 2.0 ** -120


def read_dump(path: Path) -> np.ndarray:
    b = path.read_bytes()
    n = struct.unpack("<Q", b[:8])[0]
    data = b[8 + n:]
    assert len(data) == 2 * CODES
    return np.frombuffer(data, dtype="<u2").copy()


def bf16_to_f64(codes: np.ndarray) -> np.ndarray:
    return (codes.astype(np.uint32) << 16).view(np.float32).astype(np.float64)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table-bin", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    table = read_dump(a.table_bin)
    port = np.array([sr.silu_table(c) for c in range(CODES)], dtype=np.uint16)
    assert np.array_equal(table, port), "dump-table differs from the Python port of the Lean definition"
    u = np.arange(CODES, dtype=np.uint32)
    e, m = (u >> 7) & 0xFF, u & 0x7F
    fin = e != 0xFF
    x = bf16_to_f64(u.astype(np.uint16))
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        silu64 = x / (1.0 + np.exp(-x))
    silu64 = np.where(np.isnan(silu64) & (x < 0), -0.0, silu64)  # x/(1+inf) for x <= -709
    t = bf16_to_f64(table)
    err = np.abs(t - silu64)
    bound = U * np.abs(silu64) + ETA
    ratio = np.where(fin, err / bound, 0.0)
    i = int(np.argmax(ratio))
    over = int(np.sum((ratio > 1.0) & fin))
    # mpmath at 400 bits over every finite code (independent of float64 rounding)
    mpmath.mp.prec = 400
    worst, wc, over_mp = mpmath.mpf(0), None, 0
    for c in range(CODES):
        if not sr.is_fin(c):
            continue
        xs = sr.val(c)
        s = xs / (1 + mpmath.exp(-xs))
        r = abs(sr.val(int(table[c])) - s) / (mpmath.mpf(U) * abs(s) + mpmath.mpf(2) ** -120)
        if r > 1:
            over_mp += 1
        if r > worst:
            worst, wc = r, c
    specials = {
        "nan_codes_to_0x7FC0": int(np.sum((e == 0xFF) & (m != 0) & (table == 0x7FC0))),
        "nan_codes": int(np.sum((e == 0xFF) & (m != 0))),
        "+inf_to": hex(int(table[0x7F80])), "-inf_to": hex(int(table[0xFF80])),
        "+0_to": hex(int(table[0x0000])), "-0_to": hex(int(table[0x8000])),
    }
    doc = {
        "tag": "[SIMULATED_ONLY] CPU float64 / mpmath model; no GPU. The proved bound is ZkReal.siluTable_tight "
               "[LEAN_PROVED:propext,Classical.choice,Quot.sound]",
        "table_sha256_note": "dump-table == Python port of ZkResearch.Bf16.siluTable on all 65536 codes",
        "contract": {"u": U, "eta": ETA, "ratio": "|table(x) - silu(x)| / (u |silu(x)| + eta), finite x"},
        "finite_codes": int(fin.sum()),
        "float64": {"max_ratio": float(ratio.max()), "max_at": {"code": i, "hex": hex(i), "x": float(x[i]),
                    "table_value": float(t[i]), "silu": float(silu64[i])},
                    "codes_over_bound": over, "frac_codes_over_bound": over / int(fin.sum())},
        "mpmath_400bit": {"max_ratio": mpmath.nstr(worst, 20), "max_at": {"code": wc, "hex": hex(wc)},
                          "codes_over_bound": over_mp},
        "special_codes": specials,
        "phase2a_hard_silu_t2": {"source": "evidence/redteam/runs/t2-silu-gap.json",
                                 "max_excess_ratio_bf16": 257.00195567061695, "frac_codes_over_bound": 0.363739013671875,
                                 "note": "Q8.8 hard-SiLU table of cvf-lookup, other code space (Q8.8, not bf16)"},
    }
    a.out.write_text(json.dumps(doc, indent=1))
    print(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main()
