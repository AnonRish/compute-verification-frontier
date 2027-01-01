"""RB08 (target 4, white-box: Compose.lean was read, as the target is its text): two plain sentences are false.

The theorems compile and are not attacked. RB08_worth_one.lean gives, with the file's own definitions:
  (1) "Ten checks that share one assumption are worth one check" (header of Compose.lean; README of zk-research: "ten checks
      with one shared root are worth one"). Ten checks share assumption 0 and each also rests on one of its own. Breaking
      check 1's own assumption hides the violation from check 1 and never from the ten. For three spot checks with a shared
      root and fair draws, one check misses in 4 of 8 cases and the three together in 1 of 8.
  (2) "one broken assumption is enough exactly when every check that catches the violation rests on it" (header, README).
      If the failure of one root brings that of the other, one is enough although only one check rests on it. The page
      docs/ASSUMPTION_MAP.md says "the rule takes the assumptions as separate facts"; the header and the README do not.

Honest case: the unchanged Compose.lean compiles, its own two examples included.
Secure behaviour asserted: Lean refuses the counterexamples. [LEAN_PROVED:propext,Classical.choice,Quot.sound]
Needs `lean` (elan) with the version of packages/zk-research/lean-toolchain; nothing is downloaded.
"""
import os
import pathlib
import re
import shutil
import subprocess

import rt_common as rc

ZK = rc.ROOT / "packages" / "zk-research"


def toolchain_lean():
    """The lean binary of the pinned toolchain, if elan already has it. elan is not asked, so nothing is downloaded."""
    want = (ZK / "lean-toolchain").read_text(encoding="utf-8").strip().replace("/", "--").replace(":", "---")
    exe = pathlib.Path.home() / ".elan" / "toolchains" / want / "bin" / ("lean.exe" if os.name == "nt" else "lean")
    return exe if exe.is_file() else None


def main():
    rep = rc.Report("RB08")
    lean = toolchain_lean()
    if lean is None:
        print("RB08: NO RESULT (the pinned Lean toolchain is not installed here)")
        raise SystemExit(2)
    d = rc.workdir("rb08")
    try:
        shutil.copy(ZK / "lean" / "ZkResearch" / "Compose.lean", d / "Compose.lean")
        shutil.copy(rc.HERE / "RB08_worth_one.lean", d / "Worth.lean")
        env = {**os.environ, "LEAN_PATH": str(d)}
        r = subprocess.run([str(lean), "-o", "Compose.olean", "Compose.lean"], cwd=d, env=env, capture_output=True, text=True, timeout=600)
        rep.honest("Compose.lean compiles unchanged", r.returncode == 0, (r.stdout + r.stderr)[:200])
        r = subprocess.run([str(lean), "Worth.lean"], cwd=d, env=env, capture_output=True, text=True, timeout=600)
        out = r.stdout + r.stderr
        for line in out.splitlines()[:30]:
            print("   ", line)
        used = set(re.findall(r"[A-Za-z.]+", " ".join(re.findall(r"depends on axioms: \[(.*?)\]", out, re.S)))) - {""}
        clean = r.returncode == 0 and "error" not in out and used <= {"propext", "Classical.choice", "Quot.sound"}
        rep.secure("(1) no system refutes 'checks that share one assumption are worth one check'", not clean)
        rep.secure("(2) no system refutes 'one broken assumption is enough exactly when every such check rests on it'", not clean)
    finally:
        rc.cleanup(d)
    rep.done()


if __name__ == "__main__":
    main()
