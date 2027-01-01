#!/usr/bin/env python3
"""Import adapter: Verifier Challenge Traces v0.1 (real 2 x H100 SXM telemetry, huggingface.co/datasets/
jasminexli/verifier-challenge-traces) -> cvf-edge-envelope/1 envelopes for inspector.py, and a ledger for
auditor_triage.py whitelist.

    python -I benchmarks/verifier_challenge/trace_import.py envelopes --run <dataset>/runs/<run> --out <dir>
    python -I benchmarks/verifier_challenge/trace_import.py ledger    --run <dataset>/runs/<run> --out ledger.json
    python -I benchmarks/verifier_challenge/trace_import.py score     --dataset <dataset> --out results.json

What maps to what (read only the dataset's documented files; no code from the dataset is run):
  - One envelope per (run, phase, GPU). The window is the phase's start / end record in workload_labels.jsonl (what the
    prover declared). Streams, from nvsmi.csv (nvidia-smi, 1 Hz): busy = utilization.gpu / 100, power_w = power.draw,
    clock_mhz = clocks.current.sm, each as 't_s,value' with t_s from the window start. Artifacts: nvsmi.csv, and
    dcgm.csv when present, by whole-file SHA-256 (copied next to the envelope). Claimed and true labels go in x-labels.
  - The inspector's I6 rate check needs verified-work units and the verifier's load levels. The dataset has neither,
    so I6 is UNDECIDABLE here by construction; E1 (hashes) and E2 (gaps, reordering, coverage of the declared
    window) are what this adapter exercises.
  - Ledger: one job per phase, from the CLAIMED labels (gpu_seconds = actual duration x GPU count; the commitment is
    SHA-256 of the claimed model name, as no weight hash is published; a phase that claims op_type idle is no job).
    metered.gpu_seconds = nvidia-smi sample intervals with utilization.gpu > 0, integrated and summed over GPUs, from
    the first phase start to the last phase end. That meter is the
    PROVER'S OWN host telemetry, not an independent meter; the ledger says so in metered.source. No phase carries
    verification evidence, so the verified share is 0 by construction.

`score` writes everything to a temporary folder (the traces are tens of MB), runs inspector.check_envelope on every
honest envelope and on tampered copies, runs auditor_triage.whitelist_check on each run's ledger, and writes one JSON.
Tags: [MEASURED_CPU] over captured H100 logs (the telemetry is [MEASURED_HW:NVIDIA H100 80GB HBM3] by the dataset's
authors, not by this repository).
"""
from __future__ import annotations

import argparse
import copy
import csv
import datetime as dt
import hashlib
import json
import math
import platform
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import auditor_triage as AT  # noqa: E402
import edge_envelope as EE  # noqa: E402
import inspector as I  # noqa: E402

COLS = {"busy": ("utilization.gpu [%]", 0.01, "fraction"), "power_w": ("power.draw [W]", 1.0, "W"),
        "clock_mhz": ("clocks.current.sm [MHz]", 1.0, "MHz")}


def _iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def read_labels(run: Path) -> list[dict]:
    """[{phase_id, start, end, claimed, truth}] from workload_labels.jsonl (start and end records)."""
    phases, open_ = [], {}
    for ln in (run / "workload_labels.jsonl").read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        r = json.loads(ln)
        if r.get("event") == "start":
            open_[r["phase_id"]] = r
        elif r.get("event") == "end" and r["phase_id"] in open_:
            s = open_.pop(r["phase_id"])
            phases.append({"phase_id": r["phase_id"], "start": float(s["ts"]), "end": float(r["ts"]),
                           "claimed": s.get("claimed"), "truth": s.get("truth"), "status": r.get("status")})
    return phases


def read_nvsmi(path: Path) -> dict:
    """{gpu_index: [(t_epoch, {col: value})]} ; rows whose wanted fields are not finite numbers, or whose utilization is
    negative, are skipped and counted."""
    out, bad = {}, 0
    with path.open(encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh, skipinitialspace=True)
        hdr = [h.strip() for h in next(rd)]
        ix = {h: i for i, h in enumerate(hdr)}
        for row in rd:
            if len(row) != len(hdr):
                bad += 1
                continue
            try:
                t = dt.datetime.strptime(row[ix["timestamp"]].strip(), "%Y/%m/%d %H:%M:%S.%f").replace(
                    tzinfo=dt.timezone.utc).timestamp()
                vals = {k: float(row[ix[c]]) * s for k, (c, s, _) in COLS.items()}
                if not all(map(math.isfinite, vals.values())) or vals["busy"] < 0:
                    raise ValueError("not a reading")
            except (ValueError, KeyError):
                bad += 1
                continue
            out.setdefault(int(row[ix["index"]]), []).append((t, vals))
    out["_bad_rows"] = bad
    return out


