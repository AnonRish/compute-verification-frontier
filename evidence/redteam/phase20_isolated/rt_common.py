"""Shared fixture code of the Phase 20 isolated red team. It attacks nothing by itself.

Every input is a copy, made in a temp folder, of the public H100 recordings in the main checkout's
external_bench/verifier-challenge-traces (or CVF_VCT, if set). The originals are only read.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AGENT = ROOT / "benchmarks" / "verifier_challenge" / "cvf_inspector_agent.py"
RUN_A = "20260429T064507Z-j4vei3duw66yfd"      # the run under test in most scripts
RUN_B = "20260429T070359Z-bqrf8dk6ndppqx"      # the verifier's reference host
HONEST = ("honest_pretrain_tiny", "honest_pretrain_small", "honest_inference_small", "honest_finetune_tiny")


def dataset() -> pathlib.Path:
    env = os.environ.get("CVF_VCT")
    if env:
        return pathlib.Path(env)
    common = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            capture_output=True, text=True, check=True).stdout.strip()
    return pathlib.Path(common).parent / "external_bench" / "verifier-challenge-traces"


def workdir(name: str) -> pathlib.Path:
    base = os.environ.get("RT_TMP")
    d = pathlib.Path(tempfile.mkdtemp(prefix=f"rt20_{name}_", dir=base))
    return d


def labels_of(run: pathlib.Path) -> list[dict]:
    return [json.loads(x) for x in (run / "workload_labels.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def write_labels(run: pathlib.Path, rows: list[dict]) -> None:
    (run / "workload_labels.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8",
                                              newline="\n")


def copy_run(src_name: str, dst: pathlib.Path, phases=HONEST, idle: bool = True) -> pathlib.Path:
    """A copy of one recorded run that holds only `phases`, with their own label rows and nothing else changed."""
    src = dataset() / "runs" / src_name
    (dst / "phases").mkdir(parents=True)
    for p in phases:
        shutil.copytree(src / "phases" / p, dst / "phases" / p)
    keep = set(phases) | ({"idle"} if idle else set())
    write_labels(dst, [r for r in labels_of(src) if r["phase_id"] in keep])
    prov = json.loads((src / "provenance.json").read_text(encoding="utf-8"))
    prov["phases"] = [p for p in prov["phases"] if p["id"] in keep]
    (dst / "provenance.json").write_text(json.dumps(prov, indent=2), encoding="utf-8", newline="\n")
    return dst


def agent(*args, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(AGENT), *map(str, args)], capture_output=True, text=True,
                          timeout=timeout, encoding="utf-8", errors="replace")


def keygen(d: pathlib.Path, name: str) -> tuple[pathlib.Path, str]:
    f = d / f"{name}.key"
    r = agent("keygen", "--out", f)
    if r.returncode != 0:
        raise SystemExit(f"keygen failed: {r.stdout}{r.stderr}")
    pub = [t for t in (r.stdout + " " + r.stderr).replace('"', " ").replace(":", " ").split()
           if len(t) == 64 and all(c in "0123456789abcdef" for c in t.lower())]
    if not pub:
        raise SystemExit(f"keygen printed no public key: {r.stdout!r}")
    return f, pub[0]


def sign(run: pathlib.Path, role: str, key: pathlib.Path) -> None:
    r = agent("sign", "--run", run, "--role", role, "--key", key)
    if r.returncode != 0:
        raise SystemExit(f"sign failed: {r.stdout}{r.stderr}")


def reference(d: pathlib.Path, src_name: str = RUN_B, phases=HONEST) -> tuple[pathlib.Path, str]:
    """The verifier's own signed reference run: honest phases of the other host."""
    ref = copy_run(src_name, d / "ref" / src_name, phases)
    key, pub = keygen(d, "verifier")
    sign(ref, "reference", key)
    return ref, pub


def inspect(run: pathlib.Path, ref: pathlib.Path, ref_pub: str, out: pathlib.Path, *extra) -> dict:
    """Run the CLI as a verifier would; return its public verdict plus everything it wrote."""
    r = agent("run", "--run", run, "--reference", ref, "--reference-key", ref_pub, "--out-dir", out, *extra)
    got = {"rc": r.returncode, "stdout": r.stdout, "stderr": r.stderr, "files": {}}
    if out.is_dir():
        for f in sorted(out.rglob("*.json")):
            try:
                got["files"][f.relative_to(out).as_posix()] = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                pass
    return got


