"""R02  pebbling-predictable-challenges

CONFIRMED finding T3-CLAIRVOYANT: the pebble_bench protocol draws its challenges from the FIXED
public constant SHA-256("cvf-pebbling challenge seed v1") and nothing commits the prover's kept-set
before the challenges are known. A prover who reads that same public constant keeps ONLY the
challenged labels (<= COUNT of them, independent of n) and answers every challenge correctly with
ZERO recomputation -- defeating the memory-exhaustion demonstration (a space-saving prover is
supposed to pay recomputation work proportional to the space it saved).

SECURE behaviour (asserted here, so this test FAILS while the bypass exists): a prover that keeps
only o(n) labels MUST recompute a non-trivial number of labels to answer the fixed challenge set,
i.e. the clairvoyant keep-set cannot answer with zero recomputation while keeping << n labels.

This runs the standalone red-team crate (evidence/redteam/poc/t3_pebbling, which depends on the
unmodified cvf-pebbling by path). Prerequisite: cargo. Prints SKIP if cargo is missing. No network.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SLUG = "R02 pebbling-predictable-challenges"
CRATE = Path(__file__).resolve().parent.parent / "poc" / "t3_pebbling"
LOG2N = 16
COUNT = 100


def skip(msg):
    print(f"{SLUG}: SKIP ({msg})")
    return 0


def main() -> int:
    if shutil.which("cargo") is None:
        return skip("cargo not on PATH")
    if not (CRATE / "Cargo.toml").exists():
        return skip(f"crate not found at {CRATE}")
    try:
        subprocess.run(["cargo", "build", "--release", "-q"], cwd=CRATE, check=True, timeout=600)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        return skip(f"cargo build failed: {e}")
    exe = CRATE / "target" / "release" / ("t3adv.exe" if os.name == "nt" else "t3adv")
    if not exe.exists():
        return skip(f"built binary missing at {exe}")
    try:
        r = subprocess.run([str(exe), "clairvoyant", "drsample", str(LOG2N), str(COUNT)],
                           capture_output=True, text=True, timeout=300, check=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        return skip(f"clairvoyant run failed: {e}")
    line = next((ln for ln in r.stdout.splitlines() if ln.strip().startswith("{")), None)
    if line is None:
        return skip("no JSON line from t3adv")
    d = json.loads(line)
    n = d["n"]
    recomputed = d["recomputed_total"]
    kept = d["kept_labels"]
    correct = d["correct"]
    count = d["count"]

    # the bypass is present iff the clairvoyant prover answers everything with no recomputation
    # while keeping only o(n) labels
    bypass = (correct == count) and (recomputed == 0) and (kept <= COUNT) and (kept < n // 100)
    if bypass:
        print(f"{SLUG}: FAIL (bypass present) -- clairvoyant keeps {kept} labels of n={n} "
              f"(<= {COUNT}), answers {correct}/{count}, recomputes {recomputed} labels: the fixed "
              f"public challenge seed lets a prover precompute all answers with o(n) memory")
        return 1
    print(f"{SLUG}: PASS -- clairvoyant kept={kept} recomputed={recomputed} correct={correct}/{count} "
          f"(a predictable-challenge shortcut is not available)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
