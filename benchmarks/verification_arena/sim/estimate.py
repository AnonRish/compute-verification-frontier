"""What the memory check should measure on GPUs that this project has not run on: H100, H200, B200, B300 and Rubin.

    python benchmarks/verification_arena/sim/estimate.py --cycles <newest>.json [<older>.json ...] --sim <run_sim.py --time>.json --t4 <the T4's device.json> --out <page>.md
    python benchmarks/verification_arena/sim/estimate.py --compare <page>.json --gpu "H200 SXM" --device device.json [--bulk bulk.json]
    python benchmarks/verification_arena/sim/estimate.py --sources          # are the outside files still the ones that outside.json names?

The hash is counted from each chip's machine code (cycles.py). Memory comes from other people's measurements of the same GPU model (outside.json, each with its
file, commit and SHA-256). The share of memory that could be missing comes from BULK.md's formula. Everything is an estimate `[SIMULATED_ONLY]` until a run of
our own. h100_prediction.md, written earlier from a simulator alone, stays as it is; the page sets it beside an outside measurement.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from cvf_arena_blue import bulk as B  # noqa: E402

FROZEN = HERE.parents[2] / "evidence/benchmarks/verification_arena/h100_prediction.json"
THREADS, CLOCK = 2048, 2000                               # threads that one core holds; the clock in MHz taken for Rubin, which has none published
WALK = (0.8, 0.5)                                         # the walk's share of a bulk read: value and lowest. The page says why
HOSTS = {"beside the 16 cores of a VM": (150e9, 0.2e9), "all eight GPUs of a server at once": (600e9 / 8, 2.5e9 / 8)}  # BULK.md's guesses: bytes/s, caches
# NVIDIA's own boards: GB/s each way for one GPU over NVLink-C2C (a quarter of what the link carries both ways for two), half of its processor's memory bandwidth,
# half of that processor's caches.
BOARDS = {"B200 SXM": ("GB200, a Grace processor for two GPUs", 225, (256e9, 0.1e9)), "Rubin": ("Vera Rubin, a Vera processor for two GPUs", 450, (600e9, 0.2e9))}


def got(gpu: dict, what: str) -> list:
    return [m["value"] for m in gpu["measured"] if m["what"] == what]


def like(gpus: dict, name: str, what: str) -> dict:
    """The GPU itself if somebody measured this on it, otherwise the nearest chip that has it."""
    return gpus[name] if got(gpus[name], what) else gpus["B300 SXM" if name in ("B200 SXM", "Rubin") else "H200 SXM"]


def read_ns(gpus: dict, name: str) -> tuple:
    """(value, low, high) of one dependent read of the GPU's memory."""
    g = like(gpus, name, "read")
    v = got(g, "read")[0]
    if "l2_bytes" in g:                                   # the L2 cache can have served at most its share of the chain
        hit = g["l2_bytes"] / g["chase_bytes"]
        v = (v - hit * got(g, "near")[0]) / (1 - hit)
    return v, 0.6 * v, 1.5 * v


def memory_gb_s(gpus: dict, name: str) -> tuple:
    """(value, low, high) of the GPU's own memory, read or copied in volume by a program that makes the most of it."""
    g, all_ = gpus[name], got(gpus[name], "bulk")
    if not all_:                                          # the share of the published peak that the other GPUs reach
        share = [got(x, "bulk")[0] / x["spec_gb_s"] for x in gpus.values() if got(x, "bulk")]
        all_ = [g["spec_gb_s"] * s for s in (sum(share) / len(share), min(share), max(share))]
    return all_[0], 0.9 * min(all_), min(g["spec_gb_s"], 1.1 * max(all_))


def plain_gb_s(gpus: dict, name: str, memory: tuple) -> tuple:
    """(value, low, high) of measure_device.py's plain read. Each of its threads waits for one read of 8 bytes at a time, so it gets no more than what all the threads
    have on the way, divided by how long a read takes. That time comes from an outside loop of the same kind where there is one (1,024 threads a core, 4 bytes)."""
    g, near = gpus[name], like(gpus, name, "loop")
    ns = 4 * 1024 * near["sms"] / got(near, "loop")[0] if g is near or name in ("B200 SXM", "Rubin") else got(g, "read")[0]
    most = 8 * THREADS * g["sms"] / ns
    v = min(memory[0], most)
    return v, 0.7 * v, min(g["spec_gb_s"], most / 0.6)