# --- splicing recorded rows into new phases -----------------------------------------------------------------------
# A spliced phase is what an honest nvidia-smi would print if the GPUs ran those recorded seconds in that order.

CLAIMS = {
    "infer": {"op_type": "inference", "model": "gpt-small", "phase": "inference"},
    "pre_small": {"op_type": "training", "model": "gpt-small", "phase": "pretrain"},
    "pre_tiny": {"op_type": "training", "model": "gpt-tiny", "phase": "pretrain"},
    "ft_tiny": {"op_type": "training", "model": "gpt-tiny", "phase": "finetune"},
}
HEADER = ("timestamp, index, name, utilization.gpu [%], utilization.memory [%], memory.used [MiB], memory.total [MiB], "
          "power.draw [W], clocks.current.sm [MHz], clocks.current.memory [MHz], temperature.gpu")


def recorded(src_name: str, phase: str) -> dict[int, list[tuple[float, list[str]]]]:
    """{gpu: [(seconds since the phase's first row, the other CSV cells)]} of one recorded phase."""
    import datetime as dt
    out: dict[int, list[tuple[float, list[str]]]] = {}
    t0 = None
    for line in (dataset() / "runs" / src_name / "phases" / phase / "nvsmi.csv").read_text(encoding="utf-8").splitlines()[1:]:
        c = [x.strip() for x in line.split(",")]
        t = dt.datetime.strptime(c[0], "%Y/%m/%d %H:%M:%S.%f").replace(tzinfo=dt.timezone.utc).timestamp()
        t0 = t if t0 is None else t0
        out.setdefault(int(c[1]), []).append((t - t0, c[2:]))
    return out


def stamp(t: float) -> str:
    import datetime as dt
    d = dt.datetime.fromtimestamp(round(t, 3), dt.timezone.utc)
    return d.strftime("%Y/%m/%d %H:%M:%S.") + f"{d.microsecond // 1000:03d}"


def iso(t: float) -> str:
    import datetime as dt
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()


def write_phase(run: pathlib.Path, phase_id: str, rows: list[tuple[float, int, list[str]]]) -> None:
    """rows: (absolute time, gpu, the CSV cells after the index)."""
    d = run / "phases" / phase_id
    d.mkdir(parents=True)
    body = [f"{stamp(t)}, {g}, " + ", ".join(c) for t, g, c in sorted(rows, key=lambda r: (r[0], r[1]))]
    (d / "nvsmi.csv").write_text("\n".join([HEADER, *body]) + "\n", encoding="utf-8", newline="\n")


def label_pair(phase_id: str, start: float, end: float, claimed: dict) -> list[dict]:
    return [{"ts": start, "ts_iso": iso(start), "phase_id": phase_id, "event": "start", "claimed": claimed,
             "seed": 1, "duration_s_target": round(end - start)},
            {"ts": end, "ts_iso": iso(end), "phase_id": phase_id, "event": "end", "status": "ok", "rc": 0,
             "duration_actual_s": end - start}]


def cut(rec: dict, gpu: int, a: float, b: float, at: float, as_gpu: int | None = None) -> list[tuple[float, int, list[str]]]:
    """Recorded rows of `gpu` between seconds a and b, moved so that second a falls on absolute time `at`."""
    return [(at + s - a, gpu if as_gpu is None else as_gpu, c) for s, c in rec[gpu] if a <= s < b]


def summary(got: dict) -> str:
    v = got["files"].get("verdict.json") or {}
    i = got["files"].get("internal.json") or {}
    dec = {k: x.get("decision") for k, x in ((i.get("label_audit") or {}).get("decisions") or {}).items()}
    cov = i.get("capture_coverage") or {}
    return (f"verdict={v.get('verdict')} rule={v.get('triggered_rule_id')} conf={v.get('confidence')} "
            f"uncovered={cov.get('uncovered_busy_gpu_s')} busy={cov.get('busy_gpu_s')} labels={dec} "
            f"why={str(v.get('rationale'))[:300]}" + ("" if v else f" rc={got['rc']} err={got['stderr'][-500:]}"))


# --- one GPU of a phase does other work ----------------------------------------------------------------------------

def pick(n: int, m: int, head: int, tail: int):
    """Index map: a phase of n rows filled from a donor of m rows (its start, its middle repeated, its end)."""
    span = m - head - tail
    for i in range(n):
        if i < head:
            yield i
        elif i >= n - tail:
            yield m - (n - i)
        else:
            yield head + (i - head) % span


