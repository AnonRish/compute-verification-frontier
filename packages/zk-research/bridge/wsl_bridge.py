"""Linux-only steps of the cp_verify bridge, run inside WSL2 (python3, g++ 15).

    python3 wsl_bridge.py build   FLASHPROVE_TAR WORK      extract, record the environment, verifier/build.sh
    python3 wsl_bridge.py example WORK                     the stored accepted proof: 5 timed runs, then mutations
    python3 wsl_bridge.py ysweep  WORK JOBS                every claimed next token y in 0..511 against the stored proof
    python3 wsl_bridge.py tools   SRC WORK                 build bridge/cp_ref.cpp (against FlashProve's headers) and opentrace.c
    python3 wsl_bridge.py trace   WORK CVF_LOOKUP CASE     run `cvf-lookup verify` under opentrace with no model on disk
    python3 wsl_bridge.py tracectl WORK CVF_LOOKUP         positive control: the tracer sees a model file written and read

Every step writes WORK/logs/<step>.json; commands, exit codes and last lines are recorded for
failed runs as for passing ones. Paths printed are below WORK only.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import random
import resource
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

EX = "examples/accepted-proof"


def measured(cmd: list[str], cwd: Path, stdout_path: Path | None = None, env: dict | None = None) -> dict:
    """Runs cmd; returns exit code, wall seconds, the child's user+sys CPU seconds and peak RSS."""
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    t = time.perf_counter()
    if stdout_path is not None:
        with open(stdout_path, "wb") as fo:
            r = subprocess.run(cmd, cwd=cwd, stdout=fo, stderr=subprocess.PIPE, env=env)
        out = stdout_path.read_bytes()
    else:
        r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        out = r.stdout
    wall = time.perf_counter() - t
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    lines = out.decode(errors="replace").rstrip("\n").split("\n")
    return {
        "cmd": " ".join(cmd),
        "exit": r.returncode,
        "wall_s": round(wall, 4),
        "cpu_user_s": round(after.ru_utime - before.ru_utime, 4),
        "cpu_sys_s": round(after.ru_stime - before.ru_stime, 4),
        # ru_maxrss of RUSAGE_CHILDREN is the largest of all children so far, in KiB
        "children_maxrss_kib_so_far": after.ru_maxrss,
        "last_lines": lines[-3:],
        "stderr_last": r.stderr.decode(errors="replace").rstrip("\n").split("\n")[-3:],
    }


def env_record() -> dict:
    osr = {}
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                osr[k] = v.strip('"')
    except OSError:
        pass
    gxx = subprocess.run(["g++", "--version"], capture_output=True, text=True).stdout.split("\n")[0]
    cpu = ""
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            cpu = line.split(":", 1)[1].strip()
            break
    return {
        "kernel": platform.release(), "machine": platform.machine(), "os": osr.get("PRETTY_NAME", ""),
        "gxx": gxx, "python": platform.python_version(), "nproc": os.cpu_count(), "cpu_model": cpu,
        "dev_nvidia": sorted(str(p) for p in Path("/dev").glob("nvidia*")),
        "dev_dxg_present": Path("/dev/dxg").exists(),
        "dev_dri": sorted(str(p) for p in Path("/dev/dri").glob("*")) if Path("/dev/dri").exists() else [],
        "nvidia_smi_on_path": shutil.which("nvidia-smi"),
        "CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"),
    }


def write(work: Path, name: str, obj) -> None:
    (work / "logs").mkdir(parents=True, exist_ok=True)
    (work / "logs" / f"{name}.json").write_text(json.dumps(obj, indent=1) + "\n")
    print(json.dumps(obj)[:2000])


def step_build(tar: Path, work: Path) -> int:
    work.mkdir(parents=True, exist_ok=True)
    os.chmod(work, 0o755)
    (work / "logs").mkdir(exist_ok=True)
    fp = work / "FlashProve"
    if fp.exists():
        shutil.rmtree(fp)
    fp.mkdir(mode=0o755)
    with tarfile.open(tar) as t:
        t.extractall(fp, filter="data")
    rec = {"env": env_record(), "tar_sha256": hashlib.sha256(tar.read_bytes()).hexdigest()}
    rec["build"] = measured(["bash", "verifier/build.sh"], fp, stdout_path=work / "logs" / "build.stdout.txt")
    exe = fp / "bin" / "cp_verify"
    rec["cp_verify_sha256"] = hashlib.sha256(exe.read_bytes()).hexdigest() if exe.exists() else None
    write(work, "build", rec)
    return 0 if rec["build"]["exit"] == 0 and exe.exists() else 1


