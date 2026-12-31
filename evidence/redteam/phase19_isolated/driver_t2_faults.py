#!/usr/bin/env python3
"""Fault-injection driver for target 2 (run inside WSL, one mutation at a time, sequentially).

For each mutation: fresh copy of benchmarks/verification_arena, exactly one textual change in a CUDA-only branch, rebuild
emulator_check and ops_check with the recipe of setup_sim.sh line 39 into a private --dir (shared parts symlinked), then run the
copy's run_sim.py unchanged and record what it says.
"""
import json, os, shutil, subprocess, sys, time

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "benchmarks", "verification_arena")
SIM = os.path.expanduser("~/cvf-phase19/data_cache/sim")
RT = os.path.expanduser("~/rt19")
CUDA = "kernels/cvf_arena_cuda.cu"
CORE = "kernels/cvf_arena_core.h"

MUTATIONS = {
    "M0_none": [],
    "M1_shuffle_distance": [(CUDA, "for (int o = 16; o > 0; o >>= 1) {", "for (int o = 8; o > 0; o >>= 1) {")],
    "M2_lane_left_out": [(CUDA, "uint64_t x = cvf::lane_fold(s, p, words, lane), a = x;",
                          "uint64_t x = lane == 31 ? 0 : cvf::lane_fold(s, p, words, lane), a = x;")],
    "M3_word_read_twice": [(CORE, "for (uint32_t j = 0; j < 8; ++j) w[j] = p[r + j * kWalkLanes];",
                            "for (uint32_t j = 0; j < 8; ++j) w[j] = p[r + (j == 7 ? 6 : j) * kWalkLanes];")],
    "M4_unrolled_bound_off_by_one": [(CORE, "for (; r + 7 * kWalkLanes < words; r += 8 * kWalkLanes) {",
                                      "for (; r + 6 * kWalkLanes < words; r += 8 * kWalkLanes) {")],
    "M5_mulhi_32bit_approx": [(CORE, "return __umul64hi(a, b);", "return (a >> 32) * (b & 0xffffffffull) >> 32;")],
    "M5b_mulhi_wrong_constant": [(CORE, "return __umul64hi(a, b);", "return a >> 58;")],
    "M6_read_label_byte": [(CORE, "out[i] = x << 24 | (x & 0xff00u) << 8 | (x >> 8 & 0xff00u) | x >> 24;",
                            "out[i] = x << 24 | (x & 0xff0000u) >> 8 | (x >> 8 & 0xff00u) | x >> 24;")],
    "M7a_walk_forgets_block": [(CUDA, "const uint64_t w = ((uint64_t)blockIdx.x * blockDim.x + threadIdx.x) / cvf::kWalkLanes;",
                                "const uint64_t w = (uint64_t)threadIdx.x / cvf::kWalkLanes;")],
    "M7b_label_forgets_block": [(CUDA, "uint64_t t = (uint64_t)blockIdx.x * blockDim.x + threadIdx.x;\n    if (t >= m) return;",
                                 "uint64_t t = (uint64_t)threadIdx.x;\n    if (t >= m) return;")],
}


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)


def prepare(mid):
    root = os.path.join(RT, "m", mid)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(os.path.join(root, "benchmarks"))
    shutil.copytree(SRC, os.path.join(root, "benchmarks", "verification_arena"))
    arena = os.path.join(root, "benchmarks", "verification_arena")
    for rel, old, new in MUTATIONS[mid]:
        path = os.path.join(arena, rel)
        text = open(path).read()
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"{mid}: pattern found {n} times in {rel}")
        open(path, "w").write(text.replace(old, new))
    simx = os.path.join(RT, "sim", mid)
    shutil.rmtree(simx, ignore_errors=True)
    os.makedirs(simx)
    for name in os.listdir(SIM):
        if name not in ("emulator_check", "ops_check"):
            os.symlink(os.path.join(SIM, name), os.path.join(simx, name))
    cu = [l.split("=", 1)[1].strip() for l in open(os.path.join(SIM, "paths.sh")) if l.startswith("CU=")][0]
    k = os.path.join(arena, "kernels")
    here = os.path.join(arena, "sim")
    for p in ("emulator_check", "ops_check"):
        r = sh(f'"{cu}/bin/nvcc" -std=c++17 -O3 -arch=sm_75 -cudart=shared -I"{k}" "{here}/{p}.cu" -o "{simx}/{p}" -L"{cu}/lib"')
        if r.returncode != 0:
            raise SystemExit(f"{mid}: nvcc failed for {p}:\n{r.stderr[-2000:]}")
    return root, arena, simx


def run(mid):
    t0 = time.time()
    root, arena, simx = prepare(mid)
    tb = time.time() - t0
    out = os.path.join(RT, "m", mid + ".json")
    r = sh(f'cd "{root}" && timeout 1200 python3 benchmarks/verification_arena/sim/run_sim.py --dir "{simx}" --out "{out}"')
    d = json.load(open(out)) if os.path.exists(out) else {}
    said = [f"{' '.join(b.get('args', []))}: {'; '.join(b.get('said', [])[-1:])} (as_expected={b.get('as_expected')})"
            for b in d.get("bytes", [])]
    rec = {"mutation": mid, "change": [(rel, old, new) for rel, old, new in MUTATIONS[mid]], "build_s": round(tb, 1),
           "run_s": round(time.time() - t0 - tb, 1), "run_sim_exit": r.returncode, "all_as_expected": d.get("all_as_expected"),
           "said": said, "stdout_tail": r.stdout[-1500:], "stderr_tail": r.stderr[-800:]}
    with open(os.path.join(RT, "m", "results.jsonl"), "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"== {mid}: build {rec['build_s']}s run {rec['run_s']}s run_sim exit={r.returncode} all_as_expected={rec['all_as_expected']}",
          flush=True)
    for s in said:
        print("   ", s, flush=True)


if __name__ == "__main__":
    os.makedirs(os.path.join(RT, "m"), exist_ok=True)
    for mid in sys.argv[1:]:
        run(mid)
    print("DONE", flush=True)
