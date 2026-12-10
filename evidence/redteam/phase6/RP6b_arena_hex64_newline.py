"""RP6b  arena-hex64-newline   [MEASURED_CPU:Intel64 Family 6 Model 186]

CONFIRMED finding (Phase 6 red-team, VerificationArena cvf_arena_blue.protocol): the "64 lowercase hex" rule
the arena adopted from the F89 / R06 lesson is enforced with HEX64 = re.compile(r"^[0-9a-f]{64}$"). In Python,
`$` also matches immediately before a trailing newline, so HEX64 matches a 65-character value `<64 hex>\n`,
which is NOT 64 lowercase hex. A signed commitment whose `state_sha256` is `<real 64 hex>\n` is therefore
accepted by `Verifier.receive_commitment`, and -- because state_sha256 is a declared digest that is not
otherwise recomputed -- the whole commit/reveal/answer/check protocol accepts end to end. (The same regex gap
also lets a `root` with a trailing newline pass receive_commitment, though a bad root later fails `check`.)

SECURE behaviour asserted here (this test FAILS while the break exists): `receive_commitment` must REJECT a
`state_sha256` that is not exactly 64 lowercase hex characters, including a value with a trailing newline. The
test FAILs if such a commitment is accepted (problems == []).

Black-box: drives only the public protocol interface built from the current checkout, signing commitments with
a local Ed25519 key over `protocol.canon(body)` (the documented commitment body). No files written. Prints
exactly one line and exits non-zero only on FAIL. Needs the `cryptography` package.
"""
from __future__ import annotations
import sys
from pathlib import Path

SLUG = "RP6b arena-hex64-newline"
REPO = Path(__file__).resolve().parents[3]
ARENA = REPO / "benchmarks" / "verification_arena"


def _skip(msg: str) -> int:
    print(f"{SLUG}: SKIP ({msg})")
    return 0


def main() -> int:
    if not (ARENA / "cvf_arena_blue" / "protocol.py").is_file():
        return _skip(f"protocol not found under {ARENA}")
    sys.path.insert(0, str(ARENA))
    try:
        import cvf_arena_blue.protocol as p
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives import serialization
    except Exception as e:
        return _skip(f"import failed: {e!r}")

    K, NC, DL = 7, 8, 64
    SEED = b"\x22" * 32
    sk = Ed25519PrivateKey.from_private_bytes(SEED)
    pub = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()

    def sign_commit(body):
        return {"body": body, "public_key": pub, "signature": sk.sign(p.canon(body)).hex()}

    # Honest baseline: a clean commitment must be accepted (vehicle valid), and an obviously malformed
    # state_sha256 must be rejected (the check can discriminate).
    v0 = p.Verifier(k_log2=K, n_challenges=NC, deadline_hashes=DL, pin_key=pub)
    start0 = v0.start()
    pr0 = p.HonestProver(start0, seed32=SEED)
    body0 = pr0.body()
    real_state = body0["state_sha256"]
    if v0.receive_commitment(sign_commit(dict(body0))) != []:
        return _skip("clean honest commitment was not accepted (vehicle invalid)")

    v_bad = p.Verifier(k_log2=K, n_challenges=NC, deadline_hashes=DL, pin_key=pub)
    b = p.HonestProver(v_bad.start(), seed32=SEED).body()
    b["state_sha256"] = "xyz"                      # obviously not 64 hex
    if v_bad.receive_commitment(sign_commit(b)) == []:
        return _skip("verifier accepted an obviously malformed state_sha256; cannot discriminate")

    # Attack: state_sha256 = <real 64 hex> + "\n"  (65 chars, not 64 lowercase hex)
    v = p.Verifier(k_log2=K, n_challenges=NC, deadline_hashes=DL, pin_key=pub)
    start = v.start()
    pr = p.HonestProver(start, seed32=SEED)
    body = pr.body()
    bad_state = real_state + "\n"
    body["state_sha256"] = bad_state
    problems = v.receive_commitment(sign_commit(body))

    # If accepted, go end-to-end to show the full protocol also accepts.
    end_accept = None
    if problems == []:
        reveal = v.reveal()
        end_accept = v.check(pr.answer(reveal)).get("accept")

    is_64lc_hex = len(bad_state) == 64 and all(c in "0123456789abcdef" for c in bad_state)
    detail = (f"state_sha256=<hex>+chr(10) len={len(bad_state)} is_64lc_hex={is_64lc_hex} "
              f"receive_commitment_problems={problems} full_protocol_accept={end_accept} "
              f"[MEASURED_CPU:Intel64 Family 6 Model 186]")
    if problems == [] and not is_64lc_hex:
        print(f"{SLUG}: FAIL (bypass present: a commitment with a non-64-lowercase-hex state_sha256 is "
              f"accepted) {detail}")
        return 1
    print(f"{SLUG}: PASS (non-64-lowercase-hex state_sha256 refused) {detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
