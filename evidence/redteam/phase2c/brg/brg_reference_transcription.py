"""Phase 2C: compare the reference DRS+BRG edge rule with cvf-pebbling's overlay.

The reference is `index_alpha` in `src/core.c` (lines 236-268) of
https://github.com/antiparallel-drsbrg-argon/Antiparallel-DRS-BRG at d2fe11d0697c8d798a398506c62d9705d9a6c517
(an Argon2 fork, committed by Benjamin D Harsha). This script does NOT compile or run that C code.
It is a line-by-line Python TRANSCRIPTION of the edge rule for the case we compare against:
one lane, first pass (t = 1). The numbers it prints describe the transcription, so they are
[SIMULATED_ONLY]. It reads core.c only to record its SHA-256, so the result is pinned to the file
that was read.

    python -I brg_reference_transcription.py <path to core.c> <out.json>

Transcribed rule for block a (0-based position in the lane, a >= 2, pass 0, one lane):
    ras = a - 1                                    # reference_area_size, core.c:197-211
    if ras < 2:               ref = 0
    elif ras > m // 2 + 1:    ref = rev18(ras & 0x1FFFF) % m      # core.c:242-256 "Second half uses BRG"
    else:                     (DRSample-like, core.c:258-267, after srand(123456) on EVERY call)
        g  = floor(log2 ras); g1 = R1 % (g + 1) + 1; g = min(ras, 1 << g1)
        lo = max(g // 2, 2);  r = R2 % (g - lo + 1) + lo;  ref = ras - r
rev18 swaps bits (0,17), (1,16), ..., (8,9): the loop `i = 0; j = 17; while (i < j)`.
R1, R2 are the first two rand() values after srand(123456). They are the same for every call.
They are computed here with the MSVC CRT LCG, because the code uses MSVC-only `_BitScanReverse64`
and ships a vs2015 solution. Any C library gives two constants, so the structural conclusion
(the long-edge offset is a function of the dyadic band of ras alone) does not depend on the libc.

Our rule (packages/zk-research/crates/pebbling/src/lib.rs `parents`, Graph::DrsBrg), n = 2^k:
    node i >= n/2 keeps its two DRSample parents (i-1 and i-r) and ALSO gets bitrev_{k-1}(i - n/2).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


def msvc_rand_pair(seed: int = 123456) -> tuple[int, int]:
    s = seed & 0xFFFFFFFF
    out = []
    for _ in range(2):
        s = (s * 214013 + 2531011) & 0xFFFFFFFF
        out.append((s >> 16) & 0x7FFF)
    return out[0], out[1]


R1, R2 = msvc_rand_pair()


def rev18(b: int) -> int:
    i, j = 0, 17
    while i < j:
        x = ((b >> i) ^ (b >> j)) & 1
        b ^= (x << i) | (x << j)
        i += 1
        j -= 1
    return b


def ref_parent(a: int, m: int) -> tuple[str, int]:
    """(branch, reference block) of block a in the transcription (one lane, pass 0)."""
    ras = a - 1
    if ras < 2:
        return "low", 0
    if ras > m // 2 + 1:
        return "brg", rev18(ras & 0x1FFFF) % m
    g = ras.bit_length() - 1
    g1 = R1 % (g + 1) + 1
    g = min(ras, 1 << g1)
    lo = max(g // 2, 2)
    r = R2 % (g - lo + 1) + lo
    return "drs", ras - r


def bitrev(x: int, bits: int) -> int:
    return int(format(x, f"0{bits}b")[::-1], 2) if bits else 0


def stats(m: int) -> dict:
    k = m.bit_length() - 1
    half = m // 2
    # --- reference transcription
    brg_blocks = [a for a in range(2, m) if ref_parent(a, m)[0] == "brg"]
    brg_refs = [ref_parent(a, m)[1] for a in brg_blocks]
    fwd = sum(1 for a, r in zip(brg_blocks, brg_refs) if r >= a)
    in_first_half = sum(1 for r in brg_refs if r < half)
    even = sum(1 for r in brg_refs if r % 2 == 0)
    # DRS branch: distinct long-edge offsets (a - ref) per dyadic band of ras
    bands: dict[int, set[int]] = {}
    band_sizes: dict[int, int] = {}
    for a in range(2, m):
        br, r = ref_parent(a, m)
        if br != "drs":
            continue
        b = (a - 1).bit_length() - 1
        bands.setdefault(b, set()).add(a - r)
        band_sizes[b] = band_sizes.get(b, 0) + 1
    drs_band = {str(b): {"blocks": band_sizes[b], "distinct_offsets": len(bands[b])} for b in sorted(bands)}
    # --- ours
    ours = [bitrev(i - half, k - 1) for i in range(half, m)]
    return {
        "m": m,
        "reference_transcription": {
            "brg_branch_first_block": brg_blocks[0] if brg_blocks else None,
            "brg_branch_blocks": len(brg_blocks),
            "brg_refs_forward_or_self(ref>=a)": fwd,
            "brg_refs_in_first_half": in_first_half,
            "brg_refs_even": even,
            "brg_distinct_refs": len(set(brg_refs)),
            "indegree_in_brg_branch": 2,
            "drs_branch_distinct_long_edge_offsets_per_dyadic_band": drs_band,
        },
        "ours_drsbrg_overlay": {
            "brg_first_node": half,
            "brg_nodes": len(ours),
            "brg_refs_forward_or_self": sum(1 for i, r in zip(range(half, m), ours) if r >= i),
            "brg_refs_in_first_half": sum(1 for r in ours if r < half),
            "brg_distinct_refs": len(set(ours)),
            "indegree_in_second_half": 3,
        },
    }


def main() -> int:
    core, out = Path(sys.argv[1]), Path(sys.argv[2])
    res = {
        "schema": "cvf.phase2c.brg_reference_transcription.v1",
        "tag": "[SIMULATED_ONLY] Python transcription of core.c index_alpha (one lane, pass 0); the reference C was not compiled or run",
        "reference_repo": "https://github.com/antiparallel-drsbrg-argon/Antiparallel-DRS-BRG",
        "reference_commit": "d2fe11d0697c8d798a398506c62d9705d9a6c517",
        "core_c_sha256": hashlib.sha256(core.read_bytes()).hexdigest(),
        "rand_after_srand_123456_msvc_lcg": [R1, R2],
        "sizes": [stats(1 << e) for e in (10, 12, 14, 16, 17, 18)],
    }
    out.write_text(json.dumps(res, indent=2) + "\n")
    for s in res["sizes"]:
        r, o = s["reference_transcription"], s["ours_drsbrg_overlay"]
        print(f"m=2^{s['m'].bit_length()-1}: ref BRG blocks={r['brg_branch_blocks']} fwd/self={r['brg_refs_forward_or_self(ref>=a)']} "
              f"first-half={r['brg_refs_in_first_half']} even={r['brg_refs_even']} distinct={r['brg_distinct_refs']} | "
              f"ours BRG nodes={o['brg_nodes']} fwd={o['brg_refs_forward_or_self']} first-half={o['brg_refs_in_first_half']} distinct={o['brg_distinct_refs']}")
    print("ref DRS distinct offsets per band (m=2^16):", res["sizes"][3]["reference_transcription"]["drs_branch_distinct_long_edge_offsets_per_dyadic_band"])
    print("R1,R2 =", R1, R2, " core.c sha256 =", res["core_c_sha256"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
