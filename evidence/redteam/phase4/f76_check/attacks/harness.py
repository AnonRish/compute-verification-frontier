"""Black-box harness for the F76/F70 bundle-integrity check: run `closure <args>` from this worktree's pilot as a
subprocess, keep its raw stdout/stderr/exit in ../logs/<label>.txt, and append one line per run to
evidence/redteam/phase4/runs.jsonl (and tooling failures / SUT tracebacks to failed_runs.jsonl).

It only RUNS the CLI (python -I -c "...; sys.exit(closure.cli.main())"); it never reads package source.  No bytecode is
written under packages/ (PYTHONDONTWRITEBYTECODE=1).  Scratch bundles live under %TEMP%\\cvf-rt-f76 (outside the repo).

Bundle helpers (forge.*) re-implement only what ../../f70_check/attacks/probe_formats.py established black-box from a
sim trial (and what a01_probe re-checks at this commit): prereg_sha256 / results_sha256 are SHA-256 of the compact sorted
JSON; a chain entry's hash is SHA-256 of the compact sorted JSON of {i, prev, record, ts}; signature.json is Ed25519
over the ASCII hex chain head.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE.parent                                   # evidence/redteam/phase4/f76_check
WT = CHECK.parents[3]                                 # worktree root
PILOT = WT / "packages" / "pilot" / "src"
LOGS = CHECK / "logs"
RUNS = CHECK.parent / "runs.jsonl"
FAILED = CHECK.parent / "failed_runs.jsonl"
COMMIT = "e72b2c7"
TAG = f"[MEASURED_CPU:Intel64 Family 6 Model 186:{COMMIT}]"
SCRATCH = Path(os.environ.get("F76_SCRATCH", str(Path(os.environ.get("TEMP", "/tmp")) / "cvf-rt-f76")))
# git tree id of packages/pilot/src at HEAD (git rev-parse HEAD:packages/pilot/src; no file under packages/ opened)
TREE = "13bc97996b74ca88f39e4984f736eb184293245d"
# what the SUT reports about itself: prereg.json code.src_sha256 of a sim trial made at e72b2c7 (filled by a00_setup)
SRC_SHA_FILE = SCRATCH / "src_sha256.txt"

BOOT = ("import sys; sys.path.insert(0, sys.argv[1]); import closure.cli as c; "
        "sys.argv = ['closure'] + sys.argv[2:]; sys.exit(c.main())")


def src_sha() -> str:
    try:
        return SRC_SHA_FILE.read_text(encoding="utf-8").strip() or TREE
    except OSError:
        return TREE


def utc() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def closure(label: str, args, cwd=None, timeout: int = 3600) -> dict:
    """Run `closure *args`; save raw output to logs/<label>.txt; return {exit, stdout, stderr, wall_ms, cmd}."""
    args = [str(a) for a in args]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    env.pop("PYTHONPATH", None)
    cmd = [sys.executable, "-I", "-c", BOOT, str(PILOT)] + args
    SCRATCH.mkdir(parents=True, exist_ok=True)
    t = time.perf_counter()
    try:
        r = subprocess.run(cmd, cwd=str(cwd or SCRATCH), env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        ex, so, se = r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired as e:
        ex, so, se = None, (e.stdout or ""), (e.stderr or "") + "\n[harness] TIMEOUT"
        if isinstance(so, bytes):
            so = so.decode("utf-8", "replace")
        if isinstance(se, bytes):
            se = se.decode("utf-8", "replace")
    ms = round((time.perf_counter() - t) * 1000, 1)
    LOGS.mkdir(parents=True, exist_ok=True)
    shown = "closure " + " ".join(args)
    (LOGS / f"{label}.txt").write_text(
        f"# {TAG}\n# utc={utc()} wall_ms={ms} exit={ex}\n# cmd: {shown}\n# cwd: {cwd or SCRATCH}\n"
        f"# ---- stdout ----\n{so}\n# ---- stderr ----\n{se}\n", encoding="utf-8")
    return {"exit": ex, "stdout": so, "stderr": se, "wall_ms": ms, "cmd": shown}


def record(label: str, target: str, result: str, exit_code, note: str, sha256: str | None = None,
           failed: bool = False) -> None:
    line = {"note": f"{TAG} {note}", "label": label, "utc": utc(), "sha256": sha256 or src_sha(), "result": result,
            "exit": exit_code, "target": target}
    with open(RUNS, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(line, separators=(",", ":")) + "\n")
    if failed:
        with open(FAILED, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(line, separators=(",", ":")) + "\n")


def traceback_in(r: dict) -> bool:
    return "Traceback (most recent call last)" in (r.get("stderr") or "")


def last_line(s: str) -> str:
    lines = [x for x in (s or "").strip().splitlines() if x.strip()]
    return lines[-1][:400] if lines else ""


def tail(r: dict, n: int = 300) -> str:
    t = last_line(r["stdout"]) if r["exit"] == 0 else (last_line(r["stderr"]) or last_line(r["stdout"]))
    return t[:n]


def verify_json(r: dict) -> dict:
    for ln in reversed((r.get("stdout") or "").strip().splitlines()):
        ln = ln.strip()
        if ln.startswith("{"):
            try:
                return json.loads(ln)
            except Exception:
                pass
    return {}


# --------------------------------------------------------------------------------------------------- bundle forging
def canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def file_sha(p) -> str:
    return sha(Path(p).read_bytes())


def copy_bundle(src, dst) -> Path:
    dst = Path(dst)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return dst


def read_chain(d) -> list:
    return [json.loads(x) for x in (Path(d) / "chain.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def write_chain(d, entries) -> str:
    """Re-link and re-hash every entry (i, prev, hash) and write chain.jsonl; return the new head."""
    prev = "0" * 64
    out = []
    for i, e in enumerate(entries):
        e = {"i": i, "prev": prev, "record": e["record"], "ts": e["ts"]}
        e["hash"] = sha(canon({k: e[k] for k in ("i", "prev", "record", "ts")}))
        prev = e["hash"]
        out.append(e)
    (Path(d) / "chain.jsonl").write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in out), encoding="utf-8")
    return prev


def resign(d, seed: bytes) -> dict:
    """Sign the current chain head with an Ed25519 seed (mine) and write signature.json."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    head = read_chain(d)[-1]["hash"]
    sk = Ed25519PrivateKey.from_private_bytes(seed)
    pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    sig = {"chain_head": head, "public_key": pk, "signature": sk.sign(head.encode()).hex()}
    (Path(d) / "signature.json").write_text(json.dumps(sig), encoding="utf-8")
    return sig
