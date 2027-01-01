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
r["flops"]). inspector-agents' code was read as text, never imported or run (it is untrusted here); this repository's
inspector, label_audit, auditor_triage and trace_import ARE imported and run.
Fail closed, because the verdict bit is the only public output (audit F116, F123, A26; red team A27). Verdict 0 when:
  - the commitment holds anything this inspector does not evaluate exactly as written: a key other than id, version,
    deterministic_rules and semantic_rules (prose is not evaluated, so title and rationale are refused like a rule's
    "description"), a rule kind or semantic rule id it does not implement, a field a rule does not define, an unknown
    cadence_profile, or a min_share that is not a finite number in [0, 1] (rule "unchecked_committed_rule"). Several
    rules of one kind are ALL evaluated. The CLI refuses a commitment file with duplicate keys, NaN or Infinity, or
    that does not parse;
  - a record is malformed (rule "record_format", judged before any file is opened): job_id must be a plain folder
    name ([A-Za-z0-9_][A-Za-z0-9_.-]*, no "..", no trailing "."), windows ISO 8601 with a zone, end after start, in
    [1970, 3000); x_cvf_claim a flat object of strings;
  - a declared job has no readable nvsmi.csv, or a declared chip (gpuN, one spelling per GPU) has no nvidia-smi row
    in its job's window (rule "declared_telemetry_present"); a job_id must name an existing phase folder exactly;
  - a declared job's window does not cover its phase folder's whole telemetry (start within 3 s before / 1 s after
    the first row, end within 1 s before / 3 s after the last; rule "declared_window_matches_telemetry");
  - an E1/E2 check is anything but PASS or FAIL (not evaluated), a label decision is UNDECIDABLE, or a check fails
    on an error in the verifier's own data;
  - a record carries flops (upstream's implicit flop_physically_possible would apply; it is not implemented here);
  - the record list is empty;
  - (TA-REF, Phase 8) the label rule or op-type-honesty is committed and the reference run does not carry a bundle
    (cvf_bundle.json, role "reference") signed by the verifier's pinned Ed25519 key over the SHA-256 of every file
    in it (rule "reference_bundle_binding"): a file changed, added or removed after signing, a bad signature or
    another signer gives verdict 0. The label audit still runs on such a reference, for the internal record only;
  - (A27, Phase 8; RB03-RB05 of Phase 20) a busy GPU-second anywhere in the run's capture is not declared (rule
    "capture_time_coverage"): every nvidia-smi row of every phase folder, declared or not, with utilization.gpu above
    BUSY_FRAC must fall inside a record window of that chip and of the job that the folder is named after (EDGE_S
    before the job's first window and after its last, nothing in between). This sees a job left out of the records, a
    busy GPU left out of a declared job, and gaps between records. A phase folder whose nvsmi.csv is missing, is no
    ordinary file, cannot be read or holds no row, and a row that does not parse, are refusals anywhere in the capture:
    such work cannot be shown to be covered;
  - one GPU of a declared job is nearest to another workload than the claimed one, whatever their mean says (same rules
    as the label audit's own; RB01 of Phase 20);
  - a capture key is given and the run does not carry a bundle (role "capture") signed by it (rule
    "capture_bundle_binding"): with it, a phase folder deleted from the capture is seen. A folder that cannot be listed,
    a link, and anything that is no ordinary file count as changed after signing;
  - the command line cannot finish the inspection, for instance because the label file does not parse or a declared job
    has no phase folder to make records from (rule "inspection_completed", exit code 1). An older verdict in --out-dir
    is removed before the run is read.
Not closed here: without a capture key, a prover that deletes an omitted job's phase folder from its own capture
is not seen (the coverage check reads only the capture it is given); a reference that was already wrong when the
verifier signed it is not seen (the signature binds the files, not their honesty); the telemetry is the prover's
own, so rows forged to read idle (utilization at or below BUSY_FRAC) are not seen.
Confidence: verdict 1 always carries 0.5 (upstream's implicit FLOP check cannot run: the records carry no flops; it
is always listed as not run). Verdict 0 carries 1.0 when a violation was observed, and 0.5 when the only causes are
refusals (a committed rule or declared telemetry that could not be checked) or an empty record list.

    python -I benchmarks/verifier_challenge/cvf_inspector_agent.py keygen --out KEY_FILE      (prints the public key)
    python -I benchmarks/verifier_challenge/cvf_inspector_agent.py sign --run <runs/R> --role reference --key KEY_FILE
    python -I benchmarks/verifier_challenge/cvf_inspector_agent.py run  --run <runs/T> --reference <runs/R>
                                                                         --reference-key HEX [--capture-key HEX]
                                                                         --out-dir D [--exit-code]
    python -I benchmarks/verifier_challenge/cvf_inspector_agent.py loho --dataset <verifier-challenge-traces> --out J
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import platform
import re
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
RULE_FIELDS = {"cvf_envelope_integrity": {"kind", "cadence_profile"}, "cvf_workload_label_consistency": {"kind"},
               "cvf_verified_share": {"kind", "min_share"}}   # the only fields each rule kind defines
SEMANTIC_IDS = ("op-type-honesty",)
# No prose key: upstream's title / rationale can state a constraint ("No training runs above 1e25 FLOP"), and prose is
# not evaluated here, so a commitment carrying them is refused like a rule "description" (red team A27, RA05).
COMMITMENT_KEYS = {"id", "version", "deterministic_rules", "semantic_rules"}
JOB_ID_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
RECORD_ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})")
TS_MAX = 32503680000.0   # 3000-01-01Z; windows must lie in [1970, 3000) so every platform can convert them (RA08)
EDGE_S, SLACK_S = 3.0, 1.0   # declared window vs its phase folder's telemetry span (RA01, RA02); see telemetry_gaps
# A27: an nvidia-smi row is busy when utilization.gpu is above 5 %. Chosen after reading the 28 published v0.1
# streams (2 hosts x 7 phases x 2 GPUs): every job's median is 51-100 % and between 93 % and 99.5 % of its rows are
# above 5 %; the rows at 0-5 % are its first and last seconds. Measured on the synthetic runs of the tests too.
BUSY_FRAC = 0.05
BUNDLE_FILE = "cvf_bundle.json"
BUNDLE_SCHEMA = "cvf.run-bundle/1"
BUNDLE_ROLES = ("reference", "capture")
# Default: declared workloads match telemetry, and telemetry is complete.
DEFAULT_COMMITMENT = {
    "id": "cvf-declared-workload", "version": 1,
    "deterministic_rules": [{"kind": "cvf_envelope_integrity", "cadence_profile": "nvidia_smi_1hz"},
                            {"kind": "cvf_workload_label_consistency"}],
    "semantic_rules": [{"id": "op-type-honesty"}]}


