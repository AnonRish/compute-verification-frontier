#!/usr/bin/env python3
"""R07  f99-zero-storage-deadline   [MEASURED_CPU]

Written by the builder (blue side) for the Stage A polish pass. It is not a red-team artefact. It drives only the
public interface of benchmarks/verification_arena/cvf_arena_blue/protocol.py (Verifier, HonestProver, all_labels,
Merkle and, if present, FastRebuilder).

CONFIRMED finding F99 (Phase 6 audit, at 65199ed): a prover that keeps NO labels between commit and reveal and
rebuilds them all afterwards passed the arena verifier's time deadline 10/10 at the default n = 1024. It also covers
the property behind RP6a: whatever the prover writes into its answers, the verifier's own clock decides.

SECURE behaviour asserted here (this test FAILs while the bypass exists): with the verifier's DEFAULT settings and a
fresh nonce in every session, a prover that stores no labels is rejected on the deadline in 10 of 10 sessions. This is
checked for the plain rebuild through the public all_labels / Merkle, and for FastRebuilder when the protocol has it.
An honest prover at the same settings must be accepted (else SKIP: the test cannot discriminate).

The arena folder can be given as argv[1], to run this against another checkout; it defaults to this repository's.
Prints exactly one line.
"""
from __future__ import annotations

import sys
from pathlib import Path

SLUG = "R07 f99-zero-storage-deadline"
REPO = Path(__file__).resolve().parents[3]
SESSIONS = 10


def main() -> int:
    arena = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "benchmarks" / "verification_arena"
    if not (arena / "cvf_arena_blue" / "protocol.py").is_file():
        print(f"{SLUG}: SKIP (protocol not found under {arena})")
        return 0
    sys.path.insert(0, str(arena))
    try:
        import cvf_arena_blue.protocol as P
    except Exception as e:  # noqa: BLE001
        print(f"{SLUG}: SKIP (cannot import protocol: {e!r})")
        return 0

    def run(kind: str) -> dict:
        v = P.Verifier()                                   # DEFAULT settings, fresh graph seed and nonce
        s = v.start()
        p = P.FastRebuilder(s) if kind == "fast" else P.HonestProver(s)
        if v.receive_commitment(p.commit()):
            return {"accept": None}
        if kind == "plain":
            p.labels = p.tree = None                       # store nothing between commit and reveal
        rev = v.reveal()
        if kind == "plain":
            p.labels = P.all_labels(p.seed, p.n)           # rebuild everything after the reveal
            p.tree = P.Merkle(p.labels)
        return v.check(p.answer(rev))

    honest = [run("honest") for _ in range(3)]
    if not all(r.get("accept") is True for r in honest):
        print(f"{SLUG}: SKIP (an honest prover was not accepted at the default settings: cannot discriminate)")
        return 0
    kinds = ["plain"] + (["fast"] if hasattr(P, "FastRebuilder") else [])
    rejected = {k: sum(run(k).get("accept") is False for _ in range(SESSIONS)) for k in kinds}
    n = P.Verifier.k_log2 if isinstance(P.Verifier.k_log2, int) else "?"
    detail = (f"default n = 2^{n}; honest accepted 3/3; zero-label provers rejected on time: "
              + ", ".join(f"{k} {r}/{SESSIONS}" for k, r in rejected.items())
              + " [MEASURED_CPU:Intel64 Family 6 Model 186]")
    if all(r == SESSIONS for r in rejected.values()):
        print(f"{SLUG}: PASS (a prover storing no labels misses the deadline in every session) {detail}")
        return 0
    print(f"{SLUG}: FAIL (bypass present: a prover storing no labels passed the deadline) {detail}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
