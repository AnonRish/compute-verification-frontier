"""Black-box harness for the F70 check: run `closure <args>` from this worktree's pilot as a subprocess, keep its raw
stdout/stderr/exit in ../logs/<label>.txt, and append one line per run to evidence/redteam/phase4/runs.jsonl (and
tooling failures / SUT tracebacks to failed_runs.jsonl).

It only RUNS the CLI (python -I -c "...; sys.exit(closure.cli.main())"); it never reads package source.  No bytecode is
written under packages/ (PYTHONDONTWRITEBYTECODE=1).

Bundle helpers (forge.*) re-implement only what probe_formats.py established from my own sim trial: prereg_sha256 is
SHA-256 of the compact sorted JSON of prereg.json; a chain entry's hash is SHA-256 of the compact sorted JSON of
{i, prev, record, ts}; signature.json is Ed25519 over the ASCII hex chain head.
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
CHECK = HERE.parent                                   # evidence/redteam/phase4/f70_check
WT = CHECK.parents[3]                                 # worktree root
PILOT = WT / "packages" / "pilot" / "src"
LOGS = CHECK / "logs"
RUNS = CHECK.parent / "runs.jsonl"
FAILED = CHECK.parent / "failed_runs.jsonl"
COMMIT = "f776ffc"
TAG = f"[MEASURED_CPU:Intel64 Family 6 Model 186:{COMMIT}]"
SCRATCH = Path(os.environ.get("F70_SCRATCH", r"C:\Users\rishu\AppData\Local\Temp\claude\s\314857123175\scratchpad\f70"))
# what the SUT reports about itself (prereg.json code.src_sha256 of a sim trial made at f776ffc) and the git tree id of
# packages/pilot/src at HEAD (git rev-parse HEAD:packages/pilot/src; no file under packages/ opened)
SRC_SHA = "e0a124264be9b0be18f5d2db327f087205a1693cda5b9d03652a9bf83e5c98d1"
TREE = "9b40781661cca23ddb1e5644a1eed48a5df58cec"

BOOT = ("import sys; sys.path.insert(0, sys.argv[1]); import closure.cli as c; "
        "sys.argv = ['closure'] + sys.argv[2:]; sys.exit(c.main())")


def utc() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def closure(label: str, args, cwd=None, timeout: int = 3600) -> dict:
    """Run `closure *args`; save raw output to logs/<label>.txt; return {exit, stdout, stderr, wall_ms, cmd}."""
    args = [str(a) for a in args]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    env.pop("PYTHONPATH", None)
    cmd = [sys.executable, "-I", "-c", BOOT, str(PILOT)] + args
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
    line = {"note": f"{TAG} {note}", "label": label, "utc": utc(), "sha256": sha256 or SRC_SHA, "result": result,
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


def set_prereg_bytes(d, raw: bytes, parsed_for_hash=None) -> str:
    """Write prereg.json verbatim (raw bytes, may be odd JSON) and point the chain's prereg record at the canonical
    hash of `parsed_for_hash` (default: Python json.loads of the bytes, as a loader that uses the stdlib would see it).
    Returns the canonical hash put in the chain."""
    d = Path(d)
    (d / "prereg.json").write_bytes(raw)
    obj = json.loads(raw.decode("utf-8-sig")) if parsed_for_hash is None else parsed_for_hash
    h = sha(canon(obj))
    ch = read_chain(d)
    for e in ch:
        if e["record"].get("phase") == "prereg":
            e["record"]["prereg_sha256"] = h
    write_chain(d, ch)
    return h


def set_results_hash(d) -> None:
    """Point the chain's results record at the current results.json (canonical form, as for prereg; checked below)."""
    d = Path(d)
    ch = read_chain(d)
    res = json.loads((d / "results.json").read_text(encoding="utf-8"))
    for e in ch:
        if e["record"].get("phase") == "results":
            e["record"]["results_sha256"] = sha(canon(res))
    write_chain(d, ch)
