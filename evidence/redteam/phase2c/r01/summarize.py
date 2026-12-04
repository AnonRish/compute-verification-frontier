"""Derive summary.json from the Phase 2C / R01 evidence files in this directory (stdlib only).

    python summarize.py            # writes summary.json next to this file and prints it

Every number is read from a file here (runs.jsonl, logs/, *.json, sorry-scan.txt); nothing is
typed in by hand. Each check gets "PASS", "FAIL" or "NOT RUN" by the stated rule.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
STD = {"propext", "Classical.choice", "Quot.sound"}


def load(name: str):
    p = HERE / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def run(runs: list[dict], rid: str) -> dict | None:
    rr = [r for r in runs if r.get("id") == rid]
    return rr[-1] if rr else None


def r01_line(rec: dict | None) -> str | None:
    if rec is None:
        return None
    return next((m for m in rec.get("matched", []) if m.startswith("R01 ")), None)


def main() -> None:
    runs = [json.loads(ln) for ln in (HERE / "runs.jsonl").read_text(encoding="utf-8-sig").splitlines() if ln.strip()]
    out: dict = {"code_commit": None, "checks": {}}
    checks = out["checks"]

    b = run(runs, "final-lake-build-native")
    out["code_commit"] = b["git_head"] if b else None
    checks["lake_build_native"] = {
        "status": "PASS" if b and b["exit_code"] == 0 and "Build completed successfully (39 jobs)." in b["matched"]
        and not any(re.search(r"sorry|warning|error", m) for m in b["matched"]) else "FAIL",
        "exit": b and b["exit_code"], "binary_sha256": b and next(iter(b["sha256"].values()), None),
        "packages_dirty": b and b["packages_dirty"], "log": b and b["log"]}

    w = run(runs, "final-wsl-lean-build")
    wsha = next((m for m in (w or {}).get("matched", []) if re.fullmatch(r"[0-9a-f]{64}", m)), None)
    checks["lake_build_wsl"] = {
        "status": "PASS" if w and w["exit_code"] == 0 and "Build completed successfully (39 jobs)." in w["matched"]
        and not any(re.search(r"sorry|warning|error", m) for m in w["matched"]) else "FAIL",
        "exit": w and w["exit_code"], "binary_sha256": wsha, "log": w and w["log"]}

    scan = (HERE / "sorry-scan.txt").read_text(encoding="utf-8")
    hits = int(re.search(r"# hits: (\d+)", scan).group(1))
    log_hits = int(re.search(r"# build-log hits: (\d+)", scan).group(1))
    nlogs = int(re.search(r"# build logs searched for 'sorry' \(case-insensitive\): (\d+)", scan).group(1))
    checks["forbidden_tokens"] = {"status": "PASS" if hits == 0 and log_hits == 0 and nlogs == 2 else "FAIL",
                                  "source_hits": hits, "build_log_hits": log_hits, "build_logs_searched": nlogs}
    # the complete control (all 7 patterns planted); the first control planted 6 and is superseded
    pc = run(runs, "scan-forbidden-positive-control-2")
    pc_log = (HERE / pc["log"]).read_text(encoding="utf-8") if pc else ""
    pc_hits = re.search(r"# hits: (\d+)", pc_log)
    pc_log_hits = re.search(r"# build-log hits: (\d+)", pc_log)
    pc_kinds = sorted(set(re.findall(r"(?m)^lean/Planted\.lean:\d+: (.+)$", pc_log)))
    checks["forbidden_tokens_positive_control"] = {
        "status": "PASS" if pc and pc["exit_code"] == 1 and pc_hits and int(pc_hits.group(1)) == 7
        and len(pc_kinds) == 7 and pc_log_hits and int(pc_log_hits.group(1)) == 1 else "FAIL",
        "run": pc and pc["id"], "source_hits": pc_hits and int(pc_hits.group(1)), "kinds": pc_kinds,
        "build_log_hits": pc_log_hits and int(pc_log_hits.group(1)),
        "note": "scanner run on a scratch tree with one planted token per pattern + a sorry build-log line; "
                "must exit 1 with 7 distinct source hits and 1 log hit"}

    ax = run(runs, "final-axiom-audit")
    decl = {}
    # parse the whole log (runlog.py keeps at most 50 matched lines per regex, so not those)
    audit_log = (HERE / ax["log"]).read_text(encoding="utf-8") if ax else ""
    for m in audit_log.splitlines():
        g = re.match(r"'([^']+)' (?:depends on axioms: \[([^\]]*)\]|does not depend on any axioms)", m)
        if g:
            decl[g.group(1)] = sorted(s.strip() for s in (g.group(2) or "").split(",") if s.strip())
    script = HERE.parent.parent.parent.parent / "packages" / "zk-research" / "scripts" / "AxiomAudit.lean"
    n_cmds = len(re.findall(r"(?m)^#print axioms ", script.read_text(encoding="utf-8")))
    outside = {k: v for k, v in decl.items() if set(v) - STD}
    checks["axiom_audit"] = {"status": "PASS" if ax and ax["exit_code"] == 0 and decl and len(decl) == n_cmds
                             and not outside else "FAIL",
                             "declarations": len(decl), "print_axioms_commands_in_script": n_cmds,
                             "outside_standard": outside, "axioms": decl}

    for rid, key in (("baseline-R01-native", "R01_before_native"), ("final-R01-native", "R01_after_native"),
                     ("final-R01-wsl", "R01_after_wsl"), ("baseline-R01-wsl-old-build", "R01_before_wsl")):
        r = run(runs, rid)
        line = r01_line(r)
        exe = next((m for m in (r or {}).get("matched", []) if m.startswith("# cvf-lookup under test")), None)
        status = "NOT RUN" if r is None else ("PASS" if line and ": PASS" in line else "FAIL" if line and ": FAIL" in line else "SKIP/other")
        checks[key] = {"status": status, "line": line, "binary": exe, "git_head": r and r["git_head"]}

    c = load("controls.json")
    if c:
        recs = {r["id"]: (r["outcome"], r["passed"]) for r in c["controls"]}
        ok = (all(recs.get(f"C{i}") == ("rejected", True) for i in range(1, 9)) and recs.get("P1", (None,))[0] in
              ("prover_failed", "rejected") and c["summary"]["accepted"] == 0
              and all(h["verdict"] == "accept" for h in c["honest_proofs"]))
        checks["controls_C1_C8_P1_P2"] = {"status": "PASS" if ok else "FAIL", "summary": c["summary"],
                                          "outcomes": recs, "honest": [h["verdict"] for h in c["honest_proofs"]]}
    else:
        checks["controls_C1_C8_P1_P2"] = {"status": "NOT RUN"}

    t = load("tamper.json")
    checks["tamper_512"] = {"status": "PASS" if t and t["honest_verdict"] == "accept" and t["trials_rejected"] == 3
                            and t["sweep_rejected"] == 512 and not t["sweep_other"] else ("NOT RUN" if not t else "FAIL"),
                            "honest": t and t["honest_verdict"], "trials_rejected": t and t["trials_rejected"],
                            "sweep": t and f'{t["sweep_rejected"]}/{t["sweep_positions"]}'}

    d = load("diff_cp.json")
    bridge = HERE.parent.parent.parent / "track2_zk" / "bridge"
    ref = json.loads((bridge / "diff_cp.json").read_text(encoding="utf-8"))
    same = {s: all(d["suites"][s][k] == ref["suites"][s][k] for k in ("input_sha256", "lean_out_sha256", "ref_out_sha256"))
            for s in ("e3", "tie")} if d else {}
    cr = run(runs, "final-cp-ref-sha")
    cp_ref_sha = next((m.split()[0] for m in (cr or {}).get("matched", []) if m.endswith("/cp_ref")), None)
    cp_ref_2a = re.findall(r'"sha256": "([0-9a-f]{64})"', (bridge / "tools.json").read_text(encoding="utf-8"))
    checks["diff_cp"] = {"status": "PASS" if d and d["verdict"] == "PASS" and all(same.values()) else ("NOT RUN" if not d else "FAIL"),
                         "verdict": d and d["verdict"],
                         "agree": d and {s: f'{d["suites"][s]["agree"]}/{d["suites"][s]["cases"]}' for s in ("e3", "tie")},
                         "sha256_identical_to_phase2a": same,
                         "cp_ref_sha256_measured": cp_ref_sha,
                         "cp_ref_sha256_in_phase2a_tools_json": bool(cp_ref_sha) and cp_ref_sha in cp_ref_2a}

    f = load("families-summary.json")
    if f:
        fam = {k: v["verdicts"] for k, v in f["by_family"].items()}
        zero = {k: fam[k] for k in ("insert-zero-mult", "insert-many-zero-mult")}
        ok = not f["accepted"] and not f["neither"] and all(set(v) == {"reject"} for v in fam.values())
        checks["t1a_families"] = {"status": "PASS" if ok else "FAIL", "calls": f["calls"], "accepted": len(f["accepted"]),
                                  "neither": len(f["neither"]), "zero_mult_families": zero, "by_family": fam}
    else:
        checks["t1a_families"] = {"status": "NOT RUN"}
    cs = load("case512.json")
    checks["t1a_case_honest"] = {"status": "PASS" if cs and cs["honest"]["verdict"] == "accept" else ("NOT RUN" if not cs else "FAIL"),
                                 "honest": cs and cs["honest"], "sha256": cs and cs["sha256"]}

    fl = load("flips-summary.json")
    if fl:
        regions = {k: v["by_verdict"] for k, v in fl["regions"].items()}
        ok = not fl["non_reject"] and all(set(v) <= {"reject", "invalid"} for v in regions.values())
        checks["t1a_flips"] = {"status": "PASS" if ok else "FAIL", "calls": fl["calls"], "non_reject": len(fl["non_reject"]),
                               "by_region": regions}
    else:
        checks["t1a_flips"] = {"status": "NOT RUN"}

    # every final-* run (the table's "after" rows) ran at the code commit with packages/ clean
    finals = [r for r in runs if r["id"].startswith("final-")]
    bad = [r["id"] for r in finals if r.get("git_head") != out["code_commit"] or r.get("packages_dirty") is not False]
    checks["final_runs_at_code_commit_clean"] = {"status": "PASS" if finals and not bad else "FAIL",
                                                 "final_runs": len(finals), "violations": bad}

    out["runs_logged"] = len(runs)
    out["runs_nonzero_or_failed"] = [{"id": r["id"], "exit_code": r.get("exit_code"), "outcome": r.get("outcome"),
                                      "note": r.get("note", "")[:160]} for r in runs
                                     if r.get("outcome") not in (None, "ok")]
    (HERE / "summary.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v["status"] for k, v in checks.items()}, indent=1))


if __name__ == "__main__":
    main()