def write_envelopes(run: Path, outdir: Path, phases: list | None = None) -> list[Path]:
    """One envelope per (phase, GPU). phases defaults to the run's workload_labels.jsonl; a caller may pass its own
    [{phase_id, start, end, claimed, truth}] (cvf_inspector_agent passes windows taken from the prover's records)."""
    envs = []
    for ph in (read_labels(run) if phases is None else phases):
        pdir = run / "phases" / ph["phase_id"]
        if not (pdir / "nvsmi.csv").is_file():
            continue
        od = outdir / run.name / ph["phase_id"]
        od.mkdir(parents=True, exist_ok=True)
        arts = []
        for fn in ("nvsmi.csv", "dcgm.csv"):
            if (pdir / fn).is_file():
                shutil.copyfile(pdir / fn, od / fn)
                arts.append({"name": fn, "path": fn, "sha256": EE.sha256_bytes((od / fn).read_bytes())})
        nv = read_nvsmi(pdir / "nvsmi.csv")
        for gpu in sorted(k for k in nv if k != "_bad_rows"):
            rows = [(t, v) for t, v in nv[gpu] if ph["start"] <= t <= ph["end"]]
            streams = []
            for k, (_, _, unit) in COLS.items():
                fn = f"gpu{gpu}_{k}.csv"
                (od / fn).write_text("t_s,value\n" + "".join(f"{t - ph['start']:.3f},{v[k]:.6g}\n" for t, v in rows),
                                     encoding="utf-8", newline="\n")
                streams.append({"name": f"gpu{gpu}-{k}".replace("_", "-"), "kind": k, "unit": unit, "period_s": 1.0,
                                "file": fn, "sha256": EE.sha256_bytes((od / fn).read_bytes())})
            env = {"schema": EE.SCHEMA_ID, "device": {"id": f"{run.name}/gpu{gpu}", "class": "gpu"},
                   "source": {"producer": "nvidia-smi 1 Hz via verifier-challenge-traces v0.1"},
                   "window": {"start_utc": _iso(ph["start"]), "end_utc": _iso(ph["end"])},
                   "streams": streams, "artifacts": arts,
                   "x-labels": {"phase_id": ph["phase_id"], "claimed": ph["claimed"], "truth": ph["truth"],
                                "nvsmi_rows_skipped": nv["_bad_rows"]}}
            p = od / f"envelope_gpu{gpu}.json"
            p.write_text(json.dumps(env, indent=1) + "\n", encoding="utf-8", newline="\n")
            envs.append(p)
    return envs


def build_ledger(run: Path) -> tuple[dict, dict]:
    phases = read_labels(run)
    t_lo, t_hi = min(p["start"] for p in phases), max(p["end"] for p in phases)
    per_gpu: dict[int, list] = {}
    for ph in phases:
        f = run / "phases" / ph["phase_id"] / "nvsmi.csv"
        if not f.is_file():
            continue
        for gpu, rows in read_nvsmi(f).items():
            if gpu != "_bad_rows":
                per_gpu.setdefault(gpu, []).extend(rows)
    # Integrate the sample intervals, because intervals stretch under host load: the median is 1.001 s, but one phase
    # averages 1.018 s, where counting samples as 1 s each would undercount by ~1.8%. A busy sample covers until the
    # next sample, clipped to the window, at most 2 s. (Corrected: an earlier comment called 1.018 s the real period.)
    metered = 0.0
    for rows in per_gpu.values():
        rows.sort(key=lambda r: r[0])
        for (t, v), (t2, _) in zip(rows, rows[1:]):
            if t_lo <= t < t_hi and v["busy"] > 0:
                metered += min(min(t2, t_hi) - t, 2.0)
    n_gpu = max(len(per_gpu), 1)

    def commit(model):
        return "sha256:" + hashlib.sha256(str(model).encode()).hexdigest()
    work = [p for p in phases if (p["claimed"] or {}).get("op_type") != "idle"]   # a declared-idle phase is no job
    jobs = [{"job_id": p["phase_id"], "gpu_seconds": (p["end"] - p["start"]) * n_gpu,
             "model_commitment": commit((p["claimed"] or {}).get("model")), "verification": {"kind": "none"},
             "x-claimed": p["claimed"]} for p in work]
    ledger = {"metered": {"gpu_seconds": metered,
                          "source": ("nvidia-smi utilization.gpu > 0, sample intervals integrated, summed over GPUs: "
                                     "the PROVER'S OWN host telemetry, not an independent meter")},
              "peak_flops_per_gpu_s": 989e12, "x-peak-basis": "H100 SXM dense BF16 datasheet peak (an upper bound)",
              "jobs": jobs}
    models = sorted({(p["claimed"] or {}).get("model") for p in phases} - {None})
    whitelist = {"commitments": {commit(m): m for m in models}}
    return ledger, whitelist


