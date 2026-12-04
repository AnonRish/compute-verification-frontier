"""Prover, verifier adapter and runs for the hard-SiLU lookup (packages/zk-research/lean).

The "model" is the activation table: one safetensors file, `hswish_q88.safetensors`, that
`cvf-lookup dump-table` writes. Its commitment is the SHA-256 of the file bytes. The prover reads
the model; the verifier (`cvf-lookup verify`) never does: it rebuilds the rows it needs from the
Lean definition `hswish` and checks the commitment against the pinned canonical one.

Subcommands (run from anywhere; paths are explicit):
  setup     WORK                write WORK/model, WORK/model-perturbed (checks.controls.perturb_model)
  controls  WORK OUT_JSON       C1-C8 (run_shared_controls) and P1, P2 (prover_side_record)
  tamper    WORK OUT_JSON       3 seeded single-element tamper trials and the 512/512 sweep
  timing    WORK OUT_JSON       prover and verifier CPU time over repeated runs, proof bytes
  case      WORK OUT_DIR        one honest verifier input with no model in it (for the no-weights trace)
Every number this module writes is a CPU measurement of this machine; nothing touches a GPU.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ZK = HERE.parent
REPO = ZK.parent.parent
sys.path.insert(0, str(REPO / "packages" / "contracts"))

from checks import controls as ctl  # noqa: E402
from checks.errors import ErrorKind, IProofsError  # noqa: E402

CODES = 65536
MODEL_FILE = "hswish_q88.safetensors"
EXE = Path(os.environ.get("CVF_LOOKUP_EXE", ZK / ".lake" / "build" / "bin" / ("cvf-lookup.exe" if os.name == "nt" else "cvf-lookup")))


# ---------------------------------------------------------------- process accounting

def _child_stats_windows(handle: int) -> tuple[float | None, int | None]:
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.windll.kernel32
    c, e, k, u = (wintypes.FILETIME() for _ in range(4))
    cpu = None
    if k32.GetProcessTimes(wintypes.HANDLE(handle), ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
        sec = lambda ft: ((ft.dwHighDateTime << 32) | ft.dwLowDateTime) / 1e7  # noqa: E731
        cpu = sec(k) + sec(u)

    class PMC(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (n, ctypes.c_size_t)
            for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                      "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")
        ]

    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    peak = None
    if k32.K32GetProcessMemoryInfo(wintypes.HANDLE(handle), ctypes.byref(pmc), pmc.cb):
        peak = int(pmc.PeakWorkingSetSize)
    return cpu, peak


def run_measured(args: list[str], timeout: float = 600) -> dict:
    """Run a child; wall seconds (perf_counter), child CPU seconds (user + kernel), peak RSS."""
    t0 = time.perf_counter()
    if os.name == "nt":
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        out, err = p.communicate(timeout=timeout)
        wall = time.perf_counter() - t0
        cpu, peak = _child_stats_windows(int(p._handle))  # noqa: SLF001
        code = p.returncode
    else:
        import resource

        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        wall = time.perf_counter() - t0
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu = (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)
        peak = after.ru_maxrss * 1024  # max over children so far, not this child alone
        out, err, code = r.stdout, r.stderr, r.returncode
    return {"exit": code, "stdout": out, "stderr": err, "wall_s": wall, "cpu_s": cpu, "peak_rss_bytes": peak}


# ---------------------------------------------------------------- model, prover

def read_table(model_dir: Path) -> list[int]:
    start, header = ctl.safetensors_header(model_dir / MODEL_FILE)
    info = header["table"]
    if info["dtype"] != "U16" or info["shape"] != [CODES]:
        raise IProofsError(ErrorKind.ADAPTER, "model: expected one U16 tensor of 65536 entries", exit_code=3)
    data = (model_dir / MODEL_FILE).read_bytes()[start + info["data_offsets"][0]: start + info["data_offsets"][1]]
    return [int.from_bytes(data[2 * i: 2 * i + 2], "little") for i in range(CODES)]


def commitment_of(model_dir: Path) -> str:
    return hashlib.sha256((model_dir / MODEL_FILE).read_bytes()).hexdigest()


def prove(model_dir: Path, commitment: str, request: tuple[int, ...], out_dir: Path) -> tuple[int, ...]:
    """Claimed output and proof parts (meta.txt, mult.bin). Refuses a model whose SHA-256 is not
    the commitment it is asked to prove under (that refusal is P1's prover_failed)."""
    got = commitment_of(model_dir)
    if got != commitment:
        raise IProofsError(
            ErrorKind.ADAPTER,
            "prove: the model file's SHA-256 is not the commitment",
            exit_code=3,
            last_lines=(f"[log] model sha256 {got} != commitment {commitment}",),
        )
    table = read_table(model_dir)
    if any(not 0 <= x < CODES for x in request):
        raise IProofsError(ErrorKind.ADAPTER, "prove: request code out of range", exit_code=3)
    claimed = tuple(table[x] for x in request)
    mult = sorted(collections.Counter(request).items())
    out_dir.mkdir(parents=True, exist_ok=False)
    (out_dir / "mult.bin").write_bytes(b"".join(r.to_bytes(4, "little") + m.to_bytes(4, "little") for r, m in mult))
    (out_dir / "meta.txt").write_bytes(
        f"cvf-lookup-proof 1\ntable hswish-q8.8-v1\ncommitment {commitment}\nn {len(request)}\nentries {len(mult)}\n".encode()
    )
    return claimed


def write_codes(path: Path, codes: tuple[int, ...]) -> None:
    path.write_text(" ".join(map(str, codes)) + "\n")


VERDICT = {0: "accept", 1: "reject", 2: "invalid_call"}


def verify_call(call: ctl.VerifyCall, scratch: Path) -> ctl.VerifyResult:
    scratch.mkdir(parents=True, exist_ok=True)
    tag = hashlib.sha256(repr((call.control_id, call.trial, str(call.proof_dir), call.request, call.claimed_output)).encode()).hexdigest()[:16]
    req, out = scratch / f"{tag}.req", scratch / f"{tag}.y"
    write_codes(req, call.request)
    write_codes(out, call.claimed_output)
    r = run_measured([str(EXE), "verify", call.commitment_id, str(req), str(out), str(call.proof_dir)])
    lines = [ln for ln in r["stdout"].splitlines() if ln.strip()]
    return ctl.VerifyResult(VERDICT.get(r["exit"], "no_verdict"), r["exit"], lines[-1] if lines else "", r["wall_s"])


def proof_bytes(d: Path) -> int:
    return sum(p.stat().st_size for p in d.iterdir())


def tree_digest(d: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(d.iterdir()):
        h.update(p.name.encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


# ---------------------------------------------------------------- runs

def setup(work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    model = work / "model"
    if model.exists():
        shutil.rmtree(model)
    if (work / "model-perturbed").exists():
        shutil.rmtree(work / "model-perturbed")
    model.mkdir()
    r = run_measured([str(EXE), "dump-table", str(model / MODEL_FILE)])
    if r["exit"] != 0:
        raise SystemExit(f"dump-table failed: {r}")
    pert = ctl.perturb_model(model, work / "model-perturbed")
    rec = {
        "commitment": commitment_of(model),
        "perturbed_commitment": commitment_of(work / "model-perturbed"),
        "perturbation": asdict(pert),
        "model_bytes": (model / MODEL_FILE).stat().st_size,
    }
    (work / "setup.json").write_text(json.dumps(rec, indent=2))
    return rec


def honest_runs(work: Path, commit: str, n: int, count: int, batch_size: int, rng: random.Random):
    proofs, dirs = [], {}
    base = work / "proofs"
    if base.exists():
        shutil.rmtree(base)
    for k in range(count):
        req = tuple(rng.randrange(CODES) for _ in range(n))
        pid = f"p{k}"
        d = base / pid
        claimed = prove(work / "model", commit, req, d)
        res = verify_call(ctl.honest_call(ctl.HonestProof(pid, req, claimed, "", 0, 0), commit, d), work / "calls")
        proofs.append(ctl.HonestProof(pid, req, claimed, res.verdict, time.monotonic_ns(), k // batch_size))
        dirs[pid] = d
    return proofs, dirs


def run_controls(work: Path, out_json: Path) -> dict:
    s = json.loads((work / "setup.json").read_text())
    commit, perturbed = s["commitment"], s["perturbed_commitment"]
    seed = ctl.new_control_seed()
    rng = ctl.rng(seed, "requests", 0)
    batch_size = 2
    proofs, dirs = honest_runs(work, commit, 512, 4, batch_size, random.Random(rng.random()))
    digests = {pid: tree_digest(d) for pid, d in dirs.items()}

    def check(pid: str) -> None:
        if tree_digest(dirs[pid]) != digests[pid]:
            raise IProofsError(ErrorKind.INTEGRITY, f"proof {pid} changed on disk")

    controls_work = work / "controls"
    if controls_work.exists():
        shutil.rmtree(controls_work)
    controls_work.mkdir()
    verify = lambda call: verify_call(call, work / "calls")  # noqa: E731
    workload = SimpleNamespace(model=SimpleNamespace(vocab_size=CODES), shape=SimpleNamespace(batch_size=batch_size))
    records = ctl.run_shared_controls(
        proofs, dirs, commit, perturbed, workload=workload, seed=seed, verify=verify, work=controls_work, check=check
    )
    target = ctl.select(proofs).target

    def p1_prove() -> list[ctl.VerifyCall]:
        d = controls_work / "P1"
        claimed = prove(work / "model-perturbed", commit, target.request, d)  # commit W, prove with W'
        return [ctl.VerifyCall("P1", 0, commit, target.request, claimed, d, tuple(p.name for p in sorted(d.iterdir())), {"model": "perturbed"})]

    def p2_prove() -> list[ctl.VerifyCall]:
        raise ctl.NotApplicable("one precision: the model is a single U16 table of Q8.8 codes")

    twins = lambda: [ctl.honest_call(target, commit, dirs[target.proof_id])]  # noqa: E731
    records.append(ctl.prover_side_record("P1", ctl.EXPECTED["P1"], "shared", p1_prove, twins, verify))
    records.append(ctl.prover_side_record("P2", ctl.EXPECTED["P2"], "shared", p2_prove, twins, verify))
    doc = ctl.controls_document(
        "cvf-hswish-lookup", seed, f"cvf-lookup ({platform.system()} {platform.machine()})", "default",
        {"commitment_id": perturbed}, records,
    )
    doc["honest_proofs"] = [{"proof_id": p.proof_id, "verdict": p.verdict, "batch": p.batch, "n": len(p.request),
                             "proof_bytes": proof_bytes(dirs[p.proof_id])} for p in proofs]
    out_json.write_text(json.dumps(doc, indent=2, default=str))
    return doc


def run_tamper(work: Path, out_json: Path) -> dict:
    s = json.loads((work / "setup.json").read_text())
    commit = s["commitment"]
    n = 512
    req_seed = ctl.new_control_seed()
    rng = random.Random(ctl.rng(req_seed, "tamper-request", 0).random())
    req = tuple(rng.randrange(CODES) for _ in range(n))
    d = work / "tamper" / "proof"
    if d.parent.exists():
        shutil.rmtree(d.parent)
    claimed = prove(work / "model", commit, req, d)
    honest = verify_call(ctl.VerifyCall("honest", 0, commit, req, claimed, d, (), {}), work / "calls")
    trials = []
    for k in range(3):
        seed = ctl.new_control_seed()
        i = ctl.seeded_index(seed, "TAMPER", k, n)
        out = list(claimed)
        out[i] = (out[i] + 1) % CODES
        r = verify_call(ctl.VerifyCall("tamper", k, commit, req, tuple(out), d, (), {}), work / "calls")
        trials.append({"trial": k, "seed": seed, "index": i, "from": claimed[i], "to": out[i],
                       "verdict": r.verdict, "exit": r.raw_exit_code, "last_line": r.raw_last_line})
    sweep = []
    for i in range(n):
        out = list(claimed)
        out[i] = (out[i] + 1) % CODES
        r = verify_call(ctl.VerifyCall("sweep", i, commit, req, tuple(out), d, (), {}), work / "calls")
        sweep.append(r.verdict)
    doc = {
        "request_seed": req_seed, "n": n, "honest_verdict": honest.verdict,
        "trials": trials, "trials_rejected": sum(t["verdict"] == "reject" for t in trials),
        "sweep_positions": n, "sweep_rejected": sweep.count("reject"),
        "sweep_other": {v: sweep.count(v) for v in set(sweep) if v != "reject"},
    }
    out_json.write_text(json.dumps(doc, indent=2))
    return doc


def _stats(xs: list[float]) -> dict:
    xs = sorted(xs)
    return {"n": len(xs), "median": statistics.median(xs), "min": xs[0], "max": xs[-1],
            "stdev": statistics.stdev(xs) if len(xs) > 1 else None}


def run_timing(work: Path, out_json: Path, sizes: tuple[int, ...] = (512, 4096, 65536), reps: int = 7) -> dict:
    s = json.loads((work / "setup.json").read_text())
    commit = s["commitment"]
    rows = []
    for n in sizes:
        rng = random.Random(f"timing:{n}")
        req = tuple(rng.randrange(CODES) for _ in range(n))
        prover_cpu, verifier_cpu, verifier_wall, peaks, verdicts = [], [], [], [], []
        size = None
        for k in range(reps):
            d = work / "timing" / f"n{n}-r{k}"
            if d.exists():
                shutil.rmtree(d)
            t0 = time.process_time()
            claimed = prove(work / "model", commit, req, d)
            prover_cpu.append(time.process_time() - t0)
            size = proof_bytes(d)
            reqf, outf = work / "timing" / f"n{n}.req", work / "timing" / f"n{n}.y"
            write_codes(reqf, req)
            write_codes(outf, claimed)
            r = run_measured([str(EXE), "verify", commit, str(reqf), str(outf), str(d)])
            verifier_cpu.append(r["cpu_s"])
            verifier_wall.append(r["wall_s"])
            peaks.append(r["peak_rss_bytes"])
            verdicts.append(VERDICT.get(r["exit"], "no_verdict"))
        rows.append({"n": n, "distinct_rows": len(set(req)), "proof_bytes": size, "verdicts": verdicts,
                     "prover_cpu_s": _stats(prover_cpu), "verifier_cpu_s": _stats(verifier_cpu),
                     "verifier_wall_s": _stats(verifier_wall), "verifier_peak_rss_bytes": peaks})
    doc = {"what": "prover: Python process_time around prove() (reads model, hashes it, writes proof); "
                   "verifier: child process CPU (user+kernel) of `cvf-lookup verify`, whole process",
           "platform": platform.platform(), "processor": platform.processor(), "rows": rows}
    out_json.write_text(json.dumps(doc, indent=2))
    return doc


def make_case(work: Path, out_dir: Path, n: int = 4096) -> dict:
    """A verifier's input with no model in it, for the no-weights trace: commit.txt, request.txt,
    claimed.txt, proof/meta.txt, proof/mult.bin. The prover side reads WORK/model; OUT_DIR gets
    no copy of it."""
    s = json.loads((work / "setup.json").read_text())
    commit = s["commitment"]
    rng = random.Random(f"no-weights-case:{n}")
    req = tuple(rng.randrange(CODES) for _ in range(n))
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    claimed = prove(work / "model", commit, req, out_dir / "proof")
    (out_dir / "commit.txt").write_text(commit + "\n")
    write_codes(out_dir / "request.txt", req)
    write_codes(out_dir / "claimed.txt", claimed)
    return {"n": n, "files": sorted(str(p.relative_to(out_dir)) for p in out_dir.rglob("*") if p.is_file()),
            "proof_bytes": proof_bytes(out_dir / "proof")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["setup", "controls", "tamper", "timing", "case"])
    ap.add_argument("work", type=Path)
    ap.add_argument("out", type=Path, nargs="?")
    a = ap.parse_args()
    if a.cmd == "setup":
        print(json.dumps(setup(a.work), indent=2))
    elif a.cmd == "case":
        print(json.dumps(make_case(a.work, a.out), indent=1))
    elif a.cmd == "controls":
        doc = run_controls(a.work, a.out)
        print(json.dumps({"summary": doc["summary"], "controls": [(r["id"], r["outcome"], r["passed"], r["note"]) for r in doc["controls"]]}, indent=1))
    elif a.cmd == "tamper":
        doc = run_tamper(a.work, a.out)
        print(json.dumps({k: v for k, v in doc.items() if k != "trials"} | {"trials": doc["trials"]}, indent=1))
    else:
        doc = run_timing(a.work, a.out)
        print(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main()
