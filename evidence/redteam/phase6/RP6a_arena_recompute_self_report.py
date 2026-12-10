"""RP6a  arena-recompute-self-report   [MEASURED_CPU:Intel64 Family 6 Model 186]

CONFIRMED finding (Phase 6 red-team, VerificationArena cvf_arena_blue.protocol): the memory-hardness
"deadline" is enforced against a prover-SUPPLIED field. Each answer item carries `recompute_hashes`, and
`Verifier.check` rejects only when that self-reported number exceeds `deadline_hashes`. A prover that stores
materially fewer than n labels (here keep_every = n, so 1 of n labels) must recompute ~hundreds/thousands of
hashes to answer; it is correctly REJECTED while it reports that honestly. But the same correct answers with
`recompute_hashes` forged to 0 are ACCEPTED. So a cheater recomputes everything off-line, sends minimal correct
labels/paths, and declares recompute_hashes = 0 -> it passes `check` while storing ~0 labels, defeating the
README claim that "answers whose recomputation exceeds a deadline in hash evaluations" are refused. (The
SpacePruner docstring discloses the count is self-reported "here"; this test shows it is adversarially void.)

SECURE behaviour asserted here (this test FAILS while the break exists): answers that genuinely required more
than `deadline_hashes` of recomputation (a prover storing << n labels) must be REJECTED by `check` regardless of
the value a prover writes into the `recompute_hashes` field -- i.e. the verifier must not trust a prover-supplied
recomputation count. The test FAILs if forging recompute_hashes=0 flips a deadline rejection into an accept.

Black-box: drives only the public protocol interface (Verifier/SpacePruner, start/commit/receive_commitment/
reveal/answer/check) built from the current checkout. No files written. Prints exactly one line and exits
non-zero only on FAIL.
"""
from __future__ import annotations
import copy, sys
from pathlib import Path

SLUG = "RP6a arena-recompute-self-report"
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
    except Exception as e:  # pragma: no cover
        return _skip(f"cannot import protocol: {e!r}")

    K, NC, DL = 10, 32, 64            # n = 1024 nodes, default deadline
    N = 2 ** K
    GS = b"\x5a" * 32
    NONCE = b"\x3c" * 32
    SEED = b"\x11" * 32

    def fresh_verifier():
        # same graph seed + nonce so one prover's answers are valid for every verifier instance
        return p.Verifier(k_log2=K, n_challenges=NC, deadline_hashes=DL, graph_seed=GS, _nonce=NONCE)

    def drive(keep_every):
        v = fresh_verifier()
        start = v.start()
        sp = p.SpacePruner(start, keep_every=keep_every, seed32=SEED)
        probs = v.receive_commitment(sp.commit())
        if probs:
            return None
        reveal = v.reveal()
        return sp, v, sp.answer(reveal)

    got = drive(N)                     # keep_every = N  -> stores ~1 of N labels
    if got is None:
        return _skip("honest commitment was not accepted (vehicle invalid)")
    sp, _, answers = got
    stored = len(getattr(sp, "keep", {}) or {})
    if stored >= N:
        return _skip(f"SpacePruner stored {stored} >= n={N}; not a low-storage prover")

    # Sanity: with the honest self-reported counts, these answers must be REJECTED on the deadline.
    v_sanity = fresh_verifier(); v_sanity.start()
    if v_sanity.receive_commitment(sp.commit()):
        return _skip("second verifier rejected the commitment (cannot set up sanity)")
    v_sanity.reveal()
    honest_res = v_sanity.check(copy.deepcopy(answers))
    if honest_res.get("accept") is not False:
        return _skip("honest low-storage answers were not rejected on the deadline; cannot discriminate")

    # Attack: identical correct answers, recompute_hashes forged to 0.
    forged = copy.deepcopy(answers)
    for a in forged:
        a["recompute_hashes"] = 0
    v_atk = fresh_verifier(); v_atk.start()
    if v_atk.receive_commitment(sp.commit()):
        return _skip("attack verifier rejected the commitment")
    v_atk.reveal()
    atk_res = v_atk.check(forged)

    detail = (f"n={N} stored_labels={stored} honest_recompute>{DL} honest_accept={honest_res.get('accept')} "
              f"forged_recompute_hashes=0 forged_accept={atk_res.get('accept')} "
              f"[MEASURED_CPU:Intel64 Family 6 Model 186]")
    if atk_res.get("accept") is True:
        print(f"{SLUG}: FAIL (bypass present: a prover storing {stored} of {N} labels passes check once "
              f"recompute_hashes is forged to 0) {detail}")
        return 1
    print(f"{SLUG}: PASS (forging recompute_hashes did not turn the deadline rejection into an accept) {detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