def verify_args(fp: Path, ex: Path, req: Path, y: Path, proof: Path, id_: str) -> list[str]:
    return [str(fp / "bin" / "cp_verify"), str(ex / "config"), str(ex / "ivk"), str(req), str(y), str(proof), "-id", id_]


def step_example(work: Path) -> int:
    fp = work / "FlashProve"
    ex = fp / EX
    id_ = (ex / "ID.txt").read_text().strip()
    req, y, proof = ex / "example.req", ex / "example.y", ex / "example.proof"
    mut = work / "mut"
    if mut.exists():
        shutil.rmtree(mut)
    mut.mkdir()
    out = {"honest": [], "mutations": []}
    for i in range(5):
        r = measured(verify_args(fp, ex, req, y, proof, id_), fp, stdout_path=work / "logs" / f"honest{i}.out.txt")
        r["verdict"] = r["last_lines"][-1] if r["last_lines"] else ""
        out["honest"].append(r)
    rng = random.Random(0x5EED_C0DE)
    pb = proof.read_bytes()
    muts = []
    for t in range(3):
        off = rng.randrange(len(pb))
        bit = rng.randrange(8)
        b = bytearray(pb)
        b[off] ^= 1 << bit
        p = mut / f"proof_flip{t}.proof"
        p.write_bytes(bytes(b))
        muts.append((f"proof byte {off} bit {bit} flipped", verify_args(fp, ex, req, y, p, id_)))
    yv = int.from_bytes(y.read_bytes(), "little")
    y2 = mut / "y_plus1.y"
    y2.write_bytes(((yv + 1) % 512).to_bytes(4, "little"))
    muts.append((f"claimed token y {yv} -> {(yv + 1) % 512}", verify_args(fp, ex, req, y2, proof, id_)))
    rb = bytearray(req.read_bytes())
    tok = int.from_bytes(rb[40:44], "little")
    rb[40:44] = ((tok + 1) % 512).to_bytes(4, "little")
    r2 = mut / "req_token10.req"
    r2.write_bytes(bytes(rb))
    muts.append((f"request token 10 {tok} -> {(tok + 1) % 512}", verify_args(fp, ex, r2, y, proof, id_)))
    bad_id = ("0" if id_[0] != "0" else "1") + id_[1:]
    muts.append(("commitment id first hex digit changed", verify_args(fp, ex, req, y, proof, bad_id)))
    for k, (what, args) in enumerate(muts):
        r = measured(args, fp, stdout_path=work / "logs" / f"mut{k}.out.txt")
        r["mutation"] = what
        r["verdict"] = r["last_lines"][-1] if r["last_lines"] else ""
        out["mutations"].append(r)
    honest_ok = all(h["exit"] == 0 and h["verdict"] == "YES" for h in out["honest"])
    # a rejection is exit 1 with "NO: <name>" (verifier/docs/output.md); other codes are no verdict
    rejected = sum(1 for m in out["mutations"] if m["exit"] == 1 and m["verdict"].startswith("NO: "))
    out["summary"] = {"honest_yes": sum(h["verdict"] == "YES" for h in out["honest"]), "honest_runs": 5,
                      "mutations_rejected": rejected, "mutations": len(muts),
                      "pass": honest_ok and rejected == len(muts)}
    write(work, "example", out)
    return 0 if out["summary"]["pass"] else 1


