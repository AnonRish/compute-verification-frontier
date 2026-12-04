"""Target 2: the Lean verifier proves `hswish` (hard-SiLU on Q8.8 codes), not SiLU. Quantify how far
a verifier-accepted output can be from true SiLU(x) = x*sigmoid(x), over all 65,536 Q8.8 codes.

Pure Windows Python (numpy only). hswish is transcribed from packages/zk-research/lean/ZkResearch/
HSwish.lean (hsA, hswish); the transcription is checked byte-for-byte against the table the binary
writes (cvf-lookup dump-table), passed in via --table-bin, before any comparison.

A Q8.8 code u in [0, 2^16) denotes value (u - 32768) / 256. Output code t denotes (t - 32768)/256.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

import numpy as np

CODES = 65536


def hsA(u: int) -> int:
    # clamp(s + 768, 0, 1536) with s = u - 32768, written as in HSwish.lean
    if u + 768 <= 32768:
        return 0
    return min(u + 768 - 32768, 1536)


def hswish(u: int) -> int:
    if 32768 <= u:
        return 32768 + (u - 32768) * hsA(u) // 1536
    return 32768 - ((32768 - u) * hsA(u) + 1535) // 1536


def table_from_lean_def() -> np.ndarray:
    return np.array([hswish(u) for u in range(CODES)], dtype=np.uint16)


def read_dump_table(path: Path) -> np.ndarray:
    b = path.read_bytes()
    n = struct.unpack("<Q", b[:8])[0]
    header_end = 8 + n
    data = b[header_end:]
    assert len(data) == 2 * CODES, (len(data), 2 * CODES)
    return np.frombuffer(data, dtype="<u2").copy()


def bf16_round(x: np.ndarray) -> np.ndarray:
    """Round float64 -> bfloat16 value (round-to-nearest-even on the top 8 mantissa bits)."""
    f32 = x.astype(np.float32)
    u = f32.view(np.uint32).astype(np.uint64)
    # round to nearest even at bit 16
    lsb = (u >> 16) & 1
    rounding_bias = 0x7FFF + lsb
    u = (u + rounding_bias) >> 16
    bf = (u.astype(np.uint32) << 16).view(np.float32)
    return bf.astype(np.float64)


def fp16_round(x: np.ndarray) -> np.ndarray:
    return x.astype(np.float16).astype(np.float64)


def code_to_val(c: np.ndarray) -> np.ndarray:
    return (c.astype(np.float64) - 32768.0) / 256.0


def ulp_err_q88(approx_code_float: np.ndarray, true_val: np.ndarray) -> np.ndarray:
    """|accepted output value - true value| measured in Q8.8 ULPs (one ULP = 1/256)."""
    return np.abs(approx_code_float - true_val) * 256.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table-bin", type=Path, required=True, help="output of cvf-lookup dump-table")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    lean = table_from_lean_def()
    bint = read_dump_table(a.table_bin)
    transcription_ok = bool(np.array_equal(lean, bint))
    assert transcription_ok, "hswish transcription does not match the binary's dump-table"

    u = np.arange(CODES)
    x = code_to_val(u)                       # the Q8.8 input value
    out_code = bint.astype(np.float64)       # the accepted output CODE
    out_val = code_to_val(bint)              # the value the accepted code denotes

    # true SiLU on the real value x, in float64 then rounded as a server would store the activation
    silu64 = x / (1.0 + np.exp(-x))
    silu_bf16 = bf16_round(silu64)
    silu_fp16 = fp16_round(silu64)

    def report(name, true_val):
        abs_err = np.abs(out_val - true_val)
        rel = abs_err / np.maximum(np.abs(true_val), 1e-9)
        ulp = ulp_err_q88(out_val, true_val)
        i_abs = int(np.argmax(abs_err))
        i_ulp = int(np.argmax(ulp))
        return {
            "target": name,
            "max_abs_err_value": float(abs_err.max()),
            "mean_abs_err_value": float(abs_err.mean()),
            "max_abs_err_at": {"code": int(u[i_abs]), "x": float(x[i_abs]),
                               "accepted_out_value": float(out_val[i_abs]),
                               "true_value": float(true_val[i_abs]),
                               "accepted_out_code": int(bint[i_abs])},
            "max_rel_err": float(rel.max()),
            "max_ulp_err_q88": float(ulp.max()),
            "max_ulp_err_at": {"code": int(u[i_ulp]), "x": float(x[i_ulp]),
                               "accepted_out_value": float(out_val[i_ulp]),
                               "true_value": float(true_val[i_ulp])},
            "frac_codes_off_by_ge_1_ulp": float(np.mean(ulp >= 1.0)),
            "frac_codes_off_by_ge_8_ulp": float(np.mean(ulp >= 8.0)),
        }

    # specific landmark codes
    def landmark(u0):
        return {"code": u0, "x": float(code_to_val(np.array([u0]))[0]),
                "accepted_out_code": int(bint[u0]),
                "accepted_out_value": float(code_to_val(np.array([u0]))[0] if False else code_to_val(bint[u0:u0+1])[0]),
                "silu_true": float((code_to_val(np.array([u0]))[0]) / (1 + np.exp(-code_to_val(np.array([u0]))[0])))}

    # wraparound: codes >= 0x8000 are the upper half; show the piecewise corners and the domain edges.
    corners = {}
    for label, xv in (("x=-3 (code 32768-768)", 32768 - 768), ("x=+3 (code 32768+768)", 32768 + 768),
                      ("x=-128 (code 0)", 0), ("x=+127.996 (code 65535)", 65535),
                      ("x=0 (code 32768)", 32768), ("code 0x8000=32768", 0x8000)):
        corners[label] = landmark(int(xv))

    # "two's complement" reading: some consumers read a Q8.8 code as signed int16 (value/256),
    # so code 0x8000 = -32768/256 = -128 while the verifier reads it as (0)/256 = -128 too; but a
    # consumer reading the OUTPUT code 0x8000.. as signed would see huge negative values. Show the
    # gap between the offset-binary reading (the verifier's) and a signed-int16 reading of the same
    # output bits, which is what a naive BF16/row consumer that forgot the +32768 offset would do.
    signed_val = bint.astype(np.int16).astype(np.float64) / 256.0   # two's complement reading
    offset_val = out_val                                            # verifier's offset-binary reading
    disagree = signed_val != offset_val
    max_wrap = float(np.abs(signed_val - offset_val).max())

    doc = {
        "tag": "[SIMULATED_ONLY] CPU float model; no GPU",
        "transcription_matches_binary_dump_table": transcription_ok,
        "table_sha_note": "lean hswish == binary dump-table over all 65536 codes",
        "vs_true_silu": {"bf16": report("silu_bf16", silu_bf16),
                         "fp16": report("silu_fp16", silu_fp16),
                         "float64": report("silu_float64", silu64)},
        "landmarks": corners,
        "two_complement_vs_offset_binary": {
            "codes_that_disagree": int(disagree.sum()),
            "max_abs_value_gap": max_wrap,
            "note": "the verifier reads every code as offset-binary (u-32768)/256; a consumer that "
                    "reads the same output bytes as signed int16/256 sees a value up to this far off "
                    "(e.g. output code 0x8000 -> offset-binary 0.0 vs two's-complement -128.0)"},
    }
    a.out.write_text(json.dumps(doc, indent=1))
    print(json.dumps({"bf16": doc["vs_true_silu"]["bf16"]["max_abs_err_value"],
                      "bf16_max_ulp": doc["vs_true_silu"]["bf16"]["max_ulp_err_q88"],
                      "bf16_max_at": doc["vs_true_silu"]["bf16"]["max_abs_err_at"],
                      "fp16_max_abs": doc["vs_true_silu"]["fp16"]["max_abs_err_value"],
                      "twos_complement_max_gap": max_wrap}, indent=1))


if __name__ == "__main__":
    main()
