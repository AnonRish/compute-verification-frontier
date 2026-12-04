"""Explain each mutated tie instance that both sides accepted in a diff_cp.py run.

    python harness/diff_accepts.py WORK OUT.json

A mutated instance (a key outside the table, moved multiplicities, a changed row) can only pass
the tie at a challenge alpha that is a root of Z - a P_0. diff_cp.py draws alpha at such points on
purpose in some instances: alpha = 0, alpha at a key, alpha in the base field. For every accepted
mutated instance this lists alpha, whether alpha is a padding key (then a = 0 and Z = 0), and
whether Z = 0.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    work = Path(sys.argv[1])
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import diff_cp  # noqa: PLC0415

    rep = json.loads((work / "diff_cp.json").read_text())
    seed = bytes.fromhex(rep["seed"])
    cases = diff_cp.tie_cases(diff_cp.Rng(seed + b"tie"), rep["suites"]["tie"]["cases"] - 3)
    lean = (work / "tie.lean.out").read_text().splitlines()
    rows = []
    for (cat, line), out in zip(cases, lean):
        if cat == "tie:honest" or not out.endswith(" 1"):
            continue
        w = list(map(int, line.split()[1:]))
        J, nr, k, np_ = w[:4]
        alpha = w[4:7]
        rest = w[7:]
        keys = rest[nr + nr * J: nr + nr * J + k]
        pads = rest[nr + nr * J + k:]
        o = list(map(int, out.split()))
        Z, a, P0 = o[0:3], o[3:6], o[6:9]
        base = alpha[1] == 0 and alpha[2] == 0
        rows.append({
            "category": cat, "alpha": alpha, "alpha_in_base_field": base,
            "alpha_is_padding_key": base and alpha[0] in pads,
            "alpha_is_key": base and alpha[0] in keys,
            "Z_zero": Z == [0, 0, 0], "a_zero": a == [0, 0, 0], "P0_zero": P0 == [0, 0, 0],
        })
    explained = sum(1 for r in rows if r["Z_zero"] and (r["a_zero"] or r["P0_zero"]))
    doc = {"accepted_mutated": len(rows), "explained_by_a_root_alpha": explained, "rows": rows}
    Path(sys.argv[2]).write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps({k: v for k, v in doc.items() if k != "rows"}))
    by = {}
    for r in rows:
        key = (r["category"], r["alpha_is_padding_key"], r["alpha_is_key"], r["Z_zero"], r["a_zero"], r["P0_zero"])
        by[key] = by.get(key, 0) + 1
    for key, n in sorted(by.items()):
        print(n, key)
    return 0


if __name__ == "__main__":
    sys.exit(main())