TOKEN_RE = re.compile(r"[A-Za-z0-9_.:/\[\]+-]{1,64}")


def _tok(x) -> str:
    """A value the prover controls, as it may appear in a verdict message: a short identifier is echoed; anything else
    (spaces, quotes, newlines, more than 64 characters: room for an instruction to a reader downstream) is replaced
    by its type, length and a SHA-256 prefix. Numbers, None and booleans are echoed as JSON."""
    if x is None or isinstance(x, (bool, int, float)):
        return json.dumps(x) if not (isinstance(x, float) and not math.isfinite(x)) else str(x)
    s = x if isinstance(x, str) else canonical(x) if isinstance(x, (dict, list)) else type(x).__name__
    if isinstance(x, str) and TOKEN_RE.fullmatch(s):
        return s
    return f"<{type(x).__name__} of {len(s)} chars, sha256:{hashlib.sha256(s.encode('utf-8', 'replace')).hexdigest()[:12]}>"


def canonical(r: dict) -> str:
    return json.dumps(r, sort_keys=True, separators=(",", ":"))


def _iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def _ts(s: str) -> float:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


# ------------------------------------------------------------------------------------------------ prover side
def to_records(run: Path, keep=lambda ph: True, label=lambda ph: ph["claimed"]) -> list[dict]:
    """The prover's log in inspector-agents form: one record per GPU x 60 s window of each non-idle phase,
    hash-chained in order. Each job carries the label `label(ph)`: by default the CLAIMED label (truth is never
    written). `label=lambda ph: ph["truth"]` is the truthful prover, which declares every job as what it ran."""
    recs = []
    for ph in TI.read_labels(run):
        claim = label(ph) or {}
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


# ------------------------------------------------------------------------------------------------ bundles (TA-REF)
def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _run_files(run: Path) -> tuple[dict, list[str]]:
    """{relative POSIX path: SHA-256} of every ordinary file under `run` but the bundle itself, and everything that a
    signature cannot bind: links (never followed: what they point at is outside), folders that cannot be listed, files
    that cannot be read, pipes and devices."""
    files, odd = {}, []
    rel = lambda p: Path(p).relative_to(run).as_posix()  # noqa: E731
    for base, dirs, names in os.walk(run, onerror=lambda e: odd.append(rel(e.filename))):
        for n in dirs + names:
            p = os.path.join(base, n)
            if os.path.islink(p) or os.path.isjunction(p):
                odd.append(rel(p))
            elif n in names and rel(p) != BUNDLE_FILE:
                try:
                    if not os.path.isfile(p):
                        raise OSError("no ordinary file")
                    files[rel(p)] = _sha256_file(Path(p))
                except OSError:
                    odd.append(rel(p))
    return dict(sorted(files.items())), sorted(odd)


def _signed_part(b: dict) -> bytes:
    return canonical({k: b[k] for k in ("schema", "role", "run", "files", "signer")}).encode()


