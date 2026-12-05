"""Byte diff of two Windows PE builds of the same executable, with each differing byte mapped to a
PE field when it lies in the COFF header TimeDateStamp or in a debug-directory TimeDateStamp.
Phase 4, Step 4.1 (AUDIT_REPORT row A3, Windows build reproducibility).

    python pe_diff.py A.exe B.exe
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys


def ts_fields(a: bytes) -> dict[int, str]:
    """File offsets of the 4 bytes of every TimeDateStamp field -> field name."""
    pe = struct.unpack_from("<I", a, 0x3C)[0]
    nsec = struct.unpack_from("<H", a, pe + 6)[0]
    optsz = struct.unpack_from("<H", a, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", a, opt)[0]
    dd = opt + (112 if magic == 0x20B else 96)
    out = {pe + 8 + i: "COFF header TimeDateStamp" for i in range(4)}
    secs = []
    for i in range(nsec):
        o = pe + 24 + optsz + 40 * i
        vsz, va, rsz, rptr = struct.unpack_from("<IIII", a, o + 8)
        secs.append((a[o:o + 8].rstrip(b"\0").decode(), va, max(vsz, rsz), rptr))
    rva, size = struct.unpack_from("<II", a, dd + 6 * 8)
    for name, va, span, rptr in secs:
        if rva and va <= rva < va + span:
            fo = rptr + rva - va
            for k in range(size // 28):
                typ = struct.unpack_from("<I", a, fo + 28 * k + 12)[0]
                for i in range(4):
                    out[fo + 28 * k + 4 + i] = f"debug directory entry {k} (type {typ}, section {name}) TimeDateStamp"
    return out


def main() -> int:
    a, b = (open(p, "rb").read() for p in sys.argv[1:3])
    diff = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
    fields = ts_fields(a)
    doc = {"a": {"path": sys.argv[1], "bytes": len(a), "sha256": hashlib.sha256(a).hexdigest()},
           "b": {"path": sys.argv[2], "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()},
           "differing_bytes": len(diff) + abs(len(a) - len(b)),
           "differences": [{"offset": i, "a": a[i], "b": b[i], "field": fields.get(i, "other")} for i in diff[:64]],
           "only_timestamps_differ": len(a) == len(b) and all(i in fields for i in diff)}
    print(json.dumps(doc, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