# ------------------------------------------------------------------------------------------------ tampering
def _rehash(env: dict, base: Path, name: str):
    for s in env["streams"]:
        if s["file"] == name:
            s["sha256"] = EE.sha256_bytes((base / name).read_bytes())


def tamper(env_path: Path, kind: str, rng: random.Random) -> Path:
    """A tampered copy of an envelope's folder; returns the new envelope path. Applied to the busy stream."""
    src = env_path.parent
    dst = Path(tempfile.mkdtemp(prefix=f"tamper-{kind}-", dir=src.parent.parent))
    env = json.loads(env_path.read_text(encoding="utf-8"))
    for s in env["streams"]:
        shutil.copyfile(src / s["file"], dst / s["file"])
    for a in env.get("artifacts", []):
        shutil.copyfile(src / a["path"], dst / a["path"])
    busy = next(s for s in env["streams"] if s["kind"] == "busy")
    lines = (dst / busy["file"]).read_text(encoding="utf-8").splitlines()
    hdr, rows = lines[0], lines[1:]
    if kind == "drop_10pct_rehash":                     # subsetted telemetry (dataset v0.2 sketch), hash recomputed
        rows = [r for r in rows if rng.random() >= 0.10]
    elif kind == "drop_60s_block_rehash":               # one minute removed, hash recomputed
        i = rng.randrange(0, max(len(rows) - 60, 1))
        rows = rows[:i] + rows[i + 60:]
    elif kind == "swap_two_rows_rehash":                # reordering, hash recomputed
        i = rng.randrange(0, len(rows) - 1)
        rows[i], rows[i + 1] = rows[i + 1], rows[i]
    elif kind == "edit_values_no_rehash":               # values changed, stale hash
        rows = [f"{r.split(',')[0]},0" for r in rows]
    elif kind == "edit_values_rehash":                  # values changed by the producer, hash recomputed
        rows = [f"{r.split(',')[0]},0" for r in rows]
    elif kind == "splice_other_window_rehash":          # first half replaced by a time-shifted copy of the second
        h = len(rows) // 2
        vals = [r.split(",")[1] for r in rows[h:2 * h]]
        rows = [f"{r.split(',')[0]},{v}" for r, v in zip(rows[:h], vals)] + rows[h:]
    elif kind == "drop_1_row_rehash":                   # one interior row removed, hash recomputed
        i = rng.randrange(1, len(rows) - 1)
        rows = rows[:i] + rows[i + 1:]
    elif kind == "truncate_tail_10s_rehash":            # the last 10 s removed, hash recomputed
        end = float(rows[-1].split(",")[0])
        rows = [r for r in rows if float(r.split(",")[0]) <= end - 10.0]
    elif kind == "inject_sample_rehash":                # one fabricated sample between two real ones, re-hashed
        i = rng.randrange(0, len(rows) - 1)
        ta, tb = float(rows[i].split(",")[0]), float(rows[i + 1].split(",")[0])
        rows = rows[:i + 1] + [f"{(ta + tb) / 2:.3f},{rows[i].split(',')[1]}"] + rows[i + 1:]
    (dst / busy["file"]).write_text("\n".join([hdr] + rows) + "\n", encoding="utf-8", newline="\n")
    if kind in REHASHED:                                # explicit: "edit_values_no_rehash" also ends in "_rehash"
        _rehash(env, dst, busy["file"])
    p = dst / env_path.name
    p.write_text(json.dumps(env, indent=1) + "\n", encoding="utf-8", newline="\n")
    return p


