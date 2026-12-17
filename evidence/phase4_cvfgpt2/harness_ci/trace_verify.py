"""Verify without weights, traced (RFC-0018 CH-4's question, asked of cvf-gpt2 directly; CLAUDE.md rule 5).

On the tiny model of tests/tinymodel.py: commit, then `prove` traced as the positive control (the tracer must see
the model files opened), then an honest `verify` traced twice, by opentrace (ptrace: every open-like and exec-like
call of the process tree) and by strace with the harness's own CH-4 arguments. verify runs with no model folder
(IPROOFS_MODELS names a folder that does not exist) and CUDA_VISIBLE_DEVICES="". The check: the verdict is accept,
no opened path lies under the model folder or has a model file's name, and no GPU device node is opened.

    python3 trace_verify.py SYSTEM_DIR WORK OPENTRACE OUT_JSON      (python3 with numpy; Linux)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

GPU = re.compile(r"^/dev/(nvidia|dxg|dri|kfd)")
STRACE = ["strace", "-f", "-y", "--seccomp-bpf", "-e", "trace=open,openat,openat2", "-o"]  # iproofs CH-4


def call(entry: Path, sub: str, io: Path, job: dict, models: Path, wrap: list[str] | None = None) -> dict:
    full = {"schema": "adapter-job/1", "contract": "adapter/1", "subcommand": sub, "run_id": "trace",
            "workload": {"id": "l1-gpt2-p512-o512", "version": 1}, "control": False,
            "shape": {"prompt_tokens": 9, "output_tokens": 6, "batch_size": 1, "batches_per_session": 1,
                      "context_window": 64}, **job}
    (io / "job.json").write_text(json.dumps(full))
    env = {k: v for k, v in os.environ.items() if not k.startswith("IPROOFS_")}
    env.update({"IPROOFS_IO": str(io), "IPROOFS_MODELS": str(models), "CUDA_VISIBLE_DEVICES": ""})
    r = subprocess.run([*(wrap or []), sys.executable, str(entry), sub, "/io/job.json", "/io/out.json"], env=env,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"{sub} failed ({r.returncode}): {r.stderr[-1500:]}")
    return json.loads((io / "out.json").read_text())


def opened_opentrace(path: Path) -> list[str]:
    out = []
    for line in path.read_text().splitlines():
        e = json.loads(line)
        if not e.get("syscall", "").startswith("exec"):
            out.append(e.get("resolved") or e.get("path") or "")
    return out


def opened_strace(path: Path) -> list[str]:
    out = []
    for line in path.read_text().splitlines():
        m = re.search(r'open(?:at2?)?\((?:[^,]*, )?"([^"]*)"', line)
        if m:
            out.append(m.group(1))
    return out


def judge(paths: list[str], model_dir: Path, model_names: set[str]) -> dict:
    md = str(model_dir.resolve())
    under = sorted({p for p in paths if p.startswith(md)})
    named = sorted({p for p in paths if Path(p).name in model_names})
    gpu = sorted({p for p in paths if GPU.match(p)})
    return {"opens": len(paths), "distinct": len(set(paths)), "under_model_dir": under, "model_file_names": named,
            "gpu_devices": gpu}


def main(argv: list[str]) -> int:
    system, work, opentrace, out = Path(argv[0]), Path(argv[1]), Path(argv[2]), Path(argv[3])
    sys.path.insert(0, str(system / "tests"))
    import tinymodel  # noqa: PLC0415
    if work.exists():
        shutil.rmtree(work)
    io = work / "io"
    io.mkdir(parents=True)
    models = tinymodel.make(work / "models")
    names = {p.name for p in models.iterdir()}
    entry = system / "entrypoint"
    prompt = [5, 17, 3, 44, 90, 12, 7, 7, 1]
    (io / "prompts.jsonl").write_text(json.dumps(prompt) + "\n")
    c = call(entry, "commit", io, {"model_dir": "/models"}, models)
    p = call(entry, "prove", io, {"model_dir": "/models", "commitment_id": c["commitment_id"],
                                  "prover_files": c["prover_files"], "prompts_file": "/io/prompts.jsonl",
                                  "batch_size": 1, "batches": 1}, models,
             wrap=[str(opentrace), str(work / "trace-prove.jsonl"), "--"])
    reply = p["proofs"][0]["claimed_output"]
    vjob = {"commitment_id": c["commitment_id"], "verifier_files": ["/io/state/vk.json", "/io/state/vk_params.bin"],
            "request": prompt, "claimed_output": reply, "proof_dir": "/io/proofs/" + p["proofs"][0]["proof_id"]}
    absent = work / "no-models-here"
    v1 = call(entry, "verify", io, vjob, absent, wrap=[str(opentrace), str(work / "trace-verify.jsonl"), "--"])
    v2 = call(entry, "verify", io, vjob, absent, wrap=[*STRACE, str(work / "strace-verify.txt")])
    res = {"schema": "cvf-gpt2-verify-trace/1", "model_files": sorted(names),
           "prove_positive_control": judge(opened_opentrace(work / "trace-prove.jsonl"), models, names),
           "verify_opentrace": {"verdict": v1["verdict"], **judge(opened_opentrace(work / "trace-verify.jsonl"),
                                                                   models, names)},
           "verify_strace": {"verdict": v2["verdict"], **judge(opened_strace(work / "strace-verify.txt"),
                                                                models, names)}}
    pc = res["prove_positive_control"]
    res["pass"] = (bool(pc["under_model_dir"]) and all(
        res[k]["verdict"] == "accept" and not res[k]["under_model_dir"] and not res[k]["model_file_names"]
        and not res[k]["gpu_devices"] for k in ("verify_opentrace", "verify_strace")))
    md = str(models.resolve())
    text = json.dumps(res, indent=1, sort_keys=True).replace(md, "<MODELS>").replace(str(work.resolve()), "<WORK>")
    out.write_text(text + "\n")
    print(json.dumps({"pass": res["pass"], "prove_opens_under_models": len(pc["under_model_dir"]),
                      "verify_opens": [res["verify_opentrace"]["distinct"], res["verify_strace"]["distinct"]]}))
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
