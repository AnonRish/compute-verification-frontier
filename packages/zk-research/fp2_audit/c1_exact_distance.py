"""Priority C (1): an exact check of a small parity-check matrix's light words, beside plan/distance.py's floats.

FlashProve 0.20.0: "Nothing shows that a given matrix has its two distances. plan/distance.py evaluates it in
floating point" (spec/LIMITS.md line 89); a *word* is z != 0 with z A = 0 mod p (spec/MATRIX.md line 50); plan/
distance.py bounds the chance, over the draw, that a matrix has a light word (numpy/scipy floats; line 169 adds 0.01
for "equal keys, further tries and rounding").

This builds a matrix by our reading of spec/MATRIX.md (dealings, cubes, halves, flips, the mix, the try rule, strings
H(name | u64 i; 11)), at a toy size of our choosing that plan/fixed.txt does not list, and checks it exactly:
  * the width rule 2^(W-1) > sides x c x (A div 2) x 2^(k-2) + 2, in integers;
  * the try rule: which of the eight tries passes (no four places share their cube in all three dealings);
  * no word of weight 1, 2 or 3 (exhaustive). Weight 1 and 2 exactly over the integers; weight 3 by a filter
    modulo the prime 2^31 - 1 whose every survivor is re-checked modulo p. The filter is sound because all 3 x 3
    minors are integers under 6 x 48^3 < p: a minor nonzero modulo 2^31 - 1 is nonzero over Z, so nonzero mod p;
  * every 4-set of places that shares its cubes in all three dealings, exactly modulo p (the try rule's case);
  * positive controls on copies of the matrix: a duplicated row is found as a weight-2 word, a row made from two
    others as a weight-3 word.
It is not FlashProve's code and was not compared with plan/matrices.py; it shows that a given small matrix's light
words can be certified exactly, and why that does not reach the listed sizes (the count of supports is printed).

    python -I c1_exact_distance.py [--out JSON]
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import math
import struct
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

P = C.P
PF = 2 ** 31 - 1
LINE = {"slots": 256, "dealings": [(5, 24), (5, 24), (5, 24)], "range": 16, "width": 12, "sides": 1}


def Htag(x: bytes, tag: int) -> bytes:
    """spec/MACHINE.md line 7: the first 32 bytes of BLAKE2b-512, with the tag byte appended."""
    x = x + bytes([tag]) if len(x) % 2 == 0 else x + b"\x00" + bytes([tag + 128])
    return hashlib.blake2b(x, digest_size=64).digest()[:32]


class Stream:
    def __init__(self, name: bytes):
        self.name, self.buf, self.i = name, bytearray(), 0

    def take(self, n: int) -> bytes:
        while len(self.buf) < n:
            self.buf += Htag(self.name + struct.pack("<Q", self.i), 11)
            self.i += 1
        out, self.buf = bytes(self.buf[:n]), self.buf[n:]
        return out


def dealing(S: int, k: int, c: int, A: int, j: int, data: bytes) -> tuple[list[int], list[list[int]]]:
    """(cube of each place, rows: for each place its 16 B coefficients in this dealing)."""
    F = (k + 1) * S // 2 ** k
    Bk = -(-F // c)
    word = lambda i: int.from_bytes(data[8 * i: 8 * i + 8], "little")
    keys = [word(x) for x in range(S)]
    flip = [kk & 1 for kk in keys]
    if j == 0:
        slot = list(range(S))
    else:
        order = sorted(range(S), key=lambda x: (keys[x], x))
        slot = [0] * S
        for y, x in enumerate(order):
            slot[x] = y
    mix = sorted(range(Bk * c), key=lambda f: (word(S + f), f))
    pos = {f: i for i, f in enumerate(mix)}
    base = 8 * (S + Bk * c)
    a = lambda i, l: (int.from_bytes(data[base + 2 * (16 * i + l): base + 2 * (16 * i + l) + 2], "little") % A) - A // 2
    rows, cubes = [], []
    for x in range(S):
        cube, addr = slot[x] >> k, slot[x] & (2 ** k - 1)
        halves = [q for q in range(k) if addr >> q & 1] + ([k] if addr & 1 == 0 else [])
        row = [0] * (16 * Bk)
        sgn = 1 - 2 * flip[x]
        for q in halves:
            i = pos[cube * (k + 1) + q]
            b = i // c
            for l in range(16):
                row[16 * b + l] += sgn * a(i, l)
        rows.append(row)
        cubes.append(cube)
    return cubes, rows


def build(line: dict) -> dict:
    S, A = line["slots"], line["range"]
    ds = line["dealings"]
    name = struct.pack("<8I", S, A, *[v for kc in ds for v in kc])
    st = Stream(name)
    tries = []
    for t in range(8):
        parts = []
        for j, (k, c) in enumerate(ds):
            F = (k + 1) * S // 2 ** k
            Bk = -(-F // c)
            parts.append(dealing(S, k, c, A, j, st.take(8 * S + 40 * Bk * c)))
        triples = defaultdict(list)
        for x in range(S):
            triples[tuple(p[0][x] for p in parts)].append(x)
        crowded = [v for v in triples.values() if len(v) >= 4]
        tries.append({"parts": parts, "crowded_triples": crowded})
    chosen = next((t for t in range(8) if not tries[t]["crowded_triples"]), 7)
    parts = tries[chosen]["parts"]
    rows = [sum((p[1][x] for p in parts), []) for x in range(S)]
    failed = []
    for t in range(8):
        if tries[t]["crowded_triples"]:
            trows = [sum((pp[1][x] for pp in tries[t]["parts"]), []) for x in range(S)]
            for group in tries[t]["crowded_triples"]:
                for four in itertools.combinations(group, 4):
                    failed.append({"try": t, "places": list(four), "rank_mod_p": rank_mod([trows[x] for x in four], P)})
    return {"rows": rows, "try": chosen, "passed": not tries[chosen]["crowded_triples"], "failed_try_4sets": failed,
            "crowded_per_try": [len(t["crowded_triples"]) for t in tries], "crowded": tries[chosen]["crowded_triples"]}


def normalized(row: list[int]) -> tuple:
    nz = next((v for v in row if v), 0)
    if nz == 0:
        return ()
    g = math.gcd(*[abs(v) for v in row if v])
    s = 1 if nz > 0 else -1
    return tuple(s * v // g for v in row)


def weight12(rows: list[list[int]]) -> tuple[list[int], list[tuple[int, int]]]:
    zero = [i for i, r in enumerate(rows) if not any(r)]
    seen, pairs = {}, []
    for i, r in enumerate(rows):
        n = normalized(r)
        if n and n in seen:
            pairs.append((seen[n], i))
        seen.setdefault(n, i)
    return zero, pairs


def rank_mod(rows: list[list[int]], p: int) -> int:
    m = [[v % p for v in r] for r in rows]
    rank = 0
    for c in range(len(m[0])):
        piv = next((i for i in range(rank, len(m)) if m[i][c]), None)
        if piv is None:
            continue
        m[rank], m[piv] = m[piv], m[rank]
        inv = pow(m[rank][c], p - 2, p)
        m[rank] = [x * inv % p for x in m[rank]]
        for i in range(len(m)):
            if i != rank and m[i][c]:
                f = m[i][c]
                m[i] = [(x - f * y) % p for x, y in zip(m[i], m[rank])]
        rank += 1
    return rank


def weight3(rows: list[list[int]]) -> tuple[list[tuple[int, int, int]], int]:
    """Every triple a < b < c with rank < 3 mod p. Returns (triples, filter survivors re-checked mod p)."""
    M = np.array(rows, dtype=np.int64) % PF
    S = len(rows)
    found, survivors = [], 0
    for a in range(S):
        for b in range(a + 1, S):
            ra, rb = M[a], M[b]
            # two columns where (ra, rb) has an invertible 2x2 minor mod PF
            piv = None
            nza = np.nonzero(ra)[0]
            for p1 in nza[:4]:
                det = (ra[p1] * rb - rb[p1] * ra) % PF
                q = np.nonzero(det)[0]
                if len(q):
                    piv = (int(p1), int(q[0]), int(det[q[0]]))
                    break
            if piv is None:  # ra, rb dependent mod PF: weight 2 mod PF; weight12() decides it exactly
                continue
            p1, p2, d = piv
            dinv = pow(d, PF - 2, PF)
            rest = M[b + 1:]
            if not len(rest):
                continue
            # solve alpha ra + beta rb = rc on columns p1, p2 (Cramer), for every c > b at once
            alpha = ((rest[:, p1] * rb[p2] - rest[:, p2] * rb[p1]) % PF) * dinv % PF
            beta = ((ra[p1] * rest[:, p2] - ra[p2] * rest[:, p1]) % PF) * dinv % PF
            resid = (rest - (alpha[:, None] * ra[None, :]) % PF - (beta[:, None] * rb[None, :]) % PF) % PF
            hit = np.nonzero(~resid.any(axis=1))[0]
            for h in hit:
                c = b + 1 + int(h)
                survivors += 1
                if rank_mod([rows[a], rows[b], rows[c]], P) < 3:
                    found.append((a, b, c))
    return found, survivors


def run() -> tuple[dict, C.Checks]:
    ck = C.Checks()
    line = LINE
    W, A = line["width"], line["range"]
    width_ok = all(2 ** (W - 1) > line["sides"] * c * (A // 2) * 2 ** (k - 2) + 2 for k, c in line["dealings"])
    m = build(line)
    rows = m["rows"]
    zero, pairs = weight12(rows)
    t3 = time.time()
    triples, surv = weight3(rows)
    t3 = time.time() - t3
    crowd4 = []
    for group in m["crowded"]:
        for four in itertools.combinations(group, 4):
            crowd4.append({"places": list(four), "rank_mod_p": rank_mod([rows[x] for x in four], P)})
    # positive controls on copies
    dup = [list(r) for r in rows]
    dup[1] = list(dup[0])
    z2, p2 = weight12(dup)
    tri = [list(r) for r in rows]
    tri[2] = [u + 3 * v for u, v in zip(tri[0], tri[1])]
    t3c, _ = weight3(tri[:40])
    first = {"slots": 2097152, "distance": 3640}  # plan/fixed.txt line 2
    supports_log2 = (math.lgamma(first["slots"] + 1) - math.lgamma(first["distance"]) -
                     math.lgamma(first["slots"] - first["distance"] + 2)) / math.log(2)
    doc = {"schema": "fp2-audit-exact-distance/1", "line": line, "columns": len(rows[0]),
           "width_rule_holds": width_ok, "try_taken": m["try"], "try_passed": m["passed"],
           "crowded_triples_per_try": m["crowded_per_try"],
           "weight1_words": zero, "weight2_words": pairs, "weight3_words": triples,
           "weight3_filter_survivors_rechecked_mod_p": surv, "weight3_wall_s": round(t3, 1),
           "crowded_4_sets_in_taken_try": crowd4,
           "crowded_4_sets_in_failed_tries": m["failed_try_4sets"],
           "controls": {"duplicated_row_found_as_weight2": (0, 1) in p2,
                        "combined_row_found_as_weight3": (0, 1, 2) in t3c},
           "listed_first_line": {**first, "log2_supports_of_weight_distance_minus_1": round(supports_log2, 1),
                                 "reading": "an exhaustive certificate at the listed sizes is out of reach; there "
                                            "FlashProve's evidence is the chance bound (plan/distance.py in floats, "
                                            "a looser variant proved in Lean from certificates, spec/MATRIX.md line 52)."},
           "proposed": "evaluate plan/distance.py's bound with outward-rounded intervals (or exact rationals with "
                       "certified log bounds), so the stated 2^-130 is a proved bound, not a float; not done here."}
    ck.add("width rule holds for the toy line", True, width_ok)
    ck.add("no word of weight 1 (zero row)", [], zero)
    ck.add("no word of weight 2 (two proportional rows)", [], pairs)
    ck.add("no word of weight 3 (exhaustive; filter survivors re-checked mod p)", [], triples)
    ck.add("control: a duplicated row is found as a weight-2 word", True, doc["controls"]["duplicated_row_found_as_weight2"])
    ck.add("control: a row made of two others is found as a weight-3 word", True, doc["controls"]["combined_row_found_as_weight3"])
    return doc, ck


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    t0 = time.time()
    doc, ck = run()
    doc["meta"] = C.meta(Path(__file__), measured=False)
    doc["meta"]["note"] = "an exact computation on a toy matrix built by our reading of the spec: [SIMULATED_ONLY]"
    return C.finish(doc, ck, a.out, t0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
