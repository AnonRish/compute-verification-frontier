"""SAIN Plan governance-step receipts: a state machine over Steps 1-4, with covert and overt defection kept apart.

Source (cited, not committed; packages/silicon/docs/SOURCES.md): D. Krueger (Evitable), *The SAIN Plan*, Dec 2026,
PDF SHA-256 a7bec2db...694ac. "One possible sequence of governance for chips" (pp. 6-7):
  Step 1  "Unplug the datacenters" ... verified by national technical means (e.g. satellites); note 7: "exhaustive
          attestation" as a less intrusive alternative.
  Step 2  training-capable chips "indefinitely decommissioned", "have on-chip mechanisms installed, or it is otherwise
          verified they aren't being used for training"; "in addition or instead, whole-lab inspection".
  Step 3  optional: "Inference-only" chips "which can only be used to run particular white-listed models".
  Step 4  "tested and destroyed, or transitioned to a more permanent governance regime, e.g. in dedicated,
          internationally-monitored facilities".
  "Steps 1, 2, and 4 above correspond to increasingly permanent and durable governance arrangements." (p. 7)
Covert and overt defection (pp. 4, 6): besides cheating in secret, a party may "tear up the agreement"; approaches
that "control or monitor the computations of chips" are less robust to overt defection than dismantling the supply
chain or a hardwired pause, because governed chips could be seized and retrofitted.

This module encodes that text as checks, nothing more. Which mechanism counts as which is the module's reading,
stated in MECHANISMS, and a receipt cannot relabel it. A receipt is a claim; whether its evidence holds is decided by
the evidence it cites, and evidence tagged PHYSICAL or POLICY is never counted as verified by this repository.

Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime

SCHEMA = "cvf.sain-receipt/1"

# step -> (stage, what the step needs)
STEPS = {
    "S1_unplug": 1, "S1_exhaustive_attestation": 1,
    "S2_decommissioned": 2, "S2_on_chip_mechanism": 2, "S2_whole_lab_inspection": 2,
    "S3_inference_only": 3,
    "S4_destroyed": 4, "S4_transitioned": 4,
}

# kind -> what it defends against. Covert: finds hidden cheating while the agreement stands. Overt: makes open
# defection (seizing the chips and resuming training) slow or impossible, whatever the monitoring sees.
MECHANISMS = {
    "national_technical_means": "covert", "software_attestation": "covert", "exhaustive_attestation": "covert",
    "telemetry": "covert", "closure": "covert", "on_chip_mechanism": "covert", "inspection": "covert",
    "inference_only_silicon": "overt", "decommissioning_custody": "overt", "tamper_responsive_enclosure": "overt",
    "destruction": "overt", "international_custody": "overt",
}

# what each step must carry, as kinds (any one of each inner tuple)
REQUIRES = {
    "S1_unplug": [("national_technical_means",)],
    "S1_exhaustive_attestation": [("exhaustive_attestation",)],
    "S2_decommissioned": [("decommissioning_custody",)],
    "S2_on_chip_mechanism": [("on_chip_mechanism",)],
    "S2_whole_lab_inspection": [("inspection",)],
    "S3_inference_only": [("inference_only_silicon",)],
    "S4_destroyed": [("destruction",)],
    "S4_transitioned": [("international_custody",), ("inspection", "on_chip_mechanism", "telemetry")],
}

MEASURED_OR_PROVED = ("MEASURED_HW", "MEASURED_CPU", "MEASURED_CPU_OVER_PUBLIC_HW", "LEAN_PROVED", "SBY_PROVED")
TAG = re.compile(r"\[(MEASURED_HW|MEASURED_CPU_OVER_PUBLIC_HW|MEASURED_CPU|LEAN_PROVED|SBY_PROVED|SIMULATED_ONLY|"
                 r"UNCOMPILED_NO_NVCC|GPU_REQUIRED_UNRUN|PHYSICAL|POLICY)(:[^\]]*)?\]")
POP_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
HEX64 = re.compile(r"[0-9a-f]{64}")
UTC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z")


def issued(r: dict) -> datetime:
    """issued_utc as a time (compared as times, not strings: "...00.5Z" is after "...00Z"). RFC 3339 hours run
    00-23. Hour 24 is refused here because `fromisoformat` disagrees across versions: Python 3.12 refuses
    "T24:00:00", and Python 3.14 reads it as the next day's midnight."""
    s = r["issued_utc"]
    if s[11:13] == "24":
        raise ValueError(f"hour 24 in {s!r}")
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def receipt_sha256(r: dict) -> str:
    return hashlib.sha256(canon(r)).hexdigest()


