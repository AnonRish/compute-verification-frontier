#!/usr/bin/env python3
"""COVERAGE_SCORECARD: one table per source this repository answers to, built from files that already record the
evidence, never from a status typed here without a source.

    python evidence/traceability/coverage_scorecard.py --silicon evidence/phase6_silicon/wsl_gates_1133acf \
        --out evidence/COVERAGE_SCORECARD

Sources and where each status comes from:
  Canary P001-P127   evidence/CANARY_MATRIX.md (section 5.1, the last audit) and WORK_PLAN.md. Only P018, P019 and
                     P022 were supplied; the other 124 IDs are NOT_IN_REPO, with no title (none can be checked).
  Canary Areas       C03, C08, C10, C11, from the same sections.
  AI Security RFDs   rfd_index.json (42). The 8 packaged RFDs carry the vendored suite's result; for the other 34
                     the mapping is by title only (the RFD texts are not in the repository) unless a component
                     cites the RFD number itself, and every cited path is checked to exist.
  Plan A, Hardwired  evidence/traceability/TRACEABILITY.json (trace_run.py: every cited test run).
  Pause (75 rows)
  Hardwired Pause    closure.pause.paper_claims.check_all(): the 114 printed numbers, re-derived here.
  numbers
  VCAD               packages/silicon specs and modules, with their tests' outcomes from the silicon gate 2 JUnit
                     file given by --silicon (and its gate2.json for the SBY proofs).
  SAIN Plan          packages/contracts (sain, census, regime), closure.pause.fab (lithography census) and
                     benchmarks/verification_arena (exhaustive attestation); the contracts tests and the pilot's
                     test_pause_fab.py are run by this script.
A row's tag says what kind of evidence it has; PHYSICAL and POLICY rows claim nothing for software.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "packages" / "pilot" / "src"), str(ROOT / "packages" / "contracts")]

from closure.pause import paper_claims as PAPER  # noqa: E402
from cvf_contracts import sain as SAIN  # noqa: E402
from cvf_contracts.redact import redact  # noqa: E402

RFD_INDEX = ROOT / "packages/pilot/external/aisecurity-rfds/docs/rfd_index.json"
PACKAGED_RFDS = {1, 2, 31, 32, 33, 34, 35, 37}


def git(*a: str) -> str | None:
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def need(path: str) -> str:
    if not (ROOT / path).exists():
        raise SystemExit(f"scorecard cites a path that does not exist: {path}")
    return path


def need_text(path: str, text: str) -> str:
    body = (ROOT / need(path)).read_text(encoding="utf-8")
    if text not in body:
        raise SystemExit(f"{path} no longer says {text!r}: re-read it before the scorecard repeats it")
    return path


# ---------------------------------------------------------------------------------------------------- Canary
CANARY_SUPPLIED = {
    "P018": ("C03", "Telemetry read-path integrity and accuracy", "Analyzed", "Blocked", "GPU_REQUIRED",
             "| P018 | C03 | Analyzed | **Blocked**",
             "No authenticated power or clock read path has run on hardware. RTL telemetry proofs exist, but the "
             "composed proof runs without the telemetry observer (W5)."),
    "P019": ("C03", "Bounding compute from power and analog measurement", "Started", "Blocked", "GPU_REQUIRED",
             "| P019 | C03 | Started | **Blocked** on hardware",
             "Simulation and a frozen H100/H200 kit only; the time-channel results are [SIMULATED_ONLY]."),
    "P022": ("C03", "Training-run power signature", "Started", "Blocked", "GPU_REQUIRED",
             "| P022 | C03 | Started | **Blocked**",
             "No own training-run trace. Over published H200 traces (Kimpson) training windows rank above all "
             "others, but our logistic regression's calibrated false-alarm rate does not transfer (10.1% for 1%; "
             "not Kimpson's own detector) "
             "[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]."),
}
CANARY_AREAS = {
    "C03": ("Power and telemetry (P018, P019, P022)", "Blocked", "| Area C03 | C03 |",
            "Blocked on hardware for all three problems."),
    "C08": ("Roots of trust / TEEs", "Started", "| Area C08 | C08 |",
            "RTL level: SBY proofs, Lean contracts and firmware tests; nothing on an FPGA or silicon."),
    "C10": ("Replay / determinism", "Blocked", "| Area C10 | C10 |",
            "The GEMM determinism step of the frozen kit has not run (no GPU)."),
    "C11": ("Verifiable computation, ZK", "Started", "| Area C11 | C11 |",
            "Lean-proved bf16 lookup verifiers; not zero-knowledge, not a model-level relation. Problem IDs "
            "inside C11 were not supplied."),
}


def canary() -> dict:
    src = "evidence/CANARY_MATRIX.md"
    rows = []
    for i in range(1, 128):
        pid = f"P{i:03d}"
        if pid in CANARY_SUPPLIED:
            area, title, cstat, wstat, plan, anchor, note = CANARY_SUPPLIED[pid]
            rows.append({"id": pid, "area": area, "title_as_supplied": title, "canary_status": cstat,
                         "workspace_status": wstat, "plan_status": plan, "note": note,
                         "source": need_text(src, anchor)})
        else:
            rows.append({"id": pid, "area": None, "title_as_supplied": None, "canary_status": None,
                         "workspace_status": "NOT_IN_REPO", "plan_status": "NOT_IN_REPO",
                         "note": "catalogue not vendored: no title or mapping is invented", "source": src})
    areas = []
    for aid, (title, wstat, anchor, note) in CANARY_AREAS.items():
        areas.append({"id": aid, "title_as_supplied": title, "workspace_status": wstat, "note": note,
                      "source": need_text(src, anchor)})
    need_text("WORK_PLAN.md", "| P001-P017, P020, P021, P023-P127 (124 IDs) | none | `NOT_IN_REPO` |")
    return {"n": len(rows), "counts": dict(Counter(r["workspace_status"] for r in rows)), "rows": rows,
            "areas": areas}


# ---------------------------------------------------------------------------------------------------- RFDs
# (status, [paths], note). SELF_CITED: the component names the RFD itself. BY_TITLE: this scorecard's reading of
# the RFD's title against the component; the RFD text is not in the repository.
RFD_MAP: dict[int, tuple[str, list[str], str]] = {
    3: ("BY_TITLE", ["packages/pilot/external/covert-timing-warden"],
        "timing covert channels in a tapped inference cluster; not channels trained into a model"),
    4: ("NOT_ADDRESSED", [], ""),
    5: ("BY_TITLE", ["packages/pilot/external/tap-logger-rtl", "packages/pilot/external/fides",
                     "packages/pilot/external/packet-forge"], "hash-chain frame logger RTL, packet-hashing tap, "
        "adversarial TCP reassembly"),
    6: ("PHYSICAL_DRAFT", ["packages/silicon/cad/openscad/pod_faraday_rack.scad"], "an OpenSCAD draft only"),
    7: ("BY_TITLE", ["packages/silicon/src/hwgov/recompute.py"],
        "secure recomputation verifier; the enclave is modelled, not a real TEE"),
    8: ("BY_TITLE", ["packages/silicon/src/hwgov/tee_chain.py"],
        "a TEE attestation chain as a protocol model; no COTS TEE or TPM is used (the plan-a-toolkit README lists "
        "RFD 008 as not covered there)"),
    9: ("NOT_ADDRESSED", [], ""),
    10: ("NOT_ADDRESSED", [], ""),
    11: ("BY_TITLE", ["benchmarks/verification_arena", "benchmarks/verifier_challenge"],
         "red and blue entries against public challenges, CPU and simulated time"),
    12: ("BY_TITLE", ["benchmarks/public_h200", "packages/pilot/src/closure/dcbus.py"],
         "published H200 probe traces read on CPU; no own sensor run"),
    13: ("BY_TITLE", ["benchmarks/verification_arena/cvf_arena_blue/exhaustive.py",
                      "benchmarks/verification_arena/kernels/cvf_arena_cuda.cu"],
         "link noise: CPU reference tested; since Phase 14 the CUDA kernels compile and their GPU tests pass on a "
         "T4, where the link saturation ran in the measurement step [MEASURED_HW:Tesla T4:f31ba9b] "
         "(evidence/benchmarks/verification_arena/README.md); no H100 or H200 has run them"),
    14: ("BY_TITLE", ["benchmarks/verification_arena/cvf_arena_blue/protocol.py",
                      "packages/zk-research/crates/pebbling"],
         "DRSample+BRG memory challenge; red team in simulated time; since Phase 14 the CUDA kernels compile and "
         "their GPU tests pass on a T4 [MEASURED_HW:Tesla T4:f31ba9b] "
         "(evidence/benchmarks/verification_arena/README.md); no H100 or H200 has run them"),
    15: ("BY_TITLE", ["scripts/run_sidechannel_cloud.sh"], "a frozen H100/H200 kit, refused without a GPU"),
    16: ("BY_TITLE", ["packages/zk-research/lean", "benchmarks/inference_proofs", "packages/silicon/tools/zk_vcad"],
         "Lean-proved bf16 lookup verifiers and a transparent GPT-2 prover; not zero-knowledge for a forward pass"),
    17: ("SELF_CITED", ["packages/pilot/src/closure/gateway.py", "packages/pilot/external/fides",
                        "packages/pilot/external/weight-diode"],
         "closure/coverage.py cites RFD 017 for the gateway protocol; the gateway device itself is hardware"),
    18: ("BY_TITLE", ["benchmarks/verifier_challenge", "benchmarks/public_h200"],
         "workload classification on published traces"),
    19: ("BY_TITLE", ["packages/silicon/firmware/flexheg", "packages/silicon/rtl/flexheg"],
         "FlexHEG RTL (SBY proofs) and no_std firmware; no FPGA or silicon"),
    20: ("PHYSICAL_DRAFT", ["packages/silicon/cad/openscad/flexheg_enclosure.scad"], "an OpenSCAD draft only"),
    21: ("NOT_ADDRESSED", [], "aisecurity-rfds common/channel.py cites RFD 021 only for AES-GCM nonce discipline"),
    22: ("BY_TITLE", ["packages/silicon/netgw"], "eBPF pod limiter: compiled and loaded through the kernel "
         "verifier in CI; not on a NIC"),
    23: ("SELF_CITED", ["packages/pilot/external/ai-2040-plan-a-toolkit/compute_accounting/compute_graph.py"],
         "the toolkit's compute-graph declaration"),
    24: ("SELF_CITED", ["packages/pilot/external/ai-2040-plan-a-toolkit/compute_accounting/cluster.py"],
         "the toolkit's FLOP counting with spot-check audits"),
    25: ("BY_TITLE", ["packages/silicon/src/hwgov/annexc/lease.py"], "t-of-n multi-party quorum on leases"),
    26: ("BY_TITLE", ["packages/silicon/src/hwgov/location.py",
                      "packages/pilot/external/aisecurity-rfds/src/aisecurity_rfds/rfd_031_chip_registry/location.py"],
         "latency-bound location; no field measurement"),
    27: ("SELF_CITED", ["packages/pilot/external/ai-2040-plan-a-toolkit/workload_discriminator",
                        "benchmarks/public_h200/eval_kimpson.py"],
         "network-traffic classifier (toolkit, self-cited) and power-trace detection over published H200 traces"),
    28: ("PHYSICAL_DRAFT", ["packages/silicon/cad/kicad/tamper_mesh_monitor"], "a KiCad schematic draft only"),
    29: ("BY_TITLE", ["packages/silicon/netgw/pod_limiter.bpf.c"], "bandwidth limiting in eBPF; see also RFD 033"),
    30: ("BY_TITLE", ["benchmarks/public_h200"], "fetch and evaluation of published GPU trace corpora"),
    36: ("BY_TITLE", ["packages/silicon/firmware/flexheg/src/puf.rs",
                      "packages/silicon/formal/flexheg_zeroize_fsm.sby"],
         "a simulated PUF and a proved zeroize state machine; the enclosure is physical"),
    38: ("NOT_ADDRESSED", [], ""),
    39: ("NOT_ADDRESSED", [], "the plan-a-toolkit README lists RFD 039 as not covered"),
    40: ("NOT_ADDRESSED", [], "the plan-a-toolkit README lists RFD 040 as not covered"),
    41: ("NOT_ADDRESSED", [], ""),
    42: ("NOT_ADDRESSED", [], ""),
}


def rfds(trace: dict) -> dict:
    index = json.loads(RFD_INDEX.read_text(encoding="utf-8"))
    suite = trace["external_suites"]["aisecurity-rfds"]
    rows = []
    for r in index:
        n = r["number"]
        if n in PACKAGED_RFDS:
            pkg = next((ROOT / "packages/pilot/external/aisecurity-rfds/src/aisecurity_rfds").glob(f"rfd_{n:03d}_*"))
            status = "PACKAGE_TESTED" if suite["status"] == "pass" else "PACKAGE_FAILING"
            rows.append({"rfd": n, "title": r["title"], "status": status,
                         "paths": [need(str(pkg.relative_to(ROOT)).replace("\\", "/"))],
                         "note": f"aisecurity-rfds suite: {suite['passed']} passed, {suite['failures']} failed "
                                 f"(TRACEABILITY.json)"})
        else:
            status, paths, note = RFD_MAP[n]
            rows.append({"rfd": n, "title": r["title"], "status": status, "paths": [need(p) for p in paths],
                         "note": note})
    if len(rows) != 42 or {r["rfd"] for r in rows} != set(range(1, 43)):
        raise SystemExit("rfd_index.json no longer lists RFDs 1-42")
    return {"n": len(rows), "counts": dict(Counter(r["status"] for r in rows)), "rows": rows}


# ---------------------------------------------------------------------------------------------- Plan A / HP
def traced(trace: dict, key: str) -> dict:
    t = trace[key]
    rows = [{"id": r["id"], "status": r["status"], "verdict": r["verdict"],
             "tests": len(r["tests"]), "tests_passed": sum(v == "passed" for v in r["tests"].values())}
            for r in t["rows"]]
    return {"n": t["n"], "status_counts": dict(Counter(r["status"] for r in rows)), "verdicts": t["verdicts"],
            "rows": rows}


def printed_numbers() -> dict:
    claims = PAPER.check_all()
    rows = [{"id": c.id, "status": c.status, "note": c.note} for c in claims]
    return {"n": len(rows), "counts": dict(Counter(r["status"] for r in rows)), "rows": rows}


# ---------------------------------------------------------------------------------------------------- VCAD
def _spec(name: str) -> dict:
    return json.loads((ROOT / "packages/silicon/specs" / name).read_text(encoding="utf-8"))


_ATTACKS, _PARAMS = _spec("vcad_attacks.json"), _spec("vcad_policy_params.json")
VCAD = [
    ("specs/vcad_attacks.json", f"{len(_ATTACKS['attacks'])} attacks, {len(_ATTACKS['measures'])} measures and "
     f"{len(_ATTACKS['scenarios'])} scenarios of the Pacing AI supplements, with their aggregate tables",
     ["tests/ext_d_vcad/test_auditing.py"]),
    ("specs/vcad_policy_params.json", f"{len(_PARAMS['parameters'])} policy parameters with provenance",
     ["tests/ext_d_vcad/test_pacing.py", "tests/ext_d_vcad/test_accounting.py"]),
    ("specs/vcad_disclosure.schema.json", "the disclosure schema", ["tests/ext_d_vcad/test_disclosure.py"]),
    ("src/hwgov/vcad/classifier.py", "capabilities classifier", ["tests/ext_d_vcad/test_classifier.py"]),
    ("src/hwgov/vcad/zk_vcad.py", "zk-vcad prover bridge [PROTOTYPE_CRYPTO_REQUIRES_AUDIT]", ["tests/ext_h_zk"]),
]


def junit(path: Path) -> dict:
    out: dict[str, Counter] = {}
    for c in ET.parse(path).getroot().iter("testcase"):
        f = c.get("file") or c.get("classname", "").replace(".", "/") + ".py"
        kids = {k.tag for k in c}
        o = "failed" if kids & {"failure", "error"} else "skipped" if "skipped" in kids else "passed"
        out.setdefault(f.replace("\\", "/"), Counter())[o] += 1
    return out


def vcad(silicon: Path, contracts: dict) -> dict:
    res = junit(silicon / "pytest-junit.xml")
    gate2 = json.loads((silicon / "gate2.json").read_text(encoding="utf-8"))
    rows = []
    for spec, what, tests in VCAD:
        need(f"packages/silicon/{spec}")
        c: Counter = Counter()
        for t in tests:
            need(f"packages/silicon/{t}")
            for f, cnt in res.items():
                if f.startswith(t.removesuffix(".py")):
                    c.update(cnt)
        rows.append({"spec": f"packages/silicon/{spec}", "what": what, "tests": tests, "outcomes": dict(c),
                     "status": "TESTED" if c and not c["failed"] and c["passed"] else "NOT_TESTED"})
    sby = {ch["name"]: ch["status"] for ch in gate2["checks"] if ch["name"].startswith("sby_vcad")}
    rows.append({"spec": "packages/silicon/formal/vcad_meter.sby", "what": "telemetry meter RTL",
                 "tests": sorted(sby), "outcomes": sby,
                 "status": "SBY_PROVED" if sby and all(v == "PASS" for v in sby.values()) else "NOT_PROVED"})
    rcp1 = contracts["outcomes"].get("test_rcp1_contract.py", {})
    rows.append({"spec": "packages/contracts/schemas/vcad_hw_telemetry",
                 "what": "signed RCP1 receipt contract (the RTL-to-contract round trip is step 4 of "
                         "packages/silicon/tests/ext_a_cycle_auth/test_e2e_annexc.py)",
                 "tests": [need("packages/contracts/tests/test_rcp1_contract.py")], "outcomes": rcp1,
                 "status": "TESTED" if rcp1.get("passed") and not rcp1.get("failed") else "NOT_TESTED"})
    return {"n": len(rows), "rows": rows,
            "source": "silicon gate 2 JUnit and gate2.json given by --silicon; contracts tests run by this script"}


# ---------------------------------------------------------------------------------------------------- SAIN
SAIN_ROWS = [
    ("S1_unplug", "Step 1: unplug, verified by national technical means", "POLICY", []),
    ("S1_exhaustive_attestation", "Step 1, note 7: exhaustive attestation. The challenges attest the labels only, not "
     "the Merkle trees; the bulk check bounds the share of the whole arena that can be missing", "GPU_REQUIRED_UNRUN",
     ["benchmarks/verification_arena/cvf_arena_blue/exhaustive.py", "benchmarks/verification_arena/kernels",
      "benchmarks/verification_arena/BULK.md", "benchmarks/verification_arena/cvf_arena_blue/bulk.py"]),
    ("S2_decommissioned", "Step 2: chips decommissioned", "PHYSICAL", []),
    ("S2_on_chip_mechanism", "Step 2: on-chip mechanisms", "SBY_PROVED for the RTL; firmware tested in simulation",
     ["packages/silicon/rtl/flexheg", "packages/silicon/firmware/flexheg"]),
    ("S2_whole_lab_inspection", "Step 2: whole-lab inspection", "POLICY", []),
    ("S3_inference_only", "Step 3 (optional): inference-only chips for white-listed models",
     "SBY_PROVED for the AWIC RTL; no silicon", ["packages/silicon/rtl/awic", "packages/pilot/external/weight-diode"]),
    ("S4_destroyed", "Step 4: tested and destroyed", "PHYSICAL", []),
    ("S4_transitioned", "Step 4: internationally monitored facilities", "POLICY", []),
]
SAIN_PRIMITIVES = [
    ("receipt chain", "cvf_contracts.sain: Steps 1-4 state machine, hash-linked receipts, schema",
     ["packages/contracts/cvf_contracts/sain.py", "packages/contracts/schemas/sain/sain_receipt.schema.json"]),
    ("covert / overt separation", "cvf_contracts.sain.MECHANISMS and defection_report",
     ["packages/contracts/cvf_contracts/sain.py"]),
    ("supply-chain census", "cvf_contracts.census.estimate and declaration_consistent; compute-ledger reconcile",
     ["packages/contracts/cvf_contracts/census.py", "packages/pilot/external/compute-ledger"]),
    ("tit-for-tat escrow", "cvf_contracts.census.check_escrow (W1-W4)", ["packages/contracts/cvf_contracts/census.py"]),
    ("moratorium versus regulation", "cvf_contracts.regime, with the Kimpson 0/170 bound as its one measured input",
     ["packages/contracts/cvf_contracts/regime.py"]),
    ("lithography census", "closure.pause.fab.reconcile_litho (the register against vendor delivery and service "
     "records) and litho_dark_source (dark compute charged for unregistered machines); no real register or vendor "
     "data", ["packages/pilot/src/closure/pause/fab.py", "packages/pilot/tests/test_pause_fab.py"]),
]


CONTRACT_TESTS = ("packages/contracts/tests/test_sain_contracts.py", "packages/contracts/tests/test_rcp1_contract.py")
LITHO_TESTS = ("packages/pilot/tests/test_pause_fab.py",)


def run_tests(paths: tuple[str, ...]) -> dict:
    """Run these test files; outcomes per file name."""
    with tempfile.TemporaryDirectory() as td:
        xml = Path(td) / "j.xml"
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={xml}",
                            *(need(p) for p in paths)], cwd=ROOT,
                           capture_output=True, text=True, check=False)
        out: dict[str, Counter] = {Path(p).name: Counter() for p in paths}
        for case in ET.parse(xml).getroot().iter("testcase"):
            f = case.get("classname", "").rsplit(".", 1)[-1] + ".py"
            kids = {k.tag for k in case}
            out[f]["failed" if kids & {"failure", "error"} else "skipped" if "skipped" in kids else "passed"] += 1
    return {"returncode": r.returncode, "outcomes": {f: dict(c) for f, c in out.items()}}


def passed(run: dict) -> bool:
    return run["returncode"] == 0 and run["outcomes"].get("passed", 0) > 0 and not run["outcomes"].get("failed")


def sain(contracts: dict, litho: dict) -> dict:
    run = {"returncode": contracts["returncode"], "outcomes": contracts["outcomes"]["test_sain_contracts.py"]}
    fab = {"returncode": litho["returncode"], "outcomes": litho["outcomes"]["test_pause_fab.py"]}
    ok = passed(run)
    steps = [{"step": s, "what": w, "tag": tag, "paths": [need(p) for p in paths],
              "receipt_contract": "TESTED" if ok else "FAILING"} for s, w, tag, paths in SAIN_ROWS]
    if {r["step"] for r in steps} != set(SAIN.STEPS):
        raise SystemExit("SAIN_ROWS and cvf_contracts.sain.STEPS disagree")
    prims = [{"primitive": n, "what": w, "paths": [need(p) for p in paths],
              "status": "TESTED" if (passed(fab) if n == "lithography census" else ok) else "FAILING"}
             for n, w, paths in SAIN_PRIMITIVES]
    return {"steps": steps, "primitives": prims, "contracts_tests": run, "lithography_tests": fab,
            "source": "D. Krueger, The SAIN Plan, Dec 2026 (cited in packages/silicon/docs/SOURCES.md)"}


# ---------------------------------------------------------------------------------------------------- output
def md_table(head: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(str(x).replace("|", "/") for x in r) + " |" for r in rows), ""]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--silicon", required=True,
                    help="directory with the silicon gate 2 pytest-junit.xml and gate2.json")
    ap.add_argument("--trace", default="evidence/traceability/TRACEABILITY.json")
    ap.add_argument("--out", required=True, help="output path without extension")
    a = ap.parse_args()
    trace = json.loads((ROOT / a.trace).read_text(encoding="utf-8"))
    head = {"commit": git("rev-parse", "HEAD"),
            "tree": "clean" if not git("status", "--porcelain", "--untracked-files=no") else "modified",
            "utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "python": platform.python_version(), "traceability_commit": trace["header"]["commit"],
            "traceability_tree": trace["header"]["tree"]}
    contracts, litho = run_tests(CONTRACT_TESTS), run_tests(LITHO_TESTS)
    doc = {"schema": "cvf.coverage-scorecard/1", "header": head, "canary": canary(), "rfds": rfds(trace),
           "plan_a": traced(trace, "plan_a"), "hardwired_pause": traced(trace, "hardwired_pause"),
           "hardwired_pause_printed_numbers": printed_numbers(), "vcad": vcad(ROOT / a.silicon, contracts),
           "sain": sain(contracts, litho)}
    out = ROOT / a.out
    out.with_suffix(".json").write_text(redact(json.dumps(doc, indent=1), ROOT) + "\n", encoding="utf-8",
                                        newline="\n")
    c, r, pa, hp, pn = doc["canary"], doc["rfds"], doc["plan_a"], doc["hardwired_pause"], doc[
        "hardwired_pause_printed_numbers"]
    md = ["# Coverage scorecard (generated by `evidence/traceability/coverage_scorecard.py`; do not edit by hand)", "",
          f"Commit `{head['commit']}` (tree {head['tree']}), {head['utc']}. Plan A and Hardwired Pause rows from "
          f"`TRACEABILITY.json` at `{head['traceability_commit']}` (tree {head['traceability_tree']}). "
          "Every path below exists; every status comes from the file named in its row.", "",
          "## Summary", ""]
    md += md_table(["Source", "Items", "Counts"], [
        ["Canary Open Problems P001-P127", c["n"], ", ".join(f"{k} {v}" for k, v in sorted(c["counts"].items()))],
        ["Canary Areas", len(c["areas"]), ", ".join(f"{x['id']} {x['workspace_status']}" for x in c["areas"])],
        ["AI Security Forum RFDs", r["n"], ", ".join(f"{k} {v}" for k, v in sorted(r["counts"].items()))],
        ["AI 2040 Plan A requirements", pa["n"], ", ".join(f"{k} {v}" for k, v in sorted(pa["verdicts"].items()))],
        ["Hardwired Pause requirements", hp["n"], ", ".join(f"{k} {v}" for k, v in sorted(hp["verdicts"].items()))],
        ["Hardwired Pause printed numbers", pn["n"], ", ".join(f"{k} {v}" for k, v in sorted(pn["counts"].items()))],
        ["VCAD specs and modules", doc["vcad"]["n"], ", ".join(f"{k} {v}" for k, v in sorted(
            Counter(x["status"] for x in doc["vcad"]["rows"]).items()))],
        ["SAIN Plan steps and primitives", len(doc["sain"]["steps"]) + len(doc["sain"]["primitives"]),
         f"steps {len(doc['sain']['steps'])}, primitives {len(doc['sain']['primitives'])}; contract tests: "
         + ", ".join(f"{k} {v}" for k, v in sorted(doc["sain"]["contracts_tests"]["outcomes"].items()))]])
    md += ["Status words: `NOT_IN_REPO` (the source is not vendored; nothing is invented), `PACKAGE_TESTED` (an RFD "
           "package whose suite passes), `SELF_CITED` (a component that names the RFD itself), `BY_TITLE` (this "
           "scorecard's reading of the RFD's title; the RFD text is not in the repository), `PHYSICAL_DRAFT` (CAD "
           "only), `NOT_ADDRESSED`. Plan A and Hardwired Pause verdicts are `trace_run.py`'s: hardware-gated rows "
           "ran on simulated or mock hardware only.", "", "## Canary", ""]
    md += md_table(["ID", "Area", "Title (as supplied)", "Canary status", "Workspace status", "Note"],
                   [[x["id"], x["area"], x["title_as_supplied"], x["canary_status"], x["workspace_status"], x["note"]]
                    for x in c["rows"] if x["workspace_status"] != "NOT_IN_REPO"])
    md += ["The other " + str(c["counts"].get("NOT_IN_REPO", 0)) + " IDs (" + ", ".join(
        x["id"] for x in c["rows"] if x["workspace_status"] == "NOT_IN_REPO") + ") are `NOT_IN_REPO`.", ""]
    md += md_table(["Area", "Title (as supplied)", "Workspace status", "Note"],
                   [[x["id"], x["title_as_supplied"], x["workspace_status"], x["note"]] for x in c["areas"]])
    md += ["## AI Security Forum RFDs", ""]
    md += md_table(["RFD", "Title", "Status", "Paths", "Note"],
                   [[f"{x['rfd']:03d}", x["title"], x["status"], "<br>".join(f"`{p}`" for p in x["paths"]) or "-",
                     x["note"]] for x in r["rows"]])
    for name, t in (("AI 2040 Plan A", pa), ("Hardwired Pause", hp)):
        md += [f"## {name}: {t['n']} requirements", "",
               "Status counts: " + ", ".join(f"{k} {v}" for k, v in sorted(t["status_counts"].items())) + ".", ""]
        md += md_table(["ID", "Status", "Verdict", "Cited tests passed"],
                       [[x["id"], x["status"], x["verdict"], f"{x['tests_passed']}/{x['tests']}"] for x in t["rows"]])
    md += ["## Hardwired Pause printed numbers", "",
           f"{pn['n']} re-derived by `closure.pause.paper_claims` at this commit: " + ", ".join(
               f"{k} {v}" for k, v in sorted(pn["counts"].items())) + ". The ones not OK:", ""]
    md += md_table(["ID", "Status", "Note"], [[x["id"], x["status"], x["note"]] for x in pn["rows"]
                                              if x["status"] != "OK"])
    md += ["## VCAD", ""]
    md += md_table(["Spec or module", "What", "Tests", "Outcomes", "Status"],
                   [[f"`{x['spec']}`", x["what"], "<br>".join(x["tests"]),
                     ", ".join(f"{k} {v}" for k, v in x["outcomes"].items()), x["status"]]
                    for x in doc["vcad"]["rows"]])
    md += ["## SAIN Plan", "", "Steps 1-4 of \"One possible sequence of governance for chips\". The receipt contract "
           "checks each step's required mechanisms; the tag says what the step's mechanism itself has.", ""]
    md += md_table(["Step", "What", "Mechanism evidence", "Paths", "Receipt contract"],
                   [[x["step"], x["what"], x["tag"], "<br>".join(f"`{p}`" for p in x["paths"]) or "-",
                     x["receipt_contract"]] for x in doc["sain"]["steps"]])
    md += md_table(["Primitive", "What", "Paths", "Status"],
                   [[x["primitive"], x["what"], "<br>".join(f"`{p}`" for p in x["paths"]) or "-", x["status"]]
                    for x in doc["sain"]["primitives"]])
    out.with_suffix(".md").write_text(redact("\n".join(md), ROOT) + "\n", encoding="utf-8", newline="\n")
    print(f"canary {c['counts']}; rfds {r['counts']}; plan_a {pa['verdicts']}; hardwired_pause {hp['verdicts']}; "
          f"printed {pn['counts']}; vcad {[x['status'] for x in doc['vcad']['rows']]}; sain tests "
          f"{doc['sain']['contracts_tests']}")
    bad = contracts["returncode"] != 0 or litho["returncode"] != 0 or any(
        x["status"] in ("NOT_TESTED", "NOT_PROVED") for x in doc["vcad"]["rows"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
