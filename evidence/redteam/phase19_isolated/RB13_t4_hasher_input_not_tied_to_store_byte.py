"""RB13 -- target 4, awic_weight_auth.sv: the header says "every byte written to the weight store is, in the same cycle, the byte
consumed by the hasher (formally asserted)". The assertion compares the store byte with the input bus wl_data, not with what
the hasher instance is given, so a design that hashes other bytes than it stores still passes `sby ... prove`.

White-box (chosen after reading the properties). [Bounded checks at IMAGE_BYTES=4, AW=2, depth 24.]
Variants, one design change at a time:
  a  .in_byte (wl_data ^ 8'h01)                       the hasher sees every byte with bit 0 flipped
  b  .in_valid(sha_valid && (wl_data != 8'h00))       the hasher skips zero bytes that the store still writes
With the real SHA-256 this is a time-of-check/time-of-use gap: in (a) an image X = A ^ 0x01..01 is stored while the digest is that
of the authentic A, so READY is reached with weights that were never authenticated.
Security property checked independently (the header's own sentence, on the hasher's actual inputs, routed through named wires):
whenever LOAD writes the store, the hasher consumes a byte this cycle and it is the stored byte.
Secure behaviour asserted: for each variant, the target proof must fail.
Run INSIDE WSL: python3 /mnt/c/.../RB13_t4_hasher_input_not_tied_to_store_byte.py   (under a minute)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t4_lib import mutation_case  # noqa: E402

CHECK = """  initial assume (!rst_n);
  always_comb if (rst_n && wmem_we && (state_q == WA_LOAD))
    assert (rt_in_valid && sha_ready && (rt_in_byte == wmem_wdata));"""

VARIANTS = {
    "a_byte_flipped": [(".in_byte (wl_data),", ".in_byte (wl_data ^ 8'h01),")],
    "b_zero_bytes_skipped": [(".in_valid(sha_valid),", ".in_valid(sha_valid && (wl_data != 8'h00)),")],
}
codes = {}
for v, edits in VARIANTS.items():
    print(f"== variant {v}")
    codes[v] = mutation_case(f"rb13-{v}", edits, CHECK, "-set IMAGE_BYTES 4 -set AW 2", 24)
broken = [v for v, c in codes.items() if c == 1]
if broken:
    print(f"FAIL: sby prove passes while the hasher consumes other bytes than the store gets, variants {broken}")
    sys.exit(1)
if any(c == 2 for c in codes.values()):
    print("INCONCLUSIVE")
    sys.exit(2)
print("PASS")