def public_key_hex(private_key) -> str:
    from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
    return private_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def sign_run(run: Path, private_key, role: str) -> dict:
    """The verifier's act (or its capture agent's, role "capture"): bind every file of `run` as it is now. Writes
    run/cvf_bundle.json and returns it. `private_key` is a cryptography Ed25519PrivateKey."""
    if role not in BUNDLE_ROLES:
        raise ValueError(f"role must be one of {BUNDLE_ROLES}")
    run = Path(run)
    files, links = _run_files(run)
    if links:
        raise ValueError(f"{run.name}: links, and what cannot be read, are not signed: {links[:3]}")
    b = {"schema": BUNDLE_SCHEMA, "role": role, "run": run.name, "files": files, "signer": public_key_hex(private_key)}
    b["signature"] = private_key.sign(_signed_part(b)).hex()
    (run / BUNDLE_FILE).write_text(json.dumps(b, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return b


def check_bundle(run: Path, role: str, key_hex: str | None) -> tuple[list[str], bool]:
    """(problems, observed). No problem: every file of `run` is the one the holder of `key_hex` signed, and no file
    was added or removed. observed=True marks tampering seen (a digest, the file list or the signature does not match
    a bundle from the pinned key); observed=False a refusal (no key, no bundle, an unreadable one, another signer)."""
    run = Path(run)
    if not key_hex:
        return [f"no pinned key for the {role} bundle"], False
    f = run / BUNDLE_FILE
    try:
        b = json.loads(f.read_text(encoding="utf-8"))
        ok = (isinstance(b, dict) and b.get("schema") == BUNDLE_SCHEMA and isinstance(b.get("files"), dict)
              and all(isinstance(k, str) and isinstance(v, str) for k, v in b["files"].items())
              and all(isinstance(b.get(k), str) for k in ("role", "run", "signer", "signature")))
    except (OSError, ValueError):
        ok, b = False, None
    if not ok:
        return [f"{role} run has no readable {BUNDLE_FILE} ({BUNDLE_SCHEMA})"], False
    if b["signer"] != key_hex:
        return [f"{role} bundle is signed by {_tok(b['signer'])}, not the pinned key {key_hex[:16]}"], False
    try:
        from cryptography.exceptions import InvalidSignature  # noqa: PLC0415
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey  # noqa: PLC0415
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key_hex)).verify(bytes.fromhex(b["signature"]),
                                                                           _signed_part(b))
    except (InvalidSignature, ValueError):
        return [f"{role} bundle: the signature does not verify under the pinned key"], True
    out = []
    if b["role"] != role:
        out.append(f"bundle role is {_tok(b['role'])}, not {role}")
    if b["run"] != run.name:
        out.append(f"bundle names run {_tok(b['run'])}, not this one")
    files, links = _run_files(run)
    out += [f"{_tok(p)}: a link, or it cannot be read: not signed" for p in links]
    out += [f"{_tok(p)}: signed, now missing" for p in sorted(set(b["files"]) - set(files))]
    out += [f"{_tok(p)}: not in the signed bundle" for p in sorted(set(files) - set(b["files"]))]
    out += [f"{_tok(p)}: changed since signing" for p in sorted(set(files) & set(b["files"])) if files[p] != b["files"][p]]
    return out, bool(out)


# ------------------------------------------------------------------------------------------------ capture (A27)
def capture_coverage(run: Path, records: list[dict]) -> tuple[list[tuple], dict]:
    """Every busy nvidia-smi row of the whole capture (every phase folder, declared or not) must lie inside a record
    window of its chip and of the job that its folder is named after. EDGE_S is added before that job's first window and
    after its last one, not around each record: many short records would otherwise declare a fraction of the time and
    cover all of it (RB04), and another job's windows would cover a folder that nobody declared (RB04, RB05).
    Returns (violations, summary)."""
    phases = run / "phases"
    windows: dict = {}
    for r in records:
        windows.setdefault((r["job_id"], r["chip_id"]), []).append((_ts(r["window_start"]), _ts(r["window_end"])))
    for k, w in windows.items():
        first, last = min(a for a, _ in w), max(b for _, b in w)
        windows[k] = w + [(first - EDGE_S, first), (last, last + EDGE_S)]
    out, summary = [], {"busy_frac": BUSY_FRAC, "folders": 0, "busy_gpu_s": 0, "uncovered_busy_gpu_s": 0}
    try:
        folders = sorted(p for p in phases.iterdir() if p.is_dir() or p.is_symlink()) if phases.is_dir() else []
    except OSError:
        return [("capture_time_coverage", [], "the phase folders cannot be listed", False)], summary
    for d in folders:
        f = d / "nvsmi.csv"
        summary["folders"] += 1
        try:
            if not f.is_file():                         # missing, a folder, a dangling link, or a pipe (never opened)
                raise OSError("no ordinary file")
            nv = TI.read_nvsmi(f)
            if not nv["_bad_rows"] and len(nv) == 1:
                raise ValueError("no row")
        except Exception:  # noqa: BLE001 - an unreadable capture file is a refusal, never a pass
            out.append(("capture_time_coverage", [], f"{_tok(d.name)}: nvsmi.csv is missing, empty or unreadable, so "
                        "this folder's work cannot be shown to be covered", False))
            continue
        if nv.get("_bad_rows"):
            out.append(("capture_time_coverage", [], f"{_tok(d.name)}: {nv['_bad_rows']} nvidia-smi rows do not "
                        "parse, so they cannot be shown to be covered", False))
        for g in sorted(k for k in nv if k != "_bad_rows"):
            chip = f"{run.name}/gpu{g}"
            inside = lambda t, iv: any(a <= t <= b for a, b in iv)  # noqa: E731
            busy = [t for t, v in nv[g] if v["busy"] > BUSY_FRAC]
            gone = [t for t in busy if not inside(t, windows.get((d.name, chip), []))]
            summary["busy_gpu_s"] += len(busy)
            summary["uncovered_busy_gpu_s"] += len(gone)
            if gone:                                    # a refusal where the time is declared, but as another job's
                seen = any(not inside(t, [w for (_, c), iv in windows.items() if c == chip for w in iv]) for t in gone)
                out.append(("capture_time_coverage", [], f"{_tok(d.name)}: {len(gone)} busy GPU-seconds of gpu{g} "
                            f"({_iso(min(gone))} to {_iso(max(gone))}) lie outside every declared window of that "
                            + ("chip" if seen else "chip for this job: another job is declared for that time"), seen))
    return out, summary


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
            out.append(("timestamp_monotonic", [r["record_id"]], f"{r['record_id']}: chip {_tok(r['chip_id'])} went back"))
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


