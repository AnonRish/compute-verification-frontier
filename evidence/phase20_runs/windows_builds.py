"""Gap A3 of evidence/AUDIT_REPORT.md: do two Windows builds of the same source give the same files?

    python evidence/phase20_runs/windows_builds.py        # Windows, with the Lean and Rust toolchains that packages/zk-research names; nothing is downloaded

It unpacks `git archive HEAD packages/zk-research` into two folders with different names and builds `cvf-lookup.exe`, `cvf-bf16.exe` and
`pebble_bench.exe` in each, with the settings below. Then it links the first folder's programs twice more without the settings: those have to
differ, or the comparison shows nothing. Exit 0 if every pair is equal and every control differs.
"""
import hashlib
import io
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEAN, RUST = ("cvf-lookup.exe", "cvf-bf16.exe"), "pebble_bench.exe"


def out(*cmd, cwd=ROOT, env=None) -> str:
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        sys.exit(f"{' '.join(cmd)}: exit {p.returncode}\n{(p.stdout + p.stderr)[-3000:]}")
    return p.stdout.strip()


def build(pkg: Path, settled: bool) -> dict:
    """Link the three programs again and hash them. settled: with the two settings that keep the link time out of the files."""
    env = {k: v for k, v in os.environ.items() if k not in ("SOURCE_DATE_EPOCH", "RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS", "CARGO_TARGET_DIR")}
    if settled:
        env.update(SOURCE_DATE_EPOCH="0", CARGO_ENCODED_RUSTFLAGS=f"-Clink-arg=/Brepro\x1f--remap-path-prefix={pkg}=.")   # RUSTFLAGS splits at spaces
    files = {n: pkg / ".lake/build/bin" / n for n in LEAN} | {RUST: pkg / "target/release" / RUST}
    for n in LEAN:
        files[n].unlink(missing_ok=True)
    shutil.rmtree(pkg / "target", ignore_errors=True)            # without the program alone cargo takes back its own copy and links nothing
    out("lake", "build", *(n[:-4] for n in LEAN), cwd=pkg, env=env)
    out("cargo", "build", "--release", "--offline", "--bin", RUST[:-4], cwd=pkg, env=env)
    return {n: hashlib.sha256(f.read_bytes()).hexdigest() for n, f in files.items()}


def main() -> int:
    if os.name != "nt":
        sys.exit("Windows only: the Linux builds reproduce already (AUDIT_REPORT F51)")
    pkg, bad = "packages/zk-research", 0
    print(f"# commit {out('git', 'rev-parse', 'HEAD')}, from git archive; {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}; {platform.platform()}")
    print(f"# this script: SHA-256 {hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest()}")
    print(f"# {out('rustc', '--version')}; lean-toolchain {(ROOT / pkg / 'lean-toolchain').read_text().strip()}")
    tar = subprocess.run(["git", "-c", "core.autocrlf=false", "archive", "HEAD", pkg], cwd=ROOT, capture_output=True, check=True).stdout
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        trees = [Path(d, n) for n in ("one", "a much longer name")]
        for t in trees:
            tarfile.open(fileobj=io.BytesIO(tar)).extractall(t, filter="data")
        a, b = (build(t / pkg, True) for t in trees)
        first = build(trees[0] / pkg, False)
        time.sleep(2)
        second = build(trees[0] / pkg, False)
    for n in a:
        same, control = a[n] == b[n], first[n] != second[n]
        bad += not same
        bad += not control
        print(f"{'ok  ' if same else 'FAIL'} {n}: two folders, with the settings: {a[n]} {b[n]}")
        print(f"{'ok  ' if control else 'FAIL'} {n}: one folder, without them:     {first[n]} {second[n]}")
    print(f"{bad} not as expected")
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
