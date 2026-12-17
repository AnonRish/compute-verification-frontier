#!/usr/bin/env python3
"""ct-bench diagnostics: the PUF timing statistic over many seeds, with its three controls.

    python tools/ct_bench_diag.py --exe firmware/flexheg/target/release/ct-bench --seeds 1-40 --out diag.json

Each seed runs ``ct-bench 32 20000 64 <seed> diag``, the arguments of
``tests/ext_i_sidechannel/test_constant_time.py``. ``diag`` adds ``puf_aa_control``, ``puf_null_control``
and ``puf_symmetric_source`` (described in ``src/bin/ct_bench.rs``) to the default lines.

This records, it does not judge: it exits 0 whatever the t values are, and it changes nothing in the test,
whose |t| < 10 bound stays the check. The CPU model and kernel release are recorded because the test failed
on some CI runners and passed on others at the same commit; no host name or user name is.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import statistics
import subprocess
import sys
from pathlib import Path

LINE = re.compile(r"CTBENCH (\w+) .*? t=(-?[\d.]+)")
BOUND = 10.0


def cpu_model() -> str:
    info = Path("/proc/cpuinfo")
    if info.is_file():
        for line in info.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or "unknown"


def seeds(spec: str) -> list[int]:
    lo, _, hi = spec.partition("-")
    return list(range(int(lo), int(hi or lo) + 1))


def run(exe: Path, seed: int, samples: int) -> dict[str, float]:
    proc = subprocess.run(
        [str(exe), "32", str(samples), "64", str(seed), "diag"],
        capture_output=True,
        text=True,
        check=False,
        timeout=900,
    )
    if proc.returncode != 0:
        return {"error": float(proc.returncode)}
    return {m.group(1): float(m.group(2)) for m in LINE.finditer(proc.stdout)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--exe", type=Path, required=True)
    ap.add_argument("--seeds", default="1-40")
    ap.add_argument("--samples", type=int, default=20_000)
    ap.add_argument("--label", default="", help="free text, e.g. 'quiet' or 'under load'")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    rows = []
    for seed in seeds(a.seeds):
        t = run(a.exe, seed, a.samples)
        rows.append({"seed": seed, "t": t})
        print(seed, " ".join(f"{k}={v}" for k, v in t.items()), flush=True)
    names = sorted({k for r in rows for k in r["t"] if k != "error"})
    summary = {}
    for name in names:
        ts = [r["t"][name] for r in rows if name in r["t"]]
        summary[name] = {
            "runs": len(ts),
            "over_bound": sum(abs(x) >= BOUND for x in ts),
            "mean": statistics.fmean(ts),
            "sd": statistics.stdev(ts) if len(ts) > 1 else 0.0,
            "min": min(ts),
            "max": max(ts),
        }
    doc = {
        "schema": "hwgov.ct-bench-diag/1",
        "label": a.label,
        "args": f"ct-bench 32 {a.samples} 64 <seed> diag",
        "bound": BOUND,
        "cpu_model": cpu_model(),
        "kernel": platform.release(),
        "python": sys.version.split()[0],
        "summary": summary,
        "runs": rows,
    }
    a.out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    for name, s in summary.items():
        over = f"{s['over_bound']}/{s['runs']}"
        print(f"{name:<22} |t| >= {BOUND:g} in {over}; mean {s['mean']:.2f} sd {s['sd']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