def check_receipt(r: dict) -> list:
    """Problems with one receipt on its own; [] is a well-formed receipt (not a verified one)."""
    p = []
    if not isinstance(r, dict):
        return ["receipt is not an object"]
    extra = set(r) - {"schema", "step", "population", "mechanisms", "evidence", "prev_receipt_sha256", "issued_utc"}
    if extra:
        p.append(f"unknown fields {sorted(extra)}")
    if r.get("schema") != SCHEMA:
        p.append(f"schema is {r.get('schema')!r}, not {SCHEMA}")
    step = r.get("step")
    if step not in STEPS:
        return p + [f"step {step!r} is not one of {sorted(STEPS)}"]
    pop = r.get("population")
    if not (isinstance(pop, dict) and isinstance(pop.get("id"), str) and POP_ID.fullmatch(pop["id"])
            and isinstance(pop.get("chips"), int) and not isinstance(pop.get("chips"), bool) and pop["chips"] >= 0):
        p.append("population must be {id: [a-z0-9._-], chips: integer >= 0}")
    mechs = r.get("mechanisms")
    if not isinstance(mechs, list) or not mechs:
        return p + ["mechanisms must be a non-empty list"]
    kinds = set()
    for m in mechs:
        kind = m.get("kind") if isinstance(m, dict) else None
        if kind not in MECHANISMS:
            p.append(f"mechanism kind {kind!r} is not known"); continue
        if m.get("defends_against") != MECHANISMS[kind]:
            p.append(f"{kind} defends against {MECHANISMS[kind]} defection, not {m.get('defends_against')!r}: "
                     "a receipt cannot relabel a mechanism")
        kinds.add(kind)
    for need in REQUIRES[step]:
        if not kinds & set(need):
            p.append(f"{step} needs one of {list(need)}")
    if step == "S3_inference_only":
        refs = [e.get("ref", "") for e in r.get("evidence", []) if isinstance(e, dict)]
        if not any(x.startswith("whitelist:") for x in refs):
            p.append("S3_inference_only needs the white-listed model manifest as evidence (ref 'whitelist:...')")
    ev = r.get("evidence")
    if not isinstance(ev, list):
        p.append("evidence must be a list")
    else:
        for e in ev:
            if not (isinstance(e, dict) and isinstance(e.get("tag"), str) and TAG.fullmatch(e["tag"])
                    and isinstance(e.get("ref"), str) and e["ref"]):
                p.append(f"evidence {e!r:.60}: needs a known [TAG] and a ref")
    prev = r.get("prev_receipt_sha256")
    if prev is not None and not (isinstance(prev, str) and HEX64.fullmatch(prev)):
        p.append("prev_receipt_sha256 must be null or 64 lowercase hex")
    if not (isinstance(r.get("issued_utc"), str) and UTC.fullmatch(r["issued_utc"])):
        p.append("issued_utc must be an RFC 3339 UTC time ending in Z")
    else:
        try:
            issued(r)
        except ValueError:
            p.append(f"issued_utc {r['issued_utc']!r} is not a real time")
    return p


def check_chain(receipts: list) -> list:
    """Problems with a population's receipts in order: each well formed, hash-linked to the one before, one
    population, chips never added, stages never going back, and Step 2 never skipped on the way to Step 4
    (Step 3 is optional, p. 6). Re-issuing a receipt at the same stage is allowed."""
    p = []
    for i, r in enumerate(receipts):
        p += [f"#{i}: {x}" for x in check_receipt(r)]
    if p:
        return p
    for i, r in enumerate(receipts):
        want = receipt_sha256(receipts[i - 1]) if i else None
        if r["prev_receipt_sha256"] != want:
            p.append(f"#{i}: prev_receipt_sha256 does not match receipt #{i - 1}" if i else
                     "#0: the first receipt has a prev_receipt_sha256")
        if i:
            a, b = receipts[i - 1], r
            if b["population"]["id"] != a["population"]["id"]:
                p.append(f"#{i}: population changes from {a['population']['id']} to {b['population']['id']}")
            if b["population"]["chips"] > a["population"]["chips"]:
                p.append(f"#{i}: chips rise from {a['population']['chips']} to {b['population']['chips']}")
            sa, sb = STEPS[a["step"]], STEPS[b["step"]]
            if sb < sa:
                p.append(f"#{i}: {b['step']} goes back from stage {sa} to {sb}")
            if sb > sa + 1 and not (sa == 2 and sb == 4):
                p.append(f"#{i}: {a['step']} -> {b['step']} skips a stage")
            if issued(b) < issued(a):
                p.append(f"#{i}: issued before the receipt it follows")
    if receipts and STEPS[receipts[0]["step"]] != 1:
        p.append(f"#0: a chain starts at Step 1, not {receipts[0]['step']}")
    return p


def defection_report(r: dict) -> dict:
    """Which kind of defection a (well-formed) receipt's mechanisms address, and what kind of evidence it cites.
    Covert and overt are reported separately and never summed (pp. 4, 6). Measured or proved, simulated, outside
    software (PHYSICAL, POLICY) and not run are counted apart: none of them stands in for another."""
    kinds = {m["kind"] for m in r["mechanisms"]}
    tags = [TAG.fullmatch(e["tag"]).group(1) for e in r["evidence"]]
    return {
        "step": r["step"],
        "covert": sorted(k for k in kinds if MECHANISMS[k] == "covert"),
        "overt": sorted(k for k in kinds if MECHANISMS[k] == "overt"),
        "barrier_to_overt_defection": any(MECHANISMS[k] == "overt" for k in kinds),
        "evidence_measured_or_proved": sum(t in MEASURED_OR_PROVED for t in tags),
        "evidence_simulated": sum(t == "SIMULATED_ONLY" for t in tags),
        "evidence_outside_software": sum(t in ("PHYSICAL", "POLICY") for t in tags),
        "evidence_not_run": sum(t in ("UNCOMPILED_NO_NVCC", "GPU_REQUIRED_UNRUN") for t in tags),
    }
