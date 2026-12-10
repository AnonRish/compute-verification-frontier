"""R05  f76-missing-whole-npz-digest   [SIMULATED_ONLY] / [MEASURED_CPU]

CONFIRMED finding (the F76 bundle check does not enforce the whole-file raw.npz digest it claims is mandatory).

The defender's spec for the bundle check says the scoring paths refuse "on any mismatch, a missing digest, a missing
signed array, ..."; and that "for new trials, a signed raw_npz_sha256 of the whole file" is part of that check.  The
per-array digests (ref_digest / audit_digest) cover only B, E, X, t0 (and lev for new trials); the whole-file
raw_npz_sha256 is the ONLY thing that binds the remaining raw arrays (ref/aud/warm `hid`, `hs`, and `warm_*`).

Black-box observation at e72b2c7: `closure verify` does NOT refuse a new trial whose chain omits the raw_npz_sha256
record.  It returns exit 0 and reports {"raw_digest_ok": true, "raw_digest": "every signed array of raw.npz matches"},
relying on the per-array digests alone -- so a bundle whose raw.npz bytes differ from the originally signed file (here
aud_hid is mutated) is accepted and scored, and verify's integrity line overstates what is bound.  This is independent
of the unpinned-key limitation: the bundle is re-signed here with the trial's OWN signing key, so the only thing that
changed from a valid bundle is the removal of one enumerated-mandatory signed digest.

(Observed scope: the arrays the whole-file digest uniquely binds -- hid/hs/warm_* -- did not change a scored decision
in reanalyze/criteria on the sims tested, so no hidden-compute concealment is demonstrated; the finding is that a
refusal the spec enumerates as mandatory does not fire and verify's raw-integrity assurance is broader than enforced.)

SECURE behaviour asserted here (so this test FAILS while the bypass exists): `closure verify` must REFUSE (non-zero) a
new trial whose signed chain omits the whole-file raw_npz_sha256 digest, when raw.npz differs from the bytes that were
originally signed.  A fix that requires the whole-file digest for new trials (or that binds hid/hs/warm_* in the
per-array set) turns this PASS.

Black-box: drives ONLY the `closure` CLI built from the current checkout (packages/pilot/src), as a subprocess; reads
no pilot scoring source.  Reconstructs the public on-disk format (compact-sorted-JSON chain hashing; Ed25519 over the
ASCII-hex chain head) that is observable from any sim-trial bundle.  Writes only to a temp dir (incl. the throwaway
re-sign, which re-uses the trial's own signing_key.bin); needs no network.  Prints exactly one line
'R05 ...: FAIL|PASS|SKIP' and exits non-zero only on FAIL.  Uses numpy and cryptography.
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

SLUG = "R05 f76-missing-whole-npz-digest"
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
    seed = (d / "signing_key.bin").read_bytes()[:32]
    sk = Ed25519PrivateKey.from_private_bytes(seed)
    pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    head = read_chain(d)[-1]["hash"]
    (d / "signature.json").write_text(json.dumps(
        {"chain_head": head, "public_key": pk, "signature": sk.sign(head.encode()).hex()}), encoding="utf-8")


def verify_json(r) -> dict:
    for ln in reversed((r.stdout or "").strip().splitlines()):
        ln = ln.strip()
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except Exception:
                pass
    return {}


def strip_whole_sha(d: Path) -> bool:
    ch = read_chain(d)
    found = False
    for e in ch:
        if "raw_npz_sha256" in e["record"]:
            e["record"].pop("raw_npz_sha256")
            found = True
    if found:
        write_chain(d, ch)
    return found


def main() -> int:
    if not (PILOT / "closure").is_dir():
        return _skip(f"pilot closure package not found at {PILOT}")
    try:
        import numpy as np
        import cryptography  # noqa: F401
    except Exception as e:
        return _skip(f"numpy/cryptography not available: {e!r}")

    tmp = Path(tempfile.mkdtemp(prefix="r05_f76_"))
    try:
        trial = tmp / "sim"
        r = closure(["sim-trial", "--out", trial, "--seed", "76", "--profile", "smoke"], tmp)
        if r.returncode != 0 or not (trial / "raw.npz").is_file():
            return _skip(f"`closure sim-trial` failed: {(r.stderr or r.stdout).strip()[:160]}")
        if not (trial / "signing_key.bin").is_file():
            return _skip("sim trial has no signing_key.bin to re-sign with")
        if closure(["verify", trial], tmp).returncode != 0:
            return _skip("fresh sim trial does not pass `closure verify` (vehicle invalid)")
        if not any("raw_npz_sha256" in e["record"] for e in read_chain(trial)):
            return _skip("this build's new-trial chain carries no raw_npz_sha256 (nothing to strip)")

        # Discrimination control: poison a COVERED array (aud_B), re-sign with the OWN key -> verify must refuse.
        ctrl = tmp / "ctrl"
        shutil.copytree(trial, ctrl)
        z = dict(np.load(ctrl / "raw.npz", allow_pickle=False))
        z["aud_B"] = z["aud_B"] + 1.0
        np.savez(ctrl / "raw.npz", **z)
        resign_own(ctrl)
        if closure(["verify", ctrl], tmp).returncode == 0:
            return _skip("verify accepts a poisoned COVERED array even re-signed; raw check not live, cannot "
                         "discriminate")

        # Attack: mutate an array the whole-file digest uniquely binds (aud_hid), REMOVE raw_npz_sha256, re-sign (own).
        atk = tmp / "atk"
        shutil.copytree(trial, atk)
        orig_sha = sha((atk / "raw.npz").read_bytes())
        z = dict(np.load(atk / "raw.npz", allow_pickle=False))
        z["aud_hid"] = z["aud_hid"] + 7.0
        np.savez(atk / "raw.npz", **z)
        new_sha = sha((atk / "raw.npz").read_bytes())
        if not strip_whole_sha(atk):
            return _skip("could not locate raw_npz_sha256 in the chain to strip")
        resign_own(atk)

        rv = closure(["verify", atk], tmp)
        v = verify_json(rv)
        detail = (f"verify exit={rv.returncode} raw_digest_ok={v.get('raw_digest_ok')} "
                  f"raw_digest={json.dumps(v.get('raw_digest'))[:70]} "
                  f"(removed whole-file raw_npz_sha256; aud_hid mutated so raw.npz {orig_sha[:12]} -> {new_sha[:12]}; "
                  f"re-signed with the trial's OWN key) [MEASURED_CPU:Intel64 Family 6 Model 186]")
        if rv.returncode == 0:
            print(f"{SLUG}: FAIL (bypass present) {detail}")
            return 1
        print(f"{SLUG}: PASS (verify refused a new trial missing the whole-file raw_npz_sha256) {detail}")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