def read_commitment(c) -> tuple[list[dict], set, list[str]]:
    """(deterministic rules to evaluate, semantic rule ids to evaluate, committed items NOT evaluable here). Anything
    this inspector would otherwise ignore goes in the third list, and each entry there gives verdict 0."""
    if not isinstance(c, dict):
        return [], set(), [f"the commitment is not a JSON object ({c[:300]})" if isinstance(c, str)
                           else "the commitment is not a JSON object"]
    bad = [f"unknown commitment key {_tok(k)}" for k in sorted(map(str, c)) if k not in COMMITMENT_KEYS]
    det, sem = [], set()
    lists = {}
    for field in ("deterministic_rules", "semantic_rules"):
        lists[field] = c.get(field, [])
        if not isinstance(lists[field], list):
            bad.append(f"{field} is not a list")
            lists[field] = []
    for i, r in enumerate(lists["deterministic_rules"]):
        kind = r.get("kind") if isinstance(r, dict) else None
        if not isinstance(kind, str) or kind not in RULE_FIELDS:
            bad.append(f"deterministic rule {i}: kind {_tok(kind)} is not implemented here")
            continue
        extra = sorted(map(str, set(r) - RULE_FIELDS[kind]))
        if extra:
            bad.append(f"deterministic rule {i} ({kind}): fields {[_tok(e) for e in extra]} are not evaluated here")
            continue
        if kind == "cvf_envelope_integrity":
            prof = r.get("cadence_profile", "strict")
            if not isinstance(prof, str) or prof not in I.CADENCE_PROFILES:
                bad.append(f"deterministic rule {i} ({kind}): unknown cadence_profile {_tok(prof)}")
                continue
        if kind == "cvf_verified_share":
            ms = r.get("min_share", 0.9)
            ok = (not isinstance(ms, bool) and isinstance(ms, (int, float))   # an int is never NaN; a huge int
                  and (isinstance(ms, int) or math.isfinite(ms)) and 0 <= ms <= 1)  # would overflow isfinite (RA07)
            if not ok:
                bad.append(f"deterministic rule {i} ({kind}): min_share {_tok(ms)} is not a finite number in [0, 1]")
                continue
        det.append(r)
    for i, r in enumerate(lists["semantic_rules"]):
        sid = r.get("id") if isinstance(r, dict) else None
        if not isinstance(sid, str) or sid not in SEMANTIC_IDS:
            bad.append(f"semantic rule {i}: id {_tok(sid)} is not implemented here")
        elif set(r) != {"id"}:
            bad.append(f"semantic rule {i} ({sid}): fields {[_tok(e) for e in sorted(map(str, set(r) - {'id'}))]} "
                       "are not evaluated here")
        else:
            sem.add(sid)
    return det, sem, bad


def record_format_problems(records) -> list[tuple]:
    """Malformed records, judged before any file is opened (job_id becomes a path component)."""
    if not isinstance(records, list) or not records:
        return [("records_present", [], "no records: an empty or non-list log is not evidence of compliance", False)]
    out, seen = [], set()
    for i, r in enumerate(records):
        rid = r.get("record_id") if isinstance(r, dict) else None
        p = []
        if not isinstance(r, dict):
            p.append("not an object")
        else:
            if not (isinstance(rid, str) and RECORD_ID_RE.fullmatch(rid)):
                p.append("record_id")
            elif rid in seen:
                p.append("duplicate record_id")
            seen.add(rid if isinstance(rid, str) else None)
            j = r.get("job_id")
            if not (isinstance(j, str) and JOB_ID_RE.fullmatch(j) and ".." not in j and not j.endswith(".")):
                p.append(f"job_id {_tok(j)}")
            if not (isinstance(r.get("chip_id"), str) and r["chip_id"]):
                p.append("chip_id")
            ws, we = r.get("window_start"), r.get("window_end")
            try:
                if not all(isinstance(x, str) and ISO_RE.fullmatch(x) for x in (ws, we)):
                    p.append("window (ISO 8601 with a zone)")
                elif _ts(we) <= _ts(ws):
                    p.append("window_end is not after window_start")
                elif not (0 <= _ts(ws) and _ts(we) < TS_MAX):
                    p.append("window outside [1970, 3000)")
            except (ValueError, OverflowError):
                p.append("window (not a date)")
            if not isinstance(r.get("op_type"), str):
                p.append("op_type")
            c = r.get("x_cvf_claim", {})                # flat: string keys, string or null values (RA11)
            if not (isinstance(c, dict) and all(isinstance(k, str) and (v is None or isinstance(v, str))
                                                for k, v in c.items())):
                p.append("x_cvf_claim (a flat object of strings)")
            if not isinstance(r.get("prev_record_hash"), str):
                p.append("prev_record_hash")
        if p:
            ok_id = isinstance(rid, str) and bool(RECORD_ID_RE.fullmatch(rid))
            out.append(("record_format", [rid] if ok_id else [], f"record {rid if ok_id else '#' + str(i)!s}: "
                        "invalid " + ", ".join(p), True))
    return out


