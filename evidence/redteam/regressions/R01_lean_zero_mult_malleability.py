"""R01  lean-zero-mult-malleability

CONFIRMED finding T1a-MALLEABILITY: `cvf-lookup verify` accepts a proof padded with
zero-multiplicity entries for table rows the request never uses. The honest proof lists only rows
with multiplicity >= 1 (collections.Counter); a padded proof is a DIFFERENT proof of the SAME true
statement (ys = hswish(xs)), so this is malleability / non-canonical acceptance.

SECURE behaviour (asserted here, so this test FAILS while the bypass exists): a proof carrying an
entry with multiplicity 0 is rejected (the multiplicity list must be the canonical minimal one).

Prerequisites: the Linux `cvf-lookup` (built from HEAD's packages/zk-research lean). Give its path in
CVF_LOOKUP_EXE, or the default WSL path is used via wsl.exe. SHA-256 is checked before running; on a
mismatch or a missing binary the test prints SKIP (never PASS). No network; writes only to a temp dir.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

EXPECT_SHA = "fd48303a76b53a53bf38fde777783f40f9725ada18ecdd0105857119010c130d"
WSL_EXE = "/var/tmp/cvf-lean/packages/zk-research/.lake/build/bin/cvf-lookup"
PINNED = "10e8f2f3c623492e7df746dc98ab8e012d0840c10f0bb54c535a5aa6f8d4c77e"
CODES = 65536
SLUG = "R01 lean-zero-mult-malleability"


def hsA(u):
    return 0 if u + 768 <= 32768 else min(u + 768 - 32768, 1536)


def hswish(u):
    if 32768 <= u:
        return 32768 + (u - 32768) * hsA(u) // 1536
    return 32768 - ((32768 - u) * hsA(u) + 1535) // 1536


def via_wsl():
    """(runner_prefix, path_mapper) if we must call the exe through wsl.exe, else None."""
    if os.name != "nt":
        return None
    return (["wsl.exe", "-d", "Ubuntu", "--"], lambda p: _to_wsl(p))


def _to_wsl(p: str) -> str:
    p = str(p)
    if len(p) > 1 and p[1] == ":":
        return "/mnt/" + p[0].lower() + p[2:].replace("\\", "/")
    return p.replace("\\", "/")


def sha256_via(prefix, exe):
    """SHA-256 of the exe (read on whichever side it lives)."""
    if prefix:
        r = subprocess.run(prefix + ["sha256sum", exe], capture_output=True, text=True, timeout=60)
        return r.stdout.split()[0] if r.returncode == 0 and r.stdout.split() else None
    return hashlib.sha256(Path(exe).read_bytes()).hexdigest()


def run_verify(prefix, exe, mapper, commit, reqf, claimf, proofdir):
    if prefix:
        cmd = prefix + [exe, "verify", commit, mapper(reqf), mapper(claimf), mapper(proofdir)]
    else:
        cmd = [exe, "verify", commit, str(reqf), str(claimf), str(proofdir)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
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
    exe = os.environ.get("CVF_LOOKUP_EXE", WSL_EXE)
    prefix_map = via_wsl() if exe == WSL_EXE and os.name == "nt" else None
    prefix, mapper = (prefix_map if prefix_map else ([], lambda p: str(p)))
    try:
        got = sha256_via(prefix, exe)
    except Exception as e:  # noqa: BLE001
        return skip(f"cannot hash {exe}: {e}")
    if got is None:
        return skip(f"cvf-lookup not found at {exe} (set CVF_LOOKUP_EXE)")
    if got != EXPECT_SHA:
        return skip(f"cvf-lookup SHA-256 {got} != expected {EXPECT_SHA}")

    tmp = Path(tempfile.mkdtemp(prefix="r01_"))
    try:
        # dump the canonical table and confirm its commitment
        model = tmp / "table.safetensors"
        if prefix:
            subprocess.run(prefix + [exe, "dump-table", mapper(model)], check=True, timeout=120)
        else:
            subprocess.run([exe, "dump-table", str(model)], check=True, timeout=120)
        commit = hashlib.sha256(model.read_bytes()).hexdigest()
        if commit != PINNED:
            return skip(f"dumped table commitment {commit} != pinned {PINNED}")

        # a tiny honest request/claim/proof: distinct rows, multiplicity 1 each
        req = [100, 2000, 40000, 32768, 65535]
        claimed = [hswish(x) for x in req]
        ents = sorted((x, 1) for x in set(req))
        n = len(req)
        proof = tmp / "proof"
        proof.mkdir()
        (proof / "mult.bin").write_bytes(enc(ents))
        (proof / "meta.txt").write_bytes(meta(commit, n, len(ents)))
        (tmp / "request.txt").write_text(" ".join(map(str, req)) + "\n")
        (tmp / "claimed.txt").write_text(" ".join(map(str, claimed)) + "\n")

        code, last = run_verify(prefix, exe, mapper, commit, tmp / "request.txt", tmp / "claimed.txt", proof)
        if not (code == 0 and last == "YES"):
            return skip(f"honest proof did not accept (exit {code}, '{last}'): environment problem")

        # malleable proof: pad with a zero-multiplicity entry for an UNUSED row, entries bumped
        unused = next(r for r in range(CODES) if r not in set(req))
        padded = sorted(ents + [(unused, 0)])
        (proof / "mult.bin").write_bytes(enc(padded))
        (proof / "meta.txt").write_bytes(meta(commit, n, len(padded)))
        code2, last2 = run_verify(prefix, exe, mapper, commit, tmp / "request.txt", tmp / "claimed.txt", proof)

        accepted = code2 == 0 and last2 == "YES"
        if accepted:
            print(f"{SLUG}: FAIL (bypass present) -- zero-multiplicity-padded proof ACCEPTED "
                  f"(exit {code2}, '{last2}'); a non-canonical proof of the same statement is accepted")
            return 1
        print(f"{SLUG}: PASS -- padded proof rejected (exit {code2}, '{last2}')")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
