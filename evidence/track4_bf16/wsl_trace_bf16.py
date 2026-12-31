"""No-weights trace of `cvf-bf16 verify` on Linux (WSL2), Phase 4 Step 4.1. python3, stdlib only.

    python3 wsl_trace_bf16.py trace    WORK OPENTRACE CVF_BF16 CASE   verify under opentrace, no model on disk
    python3 wsl_trace_bf16.py tracectl WORK OPENTRACE CVF_BF16        positive control: the tracer sees the
                                                                      model file written and read

The method is bridge/wsl_bridge.py's step_trace / step_tracectl (same tracer, same filters, same
environment), for cvf-bf16's file names. CASE holds commit.txt, request.bin, claimed.bin,
proof/meta.bin, proof/mult.bin and nothing else. Writes WORK/logs/<step>.json.

With CVF_BF16_FN=exp or sigmoid (Phase 4, Priority A), cos or sin (Phase 18) in the environment, the verifier
call is `cvf-bf16 verify-fn FN` and the control writes the model with `dump-table-fn FN`; unset,
it is the Step 4.1 SiLU run unchanged.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wsl_bridge import WEIGHTY, env_record, measured, write  # noqa: E402  (copied next to this file)

GPUISH = ("/dev/nvidia", "/dev/dxg", "/dev/dri", "/dev/kfd")
PINNEDS = {"silu": "141dd7093219d834ad26b47616bf3cb7c5205f9949370d075305e2aeef6a3146",
           "exp": "32dba5d43cb6dd12370549d0a319cf7b8e1ec6f03a123692228ef203cd4ce0b1",
           "sigmoid": "55256ef37ee868474b03a992a6c1a29e8546f3734e6e9ef6780243a0994af3c3",
           "cos": "ee823fe3de668243ab12d50cada6744af2a90d6cddcc80682bd69a37952c2916",
           "sin": "68796bb5bbcbff222f135386dbba3f75cbc0820e610379a03de6c7d6558992bb"}
FN = os.environ.get("CVF_BF16_FN", "silu")
if FN not in PINNEDS:
    raise SystemExit(f"CVF_BF16_FN must be one of {sorted(PINNEDS)}")
VERIFY = ["verify"] if FN == "silu" else ["verify-fn", FN]
DUMP = ["dump-table"] if FN == "silu" else ["dump-table-fn", FN]
MODEL = f"model/{FN}_bf16_table.safetensors"


def step_trace(work: Path, ot: Path, exe: Path, case: Path) -> int:
    tr = work / "trace"
    if tr.exists():
        shutil.rmtree(tr)
    tr.mkdir(parents=True)
    run_dir = tr / "run"
    shutil.copytree(case, run_dir)
    listing = sorted(str(p.relative_to(run_dir)) for p in run_dir.rglob("*"))
    commit = (run_dir / "commit.txt").read_text().strip()
    env = {"PATH": "/usr/bin:/bin", "CUDA_VISIBLE_DEVICES": "", "HOME": str(tr), "LC_ALL": "C"}
    cmd = [str(ot), str(tr / "opentrace.jsonl"), "--", str(exe), *VERIFY, commit,
           "request.bin", "claimed.bin", "proof"]
    r = measured(cmd, run_dir, env=env)
    events, footer = [], None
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
    gpu_like = [p for p in paths if p.startswith(GPUISH) or "libcuda" in p or "libnvidia" in p or "/usr/lib/wsl" in p]
    in_case = sorted(p for p in ok_paths if p.startswith(str(run_dir)))
    expected_case = sorted(str(run_dir / f) for f in ("request.bin", "claimed.bin", "proof/meta.bin", "proof/mult.bin"))
    summary = {
        "command": f"opentrace trace.jsonl -- cvf-bf16 {' '.join(VERIFY)} <commit> request.bin claimed.bin proof",
        "env": env, "case_listing_before_run": listing, "result": r, "events": len(events), "footer": footer,
        "execs": [e["resolved"] for e in events if e["syscall"] in ("execve", "execveat")],
        "paths_opened_ok": [p.replace(str(run_dir), "<case>") for p in ok_paths],
        "paths_attempted_failed": sorted({e["resolved"].replace(str(run_dir), "<case>") for e in opened if e["ret"] < 0}),
        "case_files_opened": [p.replace(str(run_dir), "<case>") for p in in_case],
        "case_files_opened_are_exactly_the_four_inputs": in_case == expected_case,
        "weight_like_paths": weight_like, "gpu_device_or_driver_paths": gpu_like,
        "exe_sha256": hashlib.sha256(exe.read_bytes()).hexdigest(),
        "env_record": env_record(),
        "pass": r["exit"] == 0 and r["last_lines"][-1] == "YES" and not weight_like and not gpu_like
        and in_case == expected_case,
    }
    write(work, "trace", summary)
    return 0 if summary["pass"] else 1


def step_tracectl(work: Path, ot: Path, exe: Path) -> int:
    d = work / "tracectl"
    if d.exists():
        shutil.rmtree(d)
    (d / "model").mkdir(parents=True)
    env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": str(d), "CUDA_VISIBLE_DEVICES": ""}
    runs = {
        "write_model": [str(ot), str(d / "write.jsonl"), "--", str(exe), *DUMP, MODEL],
        "read_model": [str(ot), str(d / "read.jsonl"), "--", "/bin/sh", "-c", f"cat {MODEL} > /dev/null"],
    }
    out: dict = {}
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
    out["model_sha256"] = hashlib.sha256((d / MODEL).read_bytes()).hexdigest()
    out["model_sha256_is_pinned"] = out["model_sha256"] == PINNEDS[FN]
    ok &= out["model_sha256_is_pinned"]
    out["pass"] = ok
    write(work, "tracectl", out)
    return 0 if ok else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["trace"] and len(a) == 5:
        sys.exit(step_trace(Path(a[1]), Path(a[2]), Path(a[3]), Path(a[4])))
    if a[:1] == ["tracectl"] and len(a) == 4:
        sys.exit(step_tracectl(Path(a[1]), Path(a[2]), Path(a[3])))
    print(__doc__)
    sys.exit(2)
