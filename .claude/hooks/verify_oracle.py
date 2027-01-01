import json
import pathlib
import re
import shutil
import subprocess
import sys

def main() -> int:
    raw = sys.stdin.read()
    has_blocker = pathlib.Path("evidence/BLOCKER.md").exists()
    if raw.strip():
        try:
            payload = json.loads(raw)
            if payload.get("stop_hook_active") is True and has_blocker:
                return 0
        except Exception:
            pass

    errors = []

    zk_dirs = [pathlib.Path("packages/zk-research/src"), pathlib.Path("packages/zk-research/lean")]
    bad_pat = re.compile(r"(--unsound-skip-|\badmit\b|\bsorry\b)")
    for d in zk_dirs:
        if d.exists():
            for f in d.rglob("*"):
                if f.is_file() and f.suffix in {".lean", ".rs", ".py", ".cu", ".cpp", ".c", ".sh", ".ps1"}:
                    if bad_pat.search(f.read_text(errors="ignore")):
                        errors.append(f"FAIL: Forbidden token (sorry/admit/--unsound-skip-) in {f}")

    # Always run fast contracts negative-control checks if present
    contracts_tests = pathlib.Path("packages/contracts/tests")
    if contracts_tests.exists() and any(contracts_tests.iterdir()):
        res = subprocess.run([sys.executable, "-m", "pytest", "-q", str(contracts_tests)], capture_output=True, text=True)
        if res.returncode != 0:
            errors.append(f"FAIL: packages/contracts pytest failed:\n{res.stdout[-1000:]}\n{res.stderr[-1000:]}")

    # Run full 19-min packages/pilot suite ONLY if pilot or contracts has uncommitted/staged edits
    pilot_tests = pathlib.Path("packages/pilot/tests")
    if pilot_tests.exists() and any(pilot_tests.iterdir()):
        diff = subprocess.run(["git", "status", "--porcelain", "--", "packages/pilot", "packages/contracts"], capture_output=True, text=True)
        if diff.stdout.strip():
            res = subprocess.run([sys.executable, "-m", "pytest", "-q", str(pilot_tests)], capture_output=True, text=True)
            if res.returncode != 0:
                errors.append(f"FAIL: modified packages/pilot pytest failed:\n{res.stdout[-1000:]}\n{res.stderr[-1000:]}")

    # Audit gap A2: the red-team regressions and the benchmark suites, ONLY if what they exercise has uncommitted or
    # staged edits (as for the pilot suite above; CI runs both on every push).
    watched = ["packages", "benchmarks", "evidence/redteam/regressions", "evidence/redteam/phase6"]
    diff = subprocess.run(["git", "status", "--porcelain", "--", *watched], capture_output=True, text=True)
    if diff.stdout.strip():
        res = subprocess.run([sys.executable, "-B", "evidence/redteam/regressions/run_all.py"],
                             capture_output=True, text=True)
        if res.returncode != 0:
            errors.append(f"FAIL: evidence/redteam/regressions/run_all.py:\n{res.stdout[-1500:]}\n{res.stderr[-500:]}")
    bench = subprocess.run(["git", "status", "--porcelain", "--", "benchmarks"], capture_output=True, text=True)
    if bench.stdout.strip():
        for suite in ("benchmarks/verifier_challenge/tests", "benchmarks/inference_proofs/systems/cvf-gpt2/tests",
                      "benchmarks/verification_arena/tests", "benchmarks/inference_proofs/tests", "benchmarks/inference_proofs/track2_fuzz",
                      "benchmarks/lucid_studio/tests", "benchmarks/public_h200/tests"):
            if pathlib.Path(suite).is_dir():
                res = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", suite],
                                     capture_output=True, text=True)
                if res.returncode != 0:
                    errors.append(f"FAIL: {suite} pytest failed:\n{res.stdout[-1000:]}\n{res.stderr[-500:]}")

    # Run Lean 4 build whenever .lean files exist
    zk_root = pathlib.Path("packages/zk-research")
    has_lean = any(zk_root.rglob("*.lean")) if zk_root.exists() else False
    if has_lean:
        if shutil.which("lake"):
            res = subprocess.run(["lake", "build"], cwd=str(zk_root), capture_output=True, text=True)
            if res.returncode != 0:
                errors.append(f"FAIL: Lean 4 `lake build` failed:\n{res.stdout[-1000:]}\n{res.stderr[-1000:]}")
        elif not has_blocker:
            errors.append("FAIL: .lean files exist in packages/zk-research without `lake` on PATH.")

    # Run Rust tests if packages/zk-research has Cargo.toml
    if (zk_root / "Cargo.toml").exists() and shutil.which("cargo"):
        res = subprocess.run(["cargo", "test"], cwd=str(zk_root), capture_output=True, text=True)
        if res.returncode != 0:
            errors.append(f"FAIL: Rust `cargo test` failed:\n{res.stdout[-1000:]}\n{res.stderr[-1000:]}")

    # Epistemic tag lint
    ev = pathlib.Path("evidence")
    tag_re = re.compile(r"\[(MEASURED_HW|LEAN_PROVED|SBY_PROVED|MEASURED_CPU|SIMULATED_ONLY)")
    if ev.exists():
        for p in ev.rglob("*.md"):
            if p.name in {"BLOCKER.md", "ENVIRONMENT.md"}:
                continue
            txt = p.read_text(errors="ignore")
            if ("tok/s" in txt or "slowdown" in txt or "MFU" in txt) and not tag_re.search(txt):
                errors.append(f"FAIL: {p} reports numeric metrics without epistemic tag.")

    if errors:
        sys.stderr.write("\n".join(errors) + "\n")
        return 2
    return 0

if __name__ == "__main__":
    sys.exit(main())