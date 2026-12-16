"""STEP 4.0 environment refresh. Appends a section (default `phase4_refresh`) to evidence/ENVIRONMENT.json.

The Phase 1 capture is left unchanged (evidence is append-only). Usage:
    python refresh_env.py <repo_root> <wsl_probe_script_wsl_path> [<section_name>]

Since 2026-12-16 every string of the new section is passed through cvf_contracts.redact before it is written: the
repository root becomes <REPO_ROOT>, home folders <HOME>, the host <HOST>, the user <USER> (OPSEC_NOTES.md). Sections
already in the file are not rewritten.
"""
import datetime
import json
import pathlib
import platform
import shutil
import subprocess
import sys

repo = pathlib.Path(sys.argv[1])
wsl_script = sys.argv[2]
section = sys.argv[3] if len(sys.argv) > 3 else "phase4_refresh"
sys.path.insert(0, str(repo / "packages" / "contracts"))
from cvf_contracts.redact import redact_obj  # noqa: E402


def run(cmd, timeout=120):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {e}"


win_tools = {}
for t, args in [("lean", ["--version"]), ("lake", ["--version"]), ("cargo", ["--version"]),
                ("rustc", ["--version"]), ("python", ["--version"]), ("git", ["--version"]),
                ("sby", ["--version"]), ("yosys", ["--version"]), ("z3", ["--version"]),
                ("clang", ["--version"]), ("iverilog", ["-V"]), ("verilator", ["--version"]),
                ("gcc", ["--version"]), ("nvidia-smi", []), ("nvcc", ["--version"]),
                ("modal", ["--version"]), ("wsl", ["--status"])]:
    p = shutil.which(t)
    entry = {"on_path": p is not None, "path": p}
    if p and args is not None:
        rc, out = run([p, *args])
        entry["returncode"] = rc
        entry["version_line"] = out.splitlines()[0] if out else ""
    win_tools[t] = entry

rc, torch_out = run([sys.executable, "-c",
                     "import torch;print(torch.__version__, torch.cuda.is_available())"])

rc_wsl, wsl_out = run(["wsl", "-d", "Ubuntu", "-e", "bash", wsl_script], timeout=300)
wsl = {"found": {}, "missing": [], "info": {}}
for line in wsl_out.splitlines():
    parts = line.split("\t")
    if parts[0] == "FOUND" and len(parts) >= 4:
        wsl["found"][parts[1]] = {"path": parts[2], "version_line": parts[3]}
    elif parts[0] == "MISSING" and len(parts) >= 2:
        wsl["missing"].append(parts[1])
    elif len(parts) >= 2:
        wsl["info"][parts[0]] = parts[1]

refresh = {
    "captured_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "probe_script": "scratchpad refresh_env.py + probe_wsl.sh (command -v / --version only; no inference, no GPU calls)",
    "git_head": run(["git", "-C", str(repo), "rev-parse", "HEAD"])[1],
    "host": {"os": platform.system(), "os_version": platform.version(),
             "processor": platform.processor(), "python": platform.python_version()},
    "windows_tools": win_tools,
    "windows_torch_probe": torch_out,
    "wsl2_Ubuntu": {"returncode": rc_wsl, **wsl,
                    "path_prefix": "$HOME/oss-cad-suite/bin:$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.elan/bin"},
    "gpu": {
        "local_nvidia_gpu_visible": False,
        "evidence": "nvidia-smi/nvcc absent on Windows and in WSL Ubuntu; no /dev/nvidia* in WSL; Windows torch is CPU-only",
        "remote_gpu_route": "Modal excluded by the user (no payment method). No H100/H200 access. Side Channel Cloud prep only (OPEN_UNTESTED_ON_GPU).",
    },
    "changes_since_phase1": [
        "WSL Ubuntu now has ~/oss-cad-suite (sby, yosys, z3, iverilog, verilator) and clang/llc 21.1.8 (eBPF compile possible; bpftool still absent, so no kernel load/verify).",
        "WSL Ubuntu now has ~/cvf-wsl-venv with pytest and numpy (no torch).",
        "cargo/rustc and lean/lake remain Windows-only (absent in WSL).",
        "Git Bash still fails to fork (MSYS_FORK_FAIL persists); PowerShell, python.exe and wsl.exe work.",
    ],
}

env_path = repo / "evidence" / "ENVIRONMENT.json"
env = json.loads(env_path.read_text(encoding="utf-8"))
if section in env:
    raise SystemExit(f"{section} already present; refusing to overwrite (append-only)")
env[section] = redact_obj(refresh, repo)
env_path.write_text(json.dumps(env, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\r\n")
print(json.dumps(redact_obj({"windows": {k: v.get("version_line", "MISSING" if not v["on_path"] else "")
                                         for k, v in win_tools.items()},
                             "wsl_found": sorted(wsl["found"]), "wsl_missing": wsl["missing"],
                             "wsl_info": wsl["info"], "torch": torch_out}, repo), indent=1))
