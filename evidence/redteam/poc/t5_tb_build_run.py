"""Target 5: build the UNMODIFIED netgw token-bucket test and the red-team fuzzer three ways
(-O0, -O2, and -fsanitize=undefined,address) in WSL, run them, print results as JSON.

    python3 t5_tb_build_run.py NETGW_DIR FUZZ_C WORKDIR [trials]

Only compiler flags differ between builds; the sources are copied unmodified from the repo.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

netgw, fuzz_c, work = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
trials = sys.argv[4] if len(sys.argv) > 4 else "500000"
work.mkdir(parents=True, exist_ok=True)
for f in ("tb_core.h", "pod_limiter_maps.h", "test_tb_core.c"):
    shutil.copy(netgw / f, work / f)
shutil.copy(fuzz_c, work / "t5_tb_fuzz.c")


def run(cmd):
    p = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=300)
    return {"cmd": cmd, "exit": p.returncode, "out": (p.stdout + p.stderr).strip()[-1500:]}


results = {"builds": [], "runs": []}
# strict builds, warnings as errors for the test (as its header says); fuzzer needs __int128 (gnu)
build_cmds = [
    ("test_O0", ["gcc", "-O0", "-Wall", "-Wextra", "-Werror", "-I.", "test_tb_core.c", "-o", "tb_test_O0"]),
    ("test_O2", ["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-I.", "test_tb_core.c", "-o", "tb_test_O2"]),
    ("fuzz_O0", ["gcc", "-O0", "-Wall", "-Wextra", "-I.", "t5_tb_fuzz.c", "-o", "tb_fuzz_O0"]),
    ("fuzz_O2", ["gcc", "-O2", "-Wall", "-Wextra", "-I.", "t5_tb_fuzz.c", "-o", "tb_fuzz_O2"]),
    ("fuzz_ubsan", ["gcc", "-O1", "-fsanitize=undefined,address", "-fno-sanitize-recover=all", "-I.",
                    "t5_tb_fuzz.c", "-o", "tb_fuzz_ubsan"]),
]
for name, cmd in build_cmds:
    r = run(cmd)
    r["name"] = name
    results["builds"].append(r)

run_cmds = [
    ("test_O0", ["./tb_test_O0"]),
    ("test_O2", ["./tb_test_O2"]),
    ("fuzz_O0", ["./tb_fuzz_O0", trials, "0x1234"]),
    ("fuzz_O2", ["./tb_fuzz_O2", trials, "0x1234"]),
    ("fuzz_ubsan", ["./tb_fuzz_ubsan", "200000", "0xBEEF"]),
]
for name, cmd in run_cmds:
    if not (work / cmd[0][2:]).exists():
        results["runs"].append({"name": name, "exit": None, "out": "binary missing (build failed)"})
        continue
    r = run(cmd)
    r["name"] = name
    results["runs"].append(r)

print(json.dumps(results, indent=1))
