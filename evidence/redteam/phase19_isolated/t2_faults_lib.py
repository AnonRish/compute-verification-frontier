"""Shared helper for the target-2 fault scripts (RB08-RB11). Run inside WSL, with the emulator that setup_sim.sh built.

fault_case(name, edits, other_args) does, in a temp folder (~/rt19-<name>):
  1. copies benchmarks/verification_arena of this checkout and applies `edits` (each: file, exact old text, new text; the old
     text must occur once, in a CUDA-only branch);
  2. builds emulator_check and ops_check twice with setup_sim.sh's recipe (nvcc -std=c++17 -O3 -arch=sm_75 -cudart=shared):
     once from the faulty copy, once from the unmodified kernels; shared emulator parts are symlinked from --sim;
  3. runs the copy's run_sim.py, unchanged, on the faulty build (black-box: what the target reports);
  4. runs emulator_check directly on both builds with `other_args`, through run_sim.Sim and run_sim.FAST, i.e. the target's own
     emulator settings (white-box: needs run_sim.py's internals);
and returns 1 (FAIL) when run_sim.py reported every check as expected although the faulty build disagrees with the CPU path on
`other_args` while the unmodified build agrees; 0 (PASS) when run_sim.py caught the fault; 2 (INCONCLUSIVE) otherwise.
"""
import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ARENA = Path(__file__).resolve().parents[3] / "benchmarks" / "verification_arena"


def _build(sim: Path, arena: Path, out: Path) -> None:
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for name in os.listdir(sim):
        if name not in ("emulator_check", "ops_check"):
            os.symlink(sim / name, out / name)
    cu = [l.split("=", 1)[1].strip() for l in open(sim / "paths.sh") if l.startswith("CU=")][0]
    for p in ("emulator_check", "ops_check"):
        subprocess.run([f"{cu}/bin/nvcc", "-std=c++17", "-O3", "-arch=sm_75", "-cudart=shared", f"-I{arena / 'kernels'}",
                        str(arena / "sim" / f"{p}.cu"), "-o", str(out / p), f"-L{cu}/lib"], check=True)


def fault_case(name: str, edits: list, other_args: list) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", default=os.path.expanduser("~/cvf-phase19/data_cache/sim"))
    sim = Path(ap.parse_args().sim)
    tmp = Path(os.path.expanduser(f"~/rt19-{name}"))
    shutil.rmtree(tmp, ignore_errors=True)
    arena = tmp / "repo" / "benchmarks" / "verification_arena"
    shutil.copytree(ARENA, arena)
    for rel, old, new in edits:
        f = arena / rel
        text = f.read_text()
        assert text.count(old) == 1, f"fault site not found once in {rel}"
        f.write_text(text.replace(old, new))
        print(f"  fault in {rel}:\n    - {old}\n    + {new}")
    _build(sim, arena, tmp / "sim_fault")
    _build(sim, ARENA, tmp / "sim_clean")
    out = tmp / "run_sim.json"
    subprocess.run([sys.executable, str(arena / "sim" / "run_sim.py"), "--dir", str(tmp / "sim_fault"), "--out", str(out)],
                   cwd=tmp / "repo", timeout=1800, check=False)
    rep = json.loads(out.read_text())
    print(f"  run_sim.py on the faulty build: all_as_expected={rep['all_as_expected']}")
    for b in rep["bytes"]:
        print(f"    {b['program']} {' '.join(b['args'])}: {b['said'][-1] if b['said'] else 'exit ' + str(b['exit'])}"
              f"{'  [control]' if b.get('control') else ''}")
    spec = importlib.util.spec_from_file_location("run_sim_copy", arena / "sim" / "run_sim.py")
    rs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rs)
    verdict = {}
    for build in ("sim_clean", "sim_fault"):
        r = rs.Sim((tmp / build).resolve()).run("emulator_check", other_args, rs.FAST, 1800)
        verdict[build] = r["said"][-1] if r["said"] else f"exit {r['exit']}"
        print(f"  emulator_check {' '.join(other_args)} on {build}: {verdict[build]} (exit {r['exit']}, {r['wall_s']} s)")
    differs = "DIFFER" in verdict["sim_fault"] or not verdict["sim_fault"].endswith("bytes equal the CPU path")
    clean_ok = verdict["sim_clean"].endswith("bytes equal the CPU path")
    if not rep["all_as_expected"]:
        print("PASS: run_sim.py noticed the fault")
        return 0
    if differs and clean_ok:
        print(f"FAIL: run_sim.py reported every byte check as expected for a CUDA kernel that disagrees with the CPU path on "
              f"{' '.join(other_args)}")
        return 1
    print("INCONCLUSIVE: the fault was not shown to change the GPU result")
    return 2
