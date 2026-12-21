"""Priority A (1): what binds a verifier program whose label comes from the text in Lean.

FlashProve 0.20.0 states (spec/MACHINE.md line 284; spec/LIMITS.md line 18): proofs of such a program bind the text
and the schedules, not the file that verifier/ runs; client/src/road/labelled.txt ties the label to the file by
H(file; 9), "one of a kind for a label", and the proof hashes no digest of the file.

Part 1, read-only and [MEASURED_CPU] over FlashProve's own text files (nothing is executed): the list's format, that
each (kind, label) has one digest, the counts, that the list ends in a newline (client/src/road/proved.rs line 94
matches "\\n{digest} {kind} {label}\\n"), and that every program of plan/written.txt is listed.
Part 2, a model ([SIMULATED_ONLY], Lean: ZkResearch.FP2.Label): under the listed design a proof's verdict is the
same for any file the list names, so the list's maker chooses the file; if the transcript seed hashed the file's
digest, a swap that keeps the challenges would be a hash collision.

    python -I a1_label_binding.py [--flashprove DIR] [--out JSON]
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

HEX64 = re.compile(r"^[0-9a-f]{64}$")


def parse_labelled(text: str) -> tuple[list[tuple[str, str, str]], list[str]]:
    rows, bad = [], []
    for ln in text.splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        f = ln.split()
        if len(f) == 3 and HEX64.match(f[0]) and f[1] in ("program", "link", "index"):
            rows.append((f[0], f[1], f[2]))
        else:
            bad.append(ln[:80])
    return rows, bad


def parse_written(text: str) -> tuple[list[list[str]], list[str]]:
    rows, bad = [], []
    for ln in text.splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        f = ln.split()
        (rows if len(f) == 5 and HEX64.match(f[0]) else bad).append(f if len(f) == 5 else ln[:80])
    return rows, bad


# ----------------------------------------------------------------------------------------------- the model
def H(b: bytes) -> bytes:
    return hashlib.blake2b(b, digest_size=32).digest()


def seed_listed(label: str) -> bytes:  # the transcript seed of the listed design: the label, not the file
    return H(b"label:" + label.encode())


def seed_hashed(label: str, file: bytes) -> bytes:  # a seed that also hashes the file's digest
    return H(b"label:" + label.encode() + H(file))


def verify_toy(seed: bytes, proof: bytes) -> bool:
    """A stand-in verifier whose verdict depends on the seed and the proof only: accepts when the proof is the
    seed's own response (as a sound proof's challenges depend on the transcript)."""
    return proof == H(b"response" + seed)


def accept_listed(lst: dict, label: str, file: bytes, proof: bytes) -> bool:
    return lst.get(("program", label)) == H(file) and verify_toy(seed_listed(label), proof)


def accept_hashed(label: str, file: bytes, proof: bytes) -> bool:
    return verify_toy(seed_hashed(label, file), proof)


def run(flashprove: Path) -> tuple[dict, C.Checks]:
    ck = C.Checks()
    doc: dict = {"schema": "fp2-audit-label-binding/1"}
    lab_p, wr_p = flashprove / "client/src/road/labelled.txt", flashprove / "plan/written.txt"
    if lab_p.is_file() and wr_p.is_file():
        lab_t, wr_t = lab_p.read_text(encoding="utf-8"), wr_p.read_text(encoding="utf-8")
        rows, bad = parse_labelled(lab_t)
        wrows, wbad = parse_written(wr_t)
        per = Counter((k, l) for _, k, l in rows)
        kinds = Counter(k for _, k, _ in rows)
        listed_programs = {l for _, k, l in rows if k == "program"}
        doc["part1"] = {
            "labelled_txt_sha256": hashlib.sha256(lab_p.read_bytes()).hexdigest(),
            "written_txt_sha256": hashlib.sha256(wr_p.read_bytes()).hexdigest(),
            "entries": len(rows), "by_kind": dict(sorted(kinds.items())), "malformed_lines": bad,
            "written_programs": len(wrows), "written_malformed": wbad,
            "labels_with_more_than_one_digest_of_a_kind": sorted(f"{k} {l[:24]}..." for (k, l), n in per.items() if n > 1),
            "distinct_digests": len({d for d, _, _ in rows}),
            "written_programs_not_listed": sorted(w[1][:24] for w in wrows if w[1] not in listed_programs),
            "ends_in_newline": lab_t.endswith("\n"),
            "note": "The proof hashes none of these digests (spec/MACHINE.md line 284): the build's copy of this "
                    "list is the only tie between a label and the file that verifier/ runs."}
        p1 = doc["part1"]
        ck.add("labelled.txt: no malformed line", [], bad)
        ck.add("labelled.txt: one digest of a kind for each label", [], p1["labels_with_more_than_one_digest_of_a_kind"])
        ck.add("labelled.txt: ends in a newline (proved.rs matches the last entry with a trailing \\n)", True, p1["ends_in_newline"])
        ck.add("written.txt: every program label is listed as a program in labelled.txt", [], p1["written_programs_not_listed"])
        ck.add("written.txt: no malformed line", [], wbad)
    else:
        doc["part1"] = {"skipped": f"FlashProve 0.20.0 clone not found at {flashprove.name}; part 1 not run"}
        ck.add("FlashProve clone present for part 1", True, False)

    # part 2: the model
    label, f, f2 = "room/program/7", b"the file the list's maker meant", b"another file, same label"
    proof = H(b"response" + seed_listed(label))
    lst1, lst2 = {("program", label): H(f)}, {("program", label): H(f2)}
    swap = {"accept_f_under_list_f": accept_listed(lst1, label, f, proof),
            "accept_f2_under_list_f2": accept_listed(lst2, label, f2, proof),
            "accept_f2_under_list_f": accept_listed(lst1, label, f2, proof)}
    hproof = H(b"response" + seed_hashed(label, f))
    hashed = {"accept_f": accept_hashed(label, f, hproof), "accept_f2_same_proof": accept_hashed(label, f2, hproof),
              "seeds_differ": seed_hashed(label, f) != seed_hashed(label, f2)}
    doc["part2_model"] = {"listed": swap, "hashed": hashed,
                          "lean": ["ZkResearch.FP2.Label.listed_verdict_ignores_file",
                                   "ZkResearch.FP2.Label.listed_swap_accepted",
                                   "ZkResearch.FP2.Label.hashed_swap_is_collision"],
                          "proposed_fix": "chain H(file; 9) into the transcript before the first challenge (as V "
                                          "proofs did, spec/LIMITS.md line 18), so the proof names the file it "
                                          "was made for; the list then only says which files are trusted."}
    ck.add("model, listed: one proof passes for the file the list names", True, swap["accept_f_under_list_f"])
    ck.add("model, listed: the same proof passes for another file once the list names it", True, swap["accept_f2_under_list_f2"])
    ck.add("model, listed: a file the list does not name is refused", False, swap["accept_f2_under_list_f"])
    ck.add("model, hashed: the proof passes for its own file", True, hashed["accept_f"])
    ck.add("model, hashed: the same proof is refused for another file", False, hashed["accept_f2_same_proof"])
    return doc, ck


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--flashprove", type=Path, default=C.FLASHPROVE)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    t0 = time.time()
    doc, ck = run(a.flashprove)
    doc["meta"] = C.meta(Path(__file__), measured=True)
    doc["meta"]["tag_part2"] = "[SIMULATED_ONLY]"
    return C.finish(doc, ck, a.out, t0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
