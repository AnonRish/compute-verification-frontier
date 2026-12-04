"""Target 1c: bit-flip and non-canonical-field campaign against FlashProve's cp_verify (unmodified).

Stdlib only (WSL python3). Scoring (README 4.2/4.3, verifier/docs/output.md): accept = exit 0 and
last line 'YES'; reject = exit 1 and a last line starting 'NO: '; anything else is 'neither' (a
finding in itself). Each worker keeps ONE on-disk copy of the honest proof and mutates it in place
(seek+write the changed bytes, run, then restore), so IO per call is a few bytes, not 4.14 MB.

Regions from `cp_verify -plan request .. -fields` (field: proof at OFF LEN CLASS: DESC), plus a
stratified whole-file sample. The README (4.4) flags that cp_verify's Ex assumes components < p and
that no input >= p was ever compared: the element-noncanonical family tests x -> x+p (when
x+p < 2^64), (x+1) mod p, and 0xff*8 on field-element coordinates.

  python3 t1c_cpverify.py run --bridge /var/tmp/cvf-bridge --exe <cp_verify> --plan plan.txt
      --out OUTDIR [--jobs 8] [--lead 512] [--strata 64] [--per-stratum 24] [--seed 0x...]
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

P = 2**64 - 2**32 + 1  # Goldilocks prime (BLK_FIELD=2)


def classify(code, out: str):
    lines = [ln for ln in out.splitlines() if ln.strip()]
    last = lines[-1] if lines else ""
    if code == 0 and last == "YES":
        return "accept", last
    if code == 1 and last.startswith("NO: "):
        return "reject", last
    if code is None:
        return "timeout", last
    return "neither", last


FIELD_RE = re.compile(r"^field: proof at (\d+) (\d+) ([a-z]+): (.*)$")


def parse_fields(plan_path: Path):
    fields = []
    for line in plan_path.read_text(errors="replace").splitlines():
        m = FIELD_RE.match(line)
        if m:
            fields.append((int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)))
    return fields


class Worker:
    _local = threading.local()

    def __init__(self, base: Path, honest: bytes, config, ivk, req, y, idhex, exe, scratch: Path):
        self.honest = honest
        self.args_tail = ["-id", idhex, "-q"]
        self.config, self.ivk, self.req, self.y, self.exe = config, ivk, req, y, exe
        self.scratch = scratch
        self.counter = 0
        self.lock = threading.Lock()

    def _proof_path(self) -> Path:
        p = getattr(self._local, "p", None)
        if p is None:
            with self.lock:
                self.counter += 1
                i = self.counter
            p = self.scratch / f"w{i}.proof"
            p.write_bytes(self.honest)
            self._local.p = p
            self._local.len = len(self.honest)
        return p

    def _run(self, proof: Path, timeout=60):
        t0 = time.perf_counter()
        try:
            r = subprocess.run([self.exe, self.config, self.ivk, self.req, self.y, str(proof)] + self.args_tail,
                               capture_output=True, timeout=timeout)
            code, out = r.returncode, r.stdout.decode("utf-8", "replace")
        except subprocess.TimeoutExpired as e:
            code, out = None, (e.stdout or b"").decode("utf-8", "replace")
        v, last = classify(code, out)
        return {"exit": code, "verdict": v, "last": last[:160], "wall_s": round(time.perf_counter() - t0, 3)}

    def splice(self, label: dict, where: int, new: bytes, timeout=60):
        """Overwrite bytes at `where` with `new` (same length), run, restore."""
        p = self._proof_path()
        old = self.honest[where:where + len(new)]
        with open(p, "r+b") as fh:
            fh.seek(where)
            fh.write(new)
        rec = label | self._run(p, timeout)
        with open(p, "r+b") as fh:
            fh.seek(where)
            fh.write(old)
        return rec

    def resize(self, label: dict, data: bytes, timeout=60):
        """Run on a proof of a different length, then restore the honest length/content."""
        p = self.scratch / f"len-{label.get('n', 0)}-{threading.get_ident()}.proof"
        p.write_bytes(data)
        rec = label | self._run(p, timeout)
        p.unlink(missing_ok=True)
        # the worker's main proof is untouched
        return rec


def build_items(fields, honest: bytes, lead: int, strata: int, per_stratum: int, seed: int):
    n = len(honest)
    items = []  # (label, kind, payload)
    # A) leading-exhaustive: every bit of proof[0:lead]
    for off in range(min(lead, n)):
        for bit in range(8):
            items.append(({"region": "leading", "byte": off, "bit": bit},
                          "splice", (off, bytes([honest[off] ^ (1 << bit)]))))
    # B) element-noncanonical: first & last field of each collapsed group, on element fields
    groups = collections.OrderedDict()
    for f in fields:
        key = (f[2], re.sub(r"\d+", "#", f[3]))
        groups.setdefault(key, []).append(f)
    el_fields = []
    for key, fs in groups.items():
        if key[0] == "elements":
            el_fields += [fs[0], fs[-1]]
    el_fields = sorted(set(el_fields))
    for (at, size, cls, desc) in el_fields:
        ncoord = size // 8
        for k in sorted({0, ncoord - 1}):
            o = at + 8 * k
            if o + 8 > n:
                continue
            v = int.from_bytes(honest[o:o + 8], "little")
            if v + P < 2**64:
                items.append(({"region": "element", "at": at, "coord": k, "kind": "x+p", "desc": desc},
                              "splice", (o, (v + P).to_bytes(8, "little"))))
            items.append(({"region": "element", "at": at, "coord": k, "kind": "(x+1)%p", "desc": desc},
                          "splice", (o, ((v + 1) % P).to_bytes(8, "little"))))
            items.append(({"region": "element", "at": at, "coord": k, "kind": "ff8", "desc": desc},
                          "splice", (o, b"\xff" * 8)))
    # C) tail: flip every bit of the last 64 bytes, and truncations / extensions
    for off in range(max(0, n - 64), n):
        for bit in range(8):
            items.append(({"region": "tail-flip", "byte": off, "bit": bit, "from_end": n - off},
                          "splice", (off, bytes([honest[off] ^ (1 << bit)]))))
    for cut in (1, 8, 64, 512):
        items.append(({"region": "truncate", "n": n - cut}, "resize", honest[:n - cut]))
    for ext, fill in ((1, b"\x00"), (8, b"\x00" * 8), (64, b"\x00" * 64), (8, b"\xff" * 8)):
        items.append(({"region": "extend", "n": n + ext, "fill": fill[:1].hex()}, "resize", honest + fill))
    # D) stratified whole-file single-bit flips (seeded)
    rng = random.Random(seed)
    width = n / strata
    for s in range(strata):
        lo, hi = int(s * width), int((s + 1) * width)
        for _ in range(per_stratum):
            off = rng.randrange(lo, hi)
            bit = rng.randrange(8)
            items.append(({"region": "stratified", "stratum": s, "byte": off, "bit": bit},
                          "splice", (off, bytes([honest[off] ^ (1 << bit)]))))
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--bridge", required=True)
    ap.add_argument("--exe", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--lead", type=int, default=512)
    ap.add_argument("--strata", type=int, default=64)
    ap.add_argument("--per-stratum", type=int, default=24)
    ap.add_argument("--seed", type=lambda x: int(x, 0), default=0x5EEDC0DE)
    ap.add_argument("--only", default="", help="comma list of regions to keep (leading,element,tail-flip,truncate,extend,stratified); empty = all")
    a = ap.parse_args()
    ex = Path(a.bridge) / "FlashProve" / "examples" / "accepted-proof"
    config, ivk = str(ex / "config"), str(ex / "ivk")
    req, y = str(ex / "example.req"), str(ex / "example.y")
    idhex = (ex / "ID.txt").read_text().strip()
    honest = (ex / "example.proof").read_bytes()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    scratch = out / "scratch"
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir()
    exe_sha = hashlib.sha256(Path(a.exe).read_bytes()).hexdigest()

    fields = parse_fields(Path(a.plan))
    w = Worker(ex, honest, config, ivk, req, y, idhex, a.exe, scratch)

    # sanity: the honest proof must accept, and one obvious mutation must reject
    base = w._run(w._proof_path())
    assert base["verdict"] == "accept", base
    items = build_items(fields, honest, a.lead, a.strata, a.per_stratum, a.seed)
    if a.only:
        keep = set(a.only.split(","))
        items = [it for it in items if it[0].get("region") in keep]

    def do(it):
        label, kind, payload = it
        if kind == "splice":
            where, new = payload
            return w.splice(label, where, new)
        return w.resize(label, payload)

    t0 = time.perf_counter()
    recs = []
    # as_completed + flush: cp.jsonl is live, and if the wrapper kills us (timeout) every completed
    # record is already on disk (a slow item cannot stall the writer, unlike pool.map's in-order yield).
    with open(out / "cp.jsonl", "w", encoding="utf-8") as fh, cf.ThreadPoolExecutor(a.jobs) as pool:
        fh.write(json.dumps({"honest": base, "exe_sha256": exe_sha, "proof_bytes": len(honest),
                             "field_count": len(fields)}) + "\n")
        fh.flush()
        futures = [pool.submit(do, it) for it in items]
        for fut in cf.as_completed(futures):
            rec = fut.result()
            recs.append(rec)
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
    wall = time.perf_counter() - t0
    shutil.rmtree(scratch, ignore_errors=True)

    by_region = collections.defaultdict(lambda: collections.Counter())
    reasons = collections.defaultdict(lambda: collections.Counter())
    for r in recs:
        by_region[r["region"]][r["verdict"]] += 1
        reasons[r["region"]][r["last"]] += 1
    summ = {
        "exe_sha256": exe_sha, "honest_verdict": base["verdict"], "honest_last": base["last"],
        "proof_bytes": len(honest), "field_count": len(fields), "calls": len(recs),
        "wall_s": round(wall, 1), "jobs": a.jobs, "seed": a.seed, "p": P,
        "cp_jsonl_sha256": hashlib.sha256((out / "cp.jsonl").read_bytes()).hexdigest(),
        "by_region": {k: dict(v) for k, v in by_region.items()},
        "reasons_by_region": {k: dict(v) for k, v in reasons.items()},
        "accepts": [r for r in recs if r["verdict"] == "accept"],
        "neither": [r for r in recs if r["verdict"] in ("neither", "timeout")],
    }
    (out / "cp-summary.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps({"calls": len(recs), "wall_s": summ["wall_s"],
                      "by_region": summ["by_region"],
                      "accepts": len(summ["accepts"]), "neither": len(summ["neither"])}, indent=1))


if __name__ == "__main__":
    main()
