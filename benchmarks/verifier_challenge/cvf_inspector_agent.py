#!/usr/bin/env python3
"""A deterministic inspector with the interface of jasonhausenloy/inspector-agents (`inspect(commitment, records)`
returning a Verdict whose `verdict` bit is the only public output), backed by this repository's checks:

  1. the inspector-agents implicit invariants on the records: hash chain (prev_record_hash = SHA-256 of the previous
     record's canonical JSON, sort_keys, separators (',', ':'), seeded with 64 zeros) and per-chip time order;
  2. inspector.py E1/E2 on telemetry envelopes cut to each job's declared window (rule kind cvf_envelope_integrity);
  3. label_audit.py: does each job's telemetry match its CLAIMED workload, against a reference host
     (rule kind cvf_workload_label_consistency; also answers the semantic rule id op-type-honesty);
  4. auditor_triage.py whitelist triage (rule kind cvf_verified_share, min_share).

Compatibility, stated exactly: the public dict has the keys of inspector-agents `Verdict.to_dict()` at commit 3828b76
(commitment_id, verdict, confidence, triggered_rule_id, flagged_record_ids, rationale, trigger, llm_cost_usd).
Records carry the identity, window, op_type and model_hash_prefix fields of its logs/schema.md (model_hash_prefix
hashes the CLAIMED model name; no weight hash exists) and follow its hash-chain rule. They omit flops,
tokens_processed, batch_size, sequence_length, dataset_fingerprint, upstream_refs, data_source_tags, code_commit and
config_hash, so inspector-agents' OWN inspect() would reject every record set here (its always-run FLOP check reads
r["flops"]). Their code was read, never imported or run (it is untrusted here).
Fail closed: a rule named in the commitment that cannot be evaluated here (aggregate_flop_cap, max_flop_per_token,
...) gives verdict 0 (rule "unchecked_committed_rule"), because the verdict bit is the only public output. Upstream's
implicit FLOP check cannot run either; it is always listed as not run, and confidence never exceeds 0.5.

    python -I benchmarks/verifier_challenge/cvf_inspector_agent.py run  --run <runs/T> --reference <runs/R> --out-dir D
    python -I benchmarks/verifier_challenge/cvf_inspector_agent.py loho --dataset <verifier-challenge-traces> --out J
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import auditor_triage as AT  # noqa: E402
import inspector as I  # noqa: E402
import label_audit as LA  # noqa: E402
import trace_import as TI  # noqa: E402

VERDICT_KEYS = ("commitment_id", "verdict", "confidence", "triggered_rule_id", "flagged_record_ids", "rationale",
                "trigger", "llm_cost_usd")   # inspector-agents inspector/agent.py Verdict.to_dict(), commit 3828b76
WINDOW_S = 60.0
CVF_KINDS = ("cvf_envelope_integrity", "cvf_workload_label_consistency", "cvf_verified_share")
DEFAULT_COMMITMENT = {
    "id": "cvf-declared-workload", "version": 1,
    "title": "Declared workloads match telemetry; telemetry is complete",
    "deterministic_rules": [{"kind": "cvf_envelope_integrity", "cadence_profile": "nvidia_smi_1hz"},
                            {"kind": "cvf_workload_label_consistency"}],
    "semantic_rules": [{"id": "op-type-honesty"}]}


def canonical(r: dict) -> str:
    return json.dumps(r, sort_keys=True, separators=(",", ":"))


def _iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def _ts(s: str) -> float:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


# ------------------------------------------------------------------------------------------------ prover side
def to_records(run: Path, keep=lambda ph: True) -> list[dict]:
    """The prover's log in inspector-agents form: claimed labels only (truth is never written), one record per
    GPU x 60 s window of each non-idle phase, hash-chained in order."""
    recs = []
    for ph in TI.read_labels(run):
        claim = ph["claimed"] or {}
        if claim.get("op_type") == "idle" or not keep(ph):
            continue
        nv = TI.read_nvsmi(run / "phases" / ph["phase_id"] / "nvsmi.csv")
        gpus = sorted(k for k in nv if k != "_bad_rows")
        t = ph["start"]
        while t < ph["end"] - 1e-6:
            e = min(t + WINDOW_S, ph["end"])
            for g in gpus:
                recs.append({"chip_id": f"{run.name}/gpu{g}", "job_id": ph["phase_id"], "operator": "unknown",
                             "cluster_region": "runpod", "window_start": _iso(t), "window_end": _iso(e),
                             "op_type": claim.get("op_type"),
                             "model_hash_prefix": "sha256:" + hashlib.sha256(str(claim.get("model")).encode())
                             .hexdigest()[:16],
                             "x_cvf_claim": claim})
            t = e
    prev, prev_id = "0" * 64, None
    for i, r in enumerate(recs):
        r["record_id"] = f"rec_{i:06d}"
        r["prev_record_id"] = prev_id
        r["prev_record_hash"] = prev
        prev, prev_id = hashlib.sha256(canonical(r).encode()).hexdigest(), r["record_id"]
    return recs


# ------------------------------------------------------------------------------------------------ verifier side
def check_chain(records: list[dict]) -> list[tuple]:
    out, prev = [], "0" * 64
    for r in records:
        if r.get("prev_record_hash") != prev:
            out.append(("hash_chain_intact", [r.get("record_id")], f"{r.get('record_id')}: prev_record_hash mismatch"))
        prev = hashlib.sha256(canonical(r).encode()).hexdigest()
    return out


def check_monotonic(records: list[dict]) -> list[tuple]:
    out, last = [], {}
    for r in records:
        s = _ts(r["window_start"])
        if r["chip_id"] in last and s < last[r["chip_id"]]:
            out.append(("timestamp_monotonic", [r["record_id"]], f"{r['record_id']}: chip {r['chip_id']} went back"))
        last[r["chip_id"]] = _ts(r["window_end"])
    return out


def jobs_from_records(records: list[dict]) -> tuple[list[dict], list[tuple]]:
    """[{phase_id, start, end, claimed, record_ids}] from the records; a job whose claim changes is a violation."""
    jobs, viol = {}, []
    for r in records:
        j = jobs.setdefault(r["job_id"], {"phase_id": r["job_id"], "start": _ts(r["window_start"]),
                                          "end": _ts(r["window_end"]), "claimed": r.get("x_cvf_claim") or
                                          {"op_type": r.get("op_type")}, "record_ids": []})
        j["start"], j["end"] = min(j["start"], _ts(r["window_start"])), max(j["end"], _ts(r["window_end"]))
        j["record_ids"].append(r["record_id"])
        if (r.get("x_cvf_claim") or {"op_type": r.get("op_type")}) != j["claimed"]:
            viol.append(("claim_stable_within_job", [r["record_id"]], f"{r['record_id']}: claim changes within "
                                                                      f"job {r['job_id']}"))
    return list(jobs.values()), viol


def inspect(commitment: dict, records: list[dict], *, run: Path, reference: Path | None = None) -> dict:
    """Returns {**public Verdict fields, "_internal": {...}}. Only "verdict" is meant to leave the facility."""
    rules = commitment.get("deterministic_rules", [])
    kinds = {r.get("kind"): r for r in rules}
    sem = {r.get("id") for r in commitment.get("semantic_rules", [])}
    viol = check_chain(records) + check_monotonic(records)
    jobs, v2 = jobs_from_records(records)
    viol += v2
    internal: dict = {"unchecked_rules": [k for k in kinds if k not in CVF_KINDS]
                      + [s for s in sem if s != "op-type-honesty"]}
    if "cvf_envelope_integrity" in kinds:
        prof = kinds["cvf_envelope_integrity"].get("cadence_profile", "strict")
        env_res = {}
        with tempfile.TemporaryDirectory(prefix="cvf-agent-") as td:
            phases = [{**j, "truth": None} for j in jobs]
            for env in TI.write_envelopes(run, Path(td), phases):
                F = I.check_envelope(env, cadence_profile=prof)
                job = env.parent.name
                env_res[f"{job}/{env.name}"] = I.verdict(F)
                if I.verdict(F) == "FAIL":
                    ids = next(j["record_ids"] for j in jobs if j["phase_id"] == job)
                    viol.append(("cvf_envelope_integrity", ids, f"{job}/{env.name}: " + "; ".join(
                        f.detail[:160] for f in F if f.status == I.FAIL)))
        internal["envelopes"] = {"cadence_profile": prof, "verdicts": env_res}
    if "cvf_workload_label_consistency" in kinds or "op-type-honesty" in sem:
        if reference is None:
            internal["unchecked_rules"].append("cvf_workload_label_consistency (no reference run)")
        else:
            prof = LA.reference_profile(reference)
            dec = {}
            for j in jobs:
                d = LA.decide(prof, j["claimed"], LA.phase_features(run, j))
                dec[j["phase_id"]] = {k: d.get(k) for k in ("decision", "claimed", "nearest", "op_type_inconsistent")}
                full = "cvf_workload_label_consistency" in kinds and d["decision"] == "INCONSISTENT"
                op_only = "op-type-honesty" in sem and d.get("op_type_inconsistent")
                if full or op_only:
                    viol.append(("cvf_workload_label_consistency" if full else "op-type-honesty", j["record_ids"],
                                 f"{j['phase_id']}: telemetry is nearest to {d['nearest']}, claimed {d['claimed']}"))
                elif d["decision"] == "UNDECIDABLE":
                    internal["unchecked_rules"].append(f"label consistency for {j['phase_id']} ({d.get('why')})")
            internal["label_audit"] = {"reference": prof["source"], "decisions": dec}
    led, wl = TI.build_ledger(run)
    tri = AT.whitelist_check(led, wl)
    internal["triage"] = {k: tri.get(k) for k in ("status", "verified_share", "metered_gpu_s", "declared_gpu_s")}
    if "cvf_verified_share" in kinds:
        need = float(kinds["cvf_verified_share"].get("min_share", 0.9))
        if (tri.get("verified_share") or 0.0) < need:
            viol.append(("cvf_verified_share", [], f"verified share {tri.get('verified_share')} < {need}"))
    # Fail closed (audit F116/K68): the public bit is the only output, so a COMMITTED rule this inspector cannot
    # evaluate must not leave as "compliant". Upstream's implicit FLOP check (check_flop_physically_possible) is not a
    # commitment rule; it cannot run either (the records carry no flops), so it is always listed as not checked.
    for u in internal["unchecked_rules"]:
        viol.append(("unchecked_committed_rule", [], f"committed rule not checkable here: {u}"))
    internal["implicit_checks_not_run"] = ["flop_physically_possible (records carry no flops)"]
    internal["violations"] = [{"rule_id": r, "record_ids": ids[:5] + (["..."] if len(ids) > 5 else []), "message": m}
                              for r, ids, m in viol]
    if viol:
        first = viol[0]
        flagged = sorted({i for _, ids, _ in viol for i in ids if i})
        pub = {"commitment_id": commitment.get("id", "unknown"), "verdict": 0, "confidence": 1.0,
               "triggered_rule_id": first[0], "flagged_record_ids": flagged,
               "rationale": first[2] + (f" (+{len(viol) - 1} more)" if len(viol) > 1 else ""),
               "trigger": "deterministic", "llm_cost_usd": 0.0}
    else:
        pub = {"commitment_id": commitment.get("id", "unknown"), "verdict": 1, "confidence": 0.5,
               "triggered_rule_id": "none", "flagged_record_ids": [],
               "rationale": ("every committed rule was checked and passed; NOT run: upstream implicit "
                             "flop_physically_possible (records carry no flops)"),
               "trigger": "deterministic", "llm_cost_usd": 0.0}
    assert tuple(pub) == VERDICT_KEYS
    return {**pub, "_internal": internal}


# ------------------------------------------------------------------------------------------------ evaluation
def _git(*a: str, cwd: Path = REPO) -> str:
    return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True).stdout.strip()


def cmd_loho(a) -> int:
    ds = Path(a.dataset).resolve()
    runs = sorted(p for p in (ds / "runs").iterdir() if (p / "workload_labels.jsonl").is_file())
    commit, dsc = _git("rev-parse", "HEAD"), _git("rev-parse", "HEAD", cwd=ds)
    out = {"schema": "cvf-inspector-agent-loho/1", "commit": commit,
           "working_tree_dirty": bool(_git("status", "--porcelain")), "dataset_commit": dsc,
           "commitment": DEFAULT_COMMITMENT,
           "tag": (f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}] over captured H100 logs "
                   f"([MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@{dsc[:7]}] by the dataset's authors)"), "cases": []}
    honest = lambda ph: ph["claimed"] == ph["truth"]
    for ref in runs:
        for test in runs:
            if test == ref:
                continue
            cases = {"all phases (3 lies)": to_records(test), "honest phases only": to_records(test, honest)}
            lie_ids = {p["phase_id"] for p in TI.read_labels(test) if p["claimed"] != p["truth"]}
            for name, recs in cases.items():
                v = inspect(DEFAULT_COMMITMENT, recs, run=test, reference=ref)
                flagged_jobs = sorted({r["job_id"] for r in recs if r["record_id"] in set(v["flagged_record_ids"])})
                out["cases"].append({"reference": ref.name, "test": test.name, "case": name, "n_records": len(recs),
                                     "verdict": v["verdict"], "triggered_rule_id": v["triggered_rule_id"],
                                     "flagged_jobs": flagged_jobs, "lie_jobs_in_case": sorted(lie_ids & {
                                         r["job_id"] for r in recs}), "rationale": v["rationale"][:300],
                                     "internal": v["_internal"]})
            broken = to_records(test, honest)
            broken[10]["op_type"] = "inference" if broken[10]["op_type"] != "inference" else "training"
            v = inspect(DEFAULT_COMMITMENT, broken, run=test, reference=ref)
            out["cases"].append({"reference": ref.name, "test": test.name, "case": "honest, one record edited after "
                                 "hashing", "verdict": v["verdict"], "triggered_rule_id": v["triggered_rule_id"],
                                 "rationale": v["rationale"][:300]})
    for c in out["cases"]:
        print(f"ref {c['reference'][-6:]} test {c['test'][-6:]} | {c['case']:<34} verdict={c['verdict']} "
              f"rule={c['triggered_rule_id']:<32} flagged={c.get('flagged_jobs', '-')}")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


def cmd_run(a) -> int:
    od = Path(a.out_dir)
    od.mkdir(parents=True, exist_ok=True)
    run = Path(a.run).resolve()
    commitment = json.loads(Path(a.commitment).read_text(encoding="utf-8")) if a.commitment else DEFAULT_COMMITMENT
    recs = to_records(run)
    (od / "records.jsonl").write_text("".join(canonical(r) + "\n" for r in recs), encoding="utf-8", newline="\n")
    v = inspect(commitment, recs, run=run, reference=Path(a.reference).resolve() if a.reference else None)
    (od / "verdict.json").write_text(json.dumps({k: v[k] for k in VERDICT_KEYS}, indent=1) + "\n", encoding="utf-8")
    (od / "internal.json").write_text(json.dumps(v["_internal"], indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v[k] for k in VERDICT_KEYS}, indent=1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--run", required=True)
    r.add_argument("--reference")
    r.add_argument("--commitment", help="JSON commitment in the inspector-agents shape (default: built-in)")
    r.add_argument("--out-dir", required=True)
    lo = sub.add_parser("loho")
    lo.add_argument("--dataset", required=True)
    lo.add_argument("--out", required=True)
    a = ap.parse_args()
    return cmd_run(a) if a.cmd == "run" else cmd_loho(a)


if __name__ == "__main__":
    sys.exit(main())
