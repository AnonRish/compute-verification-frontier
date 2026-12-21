"""Run every FlashProve 0.20.0 audit reproducer, one after another, and write the evidence.

    python -I packages/zk-research/fp2_audit/run_all.py [--out DIR]     (default evidence/track8_flashprove_v2)

Writes DIR/<script>.json for each reproducer and DIR/run.log (HEAD, the working tree's state before and after,
each script's printed checks and exit code). c2_crafted_curve.py needs `lake build` first (it runs our cvf-bf16);
its scratch tables go to a temporary directory that is removed afterwards. Exit 1 if any reproducer fails.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _common as C  # noqa: E402

ORDER = ("a1_label_binding", "a2_copy_counter", "a3_signed_advice", "b1_difr_grade", "b2_judge",
         "c1_exact_distance", "c2_crafted_curve")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=C.REPO / "evidence" / "track8_flashprove_v2")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    log = [f"HEAD {C.git('rev-parse', 'HEAD')}",
           f"porcelain_before {len(C.git('status', '--porcelain').splitlines())} lines"]
    failed = []
    scratch = Path(tempfile.mkdtemp(prefix="fp2audit-"))
    try:
        for name in ORDER:
            mod = __import__(name)
            args = ["--out", str(a.out / f"{name}.json")]
            if name == "c2_crafted_curve":
                args = [str(scratch / "c2")] + args
            buf = io.StringIO()
            t0 = time.time()
            with contextlib.redirect_stdout(buf):
                code = mod.main(args)
            log.append(f"== {name} exit {code} wall {time.time() - t0:.1f}s")
            log += [ln for ln in buf.getvalue().splitlines() if ln.startswith(("ok", "FAIL", "all_as_expected"))]
            print(log[-1], flush=True)
            if code:
                failed.append(name)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    log.append(f"porcelain_after {len(C.git('status', '--porcelain').splitlines())} lines (the JSON written above)")
    log.append(f"failed {failed}")
    (a.out / "run.log").write_text("\n".join(log) + "\n", encoding="utf-8", newline="\n")
    print("failed", failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