def arithmetic_gb_s(gpu: dict, instructions: int) -> tuple:
    """What the walk's own instructions allow, at two and at four of them a clock and core. Four is the most that a Hopper core starts, and is taken for the others."""
    return tuple(4096 / instructions * n * gpu["sms"] * (gpu["mhz"] or CLOCK) / 1e3 for n in (2, 4))


def missing(gpu: dict, gb_s: float, host: tuple, link_gb_s: float | None = None) -> float:
    """BULK.md's bound when an honest answer runs at this rate: the largest share of the arena that could have been missing."""
    spec = B.spec_for(int(gpu["memory_bytes"] - 2e9) // 4096 * 4096, 0.25, walks=2 * 64 * gpu["sms"])
    limit = B.deadline([spec.reads * spec.granule_bytes / (gb_s * 1e9)])
    rehash = 30e9 * gpu["sms"] / 132 * (gpu["mhz"] or CLOCK) / 1785       # BULK.md's guess for an H100 NVL, in proportion
    return B.missing_at_most(spec, limit, (link_gb_s or gpu["link_gb_s"]) * 1e9, host[0], rehash, cache_bytes=host[1])["missing_at_most"]


def simulated(sim: dict) -> dict:
    """{chip: {what: what the timing model says}}."""
    out: dict = {}
    for r in sim["timed"]:
        out.setdefault(r["chip"], {})[r["args"][0]] = r.get("cycles_a_read") or r["gb_per_s_whole_chip"]
    return out


def estimate(outside: dict, cycles: list, sim: dict, t4: dict) -> dict:
    """cycles: the counts of one or more compilers, the newest first. The older ones only widen the range."""
    out, gpus = {}, outside["gpus"]
    for name, g in gpus.items():
        n = [c["round"][g["arch"]]["cycles"] for c in cycles if g["arch"] in c["round"]]
        hash_, read, memory = (n[0], 0.98 * min(n), 1.02 * max(n)), read_ns(gpus, name), memory_gb_s(gpus, name)
        walk = (WALK[0] * memory[0], WALK[1] * memory[0], g["spec_gb_s"])
        row = {"arch": g["arch"], "hash_cycles": hash_, "read_ns": read, "memory_gb_s": memory, "plain_read_gb_s": plain_gb_s(gpus, name, memory), "walk_gb_s": walk,
               "arithmetic_gb_s": arithmetic_gb_s(g, next(c["walk_step"][g["arch"]]["instructions"] for c in cycles if g["arch"] in c.get("walk_step", {})))}
        if g["mhz"]:
            row |= {"mhz": g["mhz"], "round_us": [a / g["mhz"] + b / 1e3 for a, b in zip(hash_, read)]}
        bound = lambda host, link=None: [missing(g, w, host, link) for w in (walk[0], walk[2], walk[1])]  # noqa: E731, B023
        row["missing_at_most"] = {h: bound(r) for h, r in HOSTS.items()}
        if name in BOARDS:
            board, link, processor = BOARDS[name]
            row["missing_at_most"][board] = bound(processor, link)
        out[name] = row
    s, plain = simulated(sim)["T4"], t4["bulk_bytes_per_s"] / 1e9
    out["T4"] = {"arch": "sm_75", "walk_gb_s": [s["pace"] / s["bulk"] * plain, 0.5 * plain, 320.0]}
    return out


def by_simulator(outside: dict, sim: dict, t4: dict) -> list:
    """(GPU, read ns outside, read ns, plain read GB/s from outside, plain read GB/s, walk / plain read): the simulator alone, corrected by its error for the T4."""
    s, gpus, rows = simulated(sim), outside["gpus"], []
    mhz = float(t4["nvidia_smi_after_tau"]["clocks.sm"].split()[0])
    read_fix, plain_fix = t4["lookup_s"] * mhz * 1e6 / s["T4"]["answer"], t4["bulk_bytes_per_s"] / 1e9 / s["T4"]["bulk"]
    for n in (n for n in gpus if n in s):
        rows.append((n, read_ns(gpus, n)[0], s[n]["answer"] * read_fix / gpus[n]["mhz"] * 1e3, plain_gb_s(gpus, n, memory_gb_s(gpus, n))[0], s[n]["bulk"] * plain_fix,
                     s[n]["pace"] / s[n]["bulk"]))
    return rows


def frozen_check(outside: dict) -> list:
    """The earlier H100 NVL prediction beside an outside measurement of an H100 NVL: (name, measured, value, low, high, unit)."""
    rows, g = json.loads(FROZEN.read_text(encoding="utf-8"))["rows"], outside["gpus"]["H100 NVL"]
    pairs = (("read of one label", got(g, "read")[0] * g["mhz"] / 1e3), ("bulk read of the GPU's own memory", got(g, "bulk")[0]))
    return [(n, round(v), *(round(x) for x in rows[n][:3]), rows[n][3]) for n, v in pairs]


def span(v, f="{:,.0f}") -> str:
    return f"{f.format(v[0])} ({f.format(v[1])} to {f.format(v[2])})"


def page(outside: dict, rows: dict, sim: dict, t4: dict, made: str) -> str:
    gpus = {n: r for n, r in rows.items() if n != "T4"}
    pct = lambda v: f"{v[0]:.0%} ({v[1]:.0%} to {v[2]:.0%})"  # noqa: E731
    t = ["# What the memory check should measure on the newest GPUs", "",
         "Made by `benchmarks/verification_arena/sim/estimate.py`, before any run of ours on these GPUs. Every number is an estimate `[SIMULATED_ONLY]`: the hash is counted from "
         "machine code, and memory comes from other people's measurements of the same GPU models. After a run, `estimate.py --compare` sets our own beside it. This page isn't changed "
         "afterwards, also where it turns out wrong.", "",
         "| GPU | Hash of a round, cycles | One dependent read, ns | Honest round, us | Its memory in volume, GB/s | Our plain read, GB/s | The bulk check's walk, GB/s |", "|---|---|---|---|---|---|---|"]
    t += [f"| {n} | {span(r['hash_cycles'])} | {span(r['read_ns'])} | {span(r['round_us'], '{:.1f}') if 'round_us' in r else 'no clock found'} | {span(r['memory_gb_s'])} | "
          f"{span(r['plain_read_gb_s'])} | {span(r['walk_gb_s'])} |" for n, r in gpus.items()]
    t += ["", "How much of the memory could be missing without the bulk check noticing, by `BULK.md`'s formula with its guesses for the host:", "", "| GPU | " + " | ".join(HOSTS) + " | on NVIDIA's own board |",
          "|---|---|---|---|"]
    for n, r in gpus.items():
        t.append(f"| {n} | " + " | ".join(pct(r["missing_at_most"][h]) for h in HOSTS) + f" | {pct(r['missing_at_most'][BOARDS[n][0]]) + ', ' + BOARDS[n][0] if n in BOARDS else '-'} |")
    rounds = [r["round_us"] for r in gpus.values() if "round_us" in r]
    b300, rubin = gpus["B300 SXM"], gpus["Rubin"]
    t += ["", "What follows, if these hold:", "",
          f"- **The chained check sets no deadline on any of them.** An honest round should take {min(r[0] for r in rounds):.1f} to {max(r[0] for r in rounds):.1f} us, {min(r[1] for r in rounds):.1f} at the low end of the ranges, "
          "and one processor core needs less than 1 us (medians of 0.39 to 0.94 us in our measurements).",
          "- **In a normal server the bulk check is tighter on the newer GPUs,** because their memory got faster and the link to the host hardly did. On NVIDIA's own boards the processor's memory is much "
          "closer, and more could be missing.",
          "- **Every GPU that can reach another has to be challenged in the same moment** (`BULK.md`, assumption 4). In a server of eight that is eight GPUs, in a GB200 or GB300 NVL72 rack all 72.",
          f"- **Our plain read will not show the full speed of a B200, B300 or Rubin.** Each of its threads waits for every read, and the cores don't hold enough threads: about {b300['plain_read_gb_s'][0]:,.0f} of "
          f"{b300['memory_gb_s'][0]:,.0f} GB/s on a B300. No check uses that number, only comparisons like this one; the bulk check times its own walk, which has eight reads on the way.",
          f"- **On a Rubin the walk's own arithmetic may set the pace.** At {CLOCK:,} MHz it allows {rubin['arithmetic_gb_s'][0]:,.0f} to {rubin['arithmetic_gb_s'][1]:,.0f} GB/s, against {rubin['memory_gb_s'][0]:,.0f} "
          f"from memory. On a B300 it allows {b300['arithmetic_gb_s'][0]:,.0f} to {b300['arithmetic_gb_s'][1]:,.0f}.",
          f"- **The first test of this page is free:** on a T4 the walk should read {span(rows['T4']['walk_gb_s'])} GB/s, and a Colab run measures that.", "",
          "The H100 NVL page from before (`h100_prediction.md`, a simulator alone) against an outside measurement of a real H100 NVL that was not used for it:", "",
          "| What | Measured by MT4G | Our prediction | Range | |", "|---|---|---|---|---|"]
    t += [f"| {n} | {m:,} {u} | {v:,} | {lo:,} to {hi:,} | {'inside' if lo <= m <= hi else 'OUTSIDE'} |" for n, m, v, lo, hi, u in frozen_check(outside)]
    t += ["", "That page's simulated H100 NVL had 20% too much memory bandwidth and half-full cores. With both put right, the simulator alone, corrected by its error for the T4, says this, beside the figures "
          "that the first table uses:", "",
          "| GPU | Dependent read, ns: outside | simulator | Plain read, GB/s: from outside | simulator | The walk's rate over the plain read's, in the simulator |", "|---|---|---|---|---|---|"]
    t += [f"| {n} | {a:,.0f} | {b:,.0f} | {c:,.0f} | {d:,.0f} | {e:.2f} |" for n, a, b, c, d, e in by_simulator(outside, sim, t4)]
    s = simulated(sim)["T4"]
    t += ["", "Where the memory figures come from (read on 31 December 2026; nothing here was measured by this project):", "", "| GPU | Figure | How it was measured | Source |", "|---|---|---|---|"]
    for n, g in outside["gpus"].items():
        for m in g["measured"]:
            src = outside["sources"][m["source"]]
            t.append(f"| {n} | {m['value']:,} {m['unit']} | {m['how']} | [{m['source']}]({src['repo']}/blob/{src['commit']}/{urllib.parse.quote(m['file'])}) |")
    t += ["", "The other facts:", ""] + [f"- {n}: {g['facts']}." for n, g in outside["gpus"].items()]
    t += ["- NVIDIA's own boards, from its product pages: NVLink-C2C carries 900 GB/s on a GB200 and 1.8 TB/s on a Vera Rubin, both ways together and for two GPUs; the processor's memory gives 512 GB/s and "
          "1.2 TB/s. The caches are guesses."]
    t += ["", "How the numbers and ranges were made:", "",
          "- The hash: the newest compiler's count; the counts of all compilers given, 2% wider on both sides.",
          "- A dependent read: from 0.6 to 1.5 times the value. On the same H100 chip other methods find 479 cycles ([arXiv 2402.13499](https://arxiv.org/abs/2402.13499), an H800) or 554 and 728 for near and "
          "far memory ([Liu et al. 2026](https://www.comp.nus.edu.sg/~tcarlson/pdfs/liu2026ddgnatmada.pdf)) where MT4G finds 803 and 834, and a chain over all of the memory also misses the TLB. Where a chain "
          "partly ran in the L2 cache, the value assumes the largest share that the cache can hold. B200 and Rubin use the B300's figure.",
          "- Memory in volume: the outside figures, 10% wider on both sides, up to the published peak. Rubin: the share of its published peak that the other GPUs reach.",
          f"- Our plain read: the memory's rate, or {THREADS:,} threads a core with one read of 8 bytes each on the way, divided by the time of a read, whichever is less; from 0.7 of that up to 0.6 of the read's time. "
          "For H200 and B300 that time comes from an outside loop of the same kind (401 and 458 ns); B200 and Rubin use the B300's.",
          f"- The walk: {WALK[0]} of the memory's rate, from {WALK[1]} of it to the published peak. It reads random pieces of 4 KiB, and nobody has measured that. In the simulator it gets the shares of a plain read's rate in "
          f"the table above (a little low, because its two steps include the start), and {s['pace'] / s['bulk']:.2f} for the T4, the only one whose memory has rows there. On a real H200, VerificationArena's challenge gets 12.8 billion random pieces of 128 bytes a second, "
          "all over the memory, and the walk at full speed needs 1 billion of 4 KiB. So looking up addresses should not hold it back there; opening the memory's rows may.",
          "- The bound: a quarter of the memory read for each answer, 128 walks a core, hashing in proportion to cores and clock "
          f"({CLOCK:,} MHz for Rubin).",
          "", f"Made from {made}.", ""]
    return "\n".join(t)


def compare(a) -> int:
    rows, d = json.loads(a.compare.read_text(encoding="utf-8"))["rows"][a.gpu], json.loads(a.device.read_text(encoding="utf-8"))
    if a.gpu.split()[0] not in d["gpu"] or ("NVL" in a.gpu) != ("NVL" in d["gpu"]):
        print(f"REFUSE: {a.device} is about a {d['gpu']}, not a {a.gpu}")
        return 3
    spot = [(name, d[key] * f, rows[row]) for name, key, f, row in (("one dependent read, ns", "lookup_s", 1e9, "read_ns"), ("plain read, GB/s", "bulk_bytes_per_s", 1e-9, "plain_read_gb_s"),
                                                                    ("honest round, us", "round_s", 1e6, "round_us")) if row in rows]
    if a.bulk:
        spot.append(("the bulk check's walk, GB/s", json.loads(a.bulk.read_text(encoding="utf-8"))["honest"]["bytes_per_s_median"] / 1e9, rows["walk_gb_s"]))
    for name, m, (v, lo, hi) in spot:
        print(f"{'inside ' if lo <= m <= hi else 'OUTSIDE'} {name}: measured {m:,.1f}, estimated {v:,.1f} ({lo:,.1f} to {hi:,.1f})")
    return 0


def sources(outside: dict) -> int:
    bad = 0
    for name, s in outside["sources"].items():
        for f, want in s["files"].items():
            raw = urllib.request.urlopen(s["repo"].replace("github.com", "raw.githubusercontent.com") + f"/{s['commit']}/{urllib.parse.quote(f)}", timeout=60).read()
            text, ok = raw.decode("utf-8", "replace"), hashlib.sha256(raw).hexdigest() == want
            lost = [m["written"] for g in outside["gpus"].values() for m in g["measured"] if (m["source"], m["file"]) == (name, f) and m["written"] not in text]
            bad += not ok or bool(lost)
            print("ok  " if ok and not lost else "FAIL", name, f, *lost)
    return bad > 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cycles", type=Path, nargs="+")
    for f in ("sim", "t4", "out", "compare", "device", "bulk"):
        ap.add_argument(f"--{f}", type=Path)
    ap.add_argument("--gpu")
    ap.add_argument("--sources", action="store_true")
    a = ap.parse_args(argv)
    outside, load = json.loads((HERE / "outside.json").read_text(encoding="utf-8")), lambda p: json.loads(p.read_text(encoding="utf-8"))
    if a.sources:
        return sources(outside)
    if a.compare:
        return compare(a)
    if not (a.cycles and a.sim and a.t4 and a.out) or a.out.exists():
        print("REFUSE: give --cycles, --sim, --t4 and a new --out")
        return 2
    cycles, sim, t4 = [load(p) for p in a.cycles], load(a.sim), load(a.t4)
    if not sim.get("all_as_expected") or "pace" not in simulated(sim).get("B300 SXM", {}):
        print("REFUSE: the simulator's run is not complete, or not all of it was as expected")
        return 3
    rows = estimate(outside, cycles, sim, t4)
    made = ", ".join([f"`{p.as_posix()}` (nvcc {c['nvcc']})" for p, c in zip(a.cycles, cycles)] + [f"`{a.sim.as_posix()}` (commit `{sim['commit'][:7]}`)", f"`{a.t4.as_posix()}`"])
    a.out.with_suffix(".json").write_text(json.dumps({"schema": "cvf-gpu-estimates/1", "tag": "[SIMULATED_ONLY]", "from": made, "rows": rows}, indent=1) + "\n", encoding="utf-8", newline="\n")
    text = page(outside, rows, sim, t4, made)
    a.out.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
