#!/usr/bin/env python3
"""Requirement traceability by execution: run every test the Plan A and Hardwired Pause matrices cite, and say per
requirement whether its evidence passed.

    python evidence/traceability/trace_run.py --external <summary.json of `closure external test --json`> --out DIR

The matrices (closure.coverage.ROWS: AI 2040 Plan A, 79 requirements; closure.pause.coverage.ROWS: Hardwired Pause,
75) already pass a structural check: every cited function and test exists (packages/pilot/tests/test_coverage.py,
test_pause_claims.py). That check does not run anything. This script:
  1. runs the structural validators;
  2. runs every cited test under packages/pilot/tests in one pytest process (JUnit XML);
  3. reads the vendored tests' outcomes from a saved `closure external test --json` run (cited per repository), and
     says whether the vendored code has changed since that run;
  4. re-derives the 114 printed numbers of the Hardwired Pause paper (closure.pause.paper_claims);
  5. writes TRACEABILITY.json and TRACEABILITY.md: per requirement, its status and the outcome of each cited test.
A requirement is "traced" when it is implemented or hardware-gated and every cited test passed, or when it is
physical or policy (outside software: nothing is claimed for it, so nothing is run). Hardware-gated rows are traced in
software only: their tests run on simulated or mock hardware, never on a cluster.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "packages" / "pilot"
sys.path[:0] = [str(PILOT / "src"), str(ROOT / "packages" / "contracts")]

from closure import coverage as V  # noqa: E402
from closure.pause import coverage as PC  # noqa: E402
from closure.pause import paper_claims as P  # noqa: E402
from cvf_contracts.redact import redact  # noqa: E402


def git(*a):
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def run_pilot_tests(node_ids):
    """{node id: outcome} for the cited pilot tests (parametrised variants pooled: failed > skipped > passed)."""
    with tempfile.TemporaryDirectory() as td:
        xml = Path(td) / "junit.xml"
        cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "junit_family=xunit2",
               f"--junitxml={xml}", *sorted(node_ids)]
        p = subprocess.run(cmd, cwd=PILOT, capture_output=True, text=True)
        tail = (p.stdout + p.stderr).strip().splitlines()[-1:]
        cases = []
        if xml.exists():
            for c in ET.parse(xml).getroot().iter("testcase"):
                kids = {k.tag for k in c}
                o = "failed" if kids & {"failure", "error"} else "skipped" if "skipped" in kids else "passed"
                cls = c.get("classname", "")
                name = c.get("name", "").split("[")[0]
                cases.append((cls.replace(".", "/") + ".py::" + name, o))
    out = {}
    for nid in node_ids:
        hits = [o for k, o in cases if k == nid]
        out[nid] = ("not run" if not hits else "failed" if "failed" in hits else
                    "skipped" if all(h == "skipped" for h in hits) else "passed")
    return out, p.returncode, tail


def trace(rows, outcomes, ext):
    out = []
    for r in rows:
        res = {}
        for t in r["tests"]:
            if t.startswith("external/"):
                repo, _, rest = t[len("external/"):].partition("/")
                res[t] = ext.get(repo, {}).get(rest, "not run")
            else:
                res[t] = outcomes.get(t, "not run")
        if r["status"] in ("physical", "policy"):
            verdict = "outside software"
        elif r["status"] in ("implemented", "hardware-gated"):
            verdict = "traced" if res and all(v == "passed" for v in res.values()) else "NOT TRACED"
        else:                                             # partial / external / not-started
            verdict = ("partial: cited tests pass" if res and all(v == "passed" for v in res.values())
                       else "partial: no passing test" if not res or any(v != "passed" for v in res.values()) else "")
        out.append({"id": r["id"], "status": r["status"], "kind": r["kind"], "tests": res, "verdict": verdict})
    return out


def counts(rows):
    c = {}
    for r in rows:
        c[r["verdict"]] = c.get(r["verdict"], 0) + 1
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--external", required=True, help="JSON list written by `closure external test --json`")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    head = {"tag": "[MEASURED_CPU]", "commit": git("rev-parse", "HEAD"),
            "tree": "clean" if not git("status", "--porcelain", "--untracked-files=no") else "modified",
            "utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "python": platform.python_version(), "platform": platform.system()}
    struct = {"plan_a": V.validate(), "hardwired_pause": PC.validate()}
    rows_a, rows_h = list(V.ROWS), list(PC.ROWS)
    local = {t for r in rows_a + rows_h for t in r["tests"] if not t.startswith("external/")}
    outcomes, rc, tail = run_pilot_tests(local)
    raw = json.loads(Path(a.external).read_text(encoding="utf-8"))
    sweep = re.search(r":([0-9a-f]{7,40})\]", raw["meta"]["tag"]).group(1) if isinstance(raw, dict) else None
    since = sweep and git("diff", "--name-only", sweep, "HEAD", "--", "packages/pilot/external",
                          ":!packages/pilot/external/README.md")
    vendored = ("run now" if sweep is None else f"run at `{sweep}`; the vendored code has "
                + ("not changed since" if since == "" else "**changed since**"))
    raw = raw["results"] if isinstance(raw, dict) else raw       # {meta, results} as saved in evidence, or a bare list
    ext = {r["repo"]: r["cited"] for r in raw}
    ext_meta = {r["repo"]: {k: r[k] for k in ("status", "passed", "skipped", "failures", "errors", "seconds")}
                for r in raw}
    claims = P.check_all()
    cs = P.summary(claims)
    ta, th = trace(rows_a, outcomes, ext), trace(rows_h, outcomes, ext)
    doc = {"header": head, "structural_errors": struct,
           "pilot_cited_tests": {"n": len(local), "pytest_returncode": rc, "pytest_tail": tail,
                                 "outcomes": dict(sorted(outcomes.items()))},
           "external_suites": ext_meta, "external_suites_run": vendored, "hardwired_pause_printed_numbers": {
               **cs, "not_ok": {c.id: {"status": c.status, "note": c.note} for c in claims if c.status != "OK"}},
           "plan_a": {"n": len(ta), "verdicts": counts(ta), "rows": ta},
           "hardwired_pause": {"n": len(th), "verdicts": counts(th), "rows": th}}
    (out / "TRACEABILITY.json").write_text(redact(json.dumps(doc, indent=1), ROOT) + "\n", encoding="utf-8",
                                           newline="\n")
    md = ["# Requirement traceability by execution (generated by `trace_run.py`; do not edit by hand)", "",
          f"Commit `{head['commit']}` (tree {head['tree']}), {head['utc']}, Python {head['python']} on "
          f"{head['platform']}. Tag: `[MEASURED_CPU:{(head['commit'] or '')[:7]}]`. Hardware-gated rows ran on "
          "simulated or mock hardware only.", "",
          f"Structural check (every cited function and test exists): Plan A {len(struct['plan_a'])} error(s), "
          f"Hardwired Pause {len(struct['hardwired_pause'])} error(s).", "",
          f"Cited tests in `packages/pilot/tests`: {len(local)} (pytest exit {rc}: {' '.join(tail)}). Vendored "
          f"suites (`closure external test`, {vendored}): "
          + ", ".join(f"{k} {v['status']}" for k, v in sorted(ext_meta.items())) + ".", "",
          f"Hardwired Pause printed numbers re-derived: {cs['total']} (OK {cs['OK']}, WORDING {cs['WORDING']}, "
          f"INCONSISTENT {cs['INCONSISTENT']}). WORDING means the number reproduces under the reading stated in the "
          "note, not the paper's literal wording.", ""]
    for name, rows in (("Plan A (AI 2040 Verification Plan)", ta), ("Hardwired Pause", th)):
        md += [f"## {name}: {len(rows)} requirements", "",
               "| verdict | requirements |", "|---|---|"]
        md += [f"| {k} | {v} |" for k, v in sorted(counts(rows).items())]
        md += ["", "| id | status | verdict | cited tests (outcome) |", "|---|---|---|---|"]
        for r in rows:
            tests = "<br>".join(f"`{t}` {o}" for t, o in r["tests"].items()) or "-"
            md.append(f"| {r['id']} | {r['status']} | {r['verdict']} | {tests} |")
        md.append("")
    (out / "TRACEABILITY.md").write_text(redact("\n".join(md), ROOT) + "\n", encoding="utf-8", newline="\n")
    bad = [r["id"] for r in ta + th if r["verdict"] == "NOT TRACED"]
    print(f"plan_a {counts(ta)}; hardwired_pause {counts(th)}; printed numbers {cs}; structural "
          f"{sum(map(len, struct.values()))} error(s); NOT TRACED: {bad or 'none'}")
    return 1 if bad or any(struct.values()) or cs["INCONSISTENT"] or "**" in vendored else 0


if __name__ == "__main__":
    sys.exit(main())
