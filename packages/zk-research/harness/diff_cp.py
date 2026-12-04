"""Differential test: the Lean model (cvf-lookup eval-e3 / eval-tie) against FlashProve
cp_verify's own E arithmetic plus our C++ transcription of its lookup tie (bridge/cp_ref.cpp).

Agreement on these inputs is a test result, not a proof: it says that on the inputs listed, the
two programs printed the same values and verdicts.

    python harness/diff_cp.py --seed HEX --lean "EXE" --ref "CMD ..." --work DIR --out JSON
        [--n-e3 N] [--n-tie M]

--lean and --ref are command prefixes; " eval-e3"/" e3" and " eval-tie"/" tie" are appended.
Inputs are generated from the seed alone (SHA-256 counter mode), written to DIR, and fed to both.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path

P = 2**64 - 2**32 + 1
EDGE = sorted({0, 1, 2, 3, 7, P - 1, P - 2, (P - 1) // 2, (P + 1) // 2, 2**32 - 1, 2**32, 2**32 + 1,
               2**31, 2**63 - 1, 2**63, 2**64 - 2**33, P - 2**32})
assert all(0 <= e < P for e in EDGE)


class Rng:
    """Deterministic: SHA-256(seed || counter)."""

    def __init__(self, seed: bytes):
        self.seed, self.ctr, self.buf = seed, 0, b""

    def bytes(self, n: int) -> bytes:
        while len(self.buf) < n:
            self.buf += hashlib.sha256(self.seed + self.ctr.to_bytes(8, "little")).digest()
            self.ctr += 1
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def below(self, n: int) -> int:
        if n <= 1:
            return 0
        k = (n.bit_length() + 7) // 8 + 8
        return int.from_bytes(self.bytes(k), "little") % n  # bias < 2^-64

    def chance(self, num: int, den: int) -> bool:
        return self.below(den) < num

    def pick(self, xs):
        return xs[self.below(len(xs))]

    def field(self, edge_num: int = 3, edge_den: int = 10) -> int:
        return self.pick(EDGE) if self.chance(edge_num, edge_den) else self.below(P)


def e3_cases(rng: Rng, n: int) -> list[tuple[str, str]]:
    def elem():
        shape = rng.below(6)
        c = [rng.field(), rng.field(), rng.field()]
        if shape == 1:
            c[1] = c[2] = 0  # a base-field element
        elif shape == 2:
            c[0] = c[2] = 0  # a multiple of x
        elif shape == 3:
            c[0] = c[1] = 0  # a multiple of x^2
        elif shape == 4 and rng.chance(1, 4):
            c = [0, 0, 0]
        return c

    out = []
    for _ in range(n):
        op = rng.pick(["mul", "mul", "add", "sub", "pow", "inv", "inv"])
        a = elem()
        if op in ("mul", "add", "sub"):
            out.append(("e3:" + op, f"{op} {' '.join(map(str, a + elem()))}"))
        elif op == "pow":
            e = rng.pick([rng.below(16), rng.below(2**64), rng.pick([P - 2, P - 1, P, P + 1, 2**64 - 1, 2**32, 2**63])])
            out.append(("e3:pow", f"pow {' '.join(map(str, a))} {e}"))
        else:
            out.append(("e3:inv", f"inv {' '.join(map(str, a))}"))
    return out


def tie_line(J, T, B, keys, pads, alpha) -> str:
    nr = len(T)
    flat = [B[r][j] for r in range(nr) for j in range(J)]
    ws = [J, nr, len(keys), len(pads), *alpha, *T, *flat, *keys, *pads]
    return "tie " + " ".join(map(str, ws))


def honest_instance(rng: Rng):
    J = rng.pick([32, 32, 32, 16, 8])
    nr = 1 + rng.below(48)
    if rng.chance(1, 2):
        T = list(range(nr))  # a range table, as cp_verify's tau = null
    else:
        T = []
        while len(T) < nr:
            v = rng.field(1, 10)
            if v not in T:
                T.append(v)
    k = rng.below(160)
    rows = [rng.below(nr) for _ in range(k)]
    keys = [T[r] for r in rows]
    mult = [0] * nr
    for r in rows:
        mult[r] += 1
    t0 = rng.below(nr)
    np_ = rng.below(24)
    pads = [T[t0]] * np_ if rng.chance(4, 5) else sorted(T[rng.below(nr)] for _ in range(np_))
    B = [[(mult[r] >> j) & 1 for j in range(J)] for r in range(nr)]
    alpha = [rng.field(), rng.field(), rng.field()]
    special = rng.below(10)
    if special == 0:
        alpha = [0, 0, 0]
    elif special == 1 and keys:
        alpha = [rng.pick(keys), 0, 0]  # alpha at a key: Z = 0
    elif special == 2:
        alpha = [rng.field(), 0, 0]  # alpha in the base field
    return J, T, B, keys, pads, alpha, mult


def tie_cases(rng: Rng, n: int) -> list[tuple[str, str]]:
    out = []
    while len(out) < n:
        J, T, B, keys, pads, alpha, mult = honest_instance(rng)
        out.append(("tie:honest", tie_line(J, T, B, keys, pads, alpha)))
        kind = rng.pick(["key_outside", "bit_flip", "non_bit", "move_mult", "row_changed", "extra_key", "alpha_at_bad_key"])
        T2, B2, keys2, pads2, alpha2 = list(T), [list(r) for r in B], list(keys), list(pads), list(alpha)
        if kind in ("key_outside", "alpha_at_bad_key"):
            if not keys2:
                continue
            bad = rng.field()
            while bad in T2 or bad in pads2:
                bad = rng.field()
            keys2[rng.below(len(keys2))] = bad
            if kind == "alpha_at_bad_key":
                alpha2 = [bad, 0, 0]
            # multiplicities unchanged: the count still matches, only the tie can catch it
        elif kind == "bit_flip":
            r, j = rng.below(len(T2)), rng.below(J)
            B2[r][j] ^= 1
        elif kind == "non_bit":
            r, j = rng.below(len(T2)), rng.below(J)
            B2[r][j] = rng.pick([2, 3, P - 1, rng.below(P)])
            if B2[r][j] in (0, 1):
                B2[r][j] = 2
        elif kind == "move_mult":
            src = [r for r in range(len(T2)) if mult[r] > 0]
            if not src or len(T2) < 2:
                continue
            r = rng.pick(src)
            r2 = rng.below(len(T2) - 1)
            r2 = r2 + 1 if r2 >= r else r2
            m2 = list(mult)
            m2[r] -= 1
            m2[r2] += 1
            if m2[r2] >> J:
                continue
            B2 = [[(m2[x] >> j) & 1 for j in range(J)] for x in range(len(T2))]
        elif kind == "row_changed":
            src = [r for r in range(len(T2)) if mult[r] > 0]
            if not src:
                continue
            r = rng.pick(src)
            v = rng.field()
            while v in T2:
                v = rng.field()
            T2[r] = v
        elif kind == "extra_key":
            keys2.append(T2[rng.below(len(T2))])
        out.append(("tie:" + kind, tie_line(J, T2, B2, keys2, pads2, alpha2)))
    out = out[:n]
    # malformed lines: both must answer ERR
    out.append(("tie:malformed", "tie 32 2 1 0 1 2 3 4 5"))
    out.append(("tie:malformed", "tie x"))
    out.append(("tie:malformed", "tie 0 0 0 0 1 2"))  # alpha has two components
    # Every component generated is below p: cp_verify's Ex assumes it (vf_common.h:804-806) and
    # cp_ref answers ERR otherwise, while cvf-lookup reduces mod p. That contract is not compared.
    return out


def run(prefix: str, sub: str, inp: Path, outp: Path) -> tuple[int, float, list[str]]:
    cmd = shlex.split(prefix, posix=False) + [sub]
    t = time.perf_counter()
    with open(inp, "rb") as fi, open(outp, "wb") as fo:
        r = subprocess.run(cmd, stdin=fi, stdout=fo, stderr=subprocess.PIPE)
    dt = time.perf_counter() - t
    lines = outp.read_bytes().decode().replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return r.returncode, dt, lines


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", required=True)
    ap.add_argument("--lean", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-e3", type=int, default=20000)
    ap.add_argument("--n-tie", type=int, default=1200)
    a = ap.parse_args()
    seed = bytes.fromhex(a.seed)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    report = {"seed": a.seed, "p": P, "suites": {}, "verdict": None}
    ok_all = True
    for suite, gen, n, lsub, rsub in (("e3", e3_cases, a.n_e3, "eval-e3", "e3"), ("tie", tie_cases, a.n_tie, "eval-tie", "tie")):
        rng = Rng(seed + suite.encode())
        cases = gen(rng, n)
        inp = work / f"{suite}.in"
        inp.write_bytes(("\n".join(c[1] for c in cases) + "\n").encode())
        lc, lt, lo = run(a.lean, lsub, inp, work / f"{suite}.lean.out")
        rc, rt, ro = run(a.ref, rsub, inp, work / f"{suite}.ref.out")
        cats: dict[str, dict] = {}
        mism = []
        for i, (cat, line) in enumerate(cases):
            l = lo[i] if i < len(lo) else "<missing>"
            r = ro[i] if i < len(ro) else "<missing>"
            c = cats.setdefault(cat, {"n": 0, "agree": 0, "lean_accept": 0, "ref_accept": 0, "err_both": 0})
            c["n"] += 1
            if l == r:
                c["agree"] += 1
            elif len(mism) < 20:
                mism.append({"case": i, "category": cat, "input_head": line[:200], "lean": l[:300], "ref": r[:300]})
            if suite == "tie":
                c["lean_accept"] += l.endswith(" 1")
                c["ref_accept"] += r.endswith(" 1")
                c["err_both"] += (l == "ERR" and r == "ERR")
        agree = sum(c["agree"] for c in cats.values())
        ok = lc == 0 and rc == 0 and len(lo) == len(cases) and len(ro) == len(cases) and agree == len(cases)
        honest = cats.get("tie:honest")
        if honest is not None and (honest["lean_accept"] != honest["n"] or honest["ref_accept"] != honest["n"]):
            ok = False
        ok_all &= ok
        report["suites"][suite] = {
            "cases": len(cases), "agree": agree, "pass": ok,
            "lean": {"cmd": a.lean + " " + lsub, "exit": lc, "wall_s": round(lt, 3), "lines": len(lo)},
            "ref": {"cmd": a.ref + " " + rsub, "exit": rc, "wall_s": round(rt, 3), "lines": len(ro)},
            "input_sha256": sha(inp), "lean_out_sha256": sha(work / f"{suite}.lean.out"),
            "ref_out_sha256": sha(work / f"{suite}.ref.out"),
            "categories": cats, "mismatches": mism,
        }
    report["verdict"] = "PASS" if ok_all else "FAIL"
    Path(a.out).write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({s: {k: v for k, v in d.items() if k in ("cases", "agree", "pass")} for s, d in report["suites"].items()}))
    print(report["verdict"])
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
