"""How precisely must pi be known to bound cos and sin of every finite bf16 code (Phase 4, Priority B)?
Stdlib only. `[SIMULATED_ONLY]`: a numeric analysis that sizes the Lean work; not a proof.

    python -I trig_reduction_need.py OUT_JSON

For a finite code x > 0 let k = round(x / (pi/2)) and d = |x - k pi/2|, the reduced argument. If pi is
known only to lie in an interval of width w, the reduced argument is known to k w / 2. Near a zero of
cos or sin the value is about d, so a 2^-8 relative bound needs the reduction error to be well below
2^-8 d; this counts the codes for which k w / 2 <= 2^-10 d at a given w, and the width w that every
code needs. pi itself is computed here to 300 digits (Machin's formula, exact integer arithmetic).
The two widths of interest: Mathlib's `Real.pi_gt_d20` / `Real.pi_lt_d20` (w = 10^-20), and the
width every code needs.
"""
import decimal
import json
import math
import sys

decimal.getcontext().prec = 300
D = decimal.Decimal


def arctan_inv(n: int, digits: int) -> int:
    one = 10 ** (digits + 10)
    x, total, k, sign = one // n, one // n, 1, 1
    n2 = n * n
    while x:
        x //= n2
        k += 2
        sign = -sign
        total += sign * (x // k)
    return total


def pi_digits(digits: int) -> D:
    v = 4 * (4 * arctan_inv(5, digits) - arctan_inv(239, digits))
    return D(v) / D(10 ** (digits + 10))


PI = pi_digits(290)
HALF = PI / 2


def main() -> int:
    out = sys.argv[1]
    worst_bits, worst_code, rows = 0.0, None, []
    covered_d20 = 0
    total = 0
    for c in range(0x0001, 0x7F80):        # positive finite nonzero codes (cos is even, sin odd: signs follow)
        e, m = c >> 7, c & 0x7F
        x = D(m) * D(2) ** -133 if e == 0 else D(128 + m) * D(2) ** (e - 134)
        total += 1
        k = int((x / HALF).to_integral_value(rounding=decimal.ROUND_HALF_EVEN))
        d = abs(x - k * HALF)
        if k == 0:
            covered_d20 += 1               # no reduction needed
            continue
        # width w of pi such that k w / 2 <= 2^-10 d
        w_need = D(2) ** -10 * d * 2 / k
        bits = -math.log2(float(w_need)) if w_need > 0 else float("inf")
        if w_need >= D(10) ** -20:
            covered_d20 += 1
        if bits > worst_bits:
            worst_bits, worst_code = bits, c
    doc = {"tag": "[SIMULATED_ONLY]", "positive_finite_nonzero_codes": total,
           "codes_coverable_with_pi_to_1e-20": covered_d20,
           "codes_needing_more": total - covered_d20,
           "bits_of_pi_every_code_needs": round(worst_bits, 1), "hardest_code": hex(worst_code),
           "note": "w = 1e-20 is about 66 bits; a code needs log2(k / (2^-9 d)) bits"}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    print(json.dumps(doc, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
