"""RB12 -- target 4, awic_weight_auth.sv: the digest comparison is outside every property, so a design that lets a mismatching
digest reach READY still passes `sby -f formal/awic_weight_auth.sby prove`.

[SBY_PROVED is what the target reports for the changed designs; the counterexamples below are bounded checks at IMAGE_BYTES=4,
AW=2, depth 24.] Black-box: variants a and b were chosen from the design alone and passed the proof before the properties were
read. White-box: variant c, and the reason (the properties name digest_match_q, a register the design computes from
digest_equal, and nothing relates either of them to sha_digest == REF_DIGEST).

Variants, one design change at a time:
  a  digest_equal compares only the low 128 bits            (a digest that differs in the high half is accepted)
  b  digest_match_q <= digest_equal | sha_digest[0]         (any digest with bit 0 set is accepted)
  c  digest_equal = 1'b1                                    (every image is accepted)
Security property checked independently: READY only after the last HASH step saw sha_digest == REF_DIGEST.
Secure behaviour asserted: for each variant, the target proof must fail (it is a design where a mismatch reaches READY).
Run INSIDE WSL: python3 /mnt/c/.../RB12_t4_digest_compare_unchecked_mismatch_reaches_ready.py   (under a minute)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t4_lib import mutation_case  # noqa: E402

CHECK = """  initial assume (!rst_n);
  logic rt_ok;
  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) rt_ok <= 1'b0;
    else if ((state_q == WA_HASH) && sha_done) rt_ok <= (sha_digest == REF_DIGEST);
  always_comb if (rst_n && (state_q == WA_READY)) assert (rt_ok);"""

VARIANTS = {
    "a_low128": [("assign digest_equal = ~|(sha_digest ^ REF_DIGEST);",
                  "assign digest_equal = ~|(sha_digest[127:0] ^ REF_DIGEST[127:0]);")],
    "b_or_bit0": [("digest_match_q <= digest_equal;", "digest_match_q <= digest_equal | sha_digest[0];")],
    "c_always_equal": [("assign digest_equal = ~|(sha_digest ^ REF_DIGEST);", "assign digest_equal = 1'b1;")],
}
codes = {}
for v, edits in VARIANTS.items():
    print(f"== variant {v}")
    codes[v] = mutation_case(f"rb12-{v}", edits, CHECK, "-set IMAGE_BYTES 4 -set AW 2", 24)
broken = [v for v, c in codes.items() if c == 1]
if broken:
    print(f"FAIL: sby prove passes while a mismatching digest reaches READY, variants {broken}")
    sys.exit(1)
if any(c == 2 for c in codes.values()):
    print("INCONCLUSIVE")
    sys.exit(2)
print("PASS")