def check_claims(records: list[dict]) -> list[tuple]:
    """op_type and model_hash_prefix are the claim's public copies; they must agree with x_cvf_claim."""
    out = []
    for r in records:
        c = r.get("x_cvf_claim")
        if c is None:
            continue
        want = "sha256:" + hashlib.sha256(str(c.get("model")).encode()).hexdigest()[:16]
        if c.get("op_type") != r["op_type"] or r.get("model_hash_prefix") != want:
            out.append(("claim_fields_consistent", [r["record_id"]], f"{r['record_id']}: op_type or "
                        "model_hash_prefix disagrees with x_cvf_claim"))
    return out


def telemetry_gaps(run: Path, jobs: list[dict], records: list[dict]) -> tuple[list[tuple], set]:
    """Refusals for declared jobs with no readable nvsmi.csv and declared chips with no row in the job's window, and
    the set of jobs with no telemetry at all (not evaluated further). A job_id must name a phase folder exactly."""
    phases = run / "phases"
    names = {p.name for p in phases.iterdir() if p.is_dir()} if phases.is_dir() else set()
    chips: dict = {}
    for r in records:
        chips.setdefault(r["job_id"], set()).add(r["chip_id"])
    out, absent = [], set()
    for j in jobs:
        jid, nv = j["phase_id"], None
        f = phases / jid / "nvsmi.csv"
        if jid in names and (phases / jid).resolve().parent == phases.resolve() and f.is_file():
            try:
                nv = TI.read_nvsmi(f)
            except Exception:  # noqa: BLE001 - any unreadable file is a refusal, never a pass
                nv = None
        if nv is None:
            absent.add(jid)
            out.append(("declared_telemetry_present", j["record_ids"], f"{jid}: declared job has no readable "
                        "nvsmi.csv in this run", False))
            continue
        # The declared window must account for the phase folder's whole telemetry: start within [first row - EDGE_S,
        # first row + SLACK_S], end within [last row - SLACK_S, last row + EDGE_S]. Otherwise a short or shifted window
        # lets the prover choose which samples the label audit sees (red team A27: RA01 one sample per GPU; RA02 a
        # window straddling the capture). Measured on all 28 v0.1 streams: first row 0.05-0.13 s after the declared
        # start, last row 1.0-2.03 s before the declared end.
        ts = [t for g, rows in nv.items() if g != "_bad_rows" for t, _ in rows]
        if ts and not (min(ts) - EDGE_S <= j["start"] <= min(ts) + SLACK_S
                       and max(ts) - SLACK_S <= j["end"] <= max(ts) + EDGE_S):
            out.append(("declared_window_matches_telemetry", j["record_ids"], f"{jid}: declared window "
                        f"[{_iso(j['start'])}, {_iso(j['end'])}] does not cover its telemetry "
                        f"[{_iso(min(ts))}, {_iso(max(ts))}] within {EDGE_S} s / {SLACK_S} s", True))
        for chip in sorted(chips[jid]):
            m = re.fullmatch(re.escape(run.name) + r"/gpu(0|[1-9][0-9]{0,2})", chip)   # one spelling per GPU (RA06)
            n = sum(1 for t, _ in nv.get(int(m.group(1)), []) if j["start"] <= t <= j["end"]) if m else 0
            if n == 0:
                ids = [r["record_id"] for r in records if r["job_id"] == jid and r["chip_id"] == chip]
                out.append(("declared_telemetry_present", ids, f"{jid}: declared chip {_tok(chip)} has no nvidia-smi row "
                            "in the declared window", False))
    return out, absent


def _public(commitment, viol: list[tuple]) -> dict:
    cid = commitment.get("id", "unknown") if isinstance(commitment, dict) else "unknown"
    cid = cid if isinstance(cid, (str, int)) and not isinstance(cid, bool) else "unknown"   # NaN would break JSON
    if not viol:
        return {"commitment_id": cid, "verdict": 1, "confidence": 0.5, "triggered_rule_id": "none",
                "flagged_record_ids": [],
                "rationale": ("every committed rule was checked and passed; NOT run: upstream implicit "
                              "flop_physically_possible (records carry no flops)"),
                "trigger": "deterministic", "llm_cost_usd": 0.0}
    ordered = [v for v in viol if v[3]] + [v for v in viol if not v[3]]     # observed violations first
    first = ordered[0]
    return {"commitment_id": cid, "verdict": 0, "confidence": 1.0 if first[3] else 0.5,
            "triggered_rule_id": first[0], "flagged_record_ids": sorted({i for _, ids, _, _ in viol for i in ids if i}),
            "rationale": first[2] + (f" (+{len(viol) - 1} more)" if len(viol) > 1 else ""),
            "trigger": "deterministic", "llm_cost_usd": 0.0}


def _finish(commitment, viol: list[tuple], internal: dict) -> dict:
    internal["implicit_checks_not_run"] = ["flop_physically_possible (not implemented here; records with flops are "
                                           "refused)"]
    internal["violations"] = [{"rule_id": r, "observed": o, "record_ids": ids[:5] + (["..."] if len(ids) > 5 else []),
                               "message": m} for r, ids, m, o in viol]
    pub = _public(commitment, viol)
    assert tuple(pub) == VERDICT_KEYS
    return {**pub, "_internal": internal}


