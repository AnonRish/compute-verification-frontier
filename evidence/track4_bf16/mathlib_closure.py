"""Which Mathlib modules have no .olean (cache files that failed to decompress, Windows MAX_PATH),
and is any of them in the import closure of the real package? Phase 4, Step 4.1.

    python mathlib_closure.py REAL_DIR OUT_JSON

Lists every Mathlib/**/*.lean source of REAL_DIR/.lake/packages/mathlib whose .olean is missing
under .lake/build/lib/lean, computes the transitive `import` closure of REAL_DIR/lean/**/*.lean by
parsing the import lines of the sources (Mathlib, Batteries, Aesop, Qq, ProofWidgets, Plausible,
ImportGraph, LeanSearchClient packages), and reports the intersection. Exit 1 if it is non-empty.
Paths are read with the \\\\?\\ prefix so that long paths do not fail.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

IMPORT_AT = re.compile(r"(?:public\s+)?(?:meta\s+)?import\s+(?:all\s+)?([A-Za-z0-9_.«»']+)")
KEYWORD_AT = re.compile(r"(?:module|prelude)\b")


def header_imports(text: str) -> list[str]:
    """The imports of a Lean file's header only: `module` / `prelude` / `import` commands and
    comments, up to the first other token. (Run mathlib-closure-1 matched every line starting with
    `import`, including lines inside doc comments, and so reported all of Mathlib as the closure.)"""
    i, n, out = 0, len(text), []
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if text.startswith("--", i):
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if text.startswith("/-", i):
            depth, j = 1, i + 2
            while j < n and depth:
                if text.startswith("/-", j):
                    depth, j = depth + 1, j + 2
                elif text.startswith("-/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            i = j
            continue
        m = IMPORT_AT.match(text, i)
        if m:
            out.append(m.group(1))
            i = m.end()
            continue
        m = KEYWORD_AT.match(text, i)
        if m:
            i = m.end()
            continue
        break
    return out


def long(p: Path) -> str:
    s = str(p.resolve())
    return s if s.startswith("\\\\?\\") or os.name != "nt" else "\\\\?\\" + s


def main() -> int:
    real, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    pk = real / ".lake" / "packages"
    roots = {}  # top-level module prefix -> package source root
    for d in pk.iterdir():
        if d.is_dir():
            for top in d.iterdir():
                if top.is_dir() and top.name[0].isupper() and not top.name.startswith("."):
                    roots.setdefault(top.name, d)
                if top.suffix == ".lean" and top.stem[0].isupper():
                    roots.setdefault(top.stem, d)
    ml = pk / "mathlib"
    missing = []
    total = 0
    for dirpath, _dirs, files in os.walk(long(ml / "Mathlib")):
        for f in files:
            if not f.endswith(".lean"):
                continue
            total += 1
            src = Path(dirpath) / f
            rel = Path(str(src).replace("\\\\?\\", "")).relative_to(ml)
            olean = ml / ".lake" / "build" / "lib" / "lean" / rel.with_suffix(".olean")
            if not os.path.exists(long(olean)):
                missing.append(".".join(rel.with_suffix("").parts))

    def source_of(mod: str) -> Path | None:
        top = mod.split(".")[0]
        if top not in roots:
            return None
        p = roots[top] / Path(*mod.split(".")).with_suffix(".lean")
        return p if os.path.exists(long(p)) else None

    seen: set[str] = set()
    stack = []
    for f in (real / "lean").rglob("*.lean"):
        stack += header_imports(f.read_text(encoding="utf-8"))
    external = set()
    while stack:
        m = stack.pop()
        if m in seen:
            continue
        seen.add(m)
        src = source_of(m)
        if src is None:
            external.add(m)
            continue
        with open(long(src), encoding="utf-8") as fh:
            stack += header_imports(fh.read())
    closure_mathlib = sorted(m for m in seen if m.startswith("Mathlib"))
    inter = sorted(set(missing) & seen)
    doc = {"mathlib_sources": total, "missing_oleans": sorted(missing), "missing_count": len(missing),
           "closure_size": len(seen), "closure_mathlib_modules": len(closure_mathlib),
           "closure_not_resolved_to_a_package_source (core Lean / ZkResearch / ZkReal)": len(external),
           "missing_in_closure": inter, "pass": not inter}
    out.write_text(json.dumps(doc, indent=1))
    print(json.dumps({k: v for k, v in doc.items()}, indent=1))
    return 0 if not inter else 1


if __name__ == "__main__":
    sys.exit(main())
