"""Run one command, keep its whole output, append one line to runs.jsonl (Phase 4, Step 4.3, the kit's CPU-side runs;
copied unchanged from evidence/track4_bf16/runlog.py of Step 4.1, only this line differs).

    python runlog.py --id ID --target T --log logs/ID.log [--timeout S] [--cwd DIR] [--note N]
                     [--env K=V ...] [--grep REGEX ...] [--sha FILE ...] [--tail N] -- CMD ...

Adapted from evidence/redteam/phase2c/r01/runlog.py. Each log starts with a header (id, command,
cwd, git HEAD, whether anything under packages/ differs from HEAD, start UTC) and ends with the
exit code and wall time. Each record carries the same fields plus the SHA-256 of
`git diff HEAD --binary -- packages`, the SHA-256 of each --sha file after the run, the output
lines matching each --grep regex, and (psutil) the peak resident memory of the whole process tree
(the command and all its descendants, sampled every 0.5 s) and the lowest system available memory
seen during the run. Outcome: "ok" (exit 0), "nonzero", "timeout" or "spawn-error". Every run is
appended to runs.jsonl; a run whose outcome is not "ok" is also appended to failed_runs.jsonl.
What a non-zero exit means for the check is judged by the caller and stated in README.md.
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
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(HERE), *args], capture_output=True, check=False).stdout


class Sampler(threading.Thread):
    """Peak RSS of a process tree and the lowest system available memory (psutil, if present)."""

    def __init__(self, pid: int):
        super().__init__(daemon=True)
        self.pid, self.stop, self.peak_tree, self.min_avail, self.peak_procs = pid, False, 0, None, 0
        try:
            import psutil  # noqa: PLC0415

            self.psutil = psutil
        except ImportError:
            self.psutil = None

    def run(self) -> None:
        if self.psutil is None:
            return
        ps = self.psutil
        try:
            root = ps.Process(self.pid)
        except ps.Error:
            return
        while not self.stop:
            try:
                procs = [root, *root.children(recursive=True)]
                tot = 0
                for p in procs:
                    try:
                        tot += p.memory_info().rss
                    except ps.Error:
                        pass
                self.peak_tree = max(self.peak_tree, tot)
                self.peak_procs = max(self.peak_procs, len(procs))
                av = ps.virtual_memory().available
                self.min_avail = av if self.min_avail is None else min(self.min_avail, av)
            except ps.Error:
                pass
            time.sleep(0.5)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--timeout", type=float, default=3600)
    ap.add_argument("--cwd", default=os.getcwd())
    ap.add_argument("--note", default="")
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--grep", action="append", default=[])
    ap.add_argument("--sha", action="append", default=[])
    ap.add_argument("--tail", type=int, default=30)
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    log = Path(a.log) if os.path.isabs(a.log) else HERE / a.log
    log.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    for kv in a.env:
        k, _, v = kv.partition("=")
        env[k] = v
    head = git("rev-parse", "HEAD").decode().strip()
    status = git("status", "--porcelain", "--untracked-files=all", "--", ":(top)packages").decode()
    diff = git("diff", "HEAD", "--binary", "--", ":(top)packages")
    start = dt.datetime.now(dt.timezone.utc).isoformat()
    t0 = time.perf_counter()
    code, outcome = None, "ok"
    sampler = None
    with open(log, "wb") as fh:
        fh.write(f"# id {a.id}\n# start_utc {start}\n# cwd {a.cwd}\n# cmd {json.dumps(cmd)}\n"
                 f"# env_overrides {json.dumps(a.env)}\n"
                 f"# git_head {head}\n# packages_dirty {bool(status.strip())}\n".encode())
        fh.flush()
        try:
            p = subprocess.Popen(cmd, cwd=a.cwd, stdout=fh, stderr=subprocess.STDOUT, env=env)
            sampler = Sampler(p.pid)
            sampler.start()
            try:
                code = p.wait(timeout=a.timeout)
                outcome = "ok" if code == 0 else "nonzero"
            except subprocess.TimeoutExpired:
                outcome = "timeout"
                try:
                    import psutil  # noqa: PLC0415

                    for c in psutil.Process(p.pid).children(recursive=True):
                        c.kill()
                except Exception:  # noqa: BLE001
                    pass
                p.kill()
                p.wait()
        except OSError as e:
            outcome = "spawn-error"
            fh.write(f"\n# spawn error: {e}\n".encode())
        wall = time.perf_counter() - t0
        if sampler is not None:
            sampler.stop = True
            sampler.join(timeout=5)
        peak = sampler.peak_tree if sampler else None
        min_av = sampler.min_avail if sampler else None
        fh.write(f"\n# exit {code} outcome {outcome} wall_s {wall:.3f} peak_tree_rss_bytes {peak} "
                 f"min_system_available_bytes {min_av}\n".encode())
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
           "env_overrides": a.env, "git_head": head, "packages_dirty": bool(status.strip()),
           "packages_diff_sha256": hashlib.sha256(diff).hexdigest() if diff else None,
           "exit_code": code, "outcome": outcome, "wall_s": round(wall, 3),
           "peak_tree_rss_bytes": peak, "min_system_available_bytes": min_av,
           "log": log.relative_to(HERE).as_posix() if log.is_relative_to(HERE) else str(log),
           "sha256": shas, "matched": matched, "note": a.note}
    line = json.dumps(rec) + "\n"
    with open(HERE / "runs.jsonl", "a", encoding="utf-8") as fh:
        fh.write(line)
    if outcome != "ok":
        with open(HERE / "failed_runs.jsonl", "a", encoding="utf-8") as fh:
            fh.write(line)
    print(json.dumps({k: v for k, v in rec.items() if k not in ("command", "cwd")}, indent=1))
    if a.tail:
        print("----- log tail -----")
        print("\n".join(text.splitlines()[-a.tail:]))
    return 0 if code is not None else 3


if __name__ == "__main__":
    sys.exit(main())