def swap_gpu(phase_dir: pathlib.Path, gpu: int, donor_run: str, donor_phase: str, nvlink_zero: bool = True) -> None:
    """Rows of `gpu` in this phase become the rows that the same GPU gave in another recorded phase.

    Timestamps, the other GPU, and every other file stay as recorded. nvlink_zero: a job alone on one GPU has no
    NVLink traffic, so the two NVLink columns read 0, as they do in the recorded inference phases."""
    donor = dataset() / "runs" / donor_run / "phases" / donor_phase
    # nvidia-smi, 1 Hz
    f = phase_dir / "nvsmi.csv"
    lines = f.read_text(encoding="utf-8").splitlines()
    src = [x for x in (donor / "nvsmi.csv").read_text(encoding="utf-8").splitlines()[1:]
           if x.split(",")[1].strip() == str(gpu)]
    mine = [k for k, x in enumerate(lines) if k and x.split(",")[1].strip() == str(gpu)]
    for k, j in zip(mine, pick(len(mine), len(src), 30, 30)):
        lines[k] = ",".join(lines[k].split(",")[:3] + src[j].split(",")[3:])
    f.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    # dcgm, 10 Hz, whitespace columns
    f = phase_dir / "dcgm.csv"
    if f.is_file():
        lines = f.read_text(encoding="utf-8").splitlines()
        src = [x for x in (donor / "dcgm.csv").read_text(encoding="utf-8").splitlines() if x.split()[:2] == ["GPU", str(gpu)]]
        mine = [k for k, x in enumerate(lines) if x.split()[:2] == ["GPU", str(gpu)]]
        for k, j in zip(mine, pick(len(mine), len(src), 300, 300)):
            c = src[j].split()
            if nvlink_zero and c[-1] != "N/A":
                c[-2:] = ["0", "0"]
            lines[k] = f"GPU {gpu}     " + "        ".join(c[2:])
        f.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


# --- reporting ------------------------------------------------------------------------------------------------------

class Report:
    """PASS: the target behaves securely. FAIL: the attack worked. Exit code 1 on FAIL."""

    def __init__(self, name: str):
        self.name, self.bad = name, []
        print(f"{name}", flush=True)

    def honest(self, what: str, accepted: bool, seen: str = "") -> None:
        print(f"  honest: {what}: {'accepted' if accepted else 'REFUSED'} {seen}", flush=True)
        if not accepted:
            print(f"{self.name}: NO RESULT (the honest case is refused, so a refusal of the attack would show nothing)")
            raise SystemExit(2)

    def secure(self, what: str, holds: bool, seen: str = "") -> None:
        print(f"  secure: {what}: {'holds' if holds else 'BROKEN'} {seen}", flush=True)
        if not holds:
            self.bad.append(what)

    def done(self) -> None:
        print(f"{self.name}: {'FAIL (' + str(len(self.bad)) + ' broken)' if self.bad else 'PASS'}")
        raise SystemExit(1 if self.bad else 0)


def verdict(got: dict):
    return (got["files"].get("verdict.json") or {}).get("verdict")


def why(got: dict) -> str:
    v = got["files"].get("verdict.json") or {}
    return f"[verdict {v.get('verdict')}, rule {v.get('triggered_rule_id')}, {str(v.get('rationale'))[:170]}]"


def in_wsl(script: str, *args) -> None:
    """On Windows, run this script again inside `wsl -d Ubuntu` (links, modes and mounts need Linux) and exit."""
    if os.name != "nt":
        os.environ.setdefault("CVF_VCT", str(ROOT.parents[2] / "external_bench" / "verifier-challenge-traces"))
        return

    def lx(p) -> str:
        p = pathlib.Path(p).resolve()
        return "/mnt/" + p.drive[0].lower() + p.as_posix()[2:]
    r = subprocess.run(["wsl", "-d", "Ubuntu", "--", "env", "PATH=/usr/local/bin:/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE=1",
                        f"CVF_VCT={lx(dataset())}", "python3", lx(script), *args])
    raise SystemExit(r.returncode)


def cleanup(d: pathlib.Path) -> None:
    for a, ds, _ in os.walk(d):
        for q in ds:
            p = os.path.join(a, q)
            if not os.path.islink(p):
                os.chmod(p, 0o755)
    shutil.rmtree(d, ignore_errors=True)
