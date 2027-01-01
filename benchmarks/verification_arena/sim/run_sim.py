"""Runs the arena's CUDA code in GPGPU-Sim, on a machine without a GPU: do its bytes equal the CPU path, and how long would
it take? Needs setup_sim.sh first.

    python benchmarks/verification_arena/sim/run_sim.py --out evidence/benchmarks/verification_arena/sim.run1_<commit>.json
    ... --time         adds three timing runs for each of a T4, an H100 NVL, an H200 and a B300 (about twenty minutes)

Every run compiles the kernels of this checkout first, and its file names them by SHA-256. Options that the compiler or the emulator would
take from the environment are not passed on. The bytes are exact, for the sizes in BYTES and no others: the emulator executes every instruction. The times are a model `[SIMULATED_ONLY]`: it runs the compiler's
portable code (PTX), not the chip's own, on settings that the Accel-Sim project tuned for other cards, and it has no address
translation (TLB) and, except for the T4, no rows in its memory. So only code that mostly waits for memory is timed. A slice of a chip is simulated
(its cores and memory channels in proportion) and scaled up.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LAUNCH = 5000                                             # -gpgpu_kernel_launch_latency of both models, in core cycles

# The simulator's tested settings, changed to the chip and to a slice of it: (folder, slice, core MHz, changes).
# T4: 40 cores, 256-bit GDDR6 at 10 Gb/s, 1,590 MHz. H100 NVL: 132 cores, HBM3 at 3.9 TB/s, 1,785 MHz at most. H200 SXM: 132 cores, 4.8 TB/s, 1,980 MHz.
# B300 SXM: 148 cores, 8 TB/s, 2,032 MHz; the simulator has no settings for Blackwell, so everything else is the H200's.
# A memory part of the last three delivers 32 bytes in each memory clock, so 48 parts need 2,539 MHz for 3.9 TB/s. Until Phase 21 the H100 NVL had 48 parts and
# the clock for 40 (3,042 MHz), which is 20% too fast; sim.run1.json and h100_prediction.md were made with that.
# The tested settings leave out the sixth number of two options, for the shuffle, and the simulator then takes whatever is in memory. Its own defaults are 32 and 4.
SHUFFLE = {"ptx_opcode_latency_int": "4,4,4,4,21,32", "ptx_opcode_initiation_int": "2,2,2,2,2,4"}


def hbm(folder: str, slice_: int, mhz: int, cores: int, parts: int, memory_mhz: int) -> tuple:
    return folder, slice_, mhz, {"gpgpu_n_clusters": str(cores), "gpgpu_n_mem": str(parts), "gpgpu_n_chiplet_partition": "1", "gpgpu_perf_sim_memcpy": "0",
                                 "gpgpu_clock_domains": f"{mhz}:{2 * mhz}:{2 * mhz}:{memory_mhz}", **SHUFFLE}


CHIPS = {
    "T4": ("SM75_RTX2060", 4, 1590, {"gpgpu_n_clusters": "10", "gpgpu_n_mem": "4", "gpgpu_perf_sim_memcpy": "0",
                                     "gpgpu_clock_domains": "1590:1590:1590:2500.5", **SHUFFLE}),
    "H100 NVL": hbm("SM90_H100", 6, 1785, 22, 8, 2539),
    "H200 SXM": hbm("SM90_H200", 6, 1980, 22, 8, 3106),
    "B300 SXM": hbm("SM90_H200", 4, 2032, 37, 16, 3906),
}
FAST = ("SM75_RTX2060", 1, 0, {"gpgpu_ptx_sim_mode": "1"})  # executes the instructions, models no time

BYTES = [["label", "8", "64"], ["answer", "1024", "200", "1"], ["answer", "1024", "200", "0"],
         ["bulk", "1048576", "1024"], ["fill", "2048", "8"], ["walk", "64", "512", "8", "6"],
         # two blocks, a number of granules that is no power of two, and a granule that needs both loops of lane_fold and ends at their edge
         ["label", "130", "16"], ["walk", "96", "480", "16", "3"], ["walk", "64", "96", "8", "3"],
         # as large as an H100 NVL's memory: 94 GB of 4 KiB granules, 80 GB of 1 KiB granules, the last labels of 94 GB, and a session over 94 GB
         ["far_walk", "22949218", "512", "16", "128"], ["far_walk", "78125000", "128", "16", "64"],
         ["fill", "2048", "8", "2937497856"], ["far_answer", "1048576", "2801", "200"],
         # a label's usual cost (64) and one above it, 40 walks, and a session five times as long (RB10 of Phase 20)
         ["fill", "256", "64"], ["fill", "64", "67"], ["walk", "64", "96", "40", "2"], ["answer", "1024", "1000", "1"],
         # the same three over 310 GB, more than any GPU here has (a Rubin: 288 GB). Above 137 GB a label's number needs more than 32 bits
         ["far_walk", "75683594", "512", "16", "128"], ["fill", "2048", "8", "9687497952"], ["far_answer", "1048576", "9239", "200"],
         ["pace", "96", "512", "16", "3"]]
CONTROLS = [["label", "8", "64"], ["answer", "1024", "200", "1"], ["bulk", "1048576", "1024"], ["fill", "2048", "8"], ["walk", "64", "96", "8", "3"],
            ["far_walk", "78125000", "128", "16", "64"], ["far_answer", "1048576", "2801", "200"],
            ["pace", "96", "512", "16", "3"]]                                                          # one of each kind, with one byte changed
# One dependent read at a time; a plain read with every core full (2,048 threads; until Phase 21 half as many); and the walks, as many as a real answer runs at
# once, over the whole memory. Two steps of a walk include its start, so its rate comes out a tenth to a fifth low.
TIMED = {"T4": [["answer", "4096", "100", "0"], ["bulk", "983040", "20480"], ["pace", "3900000", "512", "640", "2"]],
         "H100 NVL": [["answer", "4096", "100", "0"], ["bulk", "2162688", "45056"], ["pace", "24000000", "512", "1408", "2"]],
         "H200 SXM": [["answer", "4096", "100", "0"], ["bulk", "2162688", "45056"], ["pace", "34000000", "512", "1408", "2"]],
         "B300 SXM": [["answer", "4096", "100", "0"], ["bulk", "3637248", "75776"], ["pace", "70000000", "512", "2368", "2"]]}


def environment(**more) -> dict:
    """Only what the tools need. nvcc would take more options from NVCC_PREPEND_FLAGS, so other kernels (RB10 of Phase 20), and the
    emulator another program from PTX_SIM_USE_PTX_FILE."""
    return {**{k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}, **more}


def sources() -> dict:
    """SHA-256 of everything that build() compiles."""
    files = sorted([*(HERE.parent / "kernels").glob("*.*"), HERE / "emulator_check.cu", HERE / "ops_check.cu"])
    return {f.relative_to(HERE.parent).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}


def settings(text: str, changes: dict) -> str:
    """The simulator's option file with some options changed. Every name has to be there already, once."""
    for name, value in changes.items():
        text, n = re.subn(rf"(?m)^-{name}[ \t].*$", f"-{name} {value}", text)
        if n != 1:
            raise ValueError(f"{name}: found {n} times")
    return text


