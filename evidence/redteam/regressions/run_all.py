"""Run every R<nn>_*.py regression and print a table.

Each regression prints exactly one line 'R<nn> <slug>: FAIL (bypass present)' | 'PASS' | 'SKIP (...)'
and exits non-zero only on FAIL. A CONFIRMED finding's regression is expected to FAIL here while the
bypass exists (it asserts the SECURE behaviour). This driver exits non-zero if any regression FAILs,
which is the intended state until the findings are fixed.

    python run_all.py        # Windows Python 3.12 or WSL python3 3.14, stdlib only
"""
from __future__ import annotations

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


def main() -> int:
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
    print("=" * 80)
    print(f"{'regression':<{w}}  status  detail")
    print("-" * 80)
    for name, status, line, _ in rows:
        print(f"{name:<{w}}  {status:<6}  {redact(line, REPO)}")
    print("=" * 80)
    n_fail = sum(1 for _, s, *_ in rows if s in ("FAIL", "TIMEOUT"))
    n_pass = sum(1 for _, s, *_ in rows if s == "PASS")
    n_skip = sum(1 for _, s, *_ in rows if s == "SKIP")
    print(f"{len(rows)} regressions: {n_fail} FAIL, {n_pass} PASS, {n_skip} SKIP")
    print("(FAIL is EXPECTED for a CONFIRMED finding: the test asserts the secure behaviour and so "
          "fails while the bypass is present.)")
    return 1 if any_fail else 0


if __name__ == "__main__":
    sys.exit(main())
