"""In WSL: the two proofs of the chip on each of RB07's changes to awic_weight_auth.sv, and on the design as it is (`none`). [SBY_PROVED] is
claimed for the last only. Exit 0: the design passes both proofs, and no changed design passes the block's own. What the whole chip's proof
(awic_top) says of a change is printed and not judged: in the chip no load can start while the core computes, so `busy` changes nothing there.

    python3 evidence/phase20_runs/top_changes.py [--silicon <another commit's packages/silicon>]
"""
import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RED = ROOT / "evidence/redteam/phase20_isolated"
sys.path.insert(0, str(RED))                                    # RB07 imports its helper from its own folder
spec = importlib.util.spec_from_file_location("rb07", next(RED.glob("RB07_*.py")))
rb07 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rb07)
NAME = "rtl/awic/awic_weight_auth.sv"


def prove(silicon: Path, job: str, text: str) -> str:
    with tempfile.TemporaryDirectory(prefix="cvf20top_") as d:
        for part in ("rtl", "formal"):
            shutil.copytree(silicon / part, Path(d, part))
        Path(d, NAME).write_text(text, encoding="utf-8")
        r = subprocess.run([str(rb07.OSS / "sby"), "-f", job + ".sby", "prove"], cwd=Path(d, "formal"), capture_output=True, text=True,
                           env={"PATH": f"{rb07.OSS}:/usr/local/bin:/usr/bin:/bin", "HOME": os.environ["HOME"]})
        done = [x.split("DONE ", 1)[1] for x in r.stdout.splitlines() if "DONE (" in x]
        return done[-1] if done else f"no result, exit code {r.returncode}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--silicon", type=Path, default=ROOT / "packages/silicon")
    silicon = ap.parse_args().silicon
    design = (silicon / NAME).read_text(encoding="utf-8")
    bad = 0
    for name, edits in rb07.CHANGES.items():
        text = rb07.mutate(design, edits) if edits else design
        block, chip = prove(silicon, "awic_weight_auth", text), prove(silicon, "awic_top", text)
        wrong = not (block.startswith("(PASS") and chip.startswith("(PASS")) if not edits else block.startswith(("(PASS", "no result", "(ERROR"))
        bad += wrong
        print(f"{'FAIL' if wrong else 'ok  '} {name:<13} the block's proof: {block:<22} the whole chip's: {chip}", flush=True)
    print(f"{bad} not as expected")
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main())
