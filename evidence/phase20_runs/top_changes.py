"""In WSL: the two proofs of the chip on each of RB07's four changes to awic_weight_auth.sv, and on the design as it is. [SBY_PROVED] is claimed
for the last only. Exit 0: the design passes both, and no changed design passes the block's own proof. What the whole chip's proof (awic_top)
says of each change is printed and not judged: three of the four can't reach it in the chip (see ../redteam/phase20_isolated/README.md).

    python3 evidence/phase20_runs/top_changes.py
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("rb07", next((ROOT / "evidence/redteam/phase20_isolated").glob("RB07_*.py")))
rb07 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rb07)
SILICON, NAME = ROOT / "packages/silicon", "rtl/awic/awic_weight_auth.sv"


def prove(job: str, text: str) -> str:
    with tempfile.TemporaryDirectory(prefix="cvf20top_") as d:
        for part in ("rtl", "formal"):
            shutil.copytree(SILICON / part, Path(d, part))
        Path(d, NAME).write_text(text, encoding="utf-8")
        r = subprocess.run([str(rb07.OSS / "sby"), "-f", job + ".sby", "prove"], cwd=Path(d, "formal"), capture_output=True, text=True,
                           env={"PATH": f"{rb07.OSS}:/usr/local/bin:/usr/bin:/bin", "HOME": os.environ["HOME"]})
        done = [x.split("DONE ", 1)[1] for x in r.stdout.splitlines() if "DONE (" in x]
        return done[-1] if done else f"no result, exit code {r.returncode}"


def main() -> int:
    design = (SILICON / NAME).read_text(encoding="utf-8")
    bad = 0
    for name, edits in {"(unchanged)": [], **rb07.CHANGES}.items():
        text = rb07.mutate(design, edits) if edits else design
        block, chip = prove("awic_weight_auth", text), prove("awic_top", text)
        wrong = not (block.startswith("(PASS") and chip.startswith("(PASS")) if not edits else block.startswith(("(PASS", "no result", "(ERROR"))
        bad += wrong
        print(f"{'FAIL' if wrong else 'ok  '} {name:<12} the block's proof: {block:<22} the whole chip's: {chip}", flush=True)
    print(f"{bad} not as expected")
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
