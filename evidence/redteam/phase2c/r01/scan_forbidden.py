"""Forbidden-token scan of the Lean sources (the scan of evidence/track2_zk/final/sorry-scan.txt).

    python scan_forbidden.py ZK_DIR OUT_TXT [BUILD_LOG ...]

Scans every .lean file under ZK_DIR/lean and ZK_DIR/scripts for: sorry, admit, --unsound-skip-,
native_decide, axiom declarations, implemented_by, extern. Each BUILD_LOG (the full output of a
`lake build`) is also searched for the word "sorry" (Lean reports "declaration uses 'sorry'").
Writes the report to OUT_TXT and exits 1 if any hit is found. Stdlib only.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PATTERNS = {
    "sorry": re.compile(r"\bsorry\b"),
    "admit": re.compile(r"\badmit\b"),
    "unsound-skip": re.compile(r"--unsound-skip-"),
    "native_decide": re.compile(r"native_decide"),
    "axiom declaration": re.compile(r"(?m)^\s*(?:@\[[^\]]*\]\s*)?(?:private\s+|protected\s+|noncomputable\s+)*axiom\s"),
    "implemented_by": re.compile(r"implemented_by"),
    "extern": re.compile(r"\bextern\b"),
}


def main() -> int:
    zk, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    logs = [Path(p) for p in sys.argv[3:]]
    files = sorted([*(zk / "lean").rglob("*.lean"), *(zk / "scripts").rglob("*.lean")])
    head = subprocess.run(["git", "-C", str(zk), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(zk), "status", "--porcelain", "--", "."], capture_output=True,
                           text=True).stdout.strip()
    hits = []
    for f in files:
        text = f.read_text(encoding="utf-8")
        for name, rx in PATTERNS.items():
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                hits.append(f"{f.relative_to(zk).as_posix()}:{line}: {name}")
    log_hits = []
    for lg in logs:
        for i, ln in enumerate(lg.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if re.search(r"sorry", ln, re.IGNORECASE):
                log_hits.append(f"{lg.name}:{i}: {ln.strip()}")
    rep = [
        "# scan: every .lean file under packages/zk-research/lean and packages/zk-research/scripts",
        "# pattern: \\bsorry\\b | \\badmit\\b | --unsound-skip- | native_decide | axiom declarations | "
        "implemented_by | \\bextern\\b",
        f"# commit: {head}  (packages/zk-research uncommitted changes: {'yes' if dirty else 'none'})",
        f"# files scanned: {len(files)}",
        *[f"#   {f.relative_to(zk).as_posix()}" for f in files],
        f"# hits: {len(hits)}",
        *hits,
        f"# build logs searched for 'sorry' (case-insensitive): {len(logs)}",
        *[f"#   {lg.name}" for lg in logs],
        f"# build-log hits: {len(log_hits)}",
        *log_hits,
    ]
    out.write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep))
    return 1 if hits or log_hits else 0


if __name__ == "__main__":
    sys.exit(main())
