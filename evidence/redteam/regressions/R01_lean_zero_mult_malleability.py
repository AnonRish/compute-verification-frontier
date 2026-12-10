"""R01  lean-zero-mult-malleability

CONFIRMED finding T1a-MALLEABILITY: `cvf-lookup verify` accepts a proof padded with
zero-multiplicity entries for table rows the request never uses. The honest proof lists only rows
with multiplicity >= 1; a padded proof is a DIFFERENT proof of the SAME true statement
(ys = hswish(xs)), so this is malleability / non-canonical acceptance.

SECURE behaviour (asserted here, so this test FAILS while the bypass exists): a proof carrying an
entry with multiplicity 0 is rejected (the multiplicity list must be the canonical minimal one).

This tests the verifier built FROM THE CURRENT CHECKOUT, so it turns PASS once the bug is fixed and
the binary is rebuilt. Binary resolution (AUDIT_REPORT A9: no silent fallback to a stale build):
  1. $CVF_LOOKUP_EXE, if set: that exact file (it must exist, else SKIP); labelled as operator-supplied.
  2. Otherwise `lake build cvf-lookup` is run in <repo>/packages/zk-research first (incremental: a no-op
     when the build is current), and then <repo>/packages/zk-research/.lake/build/bin/cvf-lookup[.exe]
     is used. If lake is missing or the build fails: SKIP. There is no other fallback (the former WSL
     /var/tmp fallback could pick up a build older than the checkout).
The binary's path, SHA-256, the checkout's git HEAD and how it was obtained are printed in the result
line, so run_all.py's table records them. SKIP (never PASS) when no fresh binary exists or the honest
proof does not accept. No network; writes only to a temp dir (and lake's own build directory).
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PINNED_TABLE = "10e8f2f3c623492e7df746dc98ab8e012d0840c10f0bb54c535a5aa6f8d4c77e"
REPO = Path(__file__).resolve().parents[3]
ZK = REPO / "packages" / "zk-research"
NATIVE = ZK / ".lake" / "build" / "bin" / ("cvf-lookup.exe" if os.name == "nt" else "cvf-lookup")
CODES = 65536
SLUG = "R01 lean-zero-mult-malleability"


def hsA(u):
    return 0 if u + 768 <= 32768 else min(u + 768 - 32768, 1536)


def hswish(u):
    if 32768 <= u:
        return 32768 + (u - 32768) * hsA(u) // 1536
    return 32768 - ((32768 - u) * hsA(u) + 1535) // 1536


def git_head():
    try:
        r = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=30)
        return r.stdout.strip() or "?"
    except OSError:
        return "?"


def resolve():
    """(exe, prefix, mapper, label) for the verifier under test, or (None, reason)."""
    env = os.environ.get("CVF_LOOKUP_EXE")
    if env:
        if Path(env).is_file():
            return (env, [], str, "operator-supplied $CVF_LOOKUP_EXE")
        return (None, f"$CVF_LOOKUP_EXE={env} does not exist")
    lake = shutil.which("lake")
    if not lake:
        return (None, "lake not on PATH: cannot build cvf-lookup from this checkout (no fallback)")
    b = subprocess.run([lake, "build", "cvf-lookup"], cwd=str(ZK), capture_output=True, text=True, timeout=1800)
    if b.returncode != 0:
        return (None, f"`lake build cvf-lookup` failed (exit {b.returncode}): {(b.stderr or b.stdout)[-300:]!r}")
    if not NATIVE.is_file():
        return (None, f"`lake build cvf-lookup` succeeded but {NATIVE} is missing")
    return (str(NATIVE), [], str, "fresh `lake build cvf-lookup` of this checkout")


def sha256_of(prefix, exe):
    return hashlib.sha256(Path(exe).read_bytes()).hexdigest()


def run(prefix, exe, mapper, *args, timeout=120):
    cmd = (prefix + [exe] + [mapper(x) if isinstance(x, Path) else x for x in args])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
    return r.returncode, (lines[-1] if lines else "")


def enc(ents):
    return b"".join(r.to_bytes(4, "little") + m.to_bytes(4, "little") for r, m in ents)


def meta(commit, n, d):
    return f"cvf-lookup-proof 1\ntable hswish-q8.8-v1\ncommitment {commit}\nn {n}\nentries {d}\n".encode()


def skip(msg):
    print(f"{SLUG}: SKIP ({msg})")
    return 0


def main() -> int:
    r = resolve()
    if r[0] is None:
        return skip(r[1])
    exe, prefix, mapper, label = r
    sha = sha256_of(prefix, exe)
    prov = f"[binary {exe} sha256={sha} ({label}); checkout HEAD {git_head()}]"
    print(f"# cvf-lookup under test: {prov}")

    tmp = Path(tempfile.mkdtemp(prefix="r01_"))
    try:
        model = tmp / "table.safetensors"
        rc, _ = run(prefix, exe, mapper, "dump-table", model)
        commit = hashlib.sha256(model.read_bytes()).hexdigest() if model.exists() else "?"
        if commit != PINNED_TABLE:
            return skip(f"dump-table commitment {commit} != pinned {PINNED_TABLE} (environment) {prov}")

        req = [100, 2000, 40000, 32768, 65535]
        claimed = [hswish(x) for x in req]
        ents = sorted((x, 1) for x in set(req))
        proof = tmp / "proof"
        proof.mkdir()
        (proof / "mult.bin").write_bytes(enc(ents))
        (proof / "meta.txt").write_bytes(meta(commit, len(req), len(ents)))
        (tmp / "request.txt").write_text(" ".join(map(str, req)) + "\n")
        (tmp / "claimed.txt").write_text(" ".join(map(str, claimed)) + "\n")

        code, last = run(prefix, exe, mapper, "verify", commit, tmp / "request.txt", tmp / "claimed.txt", proof)
        if not (code == 0 and last == "YES"):
            return skip(f"honest proof did not accept (exit {code}, '{last}'): environment problem {prov}")

        unused = next(x for x in range(CODES) if x not in set(req))
        padded = sorted(ents + [(unused, 0)])
        (proof / "mult.bin").write_bytes(enc(padded))
        (proof / "meta.txt").write_bytes(meta(commit, len(req), len(padded)))
        code2, last2 = run(prefix, exe, mapper, "verify", commit, tmp / "request.txt", tmp / "claimed.txt", proof)

        if code2 == 0 and last2 == "YES":
            print(f"{SLUG}: FAIL (bypass present) -- zero-multiplicity-padded proof ACCEPTED "
                  f"(exit {code2}, '{last2}'); a non-canonical proof of the same statement is accepted {prov}")
            return 1
        print(f"{SLUG}: PASS -- padded proof rejected (exit {code2}, '{last2}') {prov}")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