def network(text: str, options: str) -> str:
    """The network file for this number of cores and memory parts (k = cores + 2 per memory channel)."""
    cores = int(re.search(r"(?m)^-gpgpu_n_clusters\s+(\d+)", options)[1])
    channels = int(re.search(r"(?m)^-gpgpu_n_mem\s+(\d+)", options)[1])
    return re.sub(r"(?m)^k\s*=\s*\d+;", f"k = {cores + 2 * channels};", text)


def rate(kind: list, cycles: int, mhz: float, slice_: int) -> dict:
    """What a timed run says about the whole chip."""
    busy = cycles - LAUNCH
    seconds = busy / (mhz * 1e6)
    if kind[0] == "answer":
        return {"cycles_a_read": round(busy / int(kind[2]), 1), "read_us": round(seconds / int(kind[2]) * 1e6, 4)}
    size = 8 * (int(kind[1]) if kind[0] == "bulk" else int(kind[2]) * int(kind[3]) * int(kind[4]))
    return {"bytes": size, "gb_per_s_whole_chip": round(size * slice_ / seconds / 1e9, 1)}


class Sim:
    def __init__(self, folder: Path):
        self.dir = folder
        self.paths = dict(line.split("=", 1) for line in (folder / "paths.sh").read_text().splitlines() if "=" in line)
        self.paths = {k: shlex.split(v)[0] for k, v in self.paths.items()}
        self.programs = folder

    def build(self, out: Path) -> None:
        """Compiles the two programs from this checkout, so that a result is about the kernels of the commit it names."""
        cu = self.paths["CU"]
        for p in ("emulator_check", "ops_check"):
            subprocess.run([cu + "/bin/nvcc", "-std=c++17", "-O3", "-arch=sm_75", "-cudart=shared", f"-I{HERE.parent / 'kernels'}",
                            str(HERE / f"{p}.cu"), "-o", str(out / p), f"-L{cu}/lib"], check=True, env=environment())
        self.programs = out

    def run(self, program: str, args: list, chip: tuple, limit: int, env: dict | None = None) -> dict:
        source = Path(self.paths["G"]) / "configs/tested-cfgs" / chip[0]
        with tempfile.TemporaryDirectory(dir=self.dir) as d:
            options = settings((source / "gpgpusim.config").read_text(), chip[3])
            Path(d, "gpgpusim.config").write_text(options)
            for f in source.glob("*.icnt"):
                Path(d, f.name).write_text(network(f.read_text(), options))
            e = {**environment(), "LD_PRELOAD": str(self.dir / "libcuda13_shim.so"), "LD_LIBRARY_PATH": self.paths["LIB"],
                 "CUDA_INSTALL_PATH": self.paths["CU"], "PTXAS_CUDA_INSTALL_PATH": self.paths["CU"],
                 "CUOBJDUMP_SIM_FILE": "jj", "PATH": self.paths["CU"] + "/bin:" + os.environ["PATH"], **(env or {})}
            t = time.monotonic()
            try:
                p = subprocess.run([str(self.programs / program), *args], cwd=d, env=e, capture_output=True, timeout=limit)
                out, code = p.stdout.decode("utf-8", "replace"), p.returncode
            except subprocess.TimeoutExpired as x:
                out, code = (x.stdout or b"").decode("utf-8", "replace"), "timeout"
        said = [m.strip() for m in re.findall(r"(?m)^CVF (.*)$", out)]
        cycles = [int(c) for c in re.findall(r"gpu_tot_sim_cycle\s*=\s*(\d+)", out)]
        return {"program": program, "args": args, "exit": code, "said": said, "cycles": cycles[-1] if cycles else None,
                "wall_s": round(time.monotonic() - t, 1)}


