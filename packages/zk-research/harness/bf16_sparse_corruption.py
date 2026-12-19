"""Differential tests of committer binding at `cvf-bf16`'s table commitment (Phase 8, FlashProve gap (c)):
tables corrupted at 1, 16 and 256 entries, against the real prover and the real `cvf-bf16 verify` executable.

    python -I bf16_sparse_corruption.py WORK OUT_JSON [--seed S]

The canonical table file is written by `cvf-bf16 dump-table`; its SHA-256 must be the pinned commitment. For each
k in (1, 16, 256), k distinct codes are drawn (seeded) and each is moved by one code (+1 mod 2^16, one bf16 step),
and the corrupted file is written beside the canonical one. Then, with `prove_with_table` (the claim is the
corrupted table's values at the requested codes):

  own        the committer publishes the corrupted file's own SHA-256: rejected at the framing
             (`other_commitArg_rejected`, `other_commitment_rejected` in lean/ZkResearch/TableBinding.lean)
  hit        the committer uses the pinned commitment, and a 4,096-code request includes every corrupted code:
             rejected (`corrupted_hit_rejected`)
  each       one call per corrupted code: that code plus 63 uncorrupted ones; every call must reject
  miss       a 4,096-code request that avoids every corrupted code: accepted, and its claim is the canonical
             table's values (`opened_table_agrees`: an accept says nothing false)
  all-codes  all 65,536 codes once: rejected

Each verdict is the executable's exit code (0 accept, 1 reject). Nothing here touches a GPU.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bf16_silu_lookup as B  # noqa: E402

PINNED = "141dd7093219d834ad26b47616bf3cb7c5205f9949370d075305e2aeef6a3146"


def write_table(src: Path, dst: Path, table: list[int]) -> None:
    start, header = B.ctl.safetensors_header(src)
    lo, hi = header["table"]["data_offsets"]
    raw = bytearray(src.read_bytes())
    raw[start + lo: start + hi] = b"".join(v.to_bytes(2, "little") for v in table)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(bytes(raw))


def call(table, commitment, request, work: Path, tag: str) -> dict:
    d = work / "proofs" / tag
    claimed = B.prove_with_table(table, commitment, tuple(request), d)
    r = B.verify_call(B.ctl.VerifyCall(tag, 0, commitment, tuple(request), claimed, d, (), {}), work / "calls")
    return {"verdict": r.verdict, "exit": r.raw_exit_code, "n": len(request), "claimed": claimed}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--seed", type=int, default=20261218)
    a = ap.parse_args(argv)
    t0 = time.time()
    work = a.work
    work.mkdir(parents=True, exist_ok=True)
    canon_file = work / "model" / B.MODEL_FILE
    canon_file.parent.mkdir(parents=True, exist_ok=True)
    r = B.run_measured(B.dump_argv(canon_file))
    assert r["exit"] == 0, r
    canon = B.read_table(canon_file.parent)
    canon_sha = hashlib.sha256(canon_file.read_bytes()).hexdigest()
    assert canon_sha == PINNED, f"the dumped table is not the pinned one: {canon_sha}"
    rng = random.Random(a.seed)
    doc = {"schema": "cvf-bf16-sparse-corruption/1", "seed": a.seed, "pinned_commitment": PINNED,
           "canonical_sha256": canon_sha, "executable": B.EXE.name,
           "executable_sha256": hashlib.sha256(B.EXE.read_bytes()).hexdigest(), "corruptions": []}
    ok = True
    for k in (1, 16, 256):
        bad = sorted(rng.sample(range(B.CODES), k))
        table = list(canon)
        for x in bad:
            table[x] = (table[x] + 1) % B.CODES
        f = work / f"model-k{k}" / B.MODEL_FILE
        write_table(canon_file, f, table)
        assert B.read_table(f.parent) == table
        own = hashlib.sha256(f.read_bytes()).hexdigest()
        good = [x for x in range(B.CODES) if x not in set(bad)]
        hit_req = bad + rng.sample(good, 4096 - k)
        rng.shuffle(hit_req)
        miss_req = rng.sample(good, 4096)
        row = {"k": k, "corrupted_codes_first8": bad[:8], "corrupted_file_sha256": own,
               "corrupted_file_sha256_differs_from_pin": own != PINNED,
               "entries_differing_from_canonical": sum(t != c for t, c in zip(table, canon))}
        row["own_commitment"] = {kk: v for kk, v in call(table, own, hit_req, work, f"k{k}-own").items() if kk != "claimed"}
        row["pinned_hit"] = {kk: v for kk, v in call(table, PINNED, hit_req, work, f"k{k}-hit").items() if kk != "claimed"}
        each = [call(table, PINNED, [x] + rng.sample(good, 63), work, f"k{k}-each-{x}")["verdict"] for x in bad]
        row["pinned_each"] = {"calls": len(each), "rejected": each.count("reject"),
                              "other": {v: each.count(v) for v in set(each) if v != "reject"}}
        miss = call(table, PINNED, miss_req, work, f"k{k}-miss")
        row["pinned_miss"] = {"verdict": miss["verdict"], "exit": miss["exit"], "n": miss["n"],
                              "claim_equals_canonical": list(miss["claimed"]) == [canon[x] for x in miss_req]}
        row["pinned_all_codes"] = {kk: v for kk, v in call(table, PINNED, list(range(B.CODES)), work,
                                                           f"k{k}-all").items() if kk != "claimed"}
        row["miss_probability_uniform_4096"] = (1 - k / B.CODES) ** 4096
        row_ok = (row["corrupted_file_sha256_differs_from_pin"] and row["own_commitment"]["verdict"] == "reject"
                  and row["pinned_hit"]["verdict"] == "reject" and row["pinned_each"]["rejected"] == k
                  and row["pinned_miss"]["verdict"] == "accept" and row["pinned_miss"]["claim_equals_canonical"]
                  and row["pinned_all_codes"]["verdict"] == "reject")
        row["as_expected"] = row_ok
        ok &= row_ok
        doc["corruptions"].append(row)
        print(json.dumps({kk: v for kk, v in row.items() if kk != "corrupted_codes_first8"}), flush=True)
    honest = call(canon, PINNED, rng.sample(range(B.CODES), 4096), work, "canonical")
    doc["canonical_control"] = {"verdict": honest["verdict"], "exit": honest["exit"]}
    ok &= honest["verdict"] == "accept"
    repo = HERE.parents[2]
    commit = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True,
                                text=True).stdout.strip())
    doc.update({"all_as_expected": ok, "commit": commit, "working_tree_dirty": dirty,
                "platform": platform.platform(), "processor": platform.processor(),
                "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "tag": f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}]", "wall_s": round(time.time() - t0, 1)})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("all_as_expected", ok, "control", doc["canonical_control"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
