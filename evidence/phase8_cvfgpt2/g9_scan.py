"""Gate G9 of Inference Proofs (`iproofs validate`, RFC-0013 G9: SEC-1 to SEC-11, tokens, private keys, addresses,
host identifiers and home folders) over this repository's own files, with the benchmark's own scanner.

    <benchmark venv>/bin/python -I g9_scan.py SRC BASE_LIST OUT_JSON

SRC is a `git archive` of the commit under test, unpacked; BASE_LIST is the file of paths that changed since the
phase's base commit (`git diff --name-only BASE HEAD`). `iproofs.validate.tree.scan_text` is imported from the
benchmark's installed harness (export 25769c4), so the patterns, the allowances (version fields, `pkg==` pins) and the
binary-file rule are the benchmark's, not a copy. Every tracked file is scanned; the hits in the changed files are the
gate for this phase, and the hits elsewhere are listed apart (text already in the history is not rewritten,
OPSEC_NOTES.md). Exit 1 when a changed file has a hit.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from iproofs.validate.tree import scan_text


def main(argv: list[str]) -> int:
    src, base_list, out = Path(argv[0]), Path(argv[1]), Path(argv[2])
    changed = {ln.strip() for ln in base_list.read_text(encoding="utf-8").splitlines() if ln.strip()}
    hits_changed, hits_other, n_files, n_binary = [], [], 0, 0
    for f in sorted(p for p in src.rglob("*") if p.is_file()):
        rel = f.relative_to(src).as_posix()
        data = f.read_bytes()
        n_files += 1
        if b"\0" in data[:8000]:
            n_binary += 1
            continue
        for h in scan_text(data.decode("utf-8", errors="replace"), rel):
            row = {"where": h.path, "rule": h.rule, "message": h.message}
            (hits_changed if rel in changed else hits_other).append(row)
    doc = {"schema": "cvf.g9-scan/1", "files": n_files, "binary_skipped": n_binary, "changed_files": len(changed),
           "hits_in_changed_files": hits_changed, "hits_elsewhere": hits_other, "pass": not hits_changed}
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in doc.items()}))
    return 0 if doc["pass"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
