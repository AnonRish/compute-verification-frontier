"""Run one command with a timeout, keep its output, and append one line to runs.jsonl.

    python runlog.py --id T1a-flip --target T1a --log runs/T1a-flip.log [--timeout S] [--cwd DIR] -- CMD ...

Works on Windows Python 3.12 and WSL python3 (stdlib only). The log path is relative to
evidence/redteam/ unless absolute. The outcome is "ok" (exit 0), "nonzero" (other exit),
"timeout" or "spawn-error"; the caller judges what a non-zero exit means for the attack.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RT = Path(__file__).resolve().parent.parent  # evidence/redteam


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--timeout", type=float, default=3600)
    ap.add_argument("--cwd", default=os.getcwd())
    ap.add_argument("--note", default="")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    log = Path(a.log) if os.path.isabs(a.log) else RT / a.log
    log.parent.mkdir(parents=True, exist_ok=True)
    start = dt.datetime.now(dt.timezone.utc).isoformat()
    t0 = time.perf_counter()
    code, outcome = None, "ok"
    with open(log, "wb") as fh:
        fh.write(f"# id {a.id}\n# start_utc {start}\n# cwd {a.cwd}\n# cmd {json.dumps(cmd)}\n".encode())
        fh.flush()
        try:
            p = subprocess.run(cmd, cwd=a.cwd, stdout=fh, stderr=subprocess.STDOUT, timeout=a.timeout)
            code = p.returncode
            outcome = "ok" if code == 0 else "nonzero"
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        except OSError as e:
            outcome = "spawn-error"
            fh.write(f"\n# spawn error: {e}\n".encode())
        wall = time.perf_counter() - t0
        fh.write(f"\n# exit {code} outcome {outcome} wall_s {wall:.3f}\n".encode())
    rec = {"id": a.id, "start_utc": start, "cwd": a.cwd, "command": cmd, "target": a.target,
           "exit_code": code, "outcome": outcome, "wall_s": round(wall, 3),
           "log": str(log.relative_to(RT)) if log.is_relative_to(RT) else str(log), "note": a.note}
    with open(RT / "runs.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(json.dumps(rec))
    return 0 if code is not None else 3


if __name__ == "__main__":
    sys.exit(main())