def as_expected(r: dict, want: str, code: int = 0) -> bool:
    """The program's last line is the one wanted, and it ended with the exit code that goes with it."""
    return bool(r["said"]) and r["said"][-1].endswith(want) and r["exit"] == code


def git(*a) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dir", type=Path, default=ROOT / "data_cache/sim")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--time", action="store_true")
    ap.add_argument("--limit", type=int, default=1800, help="seconds for one run")
    a = ap.parse_args(argv)
    if a.out.exists():
        print(f"REFUSE: {a.out} exists; give a new name")
        return 2
    if not (a.dir / "paths.sh").exists():
        print(f"REFUSE: {a.dir} is not set up; run setup_sim.sh first")
        return 3
    sim = Sim(a.dir.resolve())
    built = tempfile.TemporaryDirectory(dir=sim.dir)      # removed when main returns
    sim.build(Path(built.name))
    res = {"schema": "cvf-arena-sim/1", "tag": "[SIMULATED_ONLY]", "commit": git("rev-parse", "HEAD"),
           "tree": ("no git checkout" if not git("rev-parse", "HEAD") else "clean" if not git("status", "--porcelain", "--untracked-files=no")
                    else "modified"),
           "sources_sha256": sources(), "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "bytes": [], "timed": []}

    def save():
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")

    ok = True
    for program, args, env, want in ([("ops_check", [], None, "0 of 22 kinds wrong")]
                                     + [("emulator_check", x, None, "bytes equal the CPU path") for x in BYTES]
                                     + [("emulator_check", x, {"CVF_FLIP": "1"}, "BYTES DIFFER") for x in CONTROLS]):
        r = sim.run(program, args, FAST, a.limit, env)
        r["as_expected"] = as_expected(r, want, 1 if env else 0)
        if env:
            r["control"] = "one byte of the CPU path's answer is changed: the check has to notice"
        ok &= r["as_expected"]
        res["bytes"].append(r); save()
        print("ok  " if r["as_expected"] else "FAIL", program, *args, "|", r["said"][-1] if r["said"] else f"exit {r['exit']}", flush=True)
    if a.time:
        for name, chip in CHIPS.items():
            for args in TIMED[name]:
                r = {"chip": name, "slice": f"1/{chip[1]}", "core_mhz": chip[2], **sim.run("emulator_check", args, chip, a.limit)}
                r["as_expected"] = as_expected(r, "bytes equal the CPU path") and bool(r["cycles"])
                if r["as_expected"]:
                    r.update(rate(args, r["cycles"], chip[2], chip[1]))
                ok &= r["as_expected"]
                res["timed"].append(r); save()
                print("ok  " if r["as_expected"] else "FAIL", name, *args, "|", r.get("read_us") or r.get("gb_per_s_whole_chip"),
                      f"| {r['wall_s']} s", flush=True)
    res["all_as_expected"] = ok; save()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