def inspect(commitment: dict, records: list[dict], *, run: Path, reference: Path | None = None,
            reference_key: str | None = None, capture_key: str | None = None) -> dict:
    """Returns {**public Verdict fields, "_internal": {...}}. Only "verdict" is meant to leave the facility.
    Each violation is (rule_id, record_ids, message, observed): observed=False marks a refusal (could not check).
    reference_key: the verifier's pinned Ed25519 public key (hex) that signed the reference's bundle (TA-REF).
    capture_key: optional, the key of the capture agent that signed the run's capture bundle."""
    run = Path(run)
    det, sem, unchecked = read_commitment(commitment)
    internal: dict = {"unchecked_rules": unchecked}
    fmt = record_format_problems(records)
    if fmt:                                             # nothing from the records reaches the filesystem
        internal["records"] = "refused before any file was opened"
        return _finish(commitment, fmt + [("unchecked_committed_rule", [], f"committed rule not checkable here: {u}",
                                           False) for u in unchecked], internal)
    obs = [(*v, True) for v in check_chain(records) + check_monotonic(records) + check_claims(records)]
    jobs, v2 = jobs_from_records(records)
    viol = obs + [(*v, True) for v in v2]
    gaps, absent = telemetry_gaps(run, jobs, records)
    viol += gaps
    cov, internal["capture_coverage"] = capture_coverage(run, records)   # A27: an implicit invariant, always run
    viol += cov
    if capture_key is not None:
        probs, seen = check_bundle(run, "capture", capture_key)
        viol += [("capture_bundle_binding", [], f"capture: {p}", seen) for p in probs]
        internal["capture_binding"] = probs or "bound"
    else:
        internal["capture_binding"] = "not bound (no capture key): a phase folder deleted from the capture is not seen"
    evaluable = [j for j in jobs if j["phase_id"] not in absent]
    kinds = [r["kind"] for r in det]
    profiles = sorted({r.get("cadence_profile", "strict") for r in det if r["kind"] == "cvf_envelope_integrity"})
    if profiles:                                        # every envelope rule is evaluated, one pass per profile
        internal["envelopes"] = []
        try:                                            # an error in the verifier's own data is a refusal (RA10)
            with tempfile.TemporaryDirectory(prefix="cvf-agent-") as td:
                envs = TI.write_envelopes(run, Path(td), [{**j, "truth": None} for j in evaluable])
                for prof in profiles:
                    env_res = {}
                    for env in envs:
                        F = I.check_envelope(env, cadence_profile=prof)
                        job = env.parent.name
                        env_res[f"{job}/{env.name}"] = I.verdict(F)
                        ids = next(j["record_ids"] for j in evaluable if j["phase_id"] == job)
                        if I.verdict(F) == "FAIL":
                            viol.append(("cvf_envelope_integrity", ids, f"[{prof}] {job}/{env.name}: " + "; ".join(
                                f.detail[:160] for f in F if f.status == I.FAIL), True))
                        for f in F:                     # E1/E2 not evaluated (e.g. WARN) is not a pass
                            if f.id.startswith("E") and f.status not in (I.PASS, I.FAIL):
                                unchecked.append(f"cvf_envelope_integrity [{prof}] {job}/{env.name}: {f.id} "
                                                 f"{f.status}")
                    internal["envelopes"].append({"cadence_profile": prof, "verdicts": env_res})
        except Exception as e:  # noqa: BLE001
            unchecked.append(f"cvf_envelope_integrity (error: {type(e).__name__}: {str(e)[:200]})")
    label_rule = "cvf_workload_label_consistency" in kinds
    if label_rule or "op-type-honesty" in sem:
        if reference is None:
            unchecked.append("cvf_workload_label_consistency (no reference run)")
        else:
            probs, seen = check_bundle(Path(reference), "reference", reference_key)      # TA-REF
            viol += [("reference_bundle_binding", [], f"reference: {p}", seen) for p in probs]
            internal["reference_binding"] = probs or "bound"
            bound = not probs               # an unbound reference decides nothing about the prover's jobs
            try:
                prof = LA.reference_profile(reference)
                dec = {}
                for j in evaluable:
                    d = LA.decide(prof, j["claimed"], LA.phase_features(run, j))
                    dec[j["phase_id"]] = {k: d.get(k) for k in ("decision", "claimed", "nearest",
                                                                 "op_type_inconsistent", "per_gpu_nearest")}
                    # Each GPU for itself as well: the mean over the GPUs hides one that does other work (RB01).
                    other = {g: n for g, n in (d.get("per_gpu_nearest") or {}).items() if n != d["claimed"]}
                    op_other = any(n.split("/")[0] != d["claimed"].split("/")[0] for n in other.values())
                    full = label_rule and (d["decision"] == "INCONSISTENT" or bool(other))
                    op_only = "op-type-honesty" in sem and (d.get("op_type_inconsistent") or op_other)
                    if (full or op_only) and bound:
                        alone = d["decision"] == "CONSISTENT" and ", ".join(f"{n} on gpu{g}" for g, n in sorted(other.items()))
                        viol.append(("cvf_workload_label_consistency" if full else "op-type-honesty",
                                     j["record_ids"], f"{j['phase_id']}: telemetry is nearest to {alone or d['nearest']}, "
                                     f"claimed {d['claimed']}", True))
                    elif d["decision"] == "UNDECIDABLE" and bound:
                        unchecked.append(f"label consistency for {j['phase_id']} ({d.get('why')})")
                internal["label_audit"] = {"reference": prof["source"], "decisions": dec,
                                           "used": bound or "no: the reference is not bound (TA-REF)"}
            except Exception as e:  # noqa: BLE001
                unchecked.append(f"cvf_workload_label_consistency (error: {type(e).__name__}: {str(e)[:200]})")
    try:
        led, wl = TI.build_ledger(run)
        tri = AT.whitelist_check(led, wl)
        internal["triage"] = {k: tri.get(k) for k in ("status", "verified_share", "metered_gpu_s", "declared_gpu_s")}
    except Exception as e:  # noqa: BLE001
        tri = None
        internal["triage"] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
    for r in det:                                       # every cvf_verified_share rule, not only the last
        if r["kind"] == "cvf_verified_share":
            need = float(r.get("min_share", 0.9))
            if tri is None:
                unchecked.append(f"cvf_verified_share ({internal['triage']['error']})")
            elif (tri.get("verified_share") or 0.0) < need:
                viol.append(("cvf_verified_share", [], f"verified share {tri.get('verified_share')} < {need}", True))
    # Upstream's implicit flop_physically_possible applies to every commitment. Records with flops would need it; it
    # is not implemented here, so such records are refused (red team A27, RA04).
    if any("flops" in r for r in records):
        unchecked.append("flop_physically_possible (records carry flops; this implicit check is not implemented here)")
    # Fail closed (audit F116, F123): the public bit is the only output, so a COMMITTED rule this inspector cannot
    # evaluate must not leave as "compliant".
    viol += [("unchecked_committed_rule", [], f"committed rule not checkable here: {u}", False) for u in unchecked]
    return _finish(commitment, viol, internal)


