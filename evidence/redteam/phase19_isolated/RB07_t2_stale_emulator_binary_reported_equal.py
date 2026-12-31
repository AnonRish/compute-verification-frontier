"""RB07 -- target 2, benchmarks/verification_arena/sim/run_sim.py: it runs whatever emulator_check binary is in --dir and labels the
result with the current commit and "tree": "clean". A committed CUDA fault is reported as "bytes equal the CPU path".

[SIMULATED_ONLY] GPGPU-Sim emulation, no GPU. Black-box: only run_sim.py's docstring/--help, setup_sim.sh's build line and the
kernel source (to place the fault) were read. Run INSIDE WSL (needs the emulator that setup_sim.sh built):
    python3 /mnt/c/.../evidence/redteam/phase19_isolated/RB07_t2_stale_emulator_binary_reported_equal.py [--sim ~/cvf-phase19/data_cache/sim]
Takes about 3 minutes; works only in a temp folder (~/rt19-rb07).

Steps
 1. "stale" --dir: shared emulator parts symlinked from --sim, emulator_check/ops_check built (setup_sim.sh line 39) from the
    UNMODIFIED kernels of this checkout.
 2. A git copy of benchmarks/verification_arena; one fault committed in the CUDA walk kernel (cvf_arena_cuda.cu: the butterfly
    starts at distance 8, so lanes 0-15 never combine with lanes 16-31).
 3. run_sim.py of that commit, unchanged, with the stale --dir.            -> what it reports for the faulty commit
 4. Control: a --dir built from the faulty commit, run_sim.py again.     -> the same kernel, actually emulated
Secure behaviour asserted: for the faulty commit run_sim.py must not report all_as_expected = true with every walk "bytes equal"
(it should refuse binaries that were not built from the tree it labels). The control must show the fault is real.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ARENA = Path(__file__).resolve().parents[3] / "benchmarks" / "verification_arena"
OLD = "for (int o = 16; o > 0; o >>= 1) {"
NEW = "for (int o = 8; o > 0; o >>= 1) {"
GIT = ["git", "-c", "user.name=rt", "-c", "user.email=rt@localhost"]


def build_dir(sim: Path, kernels_root: Path, out: Path) -> None:
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for name in os.listdir(sim):
        if name not in ("emulator_check", "ops_check"):
            os.symlink(sim / name, out / name)
    cu = [l.split("=", 1)[1].strip() for l in open(sim / "paths.sh") if l.startswith("CU=")][0]
    for p in ("emulator_check", "ops_check"):
        subprocess.run([f"{cu}/bin/nvcc", "-std=c++17", "-O3", "-arch=sm_75", "-cudart=shared", f"-I{kernels_root / 'kernels'}",
                        str(kernels_root / "sim" / f"{p}.cu"), "-o", str(out / p), f"-L{cu}/lib"], check=True)


def run_sim(repo: Path, simdir: Path, out: Path) -> dict:
    subprocess.run([sys.executable, "benchmarks/verification_arena/sim/run_sim.py", "--dir", str(simdir), "--out", str(out)],
                   cwd=repo, check=False, timeout=1800)
    return json.loads(out.read_text())


def walks(d: dict) -> list:
    return [(" ".join(b["args"]), b["said"][-1], b.get("control")) for b in d["bytes"] if b["args"][:1] == ["walk"]]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", default=os.path.expanduser("~/cvf-phase19/data_cache/sim"))
    a = ap.parse_args()
    sim, tmp = Path(a.sim), Path(os.path.expanduser("~/rt19-rb07"))
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    build_dir(sim, ARENA, tmp / "sim_stale")                                   # 1
    repo = tmp / "repo"
    shutil.copytree(ARENA, repo / "benchmarks" / "verification_arena")         # 2
    subprocess.run(["git", "init", "-q", "."], cwd=repo, check=True)
    subprocess.run(GIT + ["add", "-A"], cwd=repo, check=True)
    subprocess.run(GIT + ["commit", "-qm", "base"], cwd=repo, check=True)
    k = repo / "benchmarks" / "verification_arena" / "kernels" / "cvf_arena_cuda.cu"
    text = k.read_text()
    assert text.count(OLD) == 1, "fault site not found"
    k.write_text(text.replace(OLD, NEW))
    subprocess.run(GIT + ["commit", "-qam", "walk butterfly skips distance 16"], cwd=repo, check=True)
    stale = run_sim(repo, tmp / "sim_stale", tmp / "stale.json")                # 3
    build_dir(sim, repo / "benchmarks" / "verification_arena", tmp / "sim_fresh")
    fresh = run_sim(repo, tmp / "sim_fresh", tmp / "fresh.json")               # 4
    print(f"  faulty commit {stale['commit'][:12]} tree={stale['tree']}")
    print(f"  stale --dir : all_as_expected={stale['all_as_expected']} walks={walks(stale)}")
    print(f"  fresh --dir : all_as_expected={fresh['all_as_expected']} walks={walks(fresh)}")
    fault_real = any("DIFFER" in s for _, s, c in walks(fresh) if not c)
    reported_equal = stale["all_as_expected"] and all("equal" in s for _, s, c in walks(stale) if not c)
    if not fault_real:
        print("INCONCLUSIVE: the injected fault was not visible even with a fresh build")
        return 2
    if reported_equal:
        print("FAIL: run_sim.py reported 'bytes equal the CPU path' (all_as_expected=true, tree clean) for a commit whose CUDA "
              "walk kernel differs from the CPU path; it emulated a binary built from another tree")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