def step_ysweep(work: Path, jobs: int) -> int:
    fp = work / "FlashProve"
    ex = fp / EX
    id_ = (ex / "ID.txt").read_text().strip()
    yv = int.from_bytes((ex / "example.y").read_bytes(), "little")
    yd = work / "ysweep"
    if yd.exists():
        shutil.rmtree(yd)
    yd.mkdir()
    procs, results = {}, {}
    todo = list(range(512))
    t0 = time.perf_counter()
    while todo or procs:
        while todo and len(procs) < jobs:
            v = todo.pop(0)
            yp = yd / f"y{v}.y"
            yp.write_bytes(v.to_bytes(4, "little"))
            fo = open(yd / f"y{v}.out", "wb")
            p = subprocess.Popen(verify_args(fp, ex, ex / "example.req", yp, ex / "example.proof", id_), cwd=fp,
                                 stdout=fo, stderr=subprocess.DEVNULL)
            procs[p] = (v, fo)
        done = [p for p in procs if p.poll() is not None]
        if not done:
            time.sleep(0.05)
        for p in done:
            v, fo = procs.pop(p)
            fo.close()
            lines = (yd / f"y{v}.out").read_bytes().decode(errors="replace").rstrip("\n").split("\n")
            results[v] = {"exit": p.returncode, "last": lines[-1] if lines else ""}
    wall = time.perf_counter() - t0
    # verifier/docs/output.md: exit 0 + YES accepts; exit 1 + "NO: <name>" rejects; 2, 5, 14, 15 are
    # no verdict and are counted under "neither".
    accepted = sorted(v for v, r in results.items() if r["exit"] == 0 and r["last"] == "YES")
    rejected = sorted(v for v, r in results.items() if r["exit"] == 1 and r["last"].startswith("NO: "))
    other = sorted(set(results) - set(accepted) - set(rejected))
    exits = {}
    for r in results.values():
        exits[str(r["exit"])] = exits.get(str(r["exit"]), 0) + 1
    last_kinds = {}
    for v, r in results.items():
        if v != yv:
            last_kinds[r["last"][:80]] = last_kinds.get(r["last"][:80], 0) + 1
    correct = (accepted == [yv]) and len(rejected) == 511
    out = {"stored_y": yv, "candidates": 512, "jobs": jobs, "wall_s": round(wall, 1), "accepted": accepted,
           "rejected_count": len(rejected), "neither": other, "exit_codes": exits,
           "last_line_of_rejections": last_kinds, "correct_verdicts": (1 if yv in accepted else 0) + len([v for v in rejected if v != yv]),
           "pass": correct}
    write(work, "ysweep", out)
    return 0 if correct else 1


def step_tools(src: Path, work: Path) -> int:
    fp = work / "FlashProve"
    tools = work / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    for f in ("cp_ref.cpp", "opentrace.c"):
        shutil.copy(src / f, tools / f)
    vsrc = fp / "verifier" / "src"
    cmd_ref = ["g++", "-std=c++17", "-O2", "-fno-ipa-modref", "-pthread", "-Wall", "-Wextra", "-DDIGEST_WORDS=8",
               "-DBLK_FIELD=2", "-DBLK_HASH=1", "-I", ".", "-I", "../../blocks", "-I", "../../prover",
               str(tools / "cp_ref.cpp"), "-o", str(tools / "cp_ref")]
    cmd_tr = ["gcc", "-O2", "-Wall", "-Wextra", "-o", str(tools / "opentrace"), str(tools / "opentrace.c")]
    rec = {"cp_ref": measured(cmd_ref, vsrc), "opentrace": measured(cmd_tr, tools)}
    for k in ("cp_ref", "opentrace"):
        exe = tools / k
        rec[k]["sha256"] = hashlib.sha256(exe.read_bytes()).hexdigest() if exe.exists() else None
        rec[k]["source_sha256"] = hashlib.sha256((tools / ("cp_ref.cpp" if k == "cp_ref" else "opentrace.c")).read_bytes()).hexdigest()
    write(work, "tools", rec)
    return 0 if rec["cp_ref"]["exit"] == 0 and rec["opentrace"]["exit"] == 0 else 1


WEIGHTY = (".safetensors", ".gguf", ".pt", ".pth", ".ckpt", ".onnx", ".npz", ".npy", ".h5")