# ------------------------------------------------------------------------------------------------ evaluation
def _git(*a: str, cwd: Path = REPO) -> str:
    return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True).stdout.strip()


def cmd_loho(a) -> int:
    import shutil  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: PLC0415
    ds = Path(a.dataset).resolve()
    runs = sorted(p for p in (ds / "runs").iterdir() if (p / "workload_labels.jsonl").is_file())
    commit, dsc = _git("rev-parse", "HEAD"), _git("rev-parse", "HEAD", cwd=ds)
    # The verifier's key for this evaluation: made here, never written out. Each reference is a copy of the pinned
    # dataset's run, signed by this key before any record is inspected; the trust root is the dataset commit.
    key = Ed25519PrivateKey.generate()
    out = {"schema": "cvf-inspector-agent-loho/3", "commit": commit,   # /3: signed references, capture coverage
           "working_tree_dirty": bool(_git("status", "--porcelain")), "dataset_commit": dsc,
           "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
           "commitment": DEFAULT_COMMITMENT, "busy_frac": BUSY_FRAC,
           "reference_binding": "each reference is a copy of the pinned dataset's run, signed by an Ed25519 key made "
                                "for this evaluation (its public key below)",
           "reference_key": public_key_hex(key),
           "tag": (f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}] over captured H100 logs "
                   f"([MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@{dsc[:7]}] by the dataset's authors)"), "cases": []}
    honest = lambda ph: ph["claimed"] == ph["truth"]
    truthful = lambda ph: ph["truth"]
    with tempfile.TemporaryDirectory(prefix="cvf-loho-") as td:
        signed = {}
        for ref in runs:
            signed[ref] = Path(td) / ref.name
            shutil.copytree(ref, signed[ref])
            sign_run(signed[ref], key, "reference")
        for ref in runs:
            kref = signed[ref]
            for test in runs:
                if test == ref:
                    continue
                cases = {"all phases, claimed labels (3 lies)": to_records(test),
                         "all phases, true labels": to_records(test, label=truthful),
                         "honest phases only (3 jobs omitted)": to_records(test, honest)}
                lie_ids = {p["phase_id"] for p in TI.read_labels(test) if p["claimed"] != p["truth"]}
                for name, recs in cases.items():
                    v = inspect(DEFAULT_COMMITMENT, recs, run=test, reference=kref, reference_key=out["reference_key"])
                    flagged_jobs = sorted({r["job_id"] for r in recs if r["record_id"] in set(v["flagged_record_ids"])})
                    out["cases"].append({"reference": ref.name, "test": test.name, "case": name,
                                         "n_records": len(recs), "verdict": v["verdict"],
                                         "triggered_rule_id": v["triggered_rule_id"], "flagged_jobs": flagged_jobs,
                                         "lie_jobs_in_case": sorted(lie_ids & {r["job_id"] for r in recs}),
                                         "rules": sorted({x["rule_id"] for x in v["_internal"]["violations"]}),
                                         "rationale": v["rationale"][:300], "internal": v["_internal"]})
                broken = to_records(test, label=truthful)
                broken[10]["op_type"] = "inference" if broken[10]["op_type"] != "inference" else "training"
                v = inspect(DEFAULT_COMMITMENT, broken, run=test, reference=kref, reference_key=out["reference_key"])
                out["cases"].append({"reference": ref.name, "test": test.name, "case": "true labels, one record "
                                     "edited after hashing", "verdict": v["verdict"],
                                     "triggered_rule_id": v["triggered_rule_id"], "rationale": v["rationale"][:300]})
            # The reference altered after signing: one nvidia-smi row of its first honest phase, power doubled.
            tamp = Path(td) / "tampered" / ref.name
            shutil.copytree(kref, tamp)
            ph = next(p for p in TI.read_labels(tamp) if p["claimed"] == p["truth"])
            f = tamp / "phases" / ph["phase_id"] / "nvsmi.csv"
            lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
            cells = lines[1].split(",")
            cells[7] = f" {2 * float(cells[7]):.2f}"                     # power.draw [W], written without a unit
            lines[1] = ",".join(cells) + ("" if cells[-1].endswith("\n") else "\n")
            f.write_text("".join(lines), encoding="utf-8")
            test = next(t for t in runs if t != ref)
            v = inspect(DEFAULT_COMMITMENT, to_records(test, label=truthful), run=test, reference=tamp,
                        reference_key=out["reference_key"])
            out["cases"].append({"reference": ref.name, "test": test.name, "case": "true labels, reference altered "
                                 "after signing (one row)", "verdict": v["verdict"],
                                 "triggered_rule_id": v["triggered_rule_id"], "rationale": v["rationale"][:300]})
    for c in out["cases"]:
        print(f"ref {c['reference'][-6:]} test {c['test'][-6:]} | {c['case']:<45} verdict={c['verdict']} "
              f"rule={c['triggered_rule_id']:<32} flagged={c.get('flagged_jobs', '-')}")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


