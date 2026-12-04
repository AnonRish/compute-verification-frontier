"""R02  pebbling-predictable-challenges

CONFIRMED finding T3-CLAIRVOYANT: `pebble_bench` draws its challenges from the FIXED public constant
SHA-256("cvf-pebbling challenge seed v1") with nothing binding them to the prover's state, so the
exact challenge set is knowable before any prover state exists.

This exercises the SYSTEM UNDER TEST: it builds `pebble_bench` from the current checkout (an isolated
copy, so packages/ is never written) and drives it only through its CLI. It computes the two public
seed strings that appear in pebble_bench.rs (`cvf-pebbling graph seed v1`, `cvf-pebbling challenge
seed v1`), feeds the challenge seed to `answer`, and shows the per-challenge result (hashes.total)
reproduces, byte for byte, what the bench's own `sweep` produced -- i.e. the challenges are a pure
function of a public constant, available before setup.

SECURE behaviour (asserted here, so this test FAILS now): the per-challenge results of a run must NOT
be reproducible from a public constant computed with no prover state. It turns PASS once the bench
draws challenges unpredictably (fresh randomness, or a seed bound to a commitment made after setup).

Prerequisite: cargo + a network-free build of the pebbling crate. SKIP (never PASS) if cargo is
missing, the build fails, or the metric is not challenge-sensitive. No network beyond what cargo
needs for already-vendored deps; writes only to a temp dir.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SLUG = "R02 pebbling-predictable-challenges"
REPO = Path(__file__).resolve().parents[3]
CRATE = REPO / "packages" / "zk-research" / "crates" / "pebbling"
# A space-saving config that the bench's own sweep also runs (spaced, param 8): `hashes` in the answer
# JSON counts labels RECOMPUTED per challenge, so it depends on which nodes are challenged. (With
# `honest` every label is kept, the count is 0 for any challenge set, and nothing can be distinguished;
# the first version of this test used `honest` and correctly SKIPped.)
LOG2N, COUNT, GRAPH, STRATEGY, PARAM = 10, 32, "drsample", "spaced", 8
GRAPH_SEED = hashlib.sha256(b"cvf-pebbling graph seed v1").hexdigest()
CH_SEED = hashlib.sha256(b"cvf-pebbling challenge seed v1").hexdigest()
WRONG_SEED = hashlib.sha256(b"R02 not the challenge seed").hexdigest()


def skip(msg):
    print(f"{SLUG}: SKIP ({msg})")
    return 0


def fingerprint(d: dict):
    """Deterministic, challenge-set-dependent part of one pebble_bench 'answer' line (latencies excluded)."""
    h = d.get("hashes", {})
    return (h.get("total"), h.get("median"), h.get("p90"), h.get("max"))


def answer_fp(out: str):
    """(fingerprint, correct) from the pebble_bench 'answer' JSON line in `out`, or (None, None)."""
    for ln in out.splitlines():
        ln = ln.strip()
        if not ln.startswith("{"):
            continue
        try:
            d = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if d.get("phase") == "answer":
            return fingerprint(d), d.get("correct")
    return None, None


def main() -> int:
    if shutil.which("cargo") is None:
        return skip("cargo not on PATH")
    if not (CRATE / "Cargo.toml").exists():
        return skip(f"pebbling crate not found at {CRATE}")

    tmp = Path(tempfile.mkdtemp(prefix="r02_"))
    try:
        # isolated copy of the crate so the build never writes under packages/
        src = tmp / "pebbling"
        shutil.copytree(CRATE, src, ignore=shutil.ignore_patterns("target", ".git"))
        try:
            subprocess.run(["cargo", "build", "--release", "--bin", "pebble_bench"],
                           cwd=src, check=True, capture_output=True, text=True, timeout=600)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            tail = getattr(e, "stderr", "") or str(e)
            return skip(f"cargo build failed: {tail[-300:]}")
        exe = src / "target" / "release" / ("pebble_bench.exe" if os.name == "nt" else "pebble_bench")
        if not exe.exists():
            return skip(f"built binary missing at {exe}")

        def pb(*args, timeout=300):
            return subprocess.run([str(exe), *map(str, args)], cwd=tmp, capture_output=True, text=True, timeout=timeout)

        # 1) a direct run using the PUBLIC challenge-seed string (computed here, no prover state)
        state = tmp / "state"
        pb("setup", GRAPH, LOG2N, GRAPH_SEED, state)
        r_pub = pb("answer", GRAPH, LOG2N, GRAPH_SEED, state, STRATEGY, PARAM, COUNT, CH_SEED)
        f_pub, correct = answer_fp(r_pub.stdout)
        # 2) same, but a WRONG seed -> sanity that the fingerprint depends on the challenge set
        r_wrong = pb("answer", GRAPH, LOG2N, GRAPH_SEED, state, STRATEGY, PARAM, COUNT, WRONG_SEED)
        f_wrong, _ = answer_fp(r_wrong.stdout)
        if f_pub is None or f_wrong is None:
            return skip(f"could not parse pebble_bench answer output (exit {r_pub.returncode})")
        if f_pub == f_wrong:
            return skip("the recompute fingerprint is not challenge-sensitive at this size; cannot discriminate")

        # 3) the bench's OWN sweep (it hardcodes the public constants) -> its matching config line
        swout = tmp / "sweep"
        pb("sweep", swout, LOG2N, COUNT)
        f_sweep = None
        pj = swout / "pebbling.jsonl"
        if pj.exists():
            for ln in pj.read_text().splitlines():
                ln = ln.strip()
                if not ln.startswith("{"):
                    continue
                try:
                    d = json.loads(ln)
                except json.JSONDecodeError:
                    continue
                if (d.get("phase") == "answer" and d.get("graph") == GRAPH
                        and d.get("strategy") == STRATEGY and d.get("param") == PARAM):
                    f_sweep = fingerprint(d)
                    break
        if f_sweep is None:
            return skip(f"could not find the {GRAPH} {STRATEGY} {PARAM} line in the bench's sweep output")

        bypass = (correct == COUNT) and (f_pub == f_sweep)
        print(f"# built pebble_bench from {CRATE}; CH_SEED=sha256('cvf-pebbling challenge seed v1')={CH_SEED[:16]}..")
        print(f"# {GRAPH} n=2^{LOG2N} {STRATEGY} {PARAM}, {COUNT} challenges; recompute fingerprint "
              f"(total, median, p90, max): public seed {f_pub} correct={correct}/{COUNT}; wrong seed "
              f"{f_wrong}; bench sweep {f_sweep}")
        if bypass:
            print(f"{SLUG}: FAIL (bypass present) -- the bench's own sweep result {f_sweep} is reproduced "
                  f"exactly from a public constant computed with no prover state (a different seed gives "
                  f"{f_wrong}): the challenges are predictable before setup")
            return 1
        print(f"{SLUG}: PASS -- the sweep result {f_sweep} is not reproducible from the public constant "
              f"({f_pub}): challenges are unpredictable")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
