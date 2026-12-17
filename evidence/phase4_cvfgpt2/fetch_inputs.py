"""Fetch the inputs of the cvf-gpt2 CPU measurement into data_cache/ (gitignored) and check every digest.

  * openai-community/gpt2 at revision 607a30d783dfa663caf39e06633721c8d4cfcd7e: the seven files and SHA-256 digests of
    the benchmark's workload l1-gpt2-p512-o512 (inference-proofs 25769c4, workloads/l1-gpt2-p512-o512.yaml), and
    its listing digest (RFC-0012 model digest) sha256:703f4985...7264ce over them;
  * gutenberg-1342 (Pride and Prejudice), the first text of the benchmark's prompt corpus
    (workloads/prompts/corpus.yaml), whose digest is the corpus file's.
A file whose digest differs is deleted and the script exits 1. Standard library only.

Usage: python -I fetch_inputs.py DATA_CACHE
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

REV = "607a30d783dfa663caf39e06633721c8d4cfcd7e"
BASE = f"https://huggingface.co/openai-community/gpt2/resolve/{REV}/"
GPT2 = [
    ("config.json", "0daed7749b4f02b8f76240d5444551d7b08712dab4d0adb8239c56ba823bb7b4", 665),
    ("generation_config.json", "ed0b32ac72c0f5f44a719abb2d7786ea5146c871f83717b7f2018065954de02b", 124),
    ("merges.txt", "1ce1664773c50f3e0cc8842619a93edc4624525b728b188a9e0be33b7726adc5", 456318),
    ("model.safetensors", "248dfc3911869ec493c76e65bf2fcf7f615828b0254c12b473182f0f81d3a707", 548105171),
    ("tokenizer.json", "8414cab924d8b9b33013f0d221c5862f365ee9be39c5c2bfae8a5a9e970478a6", 1355256),
    ("tokenizer_config.json", "5e04eb606e3a1583530a42e36c2a6b6615c86f34fe77e44d9ddeb43ff940931f", 26),
    ("vocab.json", "196139668be63f3b5d6574427317ae82f612a97c5d1cdaf36ed2256dbf636783", 1042301),
]
MODEL_DIGEST = "sha256:703f4985110b821e5511ec79888fc1de225d9a3ecc4315b7d4e7fb80ae7264ce"
CORPUS = [("gutenberg-1342.txt", "https://www.gutenberg.org/cache/epub/1342/pg1342.txt",
           "3f6bb9d6f78e0293b56acd4714dd68cb7d6d1d293402031ce9d5a216bcaf9d75", 772386)]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def fetch(url: str, dst: Path, digest: str, size: int) -> bool:
    if dst.is_file() and dst.stat().st_size == size and sha256(dst) == digest:
        print(f"ok (cached)  {dst.name}")
        return True
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "cvf-fetch/1"})
    with urllib.request.urlopen(req, timeout=120) as r, tmp.open("wb") as f:
        while block := r.read(1 << 20):
            f.write(block)
    got = sha256(tmp)
    if got != digest or tmp.stat().st_size != size:
        tmp.unlink()
        print(f"MISMATCH     {dst.name}: sha256 {got}, {size} bytes expected {digest}")
        return False
    tmp.replace(dst)
    print(f"ok           {dst.name}")
    return True


def main(cache: Path) -> int:
    model = cache / "models" / f"gpt2-{REV[:7]}"
    ok = all([fetch(BASE + name, model / name, d, n) for name, d, n in GPT2])
    if ok:
        text = "".join(f"{name}\t{sha256(model / name)}\n" for name, _, _ in sorted(GPT2, key=lambda x: x[0].encode()))
        listing = "sha256:" + hashlib.sha256(text.encode()).hexdigest()
        print(f"model digest {listing} ({'matches' if listing == MODEL_DIGEST else 'DIFFERS from'} the workload's)")
        ok = listing == MODEL_DIGEST
    for name, url, d, n in CORPUS:
        ok = fetch(url, cache / "corpus" / name, d, n) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
