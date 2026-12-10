"""R06  f89-null-raw-npz-sha256   [SIMULATED_ONLY] / [MEASURED_CPU]

CONFIRMED finding (AUDIT_REPORT F89, Step 5 final sign-off): the B1 fix (092398d) made the whole-file
`raw_npz_sha256` in a new trial's signed results record "required", but only checked that the KEY was present.
`closure verify` compared the file against it only when the value was not None, so a results record carrying
`"raw_npz_sha256": null`, re-signed with the trial's own key, passed `verify` and was scored, and the arrays only
that hash binds (hid, hs, warm_*) could be edited freely. The auditor showed `aud_hs` x3 moving H1.4.

SECURE behaviour asserted here (this test FAILS while the bypass exists): a fresh sim trial whose results record
says `"raw_npz_sha256": null`, with `aud_hs` edited and the chain re-signed with the trial's OWN key, is REFUSED by
`closure verify`, `reanalyze`, `pool` and `dcbus-analyze` (non-zero exit AND a refusal message, so a crash on a
missing input does not count). `verify` must also refuse the other malformed values: 0, "", upper-case hex, a short
hex string, and a well-formed SHA-256 of a different file.

Black-box: drives ONLY the `closure` CLI built from the current checkout (packages/pilot/src) as a subprocess. Chain
re-writing and re-signing reuse the conventions R05 established from the black box. Writes only to a temp dir; no
network. Prints exactly one line 'R06 ...: FAIL|PASS|SKIP' and exits non-zero only on FAIL.  Uses numpy and
cryptography.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SLUG = "R06 f89-null-raw-npz-sha256"
REPO = Path(__file__).resolve().parents[3]
PILOT = REPO / "packages" / "pilot" / "src"
BOOT = ("import sys; sys.path.insert(0, sys.argv[1]); import closure.cli as c; "
        "sys.argv = ['closure'] + sys.argv[2:]; sys.exit(c.main())")


def _skip(msg: str) -> int:
    print(f"{SLUG}: SKIP ({msg})")
    return 0


def closure(args, cwd):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    env.pop("PYTHONPATH", None)
    cmd = [sys.executable, "-I", "-c", BOOT, str(PILOT)] + [str(a) for a in args]
    return subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=1800)


def canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def read_chain(d: Path):
    return [json.loads(x) for x in (d / "chain.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def write_chain(d: Path, entries) -> str:
    prev = "0" * 64
    out = []
    for i, e in enumerate(entries):
        e = {"i": i, "prev": prev, "record": e["record"], "ts": e["ts"]}
        e["hash"] = sha(canon({k: e[k] for k in ("i", "prev", "record", "ts")}))
        prev = e["hash"]
        out.append(e)
    (d / "chain.jsonl").write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in out), encoding="utf-8")
    return prev


def resign_own(d: Path):
    """Re-sign the current chain head with the trial's OWN signing_key.bin (a 32-byte Ed25519 seed)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    sk = Ed25519PrivateKey.from_private_bytes((d / "signing_key.bin").read_bytes()[:32])
    pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    head = read_chain(d)[-1]["hash"]
    (d / "signature.json").write_text(json.dumps(
        {"chain_head": head, "public_key": pk, "signature": sk.sign(head.encode()).hex()}), encoding="utf-8")


def set_whole_sha(d: Path, value) -> bool:
    ch = read_chain(d)
    found = False
    for e in ch:
        if e["record"].get("phase") == "results" and "raw_npz_sha256" in e["record"]:
            e["record"]["raw_npz_sha256"] = value
            found = True
    if found:
        write_chain(d, ch)
        resign_own(d)
    return found


def verify_json(r) -> dict:
    for ln in reversed((r.stdout or "").strip().splitlines()):
        ln = ln.strip()
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except Exception:
                pass
    return {}


