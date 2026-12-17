"""Run every R<nn>_*.py regression and print a table.

Each regression prints exactly one line 'R<nn> <slug>: FAIL (bypass present)' | 'PASS' | 'SKIP (...)'
and exits non-zero only on FAIL. A CONFIRMED finding's regression is expected to FAIL here while the
bypass exists (it asserts the SECURE behaviour). This driver exits non-zero if any regression FAILs,
which is the intended state until the findings are fixed.

    python run_all.py                  # Windows Python 3.12 or WSL python3 3.14, stdlib only
    python run_all.py --log runs/x.log # also write the output, with its header, to a file

The output starts with '#' header lines (audit gap A19): the commit, whether the tree had uncommitted changes, the UTC
start time, the command and the Python version, so a saved log says what it was run on.
"""
from __future__ import annotations

import datetime
import platform
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "packages" / "contracts"))
try:  # printed lines name binaries and checkouts: home folders, host and user become placeholders (OPSEC_NOTES.md)
    from cvf_contracts.redact import redact
except ImportError:  # pragma: no cover - packages/contracts is part of this checkout
    def redact(text, *_a, **_k):
        return text
# Phase 6 red-team reproducers that still discriminate. RP6a is NOT listed: it fixes the verifier's nonce through a
# test hook and replays precomputed answers, so against a wall-clock deadline it SKIPs ("cannot discriminate"), which
# is no evidence either way. Its property is asserted, with fresh nonces, by R07_f99_zero_storage_deadline.py.
PHASE6 = [HERE.parent / "phase6" / "RP6b_arena_hex64_newline.py"]


def _header(argv) -> list[str]:
    def git(*a):
        r = subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None
    status = git("status", "--porcelain", "--untracked-files=no")
    return [f"# commit {git('rev-parse', 'HEAD') or 'unknown'}",
            "# tree " + ("unknown" if status is None else ("clean" if not status else
                                                           f"{len(status.splitlines())} tracked file(s) modified")),
            f"# utc_start {datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}",
            "# command python " + " ".join(["evidence/redteam/regressions/run_all.py", *argv]),
            f"# python {platform.python_version()} ({platform.system()})"]


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    log = None
    if argv[:1] == ["--log"] and len(argv) == 2:
        log = Path(argv[1])
    elif argv:
        print("usage: run_all.py [--log PATH]", file=sys.stderr)
        return 2
    lines = _header(argv)
    for ln in lines:
        print(ln, flush=True)
    tests = sorted(p for p in HERE.glob("R[0-9][0-9]_*.py")) + [p for p in PHASE6 if p.is_file()]
    rows = []
    any_fail = False
    for t in tests:
        try:
            r = subprocess.run([sys.executable, "-I", str(t)], capture_output=True, text=True, timeout=1200)
            line = next((ln for ln in r.stdout.splitlines() if ": FAIL" in ln or ": PASS" in ln or ": SKIP" in ln),
                        (r.stdout.strip().splitlines() or [""])[-1])
            status = "FAIL" if ": FAIL" in line else "PASS" if ": PASS" in line else "SKIP" if ": SKIP" in line else "?"
            if status == "FAIL" or (status == "?" and r.returncode != 0):
                any_fail = True
            rows.append((t.name, status, line.strip(), r.returncode))
        except subprocess.TimeoutExpired:
            rows.append((t.name, "TIMEOUT", "timed out", None))
            any_fail = True
    w = max((len(n) for n, *_ in rows), default=10)
    body = ["=" * 80, f"{'regression':<{w}}  status  detail", "-" * 80]
    body += [f"{name:<{w}}  {status:<6}  {redact(line, REPO)}" for name, status, line, _ in rows]
    n_fail = sum(1 for _, s, *_ in rows if s in ("FAIL", "TIMEOUT"))
    n_pass = sum(1 for _, s, *_ in rows if s == "PASS")
    n_skip = sum(1 for _, s, *_ in rows if s == "SKIP")
    body += ["=" * 80, f"{len(rows)} regressions: {n_fail} FAIL, {n_pass} PASS, {n_skip} SKIP",
             "(FAIL is EXPECTED for a CONFIRMED finding: the test asserts the secure behaviour and so "
             "fails while the bypass is present.)"]
    print("\n".join(body))
    if log is not None:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(redact("\n".join(lines + body), REPO) + "\n", encoding="utf-8", newline="\n")
    return 1 if any_fail else 0


if __name__ == "__main__":
    sys.exit(main())
