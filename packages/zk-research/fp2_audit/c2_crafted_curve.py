"""Priority C (2): FlashProve's "which curve" gap against our cvf-bf16 ([MEASURED_CPU], our own executable).

FlashProve 0.20.0, spec/LIMITS.md line 37: "In int_transformer and int_general no word says which curve an
activation's table follows. In integers crafted weights can run a GELU, a ReLU or a step on a table close to SiLU".
In cvf-bf16 the curve is the Lean definition: the verifier never reads the committer's table, it rebuilds the rows it
needs from ZkResearch.Bf16.siluTable, and accepts only the pinned commitment (lean/ZkResearch/TableBinding.lean:
opened_table_agrees, corrupted_hit_rejected, other_commitment_rejected).

For each crafted curve (ReLU, a step, GELU; the canonical entry kept at NaN and infinity codes) this writes the
crafted table, counts the codes where it differs from the canonical SiLU table, and runs the real `cvf-bf16 verify`:
  own     the crafted file's own SHA-256 as commitment: rejected at the framing;
  hit     the pinned commitment, a 4,096-code request with differing codes: rejected;
  each    16 differing codes, one call each with 63 agreeing codes: every call rejected;
  miss    a request of agreeing codes only: accepted, and the claim is the canonical table's (an accept says nothing
          false: on those codes the crafted curve is SiLU).
Of our five bf16 Lean functions, silu, exp and sigmoid have executables (this runs silu); cos and sin are proved in
Lean (lean/ZkResearch/Bf16Trig.lean) and have no `dump-table-fn`/`verify-fn` path, so they are not run here.

    python -I c2_crafted_curve.py WORK [--out JSON] [--seed S]
"""
from __future__ import annotations

import argparse
import hashlib
import math
import random
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "harness"))
import _common as C  # noqa: E402
import bf16_sparse_corruption as SC  # noqa: E402

B = SC.B


def special(c: int) -> bool:
    return (c >> 7) & 0xFF == 0xFF


def to_bf16_rne(v: float) -> int:
    bits = struct.unpack("<I", struct.pack("<f", v))[0]
    return ((bits + 0x7FFF + ((bits >> 16) & 1)) >> 16) & 0xFFFF


def crafted(canon: list[int], kind: str) -> list[int]:
    out = list(canon)
    for c in range(B.CODES):
        if special(c):
            continue
        x = B.bf16_value(c)
        if kind == "relu":
            out[c] = c if x > 0 else 0x0000
        elif kind == "step":
            out[c] = 0x3F80 if x > 0 else 0x0000
        elif kind == "gelu":
            out[c] = to_bf16_rne(0.5 * x * (1.0 + math.erf(x / math.sqrt(2.0))))
    return out


def run(work: Path, seed: int) -> tuple[dict, C.Checks]:
    ck, rng = C.Checks(), random.Random(seed)
    work.mkdir(parents=True, exist_ok=True)
    canon_file = work / "model" / B.MODEL_FILE
    canon_file.parent.mkdir(parents=True, exist_ok=True)
    r = B.run_measured(B.dump_argv(canon_file))
    assert r["exit"] == 0, r
    canon = B.read_table(canon_file.parent)
    sha = hashlib.sha256(canon_file.read_bytes()).hexdigest()
    ck.add("the dumped canonical table is the pinned commitment", SC.PINNED, sha)
    doc: dict = {"schema": "fp2-audit-crafted-curve/1", "pinned_commitment": SC.PINNED,
                 "executable_sha256": hashlib.sha256(B.EXE.read_bytes()).hexdigest(), "curves": []}
    for kind in ("relu", "step", "gelu"):
        table = crafted(canon, kind)
        f = work / f"model-{kind}" / B.MODEL_FILE
        SC.write_table(canon_file, f, table)
        diff = [c for c in range(B.CODES) if table[c] != canon[c]]
        same = [c for c in range(B.CODES) if table[c] == canon[c]]
        own = hashlib.sha256(f.read_bytes()).hexdigest()
        hit_req = rng.sample(diff, min(64, len(diff))) + rng.sample(range(B.CODES), 4096 - min(64, len(diff)))
        row = {"curve": kind, "codes_differing_from_silu": len(diff), "codes_agreeing": len(same),
               "own": SC.call(table, own, hit_req, work, f"{kind}-own")["verdict"],
               "hit": SC.call(table, SC.PINNED, hit_req, work, f"{kind}-hit")["verdict"]}
        each = [SC.call(table, SC.PINNED, [x] + rng.sample(same, 63), work, f"{kind}-each-{x}")["verdict"]
                for x in rng.sample(diff, 16)]
        row["each_rejected"] = each.count("reject")
        miss_req = rng.sample(same, min(4096, len(same)))
        miss = SC.call(table, SC.PINNED, miss_req, work, f"{kind}-miss")
        row["miss"] = miss["verdict"]
        row["miss_n"] = len(miss_req)
        row["miss_claim_is_canonical"] = list(miss["claimed"]) == [canon[x] for x in miss_req]
        doc["curves"].append(row)
        print(row, flush=True)
        ck.add(f"{kind}: the crafted file's own commitment is rejected", "reject", row["own"])
        ck.add(f"{kind}: pinned commitment, request hitting differing codes, rejected", "reject", row["hit"])
        ck.add(f"{kind}: 16 single differing codes, each call rejected", 16, row["each_rejected"])
        ck.add(f"{kind}: a request of agreeing codes is accepted and its claim is canonical", ["accept", True],
               [row["miss"], row["miss_claim_is_canonical"]])
    honest = SC.call(canon, SC.PINNED, rng.sample(range(B.CODES), 4096), work, "canonical")
    doc["canonical_control"] = honest["verdict"]
    ck.add("control: the canonical table is accepted", "accept", honest["verdict"])
    doc["lean"] = ["ZkResearch.TableBinding.opened_table_agrees", "ZkResearch.TableBinding.corrupted_hit_rejected",
                   "ZkResearch.TableBinding.other_commitment_rejected"]
    doc["not_run"] = {"cos": "no executable path (Lean only)", "sin": "no executable path (Lean only)",
                      "exp": "has verify-fn; crafted curves not run here", "sigmoid": "has verify-fn; not run here"}
    return doc, ck


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--seed", type=int, default=20261221)
    a = ap.parse_args(argv)
    t0 = time.time()
    doc, ck = run(a.work, a.seed)
    doc["seed"], doc["meta"] = a.seed, C.meta(Path(__file__), measured=True)
    return C.finish(doc, ck, a.out, t0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
