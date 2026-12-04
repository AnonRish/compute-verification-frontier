"""Run one command, keep its whole output, append one line to runs.jsonl (Phase 2C, finding R01).

    python runlog.py --id ID --target T --log logs/ID.log [--timeout S] [--cwd DIR] [--note N]
                     [--grep REGEX ...] [--sha FILE ...] [--tail N] -- CMD ...

Stdlib only (Windows Python 3.12). --log is relative to this directory unless absolute. Each record
carries the worktree's git HEAD, whether anything under packages/ differed from HEAD when the run
started (and the SHA-256 of `git diff HEAD --binary -- packages`), the exit code, the wall time,
the SHA-256 of each --sha file after the run, and the output lines that match each --grep regex.
Outcome: "ok" (exit 0), "nonzero", "timeout" or "spawn-error"; what a non-zero exit means for the
check is judged by the caller and stated in README.md. Runs are only ever appended.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def git(*args: str) -> bytes:
    # pathspecs below use :(top) so they are relative to the worktree root, not to HERE
    return subprocess.run(["git", "-C", str(HERE), *args], capture_output=True, check=False).stdout


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--timeout", type=float, default=3600)
    ap.add_argument("--cwd", default=os.getcwd())
    ap.add_argument("--note", default="")
    ap.add_argument("--grep", action="append", default=[])
    ap.add_argument("--sha", action="append", default=[])
    ap.add_argument("--tail", type=int, default=30)
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    log = Path(a.log) if os.path.isabs(a.log) else HERE / a.log
    log.parent.mkdir(parents=True, exist_ok=True)
    head = git("rev-parse", "HEAD").decode().strip()
    status = git("status", "--porcelain", "--untracked-files=all", "--", ":(top)packages").decode()
    diff = git("diff", "HEAD", "--binary", "--", ":(top)packages")
    start = dt.datetime.now(dt.timezone.utc).isoformat()
    t0 = time.perf_counter()
    code, outcome = None, "ok"
    with open(log, "wb") as fh:
        fh.write(f"# id {a.id}\n# start_utc {start}\n# cwd {a.cwd}\n# cmd {json.dumps(cmd)}\n"
                 f"# git_head {head}\n# packages_dirty {bool(status.strip())}\n".encode())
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
    text = log.read_bytes().decode("utf-8", "replace")
    matched = []
    for rx in a.grep:
        r = re.compile(rx)
        matched += [ln for ln in text.splitlines() if r.search(ln)][:50]
    shas = {}
    for f in a.sha:
        fp = Path(f)
        shas[f] = hashlib.sha256(fp.read_bytes()).hexdigest() if fp.is_file() else None
    rec = {"id": a.id, "target": a.target, "start_utc": start, "cwd": a.cwd, "command": cmd,
           "git_head": head, "packages_dirty": bool(status.strip()),
           "packages_diff_sha256": hashlib.sha256(diff).hexdigest() if diff else None,
           "exit_code": code, "outcome": outcome, "wall_s": round(wall, 3),
           "log": log.relative_to(HERE).as_posix() if log.is_relative_to(HERE) else str(log),
           "sha256": shas, "matched": matched, "note": a.note}
    with open(HERE / "runs.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(json.dumps({k: v for k, v in rec.items() if k not in ("command", "cwd")}, indent=1))
    if a.tail:
        print("----- log tail -----")
        print("\n".join(text.splitlines()[-a.tail:]))
    return 0 if code is not None else 3


if __name__ == "__main__":
    sys.exit(main())
