"""Scripted inventory of the tracked tree for WORK_PLAN.md (Phase 0). Standard library only, read-only.

    python -B evidence/work_plan/inventory.py            # prints a summary, writes inventory.json next to this file

It reads `git ls-files` and the tracked text, and writes counts and repo-relative paths only: no file contents,
no matched home-path text, no host or user names.
"""
from __future__ import annotations

import collections
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
OUT = pathlib.Path(__file__).with_name("inventory.json")
TEXT_EXT = {".py", ".md", ".json", ".jsonl", ".txt", ".log", ".toml", ".yml", ".yaml", ".lean", ".rs", ".sv",
            ".v", ".sby", ".c", ".h", ".cpp", ".sh", ".ps1", ".csv", ".cff", ".html", ".tex", ".cfg", ".ini"}
# Generic home-folder shapes. The pattern names no user.
HOME_RE = re.compile(r"([A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}[^\\/\s\"'<>]+|/home/[a-z_][a-z0-9_-]*|/mnt/[a-z]/Users/[^/\s\"'<>]+)")
SKIP_RE = re.compile(r"pytest\.skip\(|importorskip\(|mark\.skip\b|mark\.skipif\(|#\[ignore\]")
TEST_FN_RE = re.compile(r"^\s*def (test_\w+)", re.M)
RUST_TEST_RE = re.compile(r"#\[test\]")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout


def read(p: str) -> str:
    try:
        return (REPO / p).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def audit_ids() -> dict:
    text = read("evidence/AUDIT_REPORT.md").splitlines()
    f_last, a_last, k_ids = {}, {}, set()
    for line in text:
        m = re.match(r"^\|\s*\**F(\d+)\**\s*\|", line)
        if m:
            cell = [c.strip() for c in line.strip().strip("|").split("|")][-1]
            v = re.search(r"\b(VERIFIED WITH ERRORS|VERIFIED|PARTIAL|CONFIRMED_WITH_CORRECTION|CONFIRMED|REFUTED|"
                          r"DOWNGRADED|SUPERSEDED|UNBACKED|FAIL|NOTE)\b", cell)
            f_last[int(m.group(1))] = v.group(1) if v else "OTHER"
        m = re.match(r"^\|\s*\**(A\d+)[^|]*\|\s*([^|]+)\|", line)
        if m:
            a_last[m.group(1)] = re.sub(r"[*`]", "", m.group(2)).strip()[:80]
        for k in re.findall(r"\bK(\d{1,3})\b", line):
            k_ids.add(int(k))
    return {
        "F_count": len(f_last),
        "F_latest_verdicts": dict(collections.Counter(f_last.values()).most_common()),
        "F_by_id": {f"F{n}": v for n, v in sorted(f_last.items())},
        "A_latest_status": dict(sorted(a_last.items(), key=lambda kv: int(kv[0][1:]))),
        "K_max": max(k_ids) if k_ids else 0,
    }


def residual_rows() -> list[dict]:
    rows = []
    for line in read("evidence/redteam/RESIDUALS.md").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) >= 3 and not set(cells[0]) <= set("-: ") and cells[0] != "ID":
            rows.append({"id": re.sub(r"[*`]", "", cells[0])[:60], "status": re.sub(r"[*`]", "", cells[2])[:90]})
    return rows


def main() -> int:
    files = [f for f in git("ls-files").splitlines() if f]
    suites = collections.defaultdict(lambda: {"test_functions": 0, "files": 0, "skip_markers": 0})
    skip_files, home_files, big = {}, collections.Counter(), []
    rust_tests = collections.Counter()
    for f in files:
        p = REPO / f
        try:
            size = p.stat().st_size
        except OSError:
            continue
        if size > 1_000_000:
            big.append({"path": f, "bytes": size})
        ext = p.suffix.lower()
        if ext not in TEXT_EXT or size > 5_000_000:
            continue
        txt = read(f)
        n_home = len(HOME_RE.findall(txt))
        if n_home:
            home_files[f.split("/")[0] + "/" + (f.split("/")[1] if f.count("/") else "")] += 1
        if ext == ".py":
            n_tests = len(TEST_FN_RE.findall(txt))
            n_skip = len(SKIP_RE.findall(txt))
            if n_tests and ("/tests/" in f or pathlib.PurePosixPath(f).name.startswith("test_")):
                root = f.split("/tests/")[0] if "/tests/" in f else str(pathlib.PurePosixPath(f).parent)
                suites[root]["test_functions"] += n_tests
                suites[root]["files"] += 1
                suites[root]["skip_markers"] += n_skip
            if n_skip:
                skip_files[f] = n_skip
        if ext == ".rs":
            n = len(RUST_TEST_RE.findall(txt))
            if n:
                crate = f.split("/src/")[0].split("/tests/")[0]
                rust_tests[crate] += n
    manifest = json.loads(read("packages/pilot/external/MANIFEST.json") or "{}").get("repos", {})
    externals = {}
    for name in sorted(p.name for p in (REPO / "packages/pilot/external").iterdir() if p.is_dir()):
        lic_files = [f for f in files if f.startswith(f"packages/pilot/external/{name}/")
                     and re.match(r"(LICEN[SC]E|COPYING)", f.rsplit("/", 1)[-1]) and f.count("/") == 4]
        m = manifest.get(name, {})
        externals[name] = {"source": m.get("source"), "commit": m.get("commit"), "manifest_license": m.get("license"),
                           "license_file": lic_files[0] if lic_files else None,
                           "recorded_tests": {k: m.get("tests", {}).get(k) for k in ("status", "passed", "skipped")}}
    inv = {
        "tracked_files": len(files),
        "head": git("rev-parse", "--short", "HEAD").strip(),
        "python_test_suites": dict(sorted(suites.items())),
        "rust_test_attributes_by_crate": dict(sorted(rust_tests.items())),
        "lean_packages": [f for f in files if f.endswith(("lakefile.toml", "lakefile.lean"))],
        "sby_tasks_files": sum(f.endswith(".sby") for f in files),
        "files_with_skip_markers": dict(sorted(skip_files.items())),
        "patch_files": [f for f in files if f.endswith((".patch", ".diff"))],
        "tracked_pdfs": [f for f in files if f.lower().endswith(".pdf")],
        "tracked_files_over_1MB": sorted(big, key=lambda d: -d["bytes"]),
        "home_path_files_by_top_folder": dict(home_files.most_common()),
        "home_path_files_total": sum(home_files.values()),
        "external_packages": externals,
        "audit": audit_ids(),
        "residual_register_rows": residual_rows(),
    }
    OUT.write_text(json.dumps(inv, indent=1, sort_keys=False) + "\n", encoding="utf-8", newline="\n")
    print(f"tracked files {inv['tracked_files']} at {inv['head']}")
    print(f"python suites {len(suites)}; test functions {sum(s['test_functions'] for s in suites.values())}")
    print(f"rust #[test] {sum(rust_tests.values())} in {len(rust_tests)} crates; lean packages {len(inv['lean_packages'])}; sby files {inv['sby_tasks_files']}")
    print(f"files with skip markers {len(skip_files)}; patches {inv['patch_files']}; pdfs {len(inv['tracked_pdfs'])}")
    print(f"files containing a home-folder path: {inv['home_path_files_total']}")
    print(f"audit: F {inv['audit']['F_count']} {inv['audit']['F_latest_verdicts']}; K max {inv['audit']['K_max']}; A {len(inv['audit']['A_latest_status'])}")
    print(f"externals without a licence file: {[k for k, v in externals.items() if not v['license_file']]}")
    print(f"wrote {OUT.relative_to(REPO).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