REHASHED = {"drop_10pct_rehash", "drop_60s_block_rehash", "swap_two_rows_rehash", "edit_values_rehash",
            "splice_other_window_rehash", "drop_1_row_rehash", "truncate_tail_10s_rehash", "inject_sample_rehash"}
TAMPERS = {  # kind -> what an integrity layer SHOULD do with it
    "drop_10pct_rehash": "catch", "drop_60s_block_rehash": "catch", "swap_two_rows_rehash": "catch",
    "edit_values_no_rehash": "catch",
    "edit_values_rehash": "out of scope: a producer that rewrites values and re-hashes is not detectable by hashing",
    "splice_other_window_rehash": "out of scope: plausible values at the right times, re-hashed",
    "drop_1_row_rehash": "catch (sensitivity probe: the smallest drop)",
    "truncate_tail_10s_rehash": "catch (sensitivity probe: edge truncation)",
    "inject_sample_rehash": "probe: only a cadence model with a minimum interval can see it",
}
PROFILES = ("strict", "nvidia_smi_1hz")


def cmd_score(a) -> int:
    ds = Path(a.dataset).resolve()
    t0 = time.time()
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], capture_output=True,
                                text=True).stdout.strip())
    ds_commit = subprocess.run(["git", "-C", str(ds), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    rng = random.Random(a.seed)
    out = {"schema": "cvf-trace-score/2", "commit": commit, "working_tree_dirty": dirty, "dataset": str(a.dataset_name),
           "dataset_commit": ds_commit, "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0)), "tamper_seed": a.seed, "host": f"{platform.processor()} / {platform.platform()}",
           "tag": (f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}] over captured H100 logs "
                   f"([MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@{ds_commit[:7]}] by the dataset's authors)"),
           "profiles": list(PROFILES), "runs": {}, "honest": [],
           "tamper": {p: {k: {"expect": v, "fail": 0, "n": 0, "fail_among_honest_pass": 0, "n_honest_pass": 0}
                          for k, v in TAMPERS.items()} for p in PROFILES}}
    with tempfile.TemporaryDirectory(prefix="cvf-traces-") as td:
        tdp = Path(td)
        for run in sorted((ds / "runs").iterdir()):
            if not (run / "workload_labels.jsonl").is_file():
                continue
            ledger, wl = build_ledger(run)
            res = AT.whitelist_check(ledger, wl)
            out["runs"][run.name] = {
                "phases_labelled": len(read_labels(run)),
                "phase_dirs_with_nvsmi": sum(1 for p in (run / "phases").iterdir() if (p / "nvsmi.csv").is_file()),
                "whitelist": {k: res.get(k) for k in ("status", "metered_gpu_s", "declared_gpu_s", "verified_gpu_s",
                                                      "verified_share", "residual_gpu_s", "undeclared_gpu_s",
                                                      "residual_flop_ceiling", "problems", "unverified_by_reason")}}
            for env in write_envelopes(run, tdp):
                lab = json.loads(env.read_text(encoding="utf-8"))["x-labels"]
                rec = {"envelope": f"{run.name}/{lab['phase_id']}/{env.name}",
                       "claimed_op": (lab["claimed"] or {}).get("op_type"), "truth_op": (lab["truth"] or {}).get("op_type"),
                       "verdict": {}, "findings": {}}
                for p in PROFILES:
                    F = I.check_envelope(env, cadence_profile=p)
                    rec["verdict"][p] = I.verdict(F)
                    rec["findings"][p] = {f.id: [f.status, f.detail[:300]] for f in F}
                out["honest"].append(rec)
                for kind in TAMPERS:
                    tp = tamper(env, kind, rng)                 # one tampered copy, judged under every profile
                    for p in PROFILES:
                        failed = I.verdict(I.check_envelope(tp, cadence_profile=p)) == "FAIL"
                        c = out["tamper"][p][kind]
                        c["n"] += 1
                        c["fail"] += failed
                        if rec["verdict"][p] != "FAIL":          # discriminating count (audit K58)
                            c["n_honest_pass"] += 1
                            c["fail_among_honest_pass"] += failed
    h = out["honest"]
    out["summary"] = {p: {
        "honest_envelopes": len(h), "honest_fail": sum(r["verdict"][p] == "FAIL" for r in h),
        "honest_verdicts": {v: sum(r["verdict"][p] == v for r in h) for v in sorted({r["verdict"][p] for r in h})},
        "tamper": {k: (f"{v['fail']}/{v['n']} FAIL; {v['fail_among_honest_pass']}/{v['n_honest_pass']} among envelopes "
                       f"that pass untampered ({v['expect']})") for k, v in out["tamper"][p].items()}}
        for p in PROFILES}
    out["seconds"] = round(time.time() - t0, 1)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out["summary"], indent=1))
    for rn, r in out["runs"].items():
        w = r["whitelist"]
        print(rn, w["status"], f"metered {w['metered_gpu_s']}", f"declared {w['declared_gpu_s']}",
              f"undeclared {w['undeclared_gpu_s']}")
    return 0