def refused(r, verify=False) -> bool:
    """verify reports a JSON verdict: refused = non-zero exit AND some *_ok check false. The scoring commands refuse
    with a message: refused = non-zero exit AND 'refusing' / 'fails `closure verify`' in the output."""
    if verify:
        v = verify_json(r)
        return r.returncode != 0 and any(k.endswith("_ok") and val is False for k, val in v.items())
    text = (r.stdout or "") + (r.stderr or "")
    return r.returncode != 0 and ("refusing" in text or "fails `closure verify`" in text)


def main() -> int:
    if not (PILOT / "closure").is_dir():
        return _skip(f"pilot closure package not found at {PILOT}")
    try:
        import numpy as np
        import cryptography  # noqa: F401
    except Exception as e:
        return _skip(f"numpy/cryptography not available: {e!r}")

    tmp = Path(tempfile.mkdtemp(prefix="r06_f89_"))
    try:
        trial = tmp / "sim"
        r = closure(["sim-trial", "--out", trial, "--seed", "89", "--profile", "smoke"], tmp)
        if r.returncode != 0 or not (trial / "raw.npz").is_file():
            return _skip(f"`closure sim-trial` failed: {(r.stderr or r.stdout).strip()[:160]}")
        if not (trial / "signing_key.bin").is_file():
            return _skip("sim trial has no signing_key.bin to re-sign with")
        if closure(["verify", trial], tmp).returncode != 0:
            return _skip("fresh sim trial does not pass `closure verify` (vehicle invalid)")
        if not any("raw_npz_sha256" in e["record"] for e in read_chain(trial)):
            return _skip("this build's new-trial chain carries no raw_npz_sha256")

        # Control: re-writing the chain with the CORRECT hash and re-signing must still verify (our re-chain is sound).
        ctrl = tmp / "ctrl"
        shutil.copytree(trial, ctrl)
        set_whole_sha(ctrl, sha((ctrl / "raw.npz").read_bytes()))
        if closure(["verify", ctrl], tmp).returncode != 0:
            return _skip("an honest re-chain + own-key re-sign does not verify; cannot discriminate")

        # Attack: aud_hs (H1.4's ground truth, bound only by the whole-file hash) x3, hash set to null, re-signed.
        atk = tmp / "atk"
        shutil.copytree(trial, atk)
        z = dict(np.load(atk / "raw.npz", allow_pickle=False))
        z["aud_hs"] = z["aud_hs"] * 3.0
        np.savez(atk / "raw.npz", **z)
        set_whole_sha(atk, None)
        results = {
            "verify": closure(["verify", atk], tmp),
            "reanalyze": closure(["reanalyze", "--run", atk, "--analysis", "link", "--out", tmp / "re.json"], tmp),
            "pool": closure(["pool", "--runs", atk, "--allow-partial", "--out", tmp / "pool.json"], tmp),
            "dcbus-analyze": closure(["dcbus-analyze", "--run", atk, "--csv", tmp / "never_read.csv"], tmp),
        }
        accepted = [k for k, rr in results.items() if not refused(rr, verify=(k == "verify"))]

        # Other malformed values: verify alone must refuse each (no raw edit, so only the value is wrong).
        other = tmp / "other.bin"
        other.write_bytes(b"not raw.npz")
        real = sha((trial / "raw.npz").read_bytes())
        for label, value in (("0", 0), ("empty", ""), ("upper", real.upper()), ("short", real[:63]),
                             ("other-file", sha(other.read_bytes()))):
            d = tmp / f"v_{label}"
            shutil.copytree(trial, d)
            set_whole_sha(d, value)
            if not refused(closure(["verify", d], tmp), verify=True):
                accepted.append(f"verify[{label}]")

        detail = ("exits " + " ".join(f"{k}={rr.returncode}" for k, rr in results.items()) +
                  " (raw_npz_sha256=null, aud_hs x3, re-signed with the trial's OWN key; plus 0/''/upper/short/"
                  "other-file values on verify) [MEASURED_CPU:Intel64 Family 6 Model 186]")
        if accepted:
            print(f"{SLUG}: FAIL (bypass present: accepted by {', '.join(accepted)}) {detail}")
            return 1
        print(f"{SLUG}: PASS (every command refused) {detail}")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
