#!/usr/bin/env python3
"""TPoW-v1 and the bulk memory check on ONE GPU at the same time: what each costs the other.

    python benchmarks/lucid_studio/joint_measure.py --solver <tpow solver binary> --ext-dir <built arena kernels> \\
        --bulk-json bulk.json --out joint.json

INTEGRATION.md section 10 leaves memory open: a TPoW solver needs about 100 MiB, so model weights can stay parked in the
rest. BULK.md bounds what is missing from an arena that fills that rest. Neither says whether one GPU can do both. Lucid's
solver runs here untouched, as a process of its own, through the protocol of its worker/main.cpp:

  alone        the solver runs by itself, --seconds long
  resident     the same, beside an arena that fills the free memory; nobody asks for it
  challenged   the same, while the arena answers a fresh nonce every --period seconds
  alone_again  by itself once more: a hot GPU is slower than a cool one, so the shares are of the mean of the two

and the arena's answer is timed without the solver and beside it. Units are drawn at random from every phase and
recomputed with tpow_v1.py, and walks of the arena with its CPU path: a wrong one stops the run (exit 5). With --bulk-json
(redteam/bulk_measure.py's output, for the machine's rates) it also gives the bound for the slowest answer of each kind.

This is a measurement of contention, not the joint profile: no beacon, no commitment, no attestation, and two processes
that share the GPU as its driver sees fit. A fused program could do better. Refuses without CUDA (exit 3) or without a
CUDA build of the kernels (exit 4). --cpu runs it on the CPU path, small: a test of this script.
Never run on a GPU [GPU_REQUIRED_UNRUN].
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verification_arena")]
import tpow_v1 as T  # noqa: E402
from cvf_arena_blue import bulk as B  # noqa: E402

GIB = 1 << 30


class Mismatch(Exception):
    """A result differs from its CPU reference."""


class Solver:
    """One solver process: PARAMS in, READY out, then RUN lines in and 16 bytes a unit out."""

    def __init__(self, cmd: list, params: T.Params):
        self.p = params
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            fcntl.fcntl(self.proc.stdout, fcntl.F_SETPIPE_SZ, 1 << 20)          # so that it never waits for the reader
        except OSError:
            pass
        self._say(f"PARAMS d={params.d} L={params.L} e={params.e} h={params.h} m={params.m}\n")
        ready = self.proc.stdout.readline()
        if ready != b"READY tpow-v1\n":
            raise RuntimeError(f"the solver did not get ready: {ready[:80]!r}")

    def _say(self, line: str) -> None:
        self.proc.stdin.write(line.encode())
        self.proc.stdin.flush()

    def run(self, seed: bytes, first: int, n: int) -> bytes:
        self._say(f"RUN {seed.hex()} {first} {n}\n")
        out = self.proc.stdout.read(16 * n)
        if len(out) != 16 * n:
            raise RuntimeError(f"the solver stopped after {len(out) // 16} of {n} units")
        return out

    def close(self) -> None:
        self.proc.stdin.close()
        try:
            self.proc.wait(30)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--solver", required=True, nargs="+", help="the solver binary (or a command that speaks its protocol)")
    ap.add_argument("--ext-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bulk-json", help="bulk_measure.py's output, for the machine's rates")
    ap.add_argument("--seconds", type=float, default=60.0, help="length of each phase")
    ap.add_argument("--period", type=float, default=1.0, help="seconds from one challenge to the next")
    ap.add_argument("--reserve-gib", type=float, default=1.0)
    ap.add_argument("--audit", type=int, default=16, help="units recomputed on the CPU after each phase")
    ap.add_argument("--check-walks", type=int, default=2, help="walks recomputed on the CPU after each kind of answer")
    ap.add_argument("--cpu", action="store_true", help="test this script on the CPU path, with the tiny TPoW parameters")
    a = ap.parse_args(argv)
    import torch
    if not a.cpu and not torch.cuda.is_available():
        print("REFUSE: no CUDA device"); return 3
    sys.path.insert(0, str(Path(a.ext_dir).resolve()))
    import cvf_arena_ext as X
    if not a.cpu and not X.with_cuda():
        print("REFUSE: cvf_arena_ext was built without CUDA (set CVF_WITH_CUDA=1 and rebuild)"); return 4
    params = T.TPOW_TINY if a.cpu else T.TPOW_V1
    name = "CPU path, not a device" if a.cpu else torch.cuda.get_device_name(0)
    rng, key = random.SystemRandom(), lambda b: torch.tensor(list(b), dtype=torch.uint8)
    res = {"schema": "cvf-joint-measure/1", "gpu": name, "function": params.name, "seconds": a.seconds, "period_s": a.period,
           "tag": f"[MEASURED_HW:{name}:<commit>] once the run's logs are committed"}

    def save() -> None:
        Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")

    def tpow_phase(solver: Solver, n: int, stop, audit: int = a.audit) -> dict:
        """RUNs of n units, one after another, until stop() after a RUN; then some of the units on the CPU."""
        seed, first, outs = os.urandom(32), rng.randrange(1 << 40), []
        t0 = time.perf_counter()
        while not outs or not stop():
            outs.append(solver.run(seed, first + n * len(outs), n))
        dt, units = time.perf_counter() - t0, n * len(outs)
        picks = sorted(rng.sample(range(units), min(audit, units)))
        want = T.Model(params, seed).digests([first + i for i in picks]) if picks else {}
        bad = [first + i for i in picks if outs[i // n][16 * (i % n):16 * (i % n) + 16] != want[first + i]]
        if bad:
            raise Mismatch(f"TPoW units {bad} differ from tpow_v1.py")
        return {"units": units, "seconds": dt, "tops": units * params.ops_unit / dt / 1e12, "audited": len(picks)}

    def last_for(seconds: float):
        end = time.perf_counter() + seconds
        return lambda: time.perf_counter() >= end

    solver = Solver(a.solver, params)
    try:
        # ---- the solver by itself; a first RUN finds how many units take about two seconds
        n = 64
        while (r := tpow_phase(solver, n, lambda: True, 0))["seconds"] < (0.02 if a.cpu else 0.5) and n < 1 << 21:
            n *= 4
        n = max(1, min(1 << 21, int(n * (0.05 if a.cpu else 2.0) / r["seconds"])))
        res["units_per_run"] = n
        res["tpow"] = {"alone": tpow_phase(solver, n, last_for(a.seconds))}
        save()

        # ---- the arena, in what the solver leaves free
        dev = torch.device("cpu" if a.cpu else "cuda")
        warps = 32
        free = 4 << 20
        if not a.cpu:
            g = torch.cuda.get_device_properties(0)
            warps, free = g.multi_processor_count * (g.max_threads_per_multi_processor // 32), torch.cuda.mem_get_info()[0]
            free -= int(a.reserve_gib * GIB)
        spec = B.spec_for(free // 4096 * 4096, 0.25, walks=2 * warps, cost=4 if a.cpu else 64)
        arena_seed = os.urandom(32)
        arena = torch.empty(spec.granules * spec.words, dtype=torch.int64, device=dev)
        fill_s = X.slow_fill(arena, key(arena_seed), spec.cost, 0)
        res["arena"] = {"bytes": spec.arena_bytes, "walks": spec.walks, "steps": spec.steps, "fill_s": fill_s}
        save()

        def answer() -> tuple:
            nonce = os.urandom(32)
            t0 = time.perf_counter()
            r = X.bulk_walk(arena, spec.granules, spec.words, key(nonce), spec.walks, spec.steps)
            return time.perf_counter() - t0, r["seconds"], nonce, r["states"]

        def answers(stop) -> dict:
            wall, device, last = [], [], None
            due = time.perf_counter()
            while not wall or not stop():
                time.sleep(max(0.0, due - time.perf_counter()))
                due = max(due + a.period, time.perf_counter())
                w, d, *last = answer()
                wall.append(w)
                device.append(d)
            nonce, states = last
            picks = rng.sample(range(spec.walks), min(a.check_walks, spec.walks))
            empty = torch.empty(0, dtype=torch.int64)
            for j in picks:
                r = X.bulk_walk(empty, spec.granules, spec.words, key(nonce), 1, spec.steps, seed=key(arena_seed),
                                cost=spec.cost, first=j)
                if int(r["states"][0]) != int(states[j]):
                    raise Mismatch(f"walk {j} of the arena differs from the CPU path")
            return {"answers": len(wall), "wall_s_median": sorted(wall)[len(wall) // 2], "wall_s_max": max(wall),
                    "device_s_median": sorted(device)[len(device) // 2], "device_s_max": max(device), "wall_s": wall,
                    "device_s": device, "walks_checked": len(picks)}

        for _ in range(2):
            answer()                                                            # load the kernel, bring the clocks up
        res["answer"] = {"without_solver": answers(last_for(a.seconds))}
        save()
        res["tpow"]["resident"] = tpow_phase(solver, n, last_for(a.seconds))
        save()

        # ---- both at once: the solver never pauses, and a challenge comes every period
        over, got = threading.Event(), {}

        def beside() -> None:
            try:
                got["tpow"] = tpow_phase(solver, n, over.is_set)
            except BaseException as e:  # noqa: BLE001 - raised again below, in the main thread
                got["error"] = e
        t = threading.Thread(target=beside)
        t.start()
        time.sleep(0.1 if a.cpu else 2.0)                                       # the solver is in its stride
        try:
            res["answer"]["beside_solver"] = answers(last_for(a.seconds))
        finally:
            over.set()
            t.join()
        if "error" in got:
            raise got["error"]
        res["tpow"]["challenged"] = got["tpow"]
        del arena
        if not a.cpu:
            torch.cuda.empty_cache()
        res["tpow"]["alone_again"] = tpow_phase(solver, n, last_for(a.seconds))
        alone = (res["tpow"]["alone"]["tops"] + res["tpow"]["alone_again"]["tops"]) / 2
        res["tpow_share_kept"] = {k: res["tpow"][k]["tops"] / alone for k in ("resident", "challenged")}
        res["answer_slowdown"] = (res["answer"]["beside_solver"]["wall_s_median"]
                                  / res["answer"]["without_solver"]["wall_s_median"])
        save()
    except Mismatch as e:
        res["error"] = f"MISMATCH: {e}"
        save()
        print(res["error"]); return 5
    finally:
        solver.close()

    # ---- what the slowest answer of each kind still bounds, by the verifier's clock (wall time)
    rates = {}
    if a.bulk_json and Path(a.bulk_json).is_file():
        rates = (json.loads(Path(a.bulk_json).read_text()).get("bound") or {}).get("rates") or {}
    if rates:
        res["rates"], res["missing_at_most"] = rates, {}
        for kind, x in res["answer"].items():
            res["missing_at_most"][kind] = B.missing_at_most(spec, B.deadline(x["wall_s"]), **rates)["missing_at_most"]
    save()
    kept = res["tpow_share_kept"]
    print(f"{name}: TPoW {alone:.4g} TOPS alone; {kept['resident']:.1%} of that beside a full "
          f"arena, {kept['challenged']:.1%} while it is challenged every {a.period:g} s. Answers take "
          f"{1e3 * res['answer']['without_solver']['wall_s_median']:.2f} ms without the solver, "
          f"{1e3 * res['answer']['beside_solver']['wall_s_median']:.2f} ms beside it"
          + "".join(f"; {k}: missing at most {v:.1%}" for k, v in res.get("missing_at_most", {}).items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
