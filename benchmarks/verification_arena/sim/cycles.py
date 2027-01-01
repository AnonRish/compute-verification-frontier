"""How long the arena's hash takes on a GPU, read off the machine code without running it.

NVIDIA's compiler schedules the instructions of fixed latency itself: every 128-bit instruction carries the number of cycles
to wait before the next one is issued. One thread that hashes runs almost nothing else, so adding those numbers along the
path of one round of `answer_kernel` gives the round's time in cycles, without its memory read.

NVIDIA doesn't document that field (bits 105 to 108; found by others, see Jia et al., arXiv 1804.06826). The check on it is a
measurement: for the Tesla T4 the sum has to agree with what the T4 needed (`--device`).

It also counts the instructions of one step of the bulk check's walk, which waits for memory, so that count is no time: `estimate.py` turns it into a ceiling.

    python benchmarks/verification_arena/sim/cycles.py --cuda <folder with bin/nvcc and bin/cuobjdump> --device <device.json> --out cycles.json
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
KERNELS = HERE.parent / "kernels"
ARCHES = {"sm_75": "T4", "sm_90": "H100, H200", "sm_100": "B200", "sm_103": "B300", "sm_107": "Rubin"}
FIRST = re.compile(r"\s*/\*([0-9a-f]{4,})\*/\s+(.*?)\s*;?\s*/\* 0x([0-9a-f]{16}) \*/")
SECOND = re.compile(r"\s*/\* 0x([0-9a-f]{16}) \*/")
BRANCH = re.compile(r"\bBRA(?:\.\w+)*\s.*?(0x[0-9a-f]+)\s*$")


def functions(sass: str) -> dict:
    """{name: [(address, text, stall cycles), ...]} from `cuobjdump -sass`."""
    out = {}
    for part in re.split(r"\n\s*Function : ", "\n" + sass)[1:]:
        name, _, body = part.partition("\n")
        code, pending = [], None
        for line in body.split("\n"):
            m = FIRST.match(line)
            if m:
                pending = (int(m[1], 16), m[2])
                continue
            m = SECOND.match(line)
            if m and pending:
                code.append((*pending, int(m[1], 16) >> 41 & 15))
                pending = None
        out[name.strip()] = code
    return out


def branch(text: str):
    """(target, conditional) of a branch, or None."""
    m = BRANCH.search(text)
    return (int(m[1], 16), text.startswith("@")) if m else None


def round_path(code: list) -> list:
    """The instructions of one hashed round: the longest loop, entered at its head, with forward conditional branches not
    taken (they leave the loop or skip the hash) and unconditional ones followed, up to the branch back to its head."""
    at = {a: i for i, (a, _, _) in enumerate(code)}
    loops = [(a - t[0], t[0], a) for a, text, _ in code if (t := branch(text)) and t[0] < a]
    if not loops:
        raise ValueError("no loop in this function")
    _, head, end = max(loops)
    path, i = [], at[head]
    while True:
        a, text, stall = code[i]
        path.append(code[i])
        if a == end:
            return path
        t = branch(text)
        if t and not t[1]:
            i = at[t[0]]
        else:
            i += 1
        if len(path) > len(code):
            raise ValueError("the path does not come back to the loop's end")


def walk_step(code: list) -> list:
    """The instructions of one step of `walk_kernel` over a granule of 512 words: its main loop (eight reads a lane) runs twice, and what is there for a
    remainder is skipped."""
    at = {a: i for i, (a, _, _) in enumerate(code)}
    loops = sorted((a - t[0], at[t[0]], i) for i, (a, text, _) in enumerate(code) if (t := branch(text)) and t[0] < a)
    reads = lambda i, j: sum(" LDG" in " " + code[k][1] for k in range(i, j))  # noqa: E731
    _, head, end = loops[-1]
    top, tail = min((h, e) for _, h, e in loops if head <= h and e < end and reads(h, e) == 8)
    path, i, turns = [], head, 0
    while i != end and len(path) < 2 * len(code):
        path.append(code[i])
        t = branch(code[i][1])
        if i == tail:
            turns += 1
            i = top if turns < 2 else i + 1
        elif t and (not t[1] or turns == 2 and reads(i, at[t[0]])):
            i = at[t[0]]
        else:
            i += 1
    path.append(code[end])
    if sum("LDG" in text for _, text, _ in path) != 16:
        raise ValueError("this path does not read a granule of 512 words with 32 lanes")
    return path


def count(path: list) -> dict:
    kinds = collections.Counter(t.split()[1 if t.startswith("@") else 0].split(".")[0] for _, t, _ in path)
    return {"instructions": len(path), "cycles": sum(max(1, s) for _, _, s in path), "kinds": dict(kinds.most_common(12))}


def compile_sass(cuda: Path, arch: str) -> str:
    with tempfile.TemporaryDirectory() as d:
        obj = Path(d) / "k.o"
        subprocess.run([cuda / "bin/nvcc", "-std=c++17", "-O3", f"-arch={arch}", f"-I{KERNELS}", "-c",
                        KERNELS / "cvf_arena_cuda.cu", "-o", obj], check=True, capture_output=True, text=True)
        return subprocess.run([cuda / "bin/cuobjdump", "-sass", obj], check=True, capture_output=True, text=True).stdout


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cuda", type=Path, required=True)
    ap.add_argument("--device", type=Path, action="append", default=[], help="a T4's device.json, to check the method")
    ap.add_argument("--arch", nargs="+", default=[a for a in ARCHES if a != "sm_107"], help="sm_107 needs a newer nvcc than setup_sim.sh installs; 13.5 has it")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    nvcc = subprocess.run([a.cuda / "bin/nvcc", "--version"], check=True, capture_output=True, text=True).stdout
    res = {"schema": "cvf-cycles/1", "tag": "[SIMULATED_ONLY]", "nvcc": re.search(r"V[\d.]+", nvcc)[0], "round": {}, "walk_step": {}}
    for arch in a.arch:
        code = functions(compile_sass(a.cuda, arch))
        kernel = lambda name: next(c for n, c in code.items() if name in n)  # noqa: E731
        res["round"][arch] = {"chips": ARCHES.get(arch, ""), **count(round_path(kernel("answer_kernel")))}
        res["walk_step"][arch] = {"words": 512, "instructions": len(walk_step(kernel("walk_kernel")))}
        print(arch, res["round"][arch]["cycles"], "cycles in", res["round"][arch]["instructions"], "instructions;",
              res["walk_step"][arch]["instructions"], "instructions in a step of the walk")
    checks = []
    for p in a.device:
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("gpu") != "Tesla T4" or "sm_75" not in res["round"]:
            continue
        mhz = float(d["nvidia_smi_after_tau"]["clocks.sm"].split()[0])
        measured = d["step_s"] * mhz * 1e6
        checks.append({"device_json": p.as_posix(), "measured_cycles": round(measured, 1),
                       "error": round(res["round"]["sm_75"]["cycles"] / measured - 1, 4)})
        print(f"T4: {measured:.0f} cycles measured, the count is off by {checks[-1]['error']:+.2%}")
    res["t4_checks"] = checks
    a.out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