def step_trace(work: Path, exe: Path, case: Path) -> int:
    """case holds commit.txt, request.txt, claimed.txt, proof/meta.txt, proof/mult.bin and nothing else."""
    tr = work / "trace"
    if tr.exists():
        shutil.rmtree(tr)
    tr.mkdir()
    run_dir = tr / "run"
    shutil.copytree(case, run_dir)
    listing = sorted(str(p.relative_to(run_dir)) for p in run_dir.rglob("*"))
    commit = (run_dir / "commit.txt").read_text().strip()
    env = {"PATH": "/usr/bin:/bin", "CUDA_VISIBLE_DEVICES": "", "HOME": str(tr), "LC_ALL": "C"}
    cmd = [str(work / "tools" / "opentrace"), str(tr / "opentrace.jsonl"), "--", str(exe), "verify", commit,
           "request.txt", "claimed.txt", "proof"]
    r = measured(cmd, run_dir, env=env)
    events = []
    footer = None
    for line in (tr / "opentrace.jsonl").read_text().splitlines():
        o = json.loads(line)
        if "syscall" in o:
            events.append(o)
        else:
            footer = o
    opened = [e for e in events if e["syscall"] not in ("execve", "execveat")]
    paths = sorted({e["resolved"] for e in opened})
    ok_paths = sorted({e["resolved"] for e in opened if e["ret"] >= 0})
    weight_like = [p for p in paths if p.lower().endswith(WEIGHTY) or "/model" in p.lower() or "weight" in p.lower()]
    gpu_like = [p for p in paths if p.startswith(("/dev/nvidia", "/dev/dxg", "/dev/dri", "/dev/kfd")) or "libcuda" in p
                or "libnvidia" in p or "/usr/lib/wsl" in p]
    in_case = sorted(p for p in ok_paths if p.startswith(str(run_dir)))
    summary = {
        "command": "opentrace trace.jsonl -- cvf-lookup verify <commit> request.txt claimed.txt proof",
        "env": env, "case_listing_before_run": listing, "result": r, "events": len(events), "footer": footer,
        "execs": [e["resolved"] for e in events if e["syscall"] in ("execve", "execveat")],
        "paths_opened_ok": [p.replace(str(run_dir), "<case>") for p in ok_paths],
        "paths_attempted_failed": sorted({e["resolved"].replace(str(run_dir), "<case>") for e in opened if e["ret"] < 0}),
        "case_files_opened": [p.replace(str(run_dir), "<case>") for p in in_case],
        "weight_like_paths": weight_like, "gpu_device_or_driver_paths": gpu_like,
        "exe_sha256": hashlib.sha256(exe.read_bytes()).hexdigest(), "env_record": env_record(),
        "pass": r["exit"] == 0 and r["last_lines"][-1] == "YES" and not weight_like and not gpu_like,
    }
    write(work, "trace", summary)
    return 0 if summary["pass"] else 1


def step_tracectl(work: Path, exe: Path) -> int:
    """Positive control of the tracer and of the weight-file filter: a run that writes the model file
    (cvf-lookup dump-table) and one that reads it (cat) must both show up as weight-like opens."""
    d = work / "tracectl"
    if d.exists():
        shutil.rmtree(d)
    (d / "model").mkdir(parents=True)
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": str(d)}
    ot = str(work / "tools" / "opentrace")
    runs = {
        "write_model": [ot, str(d / "write.jsonl"), "--", str(exe), "dump-table", "model/hswish_q88.safetensors"],
        "read_model": [ot, str(d / "read.jsonl"), "--", "/bin/sh", "-c", "cat model/hswish_q88.safetensors > /dev/null"],
    }
    out = {}
    ok = True
    for name, cmd in runs.items():
        r = measured(cmd, d, env=env)
        log = d / ("write.jsonl" if name == "write_model" else "read.jsonl")
        events = [json.loads(x) for x in log.read_text().splitlines()]
        opened = [e for e in events if e.get("syscall") not in (None, "execve", "execveat")]
        hits = sorted({e["resolved"] for e in opened if e["resolved"].lower().endswith(WEIGHTY) and e["ret"] >= 0})
        out[name] = {"exit": r["exit"], "weight_like_opens": [h.replace(str(d), "<dir>") for h in hits],
                     "events": len(events) - 1}
        ok &= r["exit"] == 0 and len(hits) == 1
    out["model_sha256"] = hashlib.sha256((d / "model" / "hswish_q88.safetensors").read_bytes()).hexdigest()
    out["pass"] = ok
    write(work, "tracectl", out)
    return 0 if ok else 1


def main() -> int:
    a = sys.argv[1:]
    if a[:1] == ["tracectl"] and len(a) == 3:
        return step_tracectl(Path(a[1]), Path(a[2]))
    if a[:1] == ["build"] and len(a) == 3:
        return step_build(Path(a[1]), Path(a[2]))
    if a[:1] == ["example"] and len(a) == 2:
        return step_example(Path(a[1]))
    if a[:1] == ["ysweep"] and len(a) == 3:
        return step_ysweep(Path(a[1]), int(a[2]))
    if a[:1] == ["tools"] and len(a) == 3:
        return step_tools(Path(a[1]), Path(a[2]))
    if a[:1] == ["trace"] and len(a) == 4:
        return step_trace(Path(a[1]), Path(a[2]), Path(a[3]))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
