import json
import pathlib
import re
import shutil
import subprocess
import sys

def main() -> int:
    raw = sys.stdin.read()
    if raw.strip():
        try:
            payload = json.loads(raw)
            if payload.get("stop_hook_active") is True and pathlib.Path("evidence/BLOCKER.md").exists():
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
                    txt = f.read_text(errors="ignore")
                    if bad_pat.search(txt):
                        errors.append(f"FAIL: Forbidden token (sorry/admit/--unsound-skip-) found in {f}")

    pilot_tests = pathlib.Path("packages/pilot/tests")
    if pilot_tests.exists() and any(pilot_tests.iterdir()):
        res = subprocess.run([sys.executable, "-m", "pytest", "-q", str(pilot_tests)], capture_output=True, text=True)
        if res.returncode != 0 and "No module named pytest" not in res.stderr:
            errors.append(f"FAIL: packages/pilot pytest failed:\n{res.stdout[-1200:]}\n{res.stderr[-1200:]}")

    verify_py = pathlib.Path("packages/silicon/tools/verify.py")
    if verify_py.exists():
        res = subprocess.run([sys.executable, str(verify_py), "--gate", "1"], capture_output=True, text=True)
        if res.returncode != 0:
            errors.append(f"FAIL: packages/silicon Gate 1 failed:\n{res.stdout[-1200:]}\n{res.stderr[-1200:]}")

    zk_root = pathlib.Path("packages/zk-research")
    if (zk_root / "lakefile.lean").exists() or (zk_root / "lakefile.toml").exists():
        if shutil.which("lake"):
            res = subprocess.run(["lake", "build"], cwd=str(zk_root), capture_output=True, text=True)
            if res.returncode != 0:
                errors.append(f"FAIL: Lean 4 `lake build` failed:\n{res.stdout[-1200:]}\n{res.stderr[-1200:]}")

    ev = pathlib.Path("evidence")
    tag_re = re.compile(r"\[(MEASURED_HW|LEAN_PROVED|SBY_PROVED|SIMULATED_ONLY)")
    if ev.exists():
        for p in ev.rglob("*.md"):
            if p.name in {"BLOCKER.md", "ENVIRONMENT.md"}:
                continue
            txt = p.read_text(errors="ignore")
            if ("tok/s" in txt or "slowdown" in txt or "MFU" in txt) and not tag_re.search(txt):
                errors.append(f"FAIL: {p} reports numeric metrics without [MEASURED_HW|LEAN_PROVED|SBY_PROVED|SIMULATED_ONLY].")

    if errors:
        sys.stderr.write("\n".join(errors) + "\n")
        return 2
    return 0

if __name__ == "__main__":
    sys.exit(main())