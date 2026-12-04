"""R01  lean-zero-mult-malleability

CONFIRMED finding T1a-MALLEABILITY: `cvf-lookup verify` accepts a proof padded with
zero-multiplicity entries for table rows the request never uses. The honest proof lists only rows
with multiplicity >= 1; a padded proof is a DIFFERENT proof of the SAME true statement
(ys = hswish(xs)), so this is malleability / non-canonical acceptance.

SECURE behaviour (asserted here, so this test FAILS while the bypass exists): a proof carrying an
entry with multiplicity 0 is rejected (the multiplicity list must be the canonical minimal one).

This tests the verifier built FROM THE CURRENT CHECKOUT, so it turns PASS once the bug is fixed and
the binary is rebuilt. Binary resolution, in order: $CVF_LOOKUP_EXE; else
<repo>/packages/zk-research/.lake/build/bin/cvf-lookup[.exe] (native); else, on Windows, the WSL
build at /var/tmp/cvf-lean/... via wsl.exe. The chosen path and its SHA-256 are printed (provenance,
not a pin). SKIP (never PASS) only when no binary is found or the honest proof does not accept.
No network; writes only to a temp dir.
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
NATIVE = REPO / "packages" / "zk-research" / ".lake" / "build" / "bin" / ("cvf-lookup.exe" if os.name == "nt" else "cvf-lookup")
WSL_EXE = "/var/tmp/cvf-lean/packages/zk-research/.lake/build/bin/cvf-lookup"
CODES = 65536
SLUG = "R01 lean-zero-mult-malleability"


def hsA(u):
    return 0 if u + 768 <= 32768 else min(u + 768 - 32768, 1536)


def hswish(u):
    if 32768 <= u:
        return 32768 + (u - 32768) * hsA(u) // 1536
    return 32768 - ((32768 - u) * hsA(u) + 1535) // 1536


def _to_wsl(p):
    p = str(p)
    if len(p) > 1 and p[1] == ":":
        return "/mnt/" + p[0].lower() + p[2:].replace("\\", "/")
    return p.replace("\\", "/")


def resolve():
    """(exe, prefix, mapper, label) for the verifier under test, or None."""
    env = os.environ.get("CVF_LOOKUP_EXE")
    if env and Path(env).exists():
        return (env, [], str, f"CVF_LOOKUP_EXE={env}")
    if NATIVE.exists():
        return (str(NATIVE), [], str, f"native {NATIVE}")
    if os.name == "nt":
        prefix = ["wsl.exe", "-d", "Ubuntu", "--"]
        r = subprocess.run(prefix + ["test", "-f", WSL_EXE], capture_output=True)
        if r.returncode == 0:
            return (WSL_EXE, prefix, _to_wsl, f"WSL {WSL_EXE}")
    return None


def sha256_of(prefix, exe):
    if prefix:
        r = subprocess.run(prefix + ["sha256sum", exe], capture_output=True, text=True, timeout=60)
        return r.stdout.split()[0] if r.returncode == 0 and r.stdout.split() else "?"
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
    if r is None:
        return skip(f"no cvf-lookup found (looked at $CVF_LOOKUP_EXE, {NATIVE}, WSL {WSL_EXE})")
    exe, prefix, mapper, label = r
    sha = sha256_of(prefix, exe)
    print(f"# cvf-lookup under test: {label} sha256={sha}")

    tmp = Path(tempfile.mkdtemp(prefix="r01_"))
    try:
        model = tmp / "table.safetensors"
        rc, _ = run(prefix, exe, mapper, "dump-table", model)
        commit = hashlib.sha256(model.read_bytes()).hexdigest() if model.exists() else "?"
        if commit != PINNED_TABLE:
            return skip(f"dump-table commitment {commit} != pinned {PINNED_TABLE} (environment)")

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
            return skip(f"honest proof did not accept (exit {code}, '{last}'): environment problem")

        unused = next(x for x in range(CODES) if x not in set(req))
        padded = sorted(ents + [(unused, 0)])
        (proof / "mult.bin").write_bytes(enc(padded))
        (proof / "meta.txt").write_bytes(meta(commit, len(req), len(padded)))
        code2, last2 = run(prefix, exe, mapper, "verify", commit, tmp / "request.txt", tmp / "claimed.txt", proof)

        if code2 == 0 and last2 == "YES":
            print(f"{SLUG}: FAIL (bypass present) -- zero-multiplicity-padded proof ACCEPTED "
                  f"(exit {code2}, '{last2}'); a non-canonical proof of the same statement is accepted")
            return 1
        print(f"{SLUG}: PASS -- padded proof rejected (exit {code2}, '{last2}')")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
