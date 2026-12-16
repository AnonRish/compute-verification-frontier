"""Fail when added lines carry a home-folder path, a default machine name or a private IPv4 address.

    python .github/scripts/leak_scan.py BASE_REV        # lines added in BASE_REV..HEAD
    python .github/scripts/leak_scan.py --files F ...   # whole files (for a local check before committing)

Only added lines are scanned. Text already in the history is not rewritten here (see OPSEC_NOTES.md), so old
evidence files do not fail the check, but nothing new may add to them. The patterns are generic: this file
names no user, host or address. Placeholders such as <home>, <REPO_ROOT>, ~ and the GitHub runner's own
/home/runner are allowed. Binary files are skipped. A line that contains the marker `leak-scan: synthetic` is skipped:
use it only on made-up test fixtures (for example the redactor's own tests), never on real output.
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
PATTERNS = {
    "windows home folder": re.compile(
        r"\b[A-Za-z]:(?:\\\\|\\|/)+Users(?:\\\\|\\|/)+(?!<|Public\b|Default\b|runneradmin\b|\.\.\.)[^\\/\s\"'<>`]+",
        re.I),
    "wsl home folder": re.compile(r"/mnt/[a-z]/Users/(?!<|Public\b|Default\b)[^/\s\"'<>`]+", re.I),
    "posix home folder": re.compile(r"(?<![\w.])/home/(?!runner\b|<|\.\.\.)[a-z_][a-z0-9_-]*"),
    "macos home folder": re.compile(r"(?<![\w:.])/Users/(?!<|Shared\b|\.\.\.)[A-Za-z][^/\s\"'<>`]*/"),
    "default windows machine name": re.compile(r"\b(?:DESKTOP|LAPTOP)-[A-Z0-9]{6,8}\b"),
    "private ipv4 address": re.compile(
        r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"),
}


SYNTHETIC = "leak-scan: synthetic"


def scan_line(text: str) -> list[str]:
    if SYNTHETIC in text:
        return []
    return [name for name, rx in PATTERNS.items() if rx.search(text)]


def added_lines(base: str):
    diff = subprocess.run(["git", "diff", "--unified=0", "--no-color", "--diff-filter=AM", f"{base}...HEAD"],
                          cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
    path, line_no = None, 0
    for raw in diff.stdout.splitlines():
        if raw.startswith("+++ "):
            path = raw[6:] if raw.startswith("+++ b/") else None
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            line_no = int(m.group(1)) if m else 0
        elif raw.startswith("+") and path:
            yield path, line_no, raw[1:]
            line_no += 1


def file_lines(paths: list[str]):
    for p in paths:
        data = (REPO / p).read_bytes() if not pathlib.Path(p).is_absolute() else pathlib.Path(p).read_bytes()
        if b"\0" in data[:8192]:
            continue
        for n, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            yield p, n, line


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    lines = file_lines(argv[1:]) if argv[0] == "--files" else added_lines(argv[0])
    hits = 0
    for path, n, text in lines:
        for name in scan_line(text):
            hits += 1
            print(f"LEAK: {path}:{n}: {name}")  # the matched text itself is not echoed
    print(f"{hits} leak(s) found")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
