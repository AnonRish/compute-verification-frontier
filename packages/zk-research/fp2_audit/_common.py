"""Shared helpers of the FlashProve 0.20.0 audit reproducers (standard library only).

Every reproducer here is a model of a limit that FlashProve states in its own files, or a check of our own code.
None executes, imports or links anything from the FlashProve clone; a1_label_binding.py only reads two text files.
"""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
FLASHPROVE = REPO / "external_bench" / "FlashProve-0.20.0"
FLASHPROVE_REV = "cb71ef0"  # tag 0.20.0; main c0b9013 has the same tree
P = 2 ** 128 - 9 * 2 ** 32 + 1  # FlashProve's field prime, spec/MACHINE.md line 6


OUTPUT_DIR = "evidence/track8_flashprove_v2"


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True).stdout.strip()


def meta(script: Path, measured: bool) -> dict:
    """measured: the script runs our own executable or reads FlashProve's files on this CPU; else a model."""
    commit = git("rev-parse", "HEAD")
    cpu = platform.processor() or platform.machine()
    # The audit's own output folder is left out: run_all writes each JSON before the next script runs.
    dirty = bool(git("status", "--porcelain", "--", ".", f":!{OUTPUT_DIR}"))
    return {"commit": commit, "working_tree_dirty": dirty, "dirty_check_excludes": OUTPUT_DIR,
            "platform": platform.platform(), "processor": cpu, "flashprove_revision": FLASHPROVE_REV,
            "script": script.name, "script_sha256": hashlib.sha256(script.read_bytes()).hexdigest(),
            "tag": f"[MEASURED_CPU:{cpu}:{commit[:7]}]" if measured else "[SIMULATED_ONLY]"}


class Checks:
    """A list of named expectations; a reproducer passes only if every one holds."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, name: str, expected, observed) -> bool:
        ok = expected == observed
        self.rows.append({"check": name, "expected": expected, "observed": observed, "ok": ok})
        return ok

    @property
    def ok(self) -> bool:
        return all(r["ok"] for r in self.rows)


def finish(doc: dict, checks: Checks, out: Path | None, t0: float) -> int:
    doc["checks"] = checks.rows
    doc["all_as_expected"] = checks.ok
    doc["wall_s"] = round(time.time() - t0, 2)
    text = json.dumps(doc, indent=1, default=str) + "\n"
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
    for r in checks.rows:
        print(("ok   " if r["ok"] else "FAIL ") + r["check"])
    print("all_as_expected", checks.ok)
    return 0 if checks.ok else 1


def is_probable_prime(n: int) -> bool:
    """Miller-Rabin with the first 25 primes as bases: exact below 3.3e24, a probable-prime test above (here it
    only picks moduli in FlashProve's range of q; no result depends on their primality)."""
    if n < 2:
        return False
    small = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97)
    for s in small:
        if n % s == 0:
            return n == s
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for a in small:
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True
