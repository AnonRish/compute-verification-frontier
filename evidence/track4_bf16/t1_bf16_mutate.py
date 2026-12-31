"""Mutation battery for `cvf-bf16 verify` (Phase 4, Step 4.1): the T1 tool of Phase 2C
(evidence/redteam/poc/t1_lean_mutate.py) for the bf16 binary formats.

  case      --exe EXE --work W --n N --seed S        model via dump-table, honest proof via the
                                                     harness's prove() (bf16_silu_lookup.py)
  flips     --exe EXE --case C --out O --jobs 8 [--regions ...] [--sample K --seed S]
                                                     every single-bit flip of the listed files
                                                     (or K seeded flips), one verify call each
  families  --exe EXE --case C --out O --jobs 8      truncation, extension, out-of-range fields,
                                                     reorder, duplicates, zero multiplicities,
                                                     meta.bin field edits, claim/request framing

`--fn exp` or `--fn sigmoid` (before the subcommand; Phase 4, Priority A) runs the same battery on
`cvf-bf16 verify-fn FN`, with the model from `dump-table-fn FN`, and adds two variants: the proof
and the command line carrying the SiLU table's commitment (another pinned table). The default,
`--fn silu`, is the Step 4.1 battery unchanged.

Scoring (CvfBf16.lean header): accept = exit 0 and last stdout line "YES"; reject = exit 1 and
"NO: ..."; invalid = exit 2 and "INVALID: ..."; anything else is "neither" (itself a finding).
Stdlib only. Per-call JSONL goes to O (not committed; its SHA-256 is in the summary).
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
HARNESS = REPO / "packages" / "zk-research" / "harness"
PINNEDS = {"silu": "141dd7093219d834ad26b47616bf3cb7c5205f9949370d075305e2aeef6a3146",
           "exp": "32dba5d43cb6dd12370549d0a319cf7b8e1ec6f03a123692228ef203cd4ce0b1",
           "sigmoid": "55256ef37ee868474b03a992a6c1a29e8546f3734e6e9ef6780243a0994af3c3",
           "cos": "ee823fe3de668243ab12d50cada6744af2a90d6cddcc80682bd69a37952c2916",
           "sin": "68796bb5bbcbff222f135386dbba3f75cbc0820e610379a03de6c7d6558992bb"}
FN = "silu"
PINNED = PINNEDS[FN]
CODES = 65536
MAGIC0, MAGIC1 = 0x62667663, 0x01363166
FILES = ("request.bin", "claimed.bin", "meta.bin", "mult.bin")


def classify(code: int | None, out: str) -> tuple[str, str]:
    lines = [ln for ln in out.splitlines() if ln.strip()]
    last = lines[-1] if lines else ""
    if code == 0 and last == "YES":
        return "accept", last
    if code == 1 and last.startswith("NO: "):
        return "reject", last
    if code == 2 and last.startswith("INVALID: "):
        return "invalid", last
    return "neither", last


def run_verify(exe: str, commit: str, req: Path, claim: Path, proof: Path, timeout: float = 120) -> dict:
    t0 = time.perf_counter()
    try:
        head = [exe, "verify"] if FN == "silu" else [exe, "verify-fn", FN]
        p = subprocess.run(head + [commit, str(req), str(claim), str(proof)], capture_output=True,
                           timeout=timeout)
        code, out, err = p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr
    except subprocess.TimeoutExpired as e:
        code, out, err = None, (e.stdout or b"").decode("utf-8", "replace"), e.stderr or b""
    wall = time.perf_counter() - t0
    verdict, last = classify(code, out)
    if code is None:
        verdict = "timeout"
    return {"exit": code, "verdict": verdict, "last": last[:200], "stderr_bytes": len(err),
            "stderr_head": err[:160].decode("utf-8", "replace"), "wall_s": round(wall, 4)}


def words(b: bytes) -> list[int]:
    return [int.from_bytes(b[i:i + 4], "little") for i in range(0, len(b), 4)]


def enc(ws) -> bytes:
    return b"".join((w % 2**32).to_bytes(4, "little") for w in ws)


def entries_of(mult: bytes) -> list[tuple[int, int]]:
    w = words(mult)
    return [(w[i], w[i + 1]) for i in range(0, len(w), 2)]


def enc_entries(ents) -> bytes:
    return enc([v for e in ents for v in e])


def meta_for(commit: str, n: int, d: int) -> bytes:
    return enc([MAGIC0, MAGIC1, n, d]) + bytes.fromhex(commit)


# ------------------------------------------------------------------ case

def make_case(a) -> None:
    sys.path.insert(0, str(HARNESS))
    os.environ["CVF_BF16_EXE"] = a.exe
    import bf16_silu_lookup as hl  # the public harness
    hl.set_fn(FN)

    work = Path(a.work)
    model = work / "model"
    model.mkdir(parents=True, exist_ok=True)
    mf = model / hl.MODEL_FILE
    if not mf.exists():
        dump = [a.exe, "dump-table"] if FN == "silu" else [a.exe, "dump-table-fn", FN]
        subprocess.run(dump + [str(mf)], check=True, timeout=600)
    commit = hl.commitment_of(model)
    assert commit == PINNED, commit
    rng = random.Random(a.seed)
    req = tuple(rng.randrange(CODES) for _ in range(a.n))
    case = work / f"case{a.n}"
    if case.exists():
        shutil.rmtree(case)
    case.mkdir(parents=True)
    claimed = hl.prove(model, commit, req, case / "proof")
    hl.write_codes(case / "request.bin", req)
    hl.write_codes(case / "claimed.bin", claimed)
    (case / "commit.txt").write_text(commit + "\n")
    r = run_verify(a.exe, commit, case / "request.bin", case / "claimed.bin", case / "proof")
    info = {"n": a.n, "seed": a.seed, "distinct_rows": len(set(req)),
            "special_codes_in_request": {"nan": sum(1 for x in req if (x >> 7) & 0xFF == 0xFF and x & 0x7F),
                                         "inf": sum(1 for x in req if x in (0x7F80, 0xFF80)),
                                         "zero": sum(1 for x in req if x in (0, 0x8000))},
            "bytes": {f: (case / ("proof/" + f if f in ("meta.bin", "mult.bin") else f)).stat().st_size for f in FILES},
            "sha256": {f: hashlib.sha256((case / ("proof/" + f if f in ("meta.bin", "mult.bin") else f)).read_bytes()).hexdigest()
                       for f in FILES},
            "honest": r}
    (case / "case.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info, indent=1))


# ------------------------------------------------------------------ mutation engine

class Engine:
    def __init__(self, exe: str, case: Path, scratch: Path, jobs: int):
        self.exe, self.case, self.scratch, self.jobs = exe, case, scratch, jobs
        self.commit = (case / "commit.txt").read_text().strip()
        self.files = {f: (case / ("proof/" + f if f in ("meta.bin", "mult.bin") else f)).read_bytes() for f in FILES}
        self.local = threading.local()
        self.counter = 0
        self.lock = threading.Lock()

    def _dir(self) -> Path:
        d = getattr(self.local, "d", None)
        if d is None:
            with self.lock:
                self.counter += 1
                d = self.scratch / f"w{self.counter}"
            (d / "proof").mkdir(parents=True, exist_ok=True)
            self.local.d = d
        return d

    def call(self, changes: dict, commit: str | None = None) -> dict:
        d = self._dir()
        for name, data in self.files.items():
            path = d / ("proof/" + name if name in ("meta.bin", "mult.bin") else name)
            content = changes.get(name, data)
            if content is None:  # drop the file
                if path.exists():
                    path.unlink()
                continue
            path.write_bytes(content)
        return run_verify(self.exe, commit or changes.get("commit", self.commit), d / "request.bin",
                          d / "claimed.bin", d / "proof")

    def run_many(self, items: list[tuple[dict, dict]], out_jsonl: Path) -> list[dict]:
        recs = []
        with open(out_jsonl, "w", encoding="utf-8") as fh, cf.ThreadPoolExecutor(self.jobs) as ex:
            futs = {ex.submit(self.call, ch): lab for lab, ch in items}
            for f in cf.as_completed(futs):
                rec = dict(futs[f]) | f.result()
                recs.append(rec)
                fh.write(json.dumps(rec) + "\n")
        return recs


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def summarize(recs: list[dict], keys: tuple[str, ...]) -> dict:
    out: dict = {}
    for k in keys:
        c = collections.Counter((str(r.get(k)), r["verdict"]) for r in recs)
        d: dict = {}
        for (kv, v), n in sorted(c.items()):
            d.setdefault(kv, {})[v] = n
        out[f"by_{k}"] = d
    out["by_verdict"] = dict(collections.Counter(r["verdict"] for r in recs))
    out["by_reason"] = dict(collections.Counter(f'{r["verdict"]}|{r["last"]}' for r in recs))
    return out


def label_for(region: str, off: int, bit: int) -> dict:
    lab = {"region": region, "byte": off, "bit": bit}
    if region == "mult.bin":
        lab["entry"], lab["field"] = off // 8, "row" if off % 8 < 4 else "mult"
        lab["word_byte"] = off % 4
    elif region == "meta.bin":
        lab["word"] = off // 4
        lab["field"] = ["magic0", "magic1", "n", "d"][off // 4] if off < 16 else "commitment"
    else:
        lab["word_byte"] = off % 4  # bytes 2 and 3 of a code word are its high half
    return lab


def flips(a) -> None:
    eng = Engine(a.exe, Path(a.case), Path(a.out) / f"scratch-flips-{a.tag}", a.jobs)
    all_items = []
    for region in a.regions.split(","):
        data = eng.files[region]
        for off in range(len(data)):
            for bit in range(8):
                b = bytearray(data)
                b[off] ^= 1 << bit
                all_items.append((label_for(region, off, bit), {region: bytes(b)}))
    items = all_items
    if a.sample:
        rng = random.Random(a.seed)
        items = rng.sample(all_items, min(a.sample, len(all_items)))
    t0 = time.perf_counter()
    out = Path(a.out)
    recs = eng.run_many(items, out / f"flips-{a.tag}.jsonl")
    summ = {"tag": a.tag, "case": json.loads((Path(a.case) / "case.json").read_text()),
            "mode": f"seeded sample of {a.sample} (seed {a.seed})" if a.sample else "exhaustive",
            "population": len(all_items), "calls": len(recs), "wall_s": round(time.perf_counter() - t0, 1),
            "jobs": a.jobs, "flips_jsonl_sha256": sha_file(out / f"flips-{a.tag}.jsonl"), "regions": {}}
    for region in a.regions.split(","):
        rr = [r for r in recs if r["region"] == region]
        keys = ("field", "word_byte") if region == "mult.bin" else (("field",) if region == "meta.bin" else ("word_byte",))
        summ["regions"][region] = {"bytes": len(eng.files[region]), "calls": len(rr)} | summarize(rr, keys)
    summ["by_verdict"] = dict(collections.Counter(r["verdict"] for r in recs))
    summ["non_reject"] = [r for r in recs if r["verdict"] not in ("reject", "invalid")]
    (out / f"flips-{a.tag}-summary.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps({k: v for k, v in summ.items() if k not in ("regions", "case")} |
                     {"by_region": {k: v["by_verdict"] for k, v in summ["regions"].items()}}, indent=1))


def families(a) -> None:
    eng = Engine(a.exe, Path(a.case), Path(a.out) / "scratch-families", a.jobs)
    mult, meta = eng.files["mult.bin"], eng.files["meta.bin"]
    req, claim = eng.files["request.bin"], eng.files["claimed.bin"]
    ents = entries_of(mult)
    n = sum(m for _, m in ents)
    d0 = len(ents)
    used = {r for r, _ in ents}
    rng = random.Random(a.seed)
    items: list[tuple[dict, dict]] = []
    # truncation of mult.bin to every shorter length, meta unchanged
    for L in range(len(mult)):
        items.append(({"family": "truncate-mult", "len": L}, {"mult.bin": mult[:L]}))
    # extension: 1..64 bytes of 0x00, 0xff, random
    for k in range(1, 65):
        for kind, tail in (("zero", bytes(k)), ("ff", b"\xff" * k), ("rand", rng.randbytes(k))):
            items.append(({"family": "extend-mult", "kind": kind, "len": k}, {"mult.bin": mult + tail}))
    # extension by whole entries with meta updated: (2^16 + r, 1), (r, 1) appended out of order
    items.append(({"family": "append-entry-row-2^16"},
                  {"mult.bin": enc_entries(ents + [(CODES, 1)]), "meta.bin": meta_for(eng.commit, n + 1, d0 + 1)}))
    # row r -> r + 2^16, r + 2^31; multiplicity m -> m + 2^31; m -> 0 with mass moved
    for i, (r, m) in enumerate(ents):
        for add, tag in ((1 << 16, "row+2^16"), (1 << 31, "row+2^31")):
            e2 = list(ents)
            e2[i] = ((r + add) % 2**32, m)
            items.append(({"family": tag, "entry": i}, {"mult.bin": enc_entries(e2)}))
        e2 = list(ents)
        e2[i] = (r, (m + (1 << 31)) % 2**32)
        items.append(({"family": "mult+2^31", "entry": i}, {"mult.bin": enc_entries(e2)}))
        if i + 1 < len(ents):
            e3 = list(ents)
            e3[i] = (r, 0)
            e3[i + 1] = (e3[i + 1][0], e3[i + 1][1] + m)
            items.append(({"family": "move-mass-to-neighbour", "entry": i}, {"mult.bin": enc_entries(e3)}))
    for i in range(len(ents) - 1):
        e2 = list(ents)
        e2[i], e2[i + 1] = e2[i + 1], e2[i]
        items.append(({"family": "swap-adjacent", "entry": i}, {"mult.bin": enc_entries(e2)}))
    for i, (r, m) in enumerate(ents):
        e2 = ents[:i + 1] + [(r, m)] + ents[i + 1:]
        items.append(({"family": "duplicate-entry", "entry": i},
                      {"mult.bin": enc_entries(e2), "meta.bin": meta_for(eng.commit, n, len(e2))}))
        if m >= 2:
            e3 = ents[:i] + [(r, 1), (r, m - 1)] + ents[i + 1:]
            items.append(({"family": "split-mult-same-row", "entry": i},
                          {"mult.bin": enc_entries(e3), "meta.bin": meta_for(eng.commit, n, len(e3))}))
        e4 = ents[:i] + ents[i + 1:]
        items.append(({"family": "drop-entry", "entry": i},
                      {"mult.bin": enc_entries(e4), "meta.bin": meta_for(eng.commit, n, len(e4))}))
    # R01 malleability probes: insert (r, 0) for unused rows r, in order, meta updated
    unused = [r for r in range(CODES) if r not in used]
    for r in sorted(rng.sample(unused, 200)):
        e2 = sorted(ents + [(r, 0)])
        items.append(({"family": "insert-zero-mult", "row": r},
                      {"mult.bin": enc_entries(e2), "meta.bin": meta_for(eng.commit, n, len(e2))}))
    for k in (2, 16, 256, 4096, len(unused)):
        e2 = sorted(ents + [(r, 0) for r in sorted(rng.sample(unused, k))])
        items.append(({"family": "insert-many-zero-mult", "k": k},
                      {"mult.bin": enc_entries(e2), "meta.bin": meta_for(eng.commit, n, len(e2))}))
    items.append(({"family": "zero-mult-row-2^16"},
                  {"mult.bin": enc_entries(ents + [(CODES, 0)]), "meta.bin": meta_for(eng.commit, n, d0 + 1)}))
    # meta.bin field edits (binary format: every field is a fixed u32 or the 32 commitment bytes)
    mw = words(meta)
    meta_variants = {
        "magic0+1": enc([mw[0] + 1] + mw[1:]), "magic1-version-2": enc([mw[0], mw[1] + (1 << 24)] + mw[2:]),
        "n+1": enc(mw[:2] + [n + 1] + mw[3:]), "n-1": enc(mw[:2] + [n - 1] + mw[3:]),
        "n+2^32-ish": enc(mw[:2] + [n + 2**31] + mw[3:]), "d+1": enc(mw[:3] + [d0 + 1] + mw[4:]),
        "d-1": enc(mw[:3] + [d0 - 1] + mw[4:]), "commitment-other": meta[:16] + bytes(32),
        "commitment-perturbed-model": meta[:16] + bytes.fromhex(
            "de5f6e326aabd255efae59febfd81c86eb35b6e3e5acbb719a705e8a18978139"),
        "truncate-1": meta[:-1], "extend-1-zero": meta + b"\0", "extend-4-zero": meta + bytes(4),
        "extend-crlf": meta + b"\r\n", "big-endian-words": b"".join(meta[i:i + 4][::-1] for i in range(0, 16, 4)) + meta[16:],
        "text-meta-of-cvf-lookup": f"cvf-lookup-proof 1\ncommitment {eng.commit}\nn {n}\nentries {d0}\n".encode(),
    }
    if FN != "silu":  # another pinned table's commitment, in the proof
        meta_variants["commitment-of-silu-table"] = meta[:16] + bytes.fromhex(PINNEDS["silu"])
    for name, data in meta_variants.items():
        items.append(({"family": "meta-variant", "variant": name}, {"meta.bin": data}))
    # command-line commitment: upper-case hex, other, the perturbed model's
    for name, c in (("upper-hex", eng.commit.upper()), ("zeros", "0" * 64),
                    ("perturbed-model", "de5f6e326aabd255efae59febfd81c86eb35b6e3e5acbb719a705e8a18978139"),
                    ("with-newline", eng.commit + "\n"), ("prefix-0x", "0x" + eng.commit)):
        items.append(({"family": "cli-commitment", "variant": name}, {"commit": c}))
    if FN != "silu":  # another pinned table's commitment, on the command line and in the proof
        items.append(({"family": "cli-commitment", "variant": "silu-table"},
                      {"commit": PINNEDS["silu"], "meta.bin": meta[:16] + bytes.fromhex(PINNEDS["silu"])}))
    # request / claim framing: trailing bytes, truncation, high half of a code word, swapped files
    for fname, data in (("request.bin", req), ("claimed.bin", claim)):
        for k in (1, 2, 3, 4, 8):
            items.append(({"family": "extend-" + fname, "len": k}, {fname: data + bytes(k)}))
        for k in (1, 2, 3, 4):
            items.append(({"family": "truncate-" + fname, "len": k}, {fname: data[:-k]}))
        w = words(data)
        for i in sorted(rng.sample(range(len(w)), min(32, len(w)))):
            w2 = list(w)
            w2[i] = w2[i] + CODES
            items.append(({"family": "code+2^16-" + fname, "index": i}, {fname: enc(w2)}))
    items.append(({"family": "swap-request-and-claim"}, {"request.bin": claim, "claimed.bin": req}))
    # claim: every position replaced by the canonical NaN / by another NaN payload where the table says NaN
    cw, rw = words(claim), words(req)
    nan_pos = [i for i, x in enumerate(rw) if (x >> 7) & 0xFF == 0xFF and x & 0x7F]
    for i in nan_pos:
        w2 = list(cw)
        w2[i] = 0x7FC1  # another NaN payload: the table fixes 0x7FC0
        items.append(({"family": "claim-other-nan-payload", "index": i}, {"claimed.bin": enc(w2)}))
    for i in sorted(rng.sample(range(len(cw)), min(32, len(cw)))):
        w2 = list(cw)
        w2[i] = cw[i] ^ 0x8000  # sign flip of the claimed output
        items.append(({"family": "claim-sign-flip", "index": i}, {"claimed.bin": enc(w2)}))
    # missing / empty parts
    for part in FILES:
        items.append(({"family": "drop-part", "part": part}, {part: None}))
        items.append(({"family": "empty-part", "part": part}, {part: b""}))
    out = Path(a.out)
    t0 = time.perf_counter()
    recs = eng.run_many(items, out / "families.jsonl")
    summ = {"calls": len(recs), "wall_s": round(time.perf_counter() - t0, 1), "seed": a.seed,
            "case": json.loads((Path(a.case) / "case.json").read_text()),
            "families_jsonl_sha256": sha_file(out / "families.jsonl"), "by_family": {}}
    fams = collections.defaultdict(list)
    for r in recs:
        fams[r["family"]].append(r)
    for fam, rr in sorted(fams.items()):
        summ["by_family"][fam] = {"calls": len(rr), "verdicts": dict(collections.Counter(r["verdict"] for r in rr)),
                                  "reasons": dict(collections.Counter(r["last"] for r in rr))}
    summ["accepted"] = [r for r in recs if r["verdict"] == "accept"]
    summ["neither"] = [r for r in recs if r["verdict"] in ("neither", "timeout")]
    (out / "families-summary.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps({"calls": len(recs), "accepted": len(summ["accepted"]), "neither": len(summ["neither"])} |
                     {k: v["verdicts"] for k, v in summ["by_family"].items()}, indent=1))


def main() -> None:
    global FN, PINNED
    ap = argparse.ArgumentParser()
    ap.add_argument("--fn", choices=sorted(PINNEDS), default="silu")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("case")
    s.add_argument("--exe", required=True)
    s.add_argument("--work", required=True)
    s.add_argument("--n", type=int, default=512)
    s.add_argument("--seed", type=lambda x: int(x, 0), default=0x5EED1A)
    for name in ("flips", "families"):
        s = sub.add_parser(name)
        s.add_argument("--exe", required=True)
        s.add_argument("--case", required=True)
        s.add_argument("--out", required=True)
        s.add_argument("--jobs", type=int, default=8)
        s.add_argument("--seed", type=lambda x: int(x, 0), default=0xF1A6)
        s.add_argument("--regions", default=",".join(FILES))
        s.add_argument("--sample", type=int, default=0)
        s.add_argument("--tag", default="all")
    a = ap.parse_args()
    FN, PINNED = a.fn, PINNEDS[a.fn]
    if a.cmd != "case":
        Path(a.out).mkdir(parents=True, exist_ok=True)
    {"case": make_case, "flips": flips, "families": families}[a.cmd](a)


if __name__ == "__main__":
    main()
