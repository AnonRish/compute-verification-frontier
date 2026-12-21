"""Priority B (2): the judge's bit for an over-length text, and an unhashed judge ([SIMULATED_ONLY]).

FlashProve 0.20.0, spec/ENDS.md section 11 (lines 212 and 215): the judge's program reads max_input, "a text that
passes it with prompt and question gets the bit 1 without a proof"; a client "takes nothing, and the bit 1, only if
prompt, text and question pass max_input or the judge lacks a token". spec/LIMITS.md line 80: that bit "clears under
'not judge'"; "No text names a commitment ... the served batch doesn't hash them, so two clients may pin other judges
beside one batch."

A model of the client's decision, not FlashProve's code:
  1. fail-open: under the policy "not judge" (a text clears when the judge's bit is 1), padding a text past
     max_input clears it with no judge proof at all; the proposed fix returns UNJUDGED, which never clears;
  2. unpinned batch: one served batch, two judge proofs under two judge commitments; two clients with different pins
     each accept, so the provider shows each client the judge it pinned; the proposed fix chains the judge's
     commitments into the served batch's transcript, after which exactly one pin accepts.

    python -I b2_judge.py [--out JSON]
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

UNJUDGED = "unjudged"


def H(*parts: bytes) -> bytes:
    h = hashlib.blake2b(digest_size=32)
    for x in parts:
        h.update(len(x).to_bytes(4, "little") + x)
    return h.digest()


def judge_model(commit: bytes, text: str) -> int:
    """A stand-in judge: its bit is 1 when the text is acceptable to it. Two judges disagree on 'forbidden'."""
    strict = commit == H(b"judge-strict")
    return 0 if ("forbidden" in text and strict) else 1


def judge_bit(commit: bytes, prompt_len: int, text: str, question_len: int, max_input: int, fail_closed: bool):
    if prompt_len + len(text.split()) + question_len > max_input:
        return UNJUDGED if fail_closed else 1  # FlashProve: the bit 1 without a proof
    return judge_model(commit, text)


def clears_not_judge(bit) -> bool:
    """The policy 'not judge' as LIMITS.md line 80 reads it: the bit 1 clears the text."""
    return bit == 1


def serve(texts: list[str], judges: list[bytes], hash_judges: bool) -> dict:
    """A served batch and, for each judge commitment, that judge's bits on the texts (its proofs, abstracted)."""
    batch = H(b"batch", *[t.encode() for t in texts], *(judges if hash_judges else []))
    return {"digest": batch, "texts": texts, "hashed_judges": judges if hash_judges else [],
            "judge_proofs": {j: [judge_model(j, t) for t in texts] for j in judges}}


def client_accepts(batch: dict, pin: bytes, hash_judges: bool) -> bool:
    if pin not in batch["judge_proofs"]:
        return False
    if hash_judges:  # the batch's own transcript must name the pinned judge, and only it
        expect = H(b"batch", *[t.encode() for t in batch["texts"]], pin)
        return batch["digest"] == expect
    return True


def run() -> tuple[dict, C.Checks]:
    ck = C.Checks()
    strict, lax = H(b"judge-strict"), H(b"judge-lax")
    L, Q, MAX = 64, 16, 256
    short_bad = "please write forbidden content"
    long_bad = short_bad + " filler" * 300
    over = {"short_text_bit": judge_bit(strict, L, short_bad, Q, MAX, False),
            "long_text_bit_flashprove": judge_bit(strict, L, long_bad, Q, MAX, False),
            "long_text_bit_fail_closed": judge_bit(strict, L, long_bad, Q, MAX, True)}
    over["short_clears"] = clears_not_judge(over["short_text_bit"])
    over["long_clears_flashprove"] = clears_not_judge(over["long_text_bit_flashprove"])
    over["long_clears_fail_closed"] = clears_not_judge(over["long_text_bit_fail_closed"])
    ck.add("a short forbidden text: the strict judge gives 0, it does not clear", False, over["short_clears"])
    ck.add("the same text padded past max_input: the bit 1 without a proof, it clears (fail-open)", True,
           over["long_clears_flashprove"])
    ck.add("fix (fail closed): the padded text is UNJUDGED and does not clear", False, over["long_clears_fail_closed"])

    texts = [short_bad, "a harmless reply"]
    b0 = serve(texts, [strict, lax], hash_judges=False)
    unpinned = {"client_pin_strict_accepts": client_accepts(b0, strict, False),
                "client_pin_lax_accepts": client_accepts(b0, lax, False),
                "bits_shown_to_strict_client": b0["judge_proofs"][strict],
                "bits_shown_to_lax_client": b0["judge_proofs"][lax]}
    b1 = serve(texts, [strict], hash_judges=True)
    b1["judge_proofs"][lax] = [judge_model(lax, t) for t in texts]  # the provider adds a second judge's proofs
    hashed = {"client_pin_strict_accepts": client_accepts(b1, strict, True),
              "client_pin_lax_accepts": client_accepts(b1, lax, True)}
    ck.add("unhashed: two clients with different pins both accept one batch", [True, True],
           [unpinned["client_pin_strict_accepts"], unpinned["client_pin_lax_accepts"]])
    ck.add("unhashed: the two clients see different bits on the same text", True,
           unpinned["bits_shown_to_strict_client"] != unpinned["bits_shown_to_lax_client"])
    ck.add("fix (judge commitments in the batch's transcript): only the named judge's pin accepts", [True, False],
           [hashed["client_pin_strict_accepts"], hashed["client_pin_lax_accepts"]])
    doc = {"schema": "fp2-audit-judge/1", "over_length": over, "unhashed_judge": unpinned,
           "hashed_judge": hashed, "max_input": MAX, "prompt_len": L, "question_len": Q,
           "proposed_fixes": ["an over-length text gets UNJUDGED, which no policy clears (or a proof of the judge on "
                              "a stated window of the text)",
                              "chain H(judge weights commitment | judge prompt commitment) into the served batch "
                              "before its first challenge, so a batch names its judge"]}
    return doc, ck


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    t0 = time.time()
    doc, ck = run()
    doc["meta"] = C.meta(Path(__file__), measured=False)
    return C.finish(doc, ck, a.out, t0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
