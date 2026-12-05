"""Run .claude/hooks/verify_oracle.py and write a self-describing log.

Usage: python oracle_logged.py <repo_root> <log_path>
The log records: command, git HEAD, porcelain status, start/end UTC, wall time,
exit code, full stdout and stderr. Exit code is passed through.
"""
import datetime
import pathlib
import subprocess
import sys
import time

repo = pathlib.Path(sys.argv[1]).resolve()
log = pathlib.Path(sys.argv[2])
log.parent.mkdir(parents=True, exist_ok=True)


def git(*a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True).stdout.strip()


head = git("rev-parse", "HEAD")
status = git("status", "--porcelain")
t0 = time.time()
start = datetime.datetime.now(datetime.timezone.utc).isoformat()
r = subprocess.run([sys.executable, ".claude/hooks/verify_oracle.py"], cwd=str(repo), input="",
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
wall = time.time() - t0
lines = [
    "command: python .claude/hooks/verify_oracle.py  (stdin empty, cwd = repo root)",
    f"git_head: {head}",
    f"porcelain_status_before: {status.replace(chr(10), ' | ') if status else '(clean)'}",
    f"start_utc: {start}",
    f"wall_s: {wall:.1f}",
    f"exit_code: {r.returncode}",
    "checks_in_oracle_source: forbidden-token scan (zk-research src/lean); contracts pytest; "
    "pilot pytest only if packages/pilot or packages/contracts dirty; lake build (packages/zk-research); "
    "cargo test (packages/zk-research, if Cargo.toml); evidence tag lint",
    "--- stdout ---", r.stdout, "--- stderr ---", r.stderr,
]
log.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print(f"exit={r.returncode} wall_s={wall:.1f} log={log}")
sys.exit(r.returncode)
