"""Forbidden-token scan for Step 4.1 (extends evidence/redteam/phase2c/r01/scan_forbidden.py).

    python scan_forbidden_bf16.py ZK_DIR OUT_TXT [BUILD_LOG ...]
    python scan_forbidden_bf16.py --positive-control ZK_DIR OUT_TXT

Scans every .lean file under ZK_DIR/lean, ZK_DIR/scripts, ZK_DIR/real/lean, ZK_DIR/real/scripts,
every .py file under ZK_DIR/real/scripts (the chunk generator), and the two lakefiles, for:
sorry, admit, --unsound-skip-, native_decide, ofReduceBool / ofReduceNat, axiom declarations,
implemented_by, extern, opaque declarations, unsafe, skipKernelTC (and any `debug.` option).
Each BUILD_LOG is searched for "sorry" (Lean reports "declaration uses 'sorry'").
--positive-control copies the scanned files to a temporary directory, plants one hit per pattern
and checks that the scan reports every one of them. Exit 1 on any hit (or a missed planted hit).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PATTERNS = {
    "sorry": re.compile(r"\bsorry\b"),
    "admit": re.compile(r"\badmit\b"),
    "unsound-skip": re.compile(r"--unsound-skip-"),
    "native_decide": re.compile(r"native_decide"),
    "ofReduceBool/Nat": re.compile(r"ofReduce(Bool|Nat)"),
    "axiom declaration": re.compile(r"(?m)^\s*(?:@\[[^\]]*\]\s*)?(?:private\s+|protected\s+|noncomputable\s+)*axiom\s"),
    "implemented_by": re.compile(r"implemented_by"),
    "extern": re.compile(r"\bextern\b"),
    "opaque declaration": re.compile(r"(?m)^\s*(?:@\[[^\]]*\]\s*)?(?:private\s+|protected\s+|noncomputable\s+|unsafe\s+)*opaque\s"),
    "unsafe": re.compile(r"\bunsafe\b"),
    "debug option / skipKernelTC": re.compile(r"skipKernelTC|\bdebug\.[A-Za-z]"),
}
PLANT = {
    "sorry": "theorem planted_a : 1 = 1 := by sorry\n",
    "admit": "theorem planted_b : 1 = 1 := by admit\n",
    "unsound-skip": "-- run with --unsound-skip-checks\n",
    "native_decide": "theorem planted_c : 2 + 2 = 4 := by native_decide\n",
    "ofReduceBool/Nat": "#check Lean.ofReduceBool\n",
    "axiom declaration": "axiom planted_ax : False\n",
    "implemented_by": "@[implemented_by planted_d] def planted_e : Nat := 0\n",
    "extern": "@[extern \"c_fn\"] opaque planted_f : Nat\n",
    "opaque declaration": "opaque planted_g : Nat\n",
    "unsafe": "unsafe def planted_h : Nat := 0\n",
    "debug option / skipKernelTC": "set_option debug.skipKernelTC true\n",
}


def files_of(zk: Path) -> list[Path]:
    fs = [*(zk / "lean").rglob("*.lean"), *(zk / "scripts").rglob("*.lean"),
          *(zk / "real" / "lean").rglob("*.lean"), *(zk / "real" / "scripts").rglob("*.lean"),
          *(zk / "real" / "scripts").rglob("*.py"), zk / "lakefile.toml", zk / "real" / "lakefile.toml"]
    return sorted(p for p in fs if p.is_file())


def scan(zk: Path) -> tuple[list[Path], list[str], dict[str, int]]:
    files = files_of(zk)
    hits, per = [], {k: 0 for k in PATTERNS}
    for f in files:
        text = f.read_text(encoding="utf-8")
        for name, rx in PATTERNS.items():
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                hits.append(f"{f.relative_to(zk).as_posix()}:{line}: {name}")
                per[name] += 1
    return files, hits, per


def main() -> int:
    args = sys.argv[1:]
    if args[0] == "--positive-control":
        zk, out = Path(args[1]).resolve(), Path(args[2])
        with tempfile.TemporaryDirectory() as td:
            dst = Path(td) / "zk"
            for f in files_of(zk):
                rel = f.relative_to(zk)
                (dst / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, dst / rel)
            clean_files, clean_hits, _ = scan(dst)
            planted = dst / "real" / "lean" / "ZkReal" / "Planted.lean"
            planted.write_text("".join(PLANT.values()), encoding="utf-8")
            _, hits, per = scan(dst)
        missed = [k for k, v in per.items() if v == 0]
        rep = ["# positive control: copy of the scanned files + real/lean/ZkReal/Planted.lean with one hit per pattern",
               f"# hits in the clean copy: {len(clean_hits)}", f"# hits after planting: {len(hits)}",
               *[f"#   {k}: {v}" for k, v in per.items()], f"# patterns missed: {missed}",
               f"# result: {'PASS' if not missed and not clean_hits else 'FAIL'}"]
        out.write_text("\n".join(rep) + "\n", encoding="utf-8")
        print("\n".join(rep))
        return 0 if not missed and not clean_hits else 1
    zk, out = Path(args[0]).resolve(), Path(args[1])
    logs = [Path(p) for p in args[2:]]
    files, hits, _ = scan(zk)
    head = subprocess.run(["git", "-C", str(zk), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(zk), "status", "--porcelain", "--", "."], capture_output=True,
                           text=True).stdout.strip()
    log_hits = []
    for lg in logs:
        for i, ln in enumerate(lg.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if re.search(r"sorry", ln, re.IGNORECASE):
                log_hits.append(f"{lg.name}:{i}: {ln.strip()}")
    rep = [
        "# scan: .lean under lean/, scripts/, real/lean/, real/scripts/; .py under real/scripts/; both lakefiles",
        "# patterns: " + " | ".join(PATTERNS),
        f"# commit: {head}  (packages/zk-research uncommitted changes: {'yes' if dirty else 'none'})",
        f"# files scanned: {len(files)}",
        *[f"#   {f.relative_to(zk).as_posix()}" for f in files],
        f"# hits: {len(hits)}",
        *hits,
        f"# build logs searched for 'sorry' (case-insensitive): {len(logs)}",
        *[f"#   {lg.name}" for lg in logs],
        f"# build-log hits: {len(log_hits)}",
        *log_hits,
    ]
    out.write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep[-6:]))
    return 1 if hits or log_hits else 0


if __name__ == "__main__":
    sys.exit(main())
