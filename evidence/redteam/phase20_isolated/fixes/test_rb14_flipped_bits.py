"""RB14 of Phase 19, the rest: one flipped bit turns LOCKED into READY in awic_weight_auth.sv. Fails on the design of today and passes with
rb14_state_encoding.patch applied:

    python -m pytest -q -p no:cacheprovider evidence/redteam/phase20_isolated/fixes/test_rb14_flipped_bits.py      # in the patched tree

This reads the encoding. The proofs (awic_weight_auth prove and cover, awic_top prove) have to pass on the patched design as well.
"""
import re
from itertools import combinations
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "packages/silicon/rtl/awic/awic_weight_auth.sv").exists())


def states() -> dict:
    text = (ROOT / "packages/silicon/rtl/awic/awic_weight_auth.sv").read_text(encoding="utf-8")
    body = re.search(r"typedef enum logic \[\d:0\] \{(.*?)\} wa_state_t;", text, re.S).group(1)
    found = {n: int(v.replace("_", ""), 2 if b == "b" else 10) for n, b, v in re.findall(r"(WA_\w+)\s*=\s*\d'([bd])([\d_]+)", body)}
    assert len(found) == 7
    return found


def test_no_one_or_two_flipped_bits_turn_one_state_into_another():
    close = {(a, b): bin(x ^ y).count("1") for (a, x), (b, y) in combinations(states().items(), 2) if bin(x ^ y).count("1") < 3}
    assert not close, f"bits to flip: {close}"
