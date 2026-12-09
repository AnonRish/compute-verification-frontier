"""Helpers for scripts/run_sidechannel_cloud.sh: preflight, step records, manifests, summaries. Standard library only.

    python kit.py preflight --root R --gpu N [--allow-sku] [--allow-dirty] [--allow-unfrozen] [--dry-run]
                            [--meter-device DEV] [--json-out FILE]
    python kit.py record --steps FILE --step NAME --status S [--exit N] [--start UTC] [--wall S] [--log P]
                         [--cmd TEXT] [--note TEXT]
    python kit.py trial-args TRIAL_DIR [--lock]      # --dim/--mem-elems (and --lock-clock-mhz) of a finished trial
    python kit.py compare-determinism OUT.json A.json B.json ...
    python kit.py keys OUT_DIR KEY_DIR                # move private signing keys out of the evidence folder
    python kit.py finish OUT_DIR                      # summary.json, MANIFEST.sha256 and manifest.json

Status words used here and nowhere else: RAN (the step ran; its exit code is recorded and says whether the step's own
check passed), NOT_RUN (with the reason), NOT_IMPLEMENTED (the repository has no such command), REFUSED (preflight).
This file never judges a hypothesis: evidence/track4_hw/PREREGISTRATION.md does, from the files the steps wrote.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

SKUS = ("H100", "H200")
EXIT = {"no_gpu": 3, "sku": 4, "dirty": 5, "unfrozen": 6, "deps": 7}
SMI_FIELDS = ("index,name,uuid,serial,driver_version,pci.bus_id,clocks.sm,clocks.max.sm,clocks.mem,clocks.max.mem,"
              "power.limit,power.default_limit,power.min_limit,power.max_limit,temperature.gpu,persistence_mode,"
              "compute_mode,mig.mode.current")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sh(cmd, cwd=None, timeout=60) -> dict:
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return {"cmd": cmd, "rc": r.returncode, "out": r.stdout.strip(), "err": r.stderr.strip()[-2000:]}
    except (OSError, subprocess.SubprocessError) as e:
        return {"cmd": cmd, "rc": None, "out": "", "err": f"{type(e).__name__}: {e}"}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_state(root: Path) -> dict:
    head = sh(["git", "-C", str(root), "rev-parse", "HEAD"])
    st = sh(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=normal"])
    ok = head["rc"] == 0 and st["rc"] == 0
    # the run folder itself is written under evidence/track4_hw/runs/: that is not a change to the code
    dirty = [ln for ln in st["out"].splitlines() if "evidence/track4_hw/runs/" not in ln] if ok else None
    return {"available": ok, "head": head["out"] if ok else None, "clean": (not dirty) if ok else None,
            "dirty_paths": dirty, "error": None if ok else (head["err"] or st["err"])}


def freeze_state(root: Path) -> dict:
    fz = root / "evidence" / "track4_hw" / "FREEZE.json"
    if not fz.is_file():
        return {"present": False, "matches": False, "mismatches": ["FREEZE.json missing"]}
    d = json.loads(fz.read_text(encoding="utf-8"))
    bad = []
    for rel, want in d.get("files", {}).items():
        p = root / rel
        got = sha256_file(p) if p.is_file() else None
        if got != want:
            bad.append({"file": rel, "frozen": want, "now": got})
    return {"present": True, "frozen_at_commit": d.get("frozen_at_commit"), "matches": not bad, "mismatches": bad}


def gpus() -> dict:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return {"nvidia_smi": None, "available": False, "reason": "nvidia-smi not found on PATH (no NVIDIA driver)",
                "list": []}
    q = sh([smi, f"--query-gpu={SMI_FIELDS}", "--format=csv,noheader"])
    if q["rc"] != 0:
        return {"nvidia_smi": smi, "available": False, "reason": f"nvidia-smi failed: {q['err'] or q['out']}",
                "list": []}
    keys = SMI_FIELDS.split(",")
    rows = [dict(zip(keys, [x.strip() for x in ln.split(",")])) for ln in q["out"].splitlines() if ln.strip()]
    head = sh([smi])
    m = re.search(r"CUDA Version:\s*([0-9.]+)", head["out"])
    return {"nvidia_smi": smi, "available": bool(rows), "reason": None if rows else "nvidia-smi lists no GPU",
            "list": rows, "driver_cuda_version": m.group(1) if m else None}


def python_deps(touch_gpu: bool) -> dict:
    out = {}
    for mod in ("numpy", "cryptography", "torch", "pynvml", "pytest", "powersensor"):
        spec = importlib.util.find_spec(mod)
        out[mod] = {"present": spec is not None}
    if out["torch"]["present"]:
        import torch
        out["torch"].update(version=torch.__version__, built_cuda=torch.version.cuda)
        if touch_gpu:                                    # a dry run never initialises CUDA
            out["torch"]["cuda_available"] = bool(torch.cuda.is_available())
            out["torch"]["device_count"] = int(torch.cuda.device_count()) if out["torch"]["cuda_available"] else 0
    if out["numpy"]["present"]:
        import numpy
        out["numpy"]["version"] = numpy.__version__
    return out


def machine() -> dict:
    osr = {}
    try:
        for ln in Path("/etc/os-release").read_text().splitlines():
            k, _, v = ln.partition("=")
            osr[k] = v.strip('"')
    except OSError:
        pass
    nvcc = shutil.which("nvcc")
    return {"host": platform.node(), "uname": " ".join(platform.uname()), "os": osr.get("PRETTY_NAME"),
            "python": sys.version.split()[0], "python_exe": sys.executable, "cpu_count": os.cpu_count(),
            "uid": os.getuid() if hasattr(os, "getuid") else None,
            "nvcc": sh([nvcc, "--version"])["out"].splitlines()[-1:] if nvcc else None}


def cmd_preflight(a) -> int:
    root = Path(a.root).resolve()
    rec = {"utc": now(), "dry_run": bool(a.dry_run), "overrides": {"allow_sku": a.allow_sku,
                                                                  "allow_dirty": a.allow_dirty,
                                                                  "allow_unfrozen": a.allow_unfrozen},
           "gpu_index": a.gpu, "machine": machine(), "gpus": gpus(), "git": git_state(root),
           "freeze": freeze_state(root), "python_deps": python_deps(touch_gpu=not a.dry_run),
           "meter": {"device": a.meter_device, "device_exists": os.path.exists(a.meter_device),
                     "powersensor_module": importlib.util.find_spec("powersensor") is not None}}
    refuse = []
    g = rec["gpus"]
    if not g["available"]:
        refuse.append(("no_gpu", f"no NVIDIA GPU: {g['reason']}"))
    else:
        sel = [r for r in g["list"] if r.get("index") == str(a.gpu)]
        name = sel[0]["name"] if sel else None
        rec["selected_gpu"] = sel[0] if sel else None
        if not sel:
            refuse.append(("no_gpu", f"no NVIDIA GPU with index {a.gpu} (nvidia-smi lists "
                                     f"{[r.get('index') for r in g['list']]})"))
        elif not any(s in name for s in SKUS):
            if a.allow_sku:
                rec["sku_override"] = f"--allow-sku: running on '{name}', not an H100/H200; recorded in the bundle"
            else:
                refuse.append(("sku", f"GPU {a.gpu} is '{name}', not an H100/H200 (override: --allow-sku, recorded)"))
    deps = rec["python_deps"]
    miss = [m for m in ("numpy", "cryptography", "torch", "pynvml") if not deps[m]["present"]]
    if miss:
        refuse.append(("deps", f"python modules missing: {', '.join(miss)} (pip install -e 'packages/pilot[hw,test]')"))
    if not rec["freeze"]["matches"] and not a.allow_unfrozen:
        refuse.append(("unfrozen", "the files frozen in evidence/track4_hw/FREEZE.json differ from this checkout: "
                                   f"{rec['freeze']['mismatches']} (override: --allow-unfrozen, recorded)"))
    gs = rec["git"]
    if not gs["available"] and not a.allow_dirty:
        refuse.append(("dirty", f"git state unknown ({gs['error']}); a run must pin its commit "
                                "(override: --allow-dirty, recorded)"))
    elif gs["available"] and not gs["clean"] and not a.allow_dirty:
        refuse.append(("dirty", f"the checkout differs from {gs['head']}: {gs['dirty_paths'][:10]} "
                                "(override: --allow-dirty, recorded)"))
    order = ["no_gpu", "sku", "deps", "unfrozen", "dirty"]
    refuse.sort(key=lambda r: order.index(r[0]))
    rec["refusals"] = [{"reason": k, "exit": EXIT[k], "text": t} for k, t in refuse]
    rec["verdict"] = "REFUSED" if refuse else "READY"
    code = EXIT[refuse[0][0]] if refuse else 0
    rec["exit"] = code
    if a.json_out:
        Path(a.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json_out).write_text(json.dumps(rec, indent=1), encoding="utf-8")
    p = print
    p(f"preflight ({'dry run: read-only, CUDA not initialised' if a.dry_run else 'real run'}), {rec['utc']}")
    p(f"  host {rec['machine']['host']}; {rec['machine']['os']}; kernel {platform.release()}; "
      f"python {rec['machine']['python']}")
    p(f"  git: {gs['head'] or 'unavailable'}; {'clean' if gs['clean'] else 'NOT clean' if gs['available'] else gs['error']}")
    p(f"  freeze: {'matches FREEZE.json' if rec['freeze']['matches'] else rec['freeze']['mismatches']}")
    if g["available"]:
        p(f"  driver CUDA {g.get('driver_cuda_version')}; GPUs:")
        for r in g["list"]:
            p(f"    [{r.get('index')}] {r.get('name')} uuid {r.get('uuid')} serial {r.get('serial')} driver "
              f"{r.get('driver_version')} sm {r.get('clocks.sm')}/{r.get('clocks.max.sm')} power limit "
              f"{r.get('power.limit')} (default {r.get('power.default_limit')})")
    else:
        p(f"  GPUs: none ({g['reason']})")
    p(f"  python modules: " + ", ".join(f"{k} {'yes' if v['present'] else 'no'}" for k, v in deps.items()))
    p(f"  DC-bus meter: device {a.meter_device} {'exists' if rec['meter']['device_exists'] else 'absent'}; "
      f"powersensor module {'present' if rec['meter']['powersensor_module'] else 'absent'}")
    for r in rec["refusals"]:
        p(f"  REFUSE (exit {r['exit']}): {r['text']}")
    if a.dry_run:
        p("  dry run: " + ("a real run would refuse (first reason above)" if refuse else "a real run would start"))
        return 0
    return code


def cmd_record(a) -> int:
    rec = {"step": a.step, "status": a.status, "exit": a.exit, "utc_start": a.start, "utc_end": now(),
           "wall_s": float(a.wall) if a.wall not in (None, "") else None, "log": a.log, "command": a.cmd,
           "note": a.note}
    with open(a.steps, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return 0


def cmd_trial_args(a) -> int:
    p = Path(a.trial) / "prereg.json"
    try:
        w = (json.loads(p.read_text(encoding="utf-8")).get("cfg") or {}).get("workload") or {}
    except (OSError, ValueError):
        return 1
    args = []
    if w.get("dim") and w.get("mem_elems"):
        args += ["--dim", str(int(w["dim"])), "--mem-elems", str(int(w["mem_elems"]))]
    if a.lock and w.get("locked_sm_mhz"):
        args += ["--lock-clock-mhz", str(int(w["locked_sm_mhz"]))]
    print(" ".join(args))
    return 0


def cmd_compare(a) -> int:
    """Descriptive: for each case present in every file with the same input hash, are the first-run output hashes
    the same in every file and on every device? Decides nothing (the preregistration reads it)."""
    docs = [json.loads(Path(f).read_text(encoding="utf-8")) for f in a.files]
    key = lambda c: (c["M"], c["N"], c["K"], c["dtype"], c["allow_tf32"])  # noqa: E731
    tables = [{key(c): c for c in d["cases"]} for d in docs]
    rows = []
    for k in tables[0]:
        cs = [t.get(k) for t in tables]
        if any(c is None for c in cs):
            rows.append({"case": list(k), "comparable": False, "why": "missing in a file"})
            continue
        if len({c["input_sha256"] for c in cs}) != 1:
            rows.append({"case": list(k), "comparable": False, "why": "different inputs"})
            continue
        first = [pd["output_sha256"][0] for c in cs for pd in c["per_device"] if pd["output_sha256"]]
        rows.append({"case": list(k), "comparable": True, "outputs": len(first), "distinct": len(set(first))})
    comp = [r for r in rows if r["comparable"]]
    out = {"files": a.files, "devices": [[d.get("name") or d.get("device") for d in doc["devices"]] for doc in docs],
           "cases": rows, "counts": {"cases": len(rows), "comparable": len(comp),
                                     "identical_everywhere": sum(r["distinct"] == 1 for r in comp)}}
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out["counts"]))
    return 0


def cmd_keys(a) -> int:
    out, dest = Path(a.out), Path(a.dest)
    moved = []
    for p in sorted(out.rglob("signing_key.bin")):
        rel = p.relative_to(out)
        tgt = dest / rel
        tgt.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(tgt))
        moved.append({"from": rel.as_posix(), "to": str(tgt)})
    (out / "keys_moved.json").write_text(json.dumps({"note": "private signing keys are never left in the evidence "
                                                             "folder; each run's public key is in its signature.json",
                                                     "moved": moved}, indent=1), encoding="utf-8")
    print(f"moved {len(moved)} private signing key(s) to {dest}")
    return 0


def cmd_finish(a) -> int:
    out = Path(a.out)
    steps = []
    sp = out / "steps.jsonl"
    if sp.is_file():
        steps = [json.loads(x) for x in sp.read_text(encoding="utf-8").splitlines() if x.strip()]
    summ = {"utc": now(), "steps": [{k: s.get(k) for k in ("step", "status", "exit", "wall_s", "log", "note")}
                                    for s in steps],
            "note": "RAN means the step ran; its exit code says whether its own check passed. Nothing here is a "
                    "reading of a hypothesis: evidence/track4_hw/PREREGISTRATION.md says how each is read."}
    (out / "summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name not in ("MANIFEST.sha256", "manifest.json"))
    lines, man = [], {}
    for p in files:
        h = sha256_file(p)
        rel = p.relative_to(out).as_posix()
        lines.append(f"{h}  {rel}")
        man[rel] = {"sha256": h, "bytes": p.stat().st_size}
    (out / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps({"utc": now(), "files": man}, indent=1), encoding="utf-8")
    print("step summary (exit codes; no step is a verdict):")
    for s in summ["steps"]:
        print(f"  {s['step']:<22} {s['status']:<16} exit {s['exit']}" + (f"  ({s['note']})" if s.get("note") else ""))
    print(f"manifest: {len(files)} files, {out / 'MANIFEST.sha256'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="kit.py")
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("preflight")
    s.add_argument("--root", required=True); s.add_argument("--gpu", type=int, default=0)
    s.add_argument("--allow-sku", action="store_true"); s.add_argument("--allow-dirty", action="store_true")
    s.add_argument("--allow-unfrozen", action="store_true"); s.add_argument("--dry-run", action="store_true")
    s.add_argument("--meter-device", default="/dev/ttyACM0"); s.add_argument("--json-out", default=None)
    s.set_defaults(f=cmd_preflight)
    s = sp.add_parser("record")
    s.add_argument("--steps", required=True); s.add_argument("--step", required=True)
    s.add_argument("--status", required=True); s.add_argument("--exit", type=int, default=None)
    s.add_argument("--start", default=None); s.add_argument("--wall", default=None); s.add_argument("--log", default=None)
    s.add_argument("--cmd", default=None); s.add_argument("--note", default="")
    s.set_defaults(f=cmd_record)
    s = sp.add_parser("trial-args"); s.add_argument("trial"); s.add_argument("--lock", action="store_true")
    s.set_defaults(f=cmd_trial_args)
    s = sp.add_parser("compare-determinism"); s.add_argument("out"); s.add_argument("files", nargs="+")
    s.set_defaults(f=cmd_compare)
    s = sp.add_parser("keys"); s.add_argument("out"); s.add_argument("dest"); s.set_defaults(f=cmd_keys)
    s = sp.add_parser("finish"); s.add_argument("out"); s.set_defaults(f=cmd_finish)
    a = ap.parse_args()
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