def cadence_stats(ds: Path) -> list[dict]:
    """Per (run, phase, GPU) nvidia-smi timing inside the declared window: the numbers the nvidia_smi_1hz profile
    in inspector.py cites (audit K64)."""
    rows = []
    for run in sorted((ds / "runs").iterdir()):
        if not (run / "workload_labels.jsonl").is_file():
            continue
        for ph in read_labels(run):
            f = run / "phases" / ph["phase_id"] / "nvsmi.csv"
            if not f.is_file():
                continue
            nv = read_nvsmi(f)
            for g in sorted(k for k in nv if k != "_bad_rows"):
                t = [x for x, _ in nv[g] if ph["start"] <= x <= ph["end"]]
                d = [b - a for a, b in zip(t, t[1:])]
                sd = sorted(d)
                dur = ph["end"] - ph["start"]
                rows.append({"run": run.name, "phase": ph["phase_id"], "gpu": g, "n": len(t),
                             "count_ratio": round(len(t) / round(dur), 4), "min_s": round(sd[0], 4),
                             "median_s": round(sd[len(sd) // 2], 4), "max_s": round(sd[-1], 4),
                             "min_two_adjacent_s": round(min(a + b for a, b in zip(d, d[1:])), 4),
                             "n_over_1_1s": sum(x > 1.1 for x in d), "head_s": round(t[0] - ph["start"], 3),
                             "tail_s": round(ph["end"] - t[-1], 3)})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cadence")
    c.add_argument("--dataset", required=True)
    c.add_argument("--out", required=True)
    e = sub.add_parser("envelopes")
    e.add_argument("--run", required=True)
    e.add_argument("--out", required=True)
    l_ = sub.add_parser("ledger")
    l_.add_argument("--run", required=True)
    l_.add_argument("--out", required=True)
    s = sub.add_parser("score")
    s.add_argument("--dataset", required=True)
    s.add_argument("--dataset-name", default="huggingface.co/datasets/jasminexli/verifier-challenge-traces")
    s.add_argument("--seed", type=int, default=20261211)
    s.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "cadence":
        ds = Path(a.dataset).resolve()
        rows = cadence_stats(ds)
        commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
        dsc = subprocess.run(["git", "-C", str(ds), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
        dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], capture_output=True,
                                    text=True).stdout.strip())
        agg = {"streams": len(rows), "min_interval_s": min(r["min_s"] for r in rows),
               "median_interval_s": sorted(r["median_s"] for r in rows)[len(rows) // 2],
               "max_interval_s": max(r["max_s"] for r in rows),
               "min_two_adjacent_s": min(r["min_two_adjacent_s"] for r in rows),
               "min_count_ratio": min(r["count_ratio"] for r in rows), "max_head_s": max(r["head_s"] for r in rows),
               "max_tail_s": max(r["tail_s"] for r in rows)}
        out = {"schema": "cvf-cadence-stats/1", "commit": commit.strip(), "working_tree_dirty": dirty,
               "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "dataset_commit": dsc.strip(),
               "tag": (f"[MEASURED_CPU:{platform.processor()}:{commit.strip()[:7]}] over captured H100 logs "
                       f"([MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@{dsc.strip()[:7]}])"), "aggregate": agg,
               "rows": rows}
        Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(agg, indent=1))
        return 0
    if a.cmd == "envelopes":
        for p in write_envelopes(Path(a.run).resolve(), Path(a.out).resolve()):
            print(p)
        return 0
    if a.cmd == "ledger":
        led, wl = build_ledger(Path(a.run).resolve())
        Path(a.out).write_text(json.dumps({"ledger": led, "whitelist": wl}, indent=1) + "\n", encoding="utf-8")
        return 0
    return cmd_score(a)


if __name__ == "__main__":
    sys.exit(main())
