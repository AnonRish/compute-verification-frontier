"""Writes down, before the run, what an H100 NVL should measure; afterwards, sets the measurements beside it.

    python benchmarks/verification_arena/sim/predict.py --cycles cycles.json --sim sim.json --t4 <the T4's device.json> --out <page>.md
    python benchmarks/verification_arena/sim/predict.py --compare <page>.json --device device.json [--bulk bulk.json]

Two sources. The hash is counted from the machine code (cycles.py). Memory comes from the simulator (run_sim.py --time), corrected
by how far the same simulator is off for a T4 that was measured. The ranges are wide where the simulator is weak: it has no TLB, and
one chip's correction need not hold for another. `[SIMULATED_ONLY]` until the run.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cvf_arena_blue import bulk as B  # noqa: E402

PEAK = 3900.0                                             # GB/s: the H100 NVL's published memory bandwidth


def one(sim: dict, chip: str, kind: str) -> dict:
    return next(r for r in sim["timed"] if r["chip"] == chip and r["args"][0] == kind)


def predict(cycles: dict, sim: dict, t4: dict) -> dict:
    """Name -> (value, low, high, unit, where it comes from)."""
    mhz = float(t4["nvidia_smi_after_tau"]["clocks.sm"].split()[0])
    hash_ = cycles["round"]["sm_90"]["cycles"]
    read_fix = t4["lookup_s"] * mhz * 1e6 / one(sim, "T4", "answer")["cycles_a_read"]
    bulk_fix = t4["bulk_bytes_per_s"] / 1e9 / one(sim, "T4", "bulk")["gb_per_s_whole_chip"]
    read = one(sim, "H100 NVL", "answer")["cycles_a_read"] * read_fix
    bulk = min(PEAK, one(sim, "H100 NVL", "bulk")["gb_per_s_whole_chip"]) * bulk_fix
    t4_bulk = t4["bulk_bytes_per_s"] / 1e9
    return {
        "hash part of a round": (hash_, 0.98 * hash_, 1.02 * hash_, "core cycles", "machine code; the T4's count was within half a percent"),
        "read of one label": (read, 0.5 * read, 1.5 * read, "core cycles", f"simulator, times {read_fix:.2f} (its error for the T4)"),
        "honest round": (hash_ + read, 0.98 * hash_ + 0.5 * read, 1.02 * hash_ + 1.5 * read, "core cycles", "the two above"),
        "bulk read of the GPU's own memory": (bulk, 0.75 * bulk, PEAK, "GB/s", f"simulator, times {bulk_fix:.2f} (its error for the T4)"),
        "bulk check's walk": (bulk, 0.5 * bulk, PEAK, "GB/s", "taken as the bulk read's rate. It reads random 4 KiB pieces, and address translation may slow that down"),
        "bulk check's walk on a T4": (t4_bulk, 0.5 * t4_bulk, 320.0, "GB/s", "the same guess, from the T4's measured bulk read; a free Colab run can test it"),
    }


def bound(gb_per_s: float) -> float:
    """The bulk check's bound for one H100 NVL beside the 16 cores of a cluster's VM, with BULK.md's guesses for everything off the
    device, when an honest answer runs at this rate."""
    spec = B.spec_for(int(92e9) // 4096 * 4096, 0.25, walks=2 * 132 * 64)
    limit = B.deadline([spec.reads * spec.granule_bytes / (gb_per_s * 1e9)])
    return B.missing_at_most(spec, limit, 63e9, 150e9, 30e9, cache_bytes=0.2e9)["missing_at_most"]


def outcome(rows: dict, mhz: float) -> list:
    low = rows["honest round"][1] / mhz
    v, lo, hi, _, _ = rows["bulk check's walk"]
    return [f"- **The chained check should set no deadline.** An honest round needs at least {low:.1f} us at {mhz:.0f} MHz. One processor core that "
            f"answers a round faster than that is enough for a cheater, and a core of the T4's machine needed 0.79 us.",
            f"- **The bulk check should show that at most about {bound(v):.0%} of the memory is missing**, or {bound(hi):.0%} to {bound(lo):.0%} over the range "
            f"above. That takes BULK.md's guesses for the link, the host's 16 cores and hashing; the run measures those too."]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for f in ("cycles", "sim", "t4", "out", "compare", "device", "bulk"):
        ap.add_argument(f"--{f}", type=Path)
    a = ap.parse_args(argv)
    load = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
    if a.compare:
        rows, d, got = load(a.compare)["rows"], load(a.device), {}
        mhz = float(d["nvidia_smi_after_tau"]["clocks.sm"].split()[0])
        t4 = "T4" in d["gpu"]
        if not t4 and "H100 NVL" not in d["gpu"]:
            print(f"REFUSE: the page predicts an H100 NVL and one T4 number, not a {d['gpu']}")
            return 3
        if not t4:                                        # the T4's other numbers went into the prediction
            got = {"hash part of a round": d["step_s"] * mhz * 1e6, "read of one label": d["lookup_s"] * mhz * 1e6,
                   "honest round": d["round_s"] * mhz * 1e6, "bulk read of the GPU's own memory": d["bulk_bytes_per_s"] / 1e9}
        if a.bulk:
            got["bulk check's walk" + (" on a T4" if t4 else "")] = load(a.bulk)["honest"]["bytes_per_s_median"] / 1e9
        print(f"{d['gpu']} at {mhz:.0f} MHz")
        for name, m in got.items():
            v, lo, hi, unit, _ = rows[name]
            print(f"{'inside ' if lo <= m <= hi else 'OUTSIDE'} {name}: measured {m:,.0f} {unit}, predicted {v:,.0f} ({lo:,.0f} to {hi:,.0f})")
        return 0
    if not (a.cycles and a.sim and a.t4 and a.out) or a.out.exists():
        print("REFUSE: give --cycles, --sim, --t4 and a new --out")
        return 2
    cycles, sim, t4 = load(a.cycles), load(a.sim), load(a.t4)
    if not sim.get("all_as_expected"):
        print("REFUSE: the simulator's checks did not all pass")
        return 3
    rows = predict(cycles, sim, t4)
    sources = {"cycles": a.cycles.as_posix(), "sim": a.sim.as_posix(), "sim_commit": sim["commit"], "t4": a.t4.as_posix()}
    a.out.with_suffix(".json").write_text(json.dumps({"schema": "cvf-h100-prediction/1", "tag": "[SIMULATED_ONLY]", "rows": rows,
                                                      "sources": sources}, indent=1) + "\n", encoding="utf-8", newline="\n")
    lines = ["# What an H100 NVL should measure, written down before the run", "",
             "Made by `benchmarks/verification_arena/sim/predict.py` from a count of the compiled code and a simulator, both without a GPU. "
             "Every number here is a prediction `[SIMULATED_ONLY]`. After a run, `predict.py --compare` sets the measurements beside it. "
             "This page isn't changed afterwards, also where it turns out wrong.", "",
             "| What | Prediction | Range | Unit | From |", "|---|---|---|---|---|"]
    lines += [f"| {n} | {v:,.0f} | {lo:,.0f} to {hi:,.0f} | {u} | {src} |" for n, (v, lo, hi, u, src) in rows.items()]
    lines += ["", "What should follow:", "", *outcome(rows, 1785.0), "", f"Sources: `{sources['cycles']}`, `{sources['sim']}` (commit `{sim['commit'][:7]}`), `{sources['t4']}`.", ""]
    a.out.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
