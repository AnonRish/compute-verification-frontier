#!/usr/bin/env python3
"""Measure the bulk check on a CUDA device, and the bound it gives there (cvf_arena_blue/bulk.py, BULK.md).

    python benchmarks/verification_arena/redteam/bulk_measure.py --ext-dir <built kernels dir> --out bulk.json \
        --device-json device.json --host-json host.json

  fill     the arena, as much device memory as is free less a reserve: seconds, so labels per second (how fast this
           device can rebuild what it dropped)
  honest   the answer with the whole arena on the device: seconds for --reps fresh nonces
  link     the same walks with every granule in pinned host memory, over the link: what that link carries
  cheaters a smaller arena with 2% and 10% of it in host memory: their answer times beside the honest one
  bound    missing_at_most for the full arena, from the slowest honest answer, the measured rates and the
           processors' caches (lscpu)

The link's rate is the largest of this measurement, the copy rate in --device-json (measure_device.py) and the PCIe
link's own rate; host processors' rates come from --host-json (host_answer.cpp). Each rate that is only measured is
multiplied by a margin (--host-margin, --regen-margin), since a better program could beat it. Every result of the
device is checked against the CPU path of the same extension first: a mismatch stops the run (exit 5). The result is
saved after every stage; a failed stage is recorded under "errors" (exit 6). Refuses without CUDA (exit 3) or without
a CUDA build of the extension (exit 4). --cpu runs the same stages on the CPU path, small: a test of this script.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from cvf_arena_blue import bulk as B  # noqa: E402

GIB = 1 << 30
PCIE_LANE_BPS = {1: 0.25e9, 2: 0.5e9, 3: 0.985e9, 4: 1.969e9, 5: 3.938e9, 6: 7.563e9}


def query(fields: str) -> list:
    try:
        r = subprocess.run(["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits", "--id=0"],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return []
    return [x.strip() for x in r.stdout.split(",")] if r.returncode == 0 else []


def cache_bytes() -> int | None:
    """Every data cache of this machine's processors (lscpu's ALL-SIZE), or None when lscpu cannot say."""
    try:
        r = subprocess.run(["lscpu", "--caches=NAME,ALL-SIZE", "--bytes"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    sizes = [int(f[1]) for f in (line.split() for line in r.stdout.splitlines())
             if len(f) == 2 and f[1].isdigit() and f[0] != "L1i"]
    return sum(sizes) if r.returncode == 0 and sizes else None


def nvlink_active() -> bool | None:
    try:
        r = subprocess.run(["nvidia-smi", "nvlink", "--status", "-i", "0"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return None if r.returncode != 0 else ("GB/s" in r.stdout and "inactive" not in r.stdout.lower())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ext-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--device-json", help="measure_device.py's output, for the link's copy rate")
    ap.add_argument("--host-json", help="host_answer's output, for the host processors' rates")
    ap.add_argument("--arena-gib", type=float, help="arena size; default: free memory less --reserve-gib")
    ap.add_argument("--reserve-gib", type=float, default=1.0)
    ap.add_argument("--read-share", type=float, default=0.25, help="share of the arena one answer reads")
    ap.add_argument("--granule", type=int, default=4096)
    ap.add_argument("--cost", type=int, default=64)
    ap.add_argument("--reps", type=int, default=11)
    ap.add_argument("--check-walks", type=int, default=8, help="walks of the first answer repeated on the CPU")
    ap.add_argument("--host-margin", type=float, default=1.25)
    ap.add_argument("--regen-margin", type=float, default=2.0)
    ap.add_argument("--cpu", action="store_true", help="test this script on the CPU path")
    a = ap.parse_args(argv)
    import torch
    if not a.cpu and not torch.cuda.is_available():
        print("REFUSE: no CUDA device"); return 3
    sys.path.insert(0, str(Path(a.ext_dir).resolve()))
    import cvf_arena_ext as X
    if not a.cpu and not X.with_cuda():
        print("REFUSE: cvf_arena_ext was built without CUDA (set CVF_WITH_CUDA=1 and rebuild)"); return 4
    dev = torch.device("cpu" if a.cpu else "cuda")
    name = "CPU path, not a device" if a.cpu else torch.cuda.get_device_name(0)
    res = {"schema": "cvf-bulk-measure/1", "gpu": name, "torch": torch.__version__, "cuda": torch.version.cuda,
           "tag": f"[MEASURED_HW:{name}:<commit>] once the run's logs are committed; the bound also rests on BULK.md's "
                  "assumptions", "granule_bytes": a.granule, "cost": a.cost, "read_share": a.read_share}
    rng = random.SystemRandom()
    seed = os.urandom(32)
    words = a.granule // 8
    key = lambda b: torch.tensor(list(b), dtype=torch.uint8)  # noqa: E731

    def save() -> None:
        Path(a.out).write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8", newline="\n")

    def stage(label: str, fn) -> bool:
        try:
            res[label] = fn()
            return True
        except Exception as e:  # noqa: BLE001 - a failed stage is recorded, and the next one still runs
            res.setdefault("errors", {})[label] = f"{type(e).__name__}: {e}"[:400]
            return False
        finally:
            save()

    def cpu_walk(nonce: bytes, spec: B.Spec, j: int) -> int:
        empty = torch.empty(0, dtype=torch.int64)
        r = X.bulk_walk(empty, spec.granules, words, key(nonce), 1, spec.steps, seed=key(seed), cost=a.cost, first=j)
        return int(r["states"][0]) & B.MASK

    def walk(buf, spec: B.Spec, nonce: bytes, rest=None) -> tuple:
        r = X.bulk_walk(buf, spec.granules, words, key(nonce), spec.walks, spec.steps, rest=rest)
        return r["seconds"], r["states"]

    def pinned_copy(t):
        out = torch.empty(t.numel(), dtype=torch.int64, pin_memory=not a.cpu)
        out.copy_(t)
        return out

    # ---- the device
    if a.cpu:
        warps, total, free = 64, 64 << 20, 64 << 20
    else:
        p = torch.cuda.get_device_properties(0)
        warps = p.multi_processor_count * (p.max_threads_per_multi_processor // 32)
        free, total = torch.cuda.mem_get_info()
    gen_width = query("pcie.link.gen.max,pcie.link.width.max")
    res["device"] = {"total_bytes": total, "free_bytes": free, "resident_warps": warps, "nvlink_active": nvlink_active(),
                     "pcie_gen_width_max": gen_width, "driver": (query("driver_version") or [None])[0]}
    walks = 64 if a.cpu else 2 * warps
    arena_bytes = int(((a.arena_gib or 0) * GIB) or (4 << 20 if a.cpu else free - a.reserve_gib * GIB)) // a.granule * a.granule
    spec = B.spec_for(arena_bytes, a.read_share, walks=walks, granule_bytes=a.granule, cost=4 if a.cpu else a.cost)
    if a.cpu:
        a.cost = res["cost"] = spec.cost
    res["spec"] = {"arena_bytes": spec.arena_bytes, "granules": spec.granules, "walks": spec.walks, "steps": spec.steps,
                   "read_bytes": spec.reads * spec.granule_bytes}
    save()
    arena = torch.empty(spec.granules * words, dtype=torch.int64, device=dev)

    # ---- fill, and the labels checked on the CPU
    def fill() -> dict:
        s = X.slow_fill(arena, key(seed), a.cost, 0)
        idx = sorted(rng.randrange(spec.granules * words // 4) for _ in range(32))
        got = [arena[4 * i: 4 * i + 4].cpu() for i in idx]
        for i, g in zip(idx, got):
            want = torch.empty(4, dtype=torch.int64)
            X.slow_fill(want, key(seed), a.cost, i)
            if not torch.equal(g, want):
                raise AssertionError(f"MISMATCH: label {i} differs from the CPU path")
        return {"seconds": s, "labels_per_s": spec.arena_bytes / 32 / s, "bytes_per_s": spec.arena_bytes / s,
                "labels_checked": len(idx)}
    if not stage("fill", fill):
        print("fill failed: " + res["errors"]["fill"]); return 5 if "MISMATCH" in res["errors"]["fill"] else 6

    # ---- the honest answer
    def honest() -> dict:
        for _ in range(2):
            walk(arena, spec, os.urandom(32))
        times, first = [], None
        for r in range(a.reps):
            nonce = os.urandom(32)
            t, states = walk(arena, spec, nonce)
            times.append(t)
            if r == 0:
                first = (nonce, states)
        nonce, states = first
        picks = rng.sample(range(spec.walks), min(a.check_walks, spec.walks))
        bad = [j for j in picks if cpu_walk(nonce, spec, j) != int(states[j]) & B.MASK]
        if bad:
            raise AssertionError(f"MISMATCH: walks {bad} differ from the CPU path")
        return {"seconds": times, "seconds_max": max(times), "seconds_median": sorted(times)[len(times) // 2],
                "bytes_per_s_median": spec.reads * spec.granule_bytes / sorted(times)[len(times) // 2],
                "walks_checked_on_cpu": picks}
    if not stage("honest", honest):
        print("honest failed: " + res["errors"]["honest"]); return 5 if "MISMATCH" in res["errors"]["honest"] else 6

    def sub_arena(nbytes: int) -> tuple:
        sp = B.spec_for(nbytes // a.granule * a.granule, a.read_share, walks=walks, granule_bytes=a.granule, cost=a.cost)
        return sp, arena[: sp.granules * words]

    # ---- every granule over the link
    def link() -> dict:
        sp, part = sub_arena(min(GIB, spec.arena_bytes // 8))
        host = pinned_copy(part)
        none = torch.empty(0, dtype=torch.int64, device=dev)
        nonce = os.urandom(32)
        _, want = walk(part, sp, nonce)
        times = []
        for _ in range(3):
            t, got = walk(none, sp, nonce, rest=host)
            if not torch.equal(got, want):
                raise AssertionError("MISMATCH: walks over the link differ from walks over device memory")
            times.append(t)
        return {"arena_bytes": sp.arena_bytes, "seconds": times,
                "bytes_per_s": sp.reads * sp.granule_bytes / min(times)}
    stage("link", link)

    # ---- cheaters that keep part of a smaller arena in host memory
    def cheaters() -> dict:
        sp, part = sub_arena(min(4 * GIB, spec.arena_bytes // 2))
        out = {"arena_bytes": sp.arena_bytes}
        hon = [walk(part, sp, os.urandom(32))[0] for _ in range(5)]
        out["honest_seconds"] = hon
        limit = B.deadline(hon)
        for f in (0.02, 0.10):
            split = sp.granules - max(1, round(f * sp.granules))
            rest = pinned_copy(part[split * words:])
            nonce = os.urandom(32)
            _, want = walk(part, sp, nonce)
            t, got = walk(part[: split * words], sp, nonce, rest=rest)
            if not torch.equal(got, want):
                raise AssertionError(f"MISMATCH: the {f:.0%} cheater's walks differ from the honest walks")
            out[f"in_host_{f:.2f}"] = {"seconds": t, "slowdown": t / min(hon), "within_deadline": t <= limit}
            del rest
        out["deadline_s"] = limit
        return out
    stage("cheaters", cheaters)

    # ---- the bound
    def bound() -> dict:
        rates, notes = {}, []
        dj = json.loads(Path(a.device_json).read_text()) if a.device_json and Path(a.device_json).is_file() else {}
        hj = json.loads(Path(a.host_json).read_text()) if a.host_json and Path(a.host_json).is_file() else {}
        copy = (dj.get("link") or {}).get("gbps")
        raw = None
        if len(gen_width) == 2 and gen_width[0].isdigit() and gen_width[1].isdigit():
            raw = PCIE_LANE_BPS.get(int(gen_width[0]), 0) * int(gen_width[1]) or None
        seen = [x for x in ((res.get("link") or {}).get("bytes_per_s"), copy * 1e9 if copy else None) if x]
        if not seen and not raw:
            raise ValueError("no link rate: run measure_device.py first, or keep the link stage")
        rates["link_bps"] = max([raw or 0.0] + [s * a.host_margin for s in seen])
        notes.append("link: the largest of the PCIe rate, the walks over the link and the copy rate, the measured ones "
                     f"times {a.host_margin}")
        if not hj:
            raise ValueError("no host rates: give --host-json (host_answer's output)")
        rates["host_bps"] = hj["bulk_bytes_per_s"] * a.host_margin
        host_hash = hj.get("bulk_cores", 1) * 2 / hj["hash_s"]            # compressions per second, every core
        rates["regen_bps"] = (res["fill"]["labels_per_s"] * a.cost + host_hash) * 32 / a.cost * a.regen_margin
        notes.append(f"regen: the device's fill rate and every host core's hash rate, times {a.regen_margin}")
        cache = cache_bytes()
        rates["cache_bytes"] = float(cache if cache is not None else 4 * GIB)
        notes.append("cache: every data cache lscpu reports" if cache is not None else "cache: lscpu said nothing; 4 GiB assumed")
        out = {"rates": rates, "notes": notes, "nvlink_active": res["device"]["nvlink_active"]}
        if res["device"]["nvlink_active"]:
            out["warning"] = "NVLink is active: the bound holds only if every peer is challenged at the same moment"
        for allow in (0.0, 1e-3):
            d = B.deadline(res["honest"]["seconds"], allowance_s=allow)
            b = B.missing_at_most(spec, d, **rates)
            b.pop("needed")
            out[f"allowance_{allow * 1e3:g}_ms"] = b
        return out
    stage("bound", bound)
    if "bound" in res:
        b = res["bound"]["allowance_0_ms"]
        print(f"{name}: arena {spec.arena_bytes / 1e9:.2f} GB, honest answer {1e3 * res['honest']['seconds_max']:.2f} ms "
              f"at most; missing at most {b['missing_at_most']:.1%}, so at least "
              f"{b['resident_bytes_at_least'] / 1e9:.2f} GB on the device")
    return 6 if "errors" in res else 0


if __name__ == "__main__":
    sys.exit(main())
