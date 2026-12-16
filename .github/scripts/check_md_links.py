"""Check relative links in tracked Markdown files. Standard library only.

    python .github/scripts/check_md_links.py            # every tracked .md outside the vendored trees
    python .github/scripts/check_md_links.py FILE ...   # only these files

A link is checked when it is relative: not http(s), mailto or a bare #anchor. The target path (without its
#fragment) must exist in the checkout. Anchors are not checked. Vendored upstream text, the
pilot's pre-registration records and evidence/ are reported but do not fail the run unless passed explicitly:
they are append-only or copied from upstream, and are not rewritten to fix old links.
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys
import urllib.parse

REPO = pathlib.Path(__file__).resolve().parents[2]
LINK = re.compile(r"(?<!\!)\[(?:[^\]\[]|\[[^\]]*\])*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
IMG = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?")
FENCE = re.compile(r"^(```|~~~)")
REPORT_ONLY = (
    "packages/pilot/external/",        # vendored upstream repositories
    "packages/contracts/spec/",        # vendored upstream RFC text (partial copy; PROVENANCE.json)
    "packages/contracts/checks/spec/",
    "packages/pilot/docs/",            # the pilot's pre-registration and deviation records
    "evidence/",                       # append-only
)


def targets(text: str):
    in_fence = False
    for n, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line.lstrip()):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        line = re.sub(r"`[^`]*`", "", line)  # links inside inline code are not links
        for m in list(LINK.finditer(line)) + list(IMG.finditer(line)):
            yield n, m.group(1)


def broken_links(path: str) -> list[tuple[int, str]]:
    src = REPO / path
    out = []
    for n, raw in targets(src.read_text(encoding="utf-8", errors="replace")):
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", raw) or raw.startswith("#"):
            continue
        rel = urllib.parse.unquote(raw.split("#", 1)[0].split("?", 1)[0])
        if not rel:
            continue
        dest = (REPO / rel.lstrip("/")) if rel.startswith("/") else (src.parent / rel)
        if not dest.exists():
            out.append((n, raw))
    return out


def main(argv: list[str]) -> int:
    explicit = bool(argv)
    files = argv or [f for f in subprocess.run(["git", "ls-files", "*.md"], cwd=REPO, capture_output=True,
                                                 text=True, check=True).stdout.splitlines()]
    failing = report_only = 0
    for f in files:
        bad = broken_links(f)
        if not bad:
            continue
        soft = not explicit and f.startswith(REPORT_ONLY)
        for n, raw in bad:
            print(f"{'note' if soft else 'BROKEN'}: {f}:{n}: {raw}")
        if soft:
            report_only += len(bad)
        else:
            failing += len(bad)
    print(f"{failing} broken relative links in checked files; {report_only} in report-only trees")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