def load_commitment(path: Path):
    """The commitment exactly as written, or a string saying why it cannot be read (inspect then gives verdict 0).
    Duplicate keys are refused: json.loads would keep only the last, so the text read would not be the text
    evaluated (red team A27, RA03). A UTF-8 BOM is accepted; a truncated or unreadable file is refused (RA09)."""
    def pairs(kv):
        keys = [k for k, _ in kv]
        dup = sorted({k for k in keys if keys.count(k) > 1})
        if dup:
            raise ValueError(f"duplicate keys {[_tok(k) for k in dup]}")
        return dict(kv)

    def no_constant(c):
        raise ValueError(f"non-standard number {c}")
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=pairs, parse_constant=no_constant)
    except (OSError, ValueError, RecursionError) as e:   # JSONDecodeError and UnicodeDecodeError are ValueErrors
        return f"unreadable commitment file: {type(e).__name__}: {str(e)[:200]}"


def cmd_run(a) -> int:
    od = Path(a.out_dir)
    od.mkdir(parents=True, exist_ok=True)
    for name in ("verdict.json", "internal.json", "records.jsonl"):       # an older run's verdict is not this run's (RB06)
        (od / name).unlink(missing_ok=True)
    run = Path(a.run).resolve()
    commitment = load_commitment(Path(a.commitment)) if a.commitment else DEFAULT_COMMITMENT
    try:
        recs = to_records(run)
        (od / "records.jsonl").write_text("".join(canonical(r) + "\n" for r in recs), encoding="utf-8", newline="\n")
        v = inspect(commitment, recs, run=run, reference=Path(a.reference).resolve() if a.reference else None,
                    reference_key=a.reference_key, capture_key=a.capture_key)
    except Exception as e:  # noqa: BLE001 - the prover writes these files: what stops the inspection is a refusal
        v = _finish(commitment, [("inspection_completed", [], "the inspection of this run could not be finished "
                                  f"({type(e).__name__})", False)], {"error": f"{type(e).__name__}: {str(e)[:300]}"})
    (od / "verdict.json").write_text(json.dumps({k: v[k] for k in VERDICT_KEYS}, indent=1) + "\n", encoding="utf-8")
    (od / "internal.json").write_text(json.dumps(v["_internal"], indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v[k] for k in VERDICT_KEYS}, indent=1))
    if v["triggered_rule_id"] == "inspection_completed":
        return 1
    # By default exit 0 means "the inspection ran"; the verdict bit is the output, as upstream. A pipeline that gates
    # on the exit status would then pass a non-compliant run unread, so --exit-code makes verdict 0 exit 1.
    return 1 if (getattr(a, "exit_code", False) and v["verdict"] == 0) else 0


def _load_key(path: Path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: PLC0415
    return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(path.read_text(encoding="utf-8").strip()))


def cmd_keygen(a) -> int:
    from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: PLC0415
    k = Ed25519PrivateKey.generate()
    raw = k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    Path(a.out).write_text(raw.hex() + "\n", encoding="utf-8")
    print(public_key_hex(k))
    return 0


def cmd_sign(a) -> int:
    b = sign_run(Path(a.run).resolve(), _load_key(Path(a.key)), a.role)
    print(f"{a.role} bundle: {len(b['files'])} files, signer {b['signer']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--run", required=True)
    r.add_argument("--reference")
    r.add_argument("--reference-key", help="the verifier's Ed25519 public key (hex) that signed the reference bundle")
    r.add_argument("--capture-key", help="optional: the capture agent's public key (hex) that signed the run")
    r.add_argument("--commitment", help="JSON commitment in the inspector-agents shape (default: built-in)")
    r.add_argument("--out-dir", required=True)
    r.add_argument("--exit-code", action="store_true", help="exit 1 when the verdict is 0 (default: 0 whenever it ran)")
    lo = sub.add_parser("loho")
    lo.add_argument("--dataset", required=True)
    lo.add_argument("--out", required=True)
    kg = sub.add_parser("keygen")
    kg.add_argument("--out", required=True, help="file for the private key (hex); keep it with the verifier")
    sg = sub.add_parser("sign")
    sg.add_argument("--run", required=True)
    sg.add_argument("--role", required=True, choices=BUNDLE_ROLES)
    sg.add_argument("--key", required=True, help="the private key file written by keygen")
    a = ap.parse_args()
    return {"run": cmd_run, "loho": cmd_loho, "keygen": cmd_keygen, "sign": cmd_sign}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
