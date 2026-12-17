"""Download the published H200 corpora this benchmark reads, into data_cache/ (git-ignored), checking every byte.

    python fetch.py simgar   [--dest data_cache/simgar_h200]        # 2 feature tables, 3.2 MB
    python fetch.py kimpson  [--dest data_cache/kimpson_h200] [--parts index|replication|negative|panel|all]
    python fetch.py kimpson  --select results-panel.tar:RUN,RUN,...    # only those runs' raw samples, by range

Nothing downloaded is ever committed. What is committed is this script, the pinned identifiers below and the
compact results in evidence/benchmarks/public_h200/.

* simgar: Gargiulo and Kulp, hf:simgar/h200-power-workload-traces-10MHz_5s, pinned to one revision. Each file is
  checked against the SHA-256 that the repository's Git LFS pointer records, which fetch.py reads from the Hub API
  for that revision. The 157 GB of raw traces are not fetched.
* kimpson: Tom Kimpson, Zenodo record 23521636 (DOI 10.5281/zenodo.23521636), version 1.0.0. Each tar (or tar part)
  is checked against the MD5 the Zenodo API lists; split tars are joined; every tar is unpacked with tarfile's
  'data' filter into <dest>/x/, and every unpacked file is checked against the archive's own dataset/SHA256SUMS
  (sha256sum -c format). Any mismatch stops with exit 1.

Downloads are sequential, resume a partial file, and send a generic user agent.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

UA = {"User-Agent": "cvf-dataset-fetch/1.0"}
HF_REPO = "simgar/h200-power-workload-traces-10MHz_5s"
HF_REV = "bcd3f8dd7873e481d0467cccfb09fb8e6ce89568"
HF_FILES = ("features_930.parquet", "features_adv_680.parquet", "README.md")
ZENODO = "23521636"
PARTS = {"index": ("dataset.tar", "results-root.tar"), "replication": ("results-replication.tar",),
         "negative": ("results-negative.tar",), "panel": ("results-panel.tar",)}


def _get(url: str, dest: Path) -> None:
    have = dest.stat().st_size if dest.exists() else 0
    req = urllib.request.Request(url, headers={**UA, **({"Range": f"bytes={have}-"} if have else {})})
    try:
        r = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as e:
        if e.code == 416:          # already complete
            return
        raise
    mode = "ab" if have and r.status == 206 else "wb"
    with r, open(dest, mode) as f:
        shutil.copyfileobj(r, f, 1 << 22)


def _digest(p: Path, algo: str) -> str:
    h = hashlib.new(algo)
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def _json(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return json.load(r)


def simgar(dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    meta = _json(f"https://huggingface.co/api/datasets/{HF_REPO}/revision/{HF_REV}?blobs=true")
    sib = {s["rfilename"]: s for s in meta["siblings"]}
    bad = 0
    for name in HF_FILES:
        p = dest / name
        _get(f"https://huggingface.co/datasets/{HF_REPO}/resolve/{HF_REV}/{name}", p)
        lfs = (sib[name].get("lfs") or {}).get("sha256")
        if lfs:
            ok = _digest(p, "sha256") == lfs
        else:                       # a plain git blob: the blob id is the git SHA-1 of "blob <n>\0" + bytes
            b = p.read_bytes(); ok = hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest() == sib[name]["blobId"]
        print(f"{name}: {'ok' if ok else 'MISMATCH'}"); bad += not ok
    return 1 if bad else 0


def kimpson(dest: Path, parts: list[str]) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    rec = _json(f"https://zenodo.org/api/records/{ZENODO}")
    md5 = {f["key"]: f["checksum"].split(":", 1)[1] for f in rec["files"]}
    want = [t for p in parts for t in PARTS[p]]
    tars = []
    for t in want:
        pieces = sorted(k for k in md5 if k.startswith(t + ".part")) or [t]
        for k in pieces:
            p = dest / k
            if not (p.exists() and _digest(p, "md5") == md5[k]):
                _get(f"https://zenodo.org/records/{ZENODO}/files/{k}?download=1", p)
            if _digest(p, "md5") != md5[k]:
                print(f"{k}: MD5 MISMATCH"); return 1
            print(f"{k}: md5 ok")
        if pieces != [t]:
            with open(dest / t, "wb") as out:
                for k in pieces:
                    with open(dest / k, "rb") as f:
                        shutil.copyfileobj(f, out, 1 << 22)
        tars.append(dest / t)
    x = dest / "x"
    for t in tars:
        with tarfile.open(t) as tf:
            tf.extractall(x, filter="data")
    sums = {}
    for line in (x / "dataset" / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        h, _, name = line.partition("  ")
        sums[name.strip()] = h
    ok = bad = 0
    for p in sorted(q for q in x.rglob("*") if q.is_file()):
        rel = p.relative_to(x).as_posix()
        if rel == "dataset/SHA256SUMS":
            continue
        if rel not in sums:
            print(f"{rel}: NOT IN SHA256SUMS"); bad += 1; continue
        if _digest(p, "sha256") == sums[rel]:
            ok += 1
        else:
            print(f"{rel}: SHA256 MISMATCH"); bad += 1
    print(f"unpacked files: {ok} ok, {bad} bad")
    return 1 if bad else 0


class _Remote:
    """The bytes of one tar split into Zenodo parts, read by HTTP range requests (Zenodo answers 206)."""

    def __init__(self, rec: dict, tar: str):
        files = {f["key"]: f["size"] for f in rec["files"]}
        self.keys = sorted(k for k in files if k.startswith(tar + ".part")) or [tar]
        self.starts, s = [], 0
        for k in self.keys:
            self.starts.append(s); s += files[k]
        self.sizes, self.total = [files[k] for k in self.keys], s

    def read(self, off: int, n: int) -> bytes:
        out = bytearray()
        while n > 0:
            i = max(j for j, s0 in enumerate(self.starts) if s0 <= off)
            lo = off - self.starts[i]; m = min(n, self.sizes[i] - lo)
            for attempt in range(6):
                try:
                    req = urllib.request.Request(f"https://zenodo.org/records/{ZENODO}/files/{self.keys[i]}?download=1",
                                                 headers={**UA, "Range": f"bytes={lo}-{lo + m - 1}"})
                    with urllib.request.urlopen(req, timeout=300) as r:
                        if r.status != 206:
                            raise OSError(f"range request answered {r.status}")
                        b = r.read()
                    if len(b) != m:
                        raise OSError(f"short read {len(b)} of {m}")
                    break
                except OSError:
                    if attempt == 5:
                        raise
            out += b; off += m; n -= m
        return bytes(out)


def _octal(field: bytes) -> int:
    if field[0] & 0x80:                       # base-256 (GNU) for sizes over 8 GiB
        return int.from_bytes(field[1:], "big")
    return int(field.strip(b"\0 ") or b"0", 8)


def kimpson_select(dest: Path, tar: str, runs: set) -> int:
    """Fetch only the members of `tar` under results/<tree>/<run>/ for the given run ids, plus every member that is
    not a raw sample file, walking the tar headers remotely. Each file is checked against dataset/SHA256SUMS."""
    x = dest / "x"
    sums = {}
    for line in (x / "dataset" / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        h, _, name = line.partition("  ")
        sums[name.strip()] = h
    R = _Remote(_json(f"https://zenodo.org/api/records/{ZENODO}"), tar)
    off, pax, longname, ok, bad, skipped = 0, {}, None, 0, 0, 0
    while off + 512 <= R.total:
        h = R.read(off, 512)
        if h == bytes(512):
            break
        if sum(h[:148]) + 256 + sum(h[156:]) != _octal(h[148:156]):
            print(f"tar header checksum fails at offset {off}"); return 1
        name = h[:100].split(b"\0")[0].decode()
        prefix = h[345:500].split(b"\0")[0].decode() if h[257:262] == b"ustar" else ""
        name = f"{prefix}/{name}" if prefix else name
        size, typ, data = _octal(h[124:136]), h[156:157], off + 512
        nxt = data + (size + 511) // 512 * 512
        if typ == b"x":                        # pax header: "<len> key=value\n" records for the next member
            for rec in R.read(data, size).decode().splitlines():
                k, _, v = rec.partition(" ")[2].partition("=")
                pax[k] = v
            off = nxt; continue
        if typ == b"L":                        # GNU long name for the next member
            longname = R.read(data, size).rstrip(b"\0").decode(); off = nxt; continue
        name = longname or pax.get("path", name)
        size = int(pax.get("size", size)); nxt = data + (size + 511) // 512 * 512
        pax, longname = {}, None
        if typ in (b"0", b"\0"):
            parts = name.split("/")
            if name.startswith("/") or ".." in parts or "\\" in name or parts[0] != "results":
                print(f"refusing member path {name!r}"); return 1
            is_raw = len(parts) >= 4 and parts[3] == "raw"
            if not is_raw or (len(parts) > 2 and parts[2] in runs):
                p = x / name
                p.parent.mkdir(parents=True, exist_ok=True)
                hsh, pos = hashlib.sha256(), 0
                if not (p.exists() and p.stat().st_size == size and _digest(p, "sha256") == sums.get(name)):
                    with open(p, "wb") as f:
                        while pos < size:
                            b = R.read(data + pos, min(1 << 24, size - pos)); f.write(b); pos += len(b)
                if _digest(p, "sha256") == sums.get(name):
                    ok += 1
                else:
                    print(f"{name}: SHA256 MISMATCH or not in SHA256SUMS"); bad += 1
            else:
                skipped += 1
        off = nxt
    print(f"{tar}: {ok} files fetched and verified, {bad} bad, {skipped} raw files of other runs skipped")
    return 1 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("corpus", choices=("simgar", "kimpson"))
    ap.add_argument("--dest", default=None)
    ap.add_argument("--parts", default="index,replication", help="kimpson only: comma list of " + ",".join(PARTS) + " or all")
    ap.add_argument("--select", default=None, help="kimpson only: TAR:RUN,RUN,... fetch just these runs' raw files "
                    "(and every non-raw file) from TAR by range requests; needs the index part first")
    a = ap.parse_args(argv)
    root = Path(__file__).resolve().parents[2] / "data_cache"
    if a.select:
        tar, _, runs = a.select.partition(":")
        return kimpson_select(Path(a.dest) if a.dest else root / "kimpson_h200", tar, {r for r in runs.split(",") if r})
    if a.corpus == "simgar":
        return simgar(Path(a.dest) if a.dest else root / "simgar_h200")
    parts = list(PARTS) if a.parts == "all" else [p for p in a.parts.split(",") if p]
    unknown = [p for p in parts if p not in PARTS]
    if unknown:
        ap.error(f"unknown parts {unknown}")
    if "index" not in parts:
        parts.insert(0, "index")    # SHA256SUMS lives in dataset.tar
    return kimpson(Path(a.dest) if a.dest else root / "kimpson_h200", parts)


if __name__ == "__main__":
    sys.exit(main())
