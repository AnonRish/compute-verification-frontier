"""Target 1a/1b: attack `cvf-lookup verify` (packages/zk-research/lean/Main.lean) from outside.

Stdlib only; written for WSL python3 (the Linux cvf-lookup), also runs on Windows Python.

  case     --exe EXE --work W --n 512 --seed S      model via dump-table, honest proof via the
                                                    harness's prove() (imported read only)
  flips    --exe EXE --case C --out O --jobs 8      every single-bit flip of mult.bin, meta.txt,
                                                    claimed.txt (one verify call each)
  families --exe EXE --case C --out O --jobs 8      truncation, extension, non-canonical fields,
                                                    reorder, duplicates, zero multiplicities
  parser   --exe EXE --case C --out O               statement-side parser probes (1b)
  dos      --exe EXE --case C --out O               resource probes under RLIMIT_AS + timeout

Scoring (Main.lean header): accept = exit 0 and last stdout line "YES"; reject = exit 1 and last
line "NO: ..."; invalid = exit 2 and "INVALID: ..."; anything else is "neither" (itself a finding).
Bulky per-call JSONL goes to O; only summaries are meant to be committed.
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
REPO = HERE.parent.parent.parent
HARNESS = REPO / "packages" / "zk-research" / "harness"
PINNED = "10e8f2f3c623492e7df746dc98ab8e012d0840c10f0bb54c535a5aa6f8d4c77e"
CODES = 65536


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


def run_verify(exe: str, commit: str, req: Path, claim: Path, proof: Path, timeout: float = 60,
               limits: dict | None = None) -> dict:
    pre = None
    if limits and os.name != "nt":
        import resource

        def pre():  # noqa: E306
            if "as" in limits:
                resource.setrlimit(resource.RLIMIT_AS, (limits["as"], limits["as"]))
    t0 = time.perf_counter()
    try:
        p = subprocess.run([exe, "verify", commit, str(req), str(claim), str(proof)], capture_output=True,
                           timeout=timeout, preexec_fn=pre)
        code, out, err = p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr
    except subprocess.TimeoutExpired as e:
        code, out, err = None, (e.stdout or b"").decode("utf-8", "replace"), e.stderr or b""
    wall = time.perf_counter() - t0
    verdict, last = classify(code, out)
    if code is None:
        verdict = "timeout"
    return {"exit": code, "verdict": verdict, "last": last[:200], "stderr_bytes": len(err),
            "stderr_head": err[:160].decode("utf-8", "replace"), "wall_s": round(wall, 4)}


# ------------------------------------------------------------------ case

def make_case(a) -> None:
    sys.path.insert(0, str(HARNESS))
    os.environ["CVF_LOOKUP_EXE"] = a.exe
    import hswish_lookup as hl  # read-only import of the public harness

    work = Path(a.work)
    model = work / "model"
    model.mkdir(parents=True, exist_ok=True)
    mf = model / hl.MODEL_FILE
    if not mf.exists():
        subprocess.run([a.exe, "dump-table", str(mf)], check=True, timeout=120)
    commit = hl.commitment_of(model)
    assert commit == PINNED, commit
    rng = random.Random(a.seed)
    req = tuple(rng.randrange(CODES) for _ in range(a.n))
    case = work / f"case{a.n}"
    if case.exists():
        shutil.rmtree(case)
    case.mkdir(parents=True)
    claimed = hl.prove(model, commit, req, case / "proof")
    hl.write_codes(case / "request.txt", req)
    hl.write_codes(case / "claimed.txt", claimed)
    (case / "commit.txt").write_text(commit + "\n")
    r = run_verify(a.exe, commit, case / "request.txt", case / "claimed.txt", case / "proof")
    info = {"n": a.n, "seed": a.seed, "distinct_rows": len(set(req)),
            "mult_bytes": (case / "proof" / "mult.bin").stat().st_size,
            "meta_bytes": (case / "proof" / "meta.txt").stat().st_size,
            "sha256": {f: hashlib.sha256((case / f).read_bytes()).hexdigest()
                       for f in ("request.txt", "claimed.txt", "proof/meta.txt", "proof/mult.bin")},
            "honest": r}
    (case / "case.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info, indent=1))


# ------------------------------------------------------------------ mutation engine

class Engine:
    def __init__(self, exe: str, case: Path, scratch: Path, jobs: int):
        self.exe, self.case, self.scratch, self.jobs = exe, case, scratch, jobs
        self.commit = (case / "commit.txt").read_text().strip()
        self.files = {"request.txt": (case / "request.txt").read_bytes(),
                      "claimed.txt": (case / "claimed.txt").read_bytes(),
                      "meta.txt": (case / "proof" / "meta.txt").read_bytes(),
                      "mult.bin": (case / "proof" / "mult.bin").read_bytes()}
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

    def call(self, changes: dict, commit: str | None = None, timeout: float = 60, limits=None) -> dict:
        d = self._dir()
        for name, data in self.files.items():
            path = d / ("proof/" + name if name in ("meta.txt", "mult.bin") else name)
            content = changes.get(name, data)
            if content is None:  # drop the file
                if path.exists():
                    path.unlink()
                continue
            path.write_bytes(content)
        return run_verify(self.exe, commit or self.commit, d / "request.txt", d / "claimed.txt", d / "proof",
                          timeout=timeout, limits=limits)

    def run_many(self, items: list[tuple[dict, dict]], out_jsonl: Path) -> list[dict]:
        """items: (label, changes). Writes one JSON line per call; returns the records."""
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


def flips(a) -> None:
    eng = Engine(a.exe, Path(a.case), Path(a.out) / "scratch-flips", a.jobs)
    items = []
    for region in a.regions.split(","):
        data = eng.files[region]
        for off in range(len(data)):
            for bit in range(8):
                b = bytearray(data)
                b[off] ^= 1 << bit
                lab = {"region": region, "byte": off, "bit": bit}
                if region == "mult.bin":
                    lab["entry"], lab["field_byte"] = off // 8, off % 8
                    lab["field"] = "row" if off % 8 < 4 else "mult"
                if region == "meta.txt":
                    lab["line"] = data[:off].count(b"\n") + 1
                items.append((lab, {region: bytes(b)}))
    t0 = time.perf_counter()
    out = Path(a.out)
    recs = eng.run_many(items, out / "flips.jsonl")
    summ = {"calls": len(recs), "wall_s": round(time.perf_counter() - t0, 1), "jobs": a.jobs,
            "flips_jsonl_sha256": sha_file(out / "flips.jsonl"),
            "regions": {}}
    for region in a.regions.split(","):
        rr = [r for r in recs if r["region"] == region]
        keys = ("field_byte", "field") if region == "mult.bin" else (("line",) if region == "meta.txt" else ())
        summ["regions"][region] = {"bytes": len(eng.files[region]), "calls": len(rr)} | summarize(rr, keys)
    summ["non_reject"] = [r for r in recs if r["verdict"] not in ("reject", "invalid")]
    (out / "flips-summary.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps({k: v for k, v in summ.items() if k != "regions"} |
                     {"by_region": {k: v["by_verdict"] for k, v in summ["regions"].items()}}, indent=1))


def entries_of(mult: bytes) -> list[tuple[int, int]]:
    return [(int.from_bytes(mult[i:i + 4], "little"), int.from_bytes(mult[i + 4:i + 8], "little"))
            for i in range(0, len(mult), 8)]


def enc(ents: list[tuple[int, int]]) -> bytes:
    return b"".join(r.to_bytes(4, "little") + m.to_bytes(4, "little") for r, m in ents)


def meta_for(commit: str, n: int, d: int) -> bytes:
    return f"cvf-lookup-proof 1\ntable hswish-q8.8-v1\ncommitment {commit}\nn {n}\nentries {d}\n".encode()


def families(a) -> None:
    eng = Engine(a.exe, Path(a.case), Path(a.out) / "scratch-families", a.jobs)
    mult, meta = eng.files["mult.bin"], eng.files["meta.txt"]
    ents = entries_of(mult)
    n = sum(m for _, m in ents)
    used = {r for r, _ in ents}
    rng = random.Random(a.seed)
    items: list[tuple[dict, dict]] = []
    P = 2**64 - 2**32 + 1
    # truncation of mult.bin to every shorter length, meta unchanged
    for L in range(len(mult)):
        items.append(({"family": "truncate-mult", "len": L}, {"mult.bin": mult[:L]}))
    # extension: 1..64 bytes of 0x00, 0xff, random
    for k in range(1, 65):
        for kind, tail in (("zero", bytes(k)), ("ff", b"\xff" * k), ("rand", rng.randbytes(k))):
            items.append(({"family": "extend-mult", "kind": kind, "len": k}, {"mult.bin": mult + tail}))
    # row index r -> r + 2^16 (and + 2^31): the u32 layout admits it, indicesOK must refuse it
    for i, (r, m) in enumerate(ents):
        for add, tag in ((1 << 16, "row+2^16"), (1 << 31, "row+2^31")):
            e2 = list(ents)
            e2[i] = ((r + add) % 2**32, m)
            items.append(({"family": tag, "entry": i}, {"mult.bin": enc(e2)}))
    # multiplicity m -> m + 2^31 (sum check), m -> 0 with the mass moved to a neighbour (count unchanged)
    for i, (r, m) in enumerate(ents):
        e2 = list(ents)
        e2[i] = (r, (m + (1 << 31)) % 2**32)
        items.append(({"family": "mult+2^31", "entry": i}, {"mult.bin": enc(e2)}))
        if i + 1 < len(ents):
            e3 = list(ents)
            e3[i] = (r, 0)
            e3[i + 1] = (e3[i + 1][0], e3[i + 1][1] + m)
            items.append(({"family": "move-mass-to-neighbour", "entry": i}, {"mult.bin": enc(e3)}))
    # reorder: swap adjacent entries
    for i in range(len(ents) - 1):
        e2 = list(ents)
        e2[i], e2[i + 1] = e2[i + 1], e2[i]
        items.append(({"family": "swap-adjacent", "entry": i}, {"mult.bin": enc(e2)}))
    # duplicate an entry (meta updated to d+1), and split a multiplicity m >= 2 over two equal rows
    for i, (r, m) in enumerate(ents):
        e2 = ents[:i + 1] + [(r, m)] + ents[i + 1:]
        items.append(({"family": "duplicate-entry", "entry": i},
                      {"mult.bin": enc(e2), "meta.txt": meta_for(eng.commit, n, len(e2))}))
        if m >= 2:
            e3 = ents[:i] + [(r, 1), (r, m - 1)] + ents[i + 1:]
            items.append(({"family": "split-mult-same-row", "entry": i},
                          {"mult.bin": enc(e3), "meta.txt": meta_for(eng.commit, n, len(e3))}))
    # drop an entry (meta updated): the sum check must fail
    for i in range(len(ents)):
        e2 = ents[:i] + ents[i + 1:]
        items.append(({"family": "drop-entry", "entry": i},
                      {"mult.bin": enc(e2), "meta.txt": meta_for(eng.commit, n, len(e2))}))
    # MALLEABILITY probe: insert (r, 0) for unused rows r, in order, meta updated
    unused = [r for r in range(CODES) if r not in used]
    picks = sorted(rng.sample(unused, 200))
    for r in picks:
        e2 = sorted(ents + [(r, 0)])
        items.append(({"family": "insert-zero-mult", "row": r},
                      {"mult.bin": enc(e2), "meta.txt": meta_for(eng.commit, n, len(e2))}))
    for k in (2, 16, 256, 4096, len(unused)):
        e2 = sorted(ents + [(r, 0) for r in sorted(rng.sample(unused, k))])
        items.append(({"family": "insert-many-zero-mult", "k": k},
                      {"mult.bin": enc(e2), "meta.txt": meta_for(eng.commit, n, len(e2))}))
    # zero-mult entry for a USED row cannot be added (strict order); a zero-mult row >= 2^16 must fail
    e2 = ents + [(CODES, 0)]
    items.append(({"family": "zero-mult-row-2^16"},
                  {"mult.bin": enc(e2), "meta.txt": meta_for(eng.commit, n, len(e2))}))
    # meta.txt non-canonical renderings
    good = meta.decode()
    variants = {
        "crlf": good.replace("\n", "\r\n"), "no-final-newline": good[:-1], "extra-final-newline": good + "\n",
        "bom": "\ufeff" + good, "upper-hex": good.replace(eng.commit, eng.commit.upper()),
        "n-leading-zero": good.replace(f"\nn {n}\n", f"\nn 0{n}\n"),
        "n-plus": good.replace(f"\nn {n}\n", f"\nn +{n}\n"),
        "entries-leading-zero": good.replace(f"entries {len(ents)}", f"entries 0{len(ents)}"),
        "double-space": good.replace("\nn ", "\nn  "), "tab": good.replace("\nn ", "\nn\t"),
        "trailing-space-line": good.replace(f"\nn {n}\n", f"\nn {n} \n"),
        "extra-line": good + "x\n", "version-2": good.replace("proof 1", "proof 2"),
        "table-renamed": good.replace("hswish-q8.8-v1", "hswish-q8.8-v2"),
        "commitment-other": good.replace(eng.commit, "0" * 64),
        "nul-suffix": good + "\0", "latin1-byte": None,
    }
    for name, v in variants.items():
        data = meta + b"\xa0" if v is None else v.encode()
        items.append(({"family": "meta-variant", "variant": name}, {"meta.txt": data}))
    # missing / empty parts
    items.append(({"family": "drop-part", "part": "mult.bin"}, {"mult.bin": None}))
    items.append(({"family": "drop-part", "part": "meta.txt"}, {"meta.txt": None}))
    items.append(({"family": "empty-part", "part": "mult.bin"}, {"mult.bin": b""}))
    items.append(({"family": "empty-part", "part": "meta.txt"}, {"meta.txt": b""}))
    out = Path(a.out)
    t0 = time.perf_counter()
    recs = eng.run_many(items, out / "families.jsonl")
    summ = {"calls": len(recs), "wall_s": round(time.perf_counter() - t0, 1), "seed": a.seed,
            "field_modulus_p": P, "families_jsonl_sha256": sha_file(out / "families.jsonl"),
            "layout_note": "mult.bin entries are (u32 LE row, u32 LE multiplicity); m+p, m+2^32 and r+p do not "
                           "fit in 4 bytes, so mod-p / mod-2^32 aliases of a field are not encodable",
            "by_family": {}}
    fams = collections.defaultdict(list)
    for r in recs:
        fams[r["family"]].append(r)
    for fam, rr in sorted(fams.items()):
        summ["by_family"][fam] = {"calls": len(rr), "verdicts": dict(collections.Counter(r["verdict"] for r in rr)),
                                  "reasons": dict(collections.Counter(r["last"] for r in rr))}
    summ["accepted"] = sorted([{k: v for k, v in r.items() if k not in ("stderr_head",)} for r in recs
                               if r["verdict"] == "accept"], key=lambda r: json.dumps(r, sort_keys=True))
    summ["neither"] = [r for r in recs if r["verdict"] in ("neither", "timeout")]
    (out / "families-summary.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps({k: v["verdicts"] for k, v in summ["by_family"].items()}, indent=1))


# ------------------------------------------------------------------ 1b: statement-side parser probes

def parser(a) -> None:
    eng = Engine(a.exe, Path(a.case), Path(a.out) / "scratch-parser", 1)
    req_s, cl_s = eng.files["request.txt"].decode(), eng.files["claimed.txt"].decode()
    xs, ys = [int(t) for t in req_s.split()], [int(t) for t in cl_s.split()]

    def j(codes, sep=" ", end="\n"):
        return (sep.join(map(str, codes)) + end).encode()

    cases = {
        "honest": {},
        "crlf-one-per-line": {"request.txt": j(xs, "\r\n", "\r\n"), "claimed.txt": j(ys, "\r\n", "\r\n")},
        "cr-only": {"request.txt": j(xs, "\r", "\r"), "claimed.txt": j(ys, "\r", "\r")},
        "tabs": {"request.txt": j(xs, "\t"), "claimed.txt": j(ys, "\t")},
        "blank-lines": {"claimed.txt": ("\n\n" + "\n\n".join(map(str, ys)) + "\n\n\n").encode()},
        "no-final-newline": {"claimed.txt": j(ys, " ", "")},
        "leading-ws": {"claimed.txt": b"   \t\r\n" + j(ys)},
        "bom": {"claimed.txt": "\ufeff".encode() + j(ys)},
        "leading-zero": {"claimed.txt": j(["0" + str(ys[0])] + ys[1:])},
        "plus-sign": {"claimed.txt": j(["+" + str(ys[0])] + ys[1:])},
        "negative": {"claimed.txt": j(["-" + str(ys[0])] + ys[1:])},
        "trailing-junk": {"claimed.txt": j(ys) + b"x"},
        "trailing-nul": {"claimed.txt": j(ys) + b"\0"},
        "vtab-sep": {"claimed.txt": j(ys, "\v")},
        "formfeed-sep": {"claimed.txt": j(ys, "\f")},
        "nbsp-sep": {"claimed.txt": j(ys, "\u00a0")},
        "unicode-digits": {"claimed.txt": j(["".join(chr(0x660 + int(c)) for c in str(ys[0]))] + ys[1:])},
        "fullwidth-digits": {"claimed.txt": j(["".join(chr(0xFF10 + int(c)) for c in str(ys[0]))] + ys[1:])},
        "underscore": {"claimed.txt": j([str(ys[0])[:1] + "_" + str(ys[0])[1:]] + ys[1:])},
        "hex-literal": {"claimed.txt": j([hex(ys[0])] + ys[1:])},
        "float": {"claimed.txt": j([f"{ys[0]}.0"] + ys[1:])},
        "exp": {"claimed.txt": j([f"{ys[0]}e0"] + ys[1:])},
        "value-2^16": {"claimed.txt": j([CODES] + ys[1:])},
        "value-2^16+y": {"claimed.txt": j([CODES + ys[0]] + ys[1:])},
        "value-p+y": {"claimed.txt": j([2**64 - 2**32 + 1 + ys[0]] + ys[1:])},
        "req-2^16+x": {"request.txt": j([CODES + xs[0]] + xs[1:])},
        "req-p+x": {"request.txt": j([2**64 - 2**32 + 1 + xs[0]] + xs[1:])},
        "huge-token-1e3": {"claimed.txt": j(["9" * 1000] + ys[1:])},
        "missing-last": {"claimed.txt": j(ys[:-1])},
        "duplicate-last": {"claimed.txt": j(ys + ys[-1:])},
        "claim-two-tokens-per-line": {"claimed.txt": "\n".join(" ".join(map(str, ys[i:i + 2]))
                                                              for i in range(0, len(ys), 2)).encode() + b"\n"},
        "invalid-utf8": {"claimed.txt": j(ys) + b"\xff"},
        "utf16le": {"claimed.txt": j(ys).decode().encode("utf-16-le")},
        "empty-claim": {"claimed.txt": b""},
    }
    recs = []
    for name, ch in cases.items():
        r = eng.call(ch)
        # what other consumers read: Python int() over split() and over splitlines()
        alt = {}
        for f in ("request.txt", "claimed.txt"):
            raw = ch.get(f, eng.files[f])
            try:
                txt = raw.decode("utf-8")
                try:
                    alt[f + ":split"] = [int(t) for t in txt.split()] == (xs if f == "request.txt" else ys)
                except ValueError:
                    alt[f + ":split"] = "ValueError"
                try:
                    alt[f + ":lines"] = [int(t) for t in txt.splitlines() if t.strip()] == \
                        (xs if f == "request.txt" else ys)
                except ValueError:
                    alt[f + ":lines"] = "ValueError"
            except UnicodeDecodeError:
                alt[f] = "UnicodeDecodeError"
        recs.append({"case": name} | r | {"python_reads_same_as_honest": alt})
    # n = 0: empty request, empty claim, empty proof
    r0 = eng.call({"request.txt": b"", "claimed.txt": b"", "mult.bin": b"",
                   "meta.txt": meta_for(eng.commit, 0, 0)})
    recs.append({"case": "n=0 empty request/claim/proof"} | r0)
    r1 = eng.call({"request.txt": b"\n", "claimed.txt": b" \t\r\n", "mult.bin": b"",
                   "meta.txt": meta_for(eng.commit, 0, 0)})
    recs.append({"case": "n=0 whitespace-only files"} | r1)
    out = Path(a.out)
    (out / "parser.json").write_text(json.dumps(recs, indent=1))
    for r in recs:
        print(f'{r["case"]:32s} {r["verdict"]:8s} {r["last"]}')


# ------------------------------------------------------------------ resource probes (Linux)

def dos(a) -> None:
    eng = Engine(a.exe, Path(a.case), Path(a.out) / "scratch-dos", 1)
    n = len(eng.files["request.txt"].split())
    lim = {"as": a.as_bytes}
    recs = []

    def probe(label: dict, changes: dict, timeout: float) -> None:
        # one child per probe, measured by a fresh python3 (measure_child.py) so ru_maxrss is
        # this child's alone; stdout/stderr are streamed and counted, not held
        d = eng._dir()
        for name, data in eng.files.items():
            path = d / ("proof/" + name if name in ("meta.txt", "mult.bin") else name)
            path.write_bytes(changes.get(name, data))
        p = subprocess.run([sys.executable, str(HERE / "measure_child.py"), str(a.as_bytes), str(timeout),
                            eng.exe, "verify", eng.commit, str(d / "request.txt"), str(d / "claimed.txt"),
                            str(d / "proof")], capture_output=True, timeout=timeout + 60)
        rec = json.loads(p.stdout)
        v, last = classify(rec["exit"], rec["stdout_tail"])
        rec = label | {"verdict": "timeout" if rec["timed_out"] else v, "last": last} | rec
        recs.append(rec)
        print(json.dumps({k: rec[k] for k in ("probe", "param", "verdict", "exit", "wall_s", "maxrss_kib", "last")}),
              flush=True)

    probe({"probe": "honest", "param": n}, {}, a.timeout)
    # meta "entries D": list of D entries is built before the 8*D == |mult.bin| size check
    for D in (10**5, 10**6, 10**7, 3 * 10**7, 10**8, 10**12, 10**18, 10**40):
        probe({"probe": "meta-entries-D", "param": D},
              {"meta.txt": meta_for(eng.commit, n, D)}, a.timeout)
    # meta "n N": compared only, never allocated
    for N in (10**12, 10**4000):
        probe({"probe": "meta-n-N", "param": f"10^{len(str(N)) - 1}"},
              {"meta.txt": meta_for(eng.commit, N, len(eng.files['mult.bin']) // 8)}, a.timeout)
    # one long decimal token in the prover-supplied claimed.txt (parsed before the < 2^16 guard)
    for L in (10**4, 3 * 10**4, 10**5, 3 * 10**5, 10**6, 3 * 10**6):
        probe({"probe": "claim-one-token-digits", "param": L}, {"claimed.txt": b"9" * L + b"\n"}, a.timeout)
    # many small tokens (n far above MAXN = 2^21): parse cost and memory per input byte
    for k in (2**21 + 1, 2**23):
        probe({"probe": "claim-many-tokens", "param": k}, {"claimed.txt": b"0 " * k}, a.timeout)
    out = Path(a.out)
    (out / "dos.json").write_text(json.dumps({"rlimit_as_bytes": a.as_bytes, "timeout_s": a.timeout,
                                              "records": recs}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("case")
    s.add_argument("--exe", required=True)
    s.add_argument("--work", required=True)
    s.add_argument("--n", type=int, default=512)
    s.add_argument("--seed", type=lambda x: int(x, 0), default=0x5EED1A)
    for name in ("flips", "families", "parser", "dos"):
        s = sub.add_parser(name)
        s.add_argument("--exe", required=True)
        s.add_argument("--case", required=True)
        s.add_argument("--out", required=True)
        s.add_argument("--jobs", type=int, default=8)
        s.add_argument("--seed", type=lambda x: int(x, 0), default=0xF1A6)
        s.add_argument("--regions", default="mult.bin,meta.txt,claimed.txt")
        s.add_argument("--as-bytes", type=int, default=3 * 2**30)
        s.add_argument("--timeout", type=float, default=120)
    a = ap.parse_args()
    if a.cmd != "case":
        Path(a.out).mkdir(parents=True, exist_ok=True)
    {"case": make_case, "flips": flips, "families": families, "parser": parser, "dos": dos}[a.cmd](a)


if __name__ == "__main__":
    main()
