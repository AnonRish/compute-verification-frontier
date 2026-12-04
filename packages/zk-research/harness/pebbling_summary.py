"""Summarise pebble_bench sweep output (JSON lines) into one table per graph and size.

    python harness/pebbling_summary.py SWEEP.jsonl OUT.json

For each adversary configuration: the fraction and bytes of labels kept, the median and p90
latency of one answer, their ratio to the honest prover's median at the same graph and size, the
mean number of labels recomputed per challenge, the correct-answer count and the peak working set
of the answering process. Nothing is extrapolated.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines() if line.strip()]
    failed = [r for r in rows if r.get("phase") == "failed"]
    setups = {(r["graph"], r["log2n"]): r for r in rows if r.get("phase") == "setup"}
    answers = [r for r in rows if r.get("phase") == "answer"]
    out = {"failed_runs": failed, "tables": []}
    for (g, l2), s in sorted(setups.items()):
        group = [r for r in answers if r["graph"] == g and r["log2n"] == l2]
        honest = next((r for r in group if r["strategy"] == "honest"), None)
        if honest is None:
            out["tables"].append({"graph": g, "log2n": l2, "error": "no honest run"})
            continue
        h_med = max(honest["latency_ns"]["median"], 1)
        h_mean = max(honest["latency_ns"]["mean"], 1e-9)
        table = {"graph": g, "log2n": l2, "n": s["n"], "setup_label_all_s": s["label_all_ns"] / 1e9,
                 "max_fanout": s["max_fanout"], "rows": []}
        for r in group:
            table["rows"].append({
                "strategy": r["strategy"], "param": r["param"], "kept_fraction": r["kept_fraction"],
                "kept_bytes": r["kept_bytes"], "challenges": r["challenges"], "correct": r["correct"],
                "latency_median_us": r["latency_ns"]["median"] / 1e3, "latency_p90_us": r["latency_ns"]["p90"] / 1e3,
                "latency_max_us": r["latency_ns"]["max"] / 1e3, "latency_mean_us": r["latency_ns"]["mean"] / 1e3,
                "median_ratio_to_honest": r["latency_ns"]["median"] / h_med,
                "mean_ratio_to_honest": r["latency_ns"]["mean"] / h_mean,
                "labels_recomputed_mean": r["hashes"]["mean"], "labels_recomputed_median": r["hashes"]["median"],
                "labels_recomputed_max": r["hashes"]["max"],
                "peak_working_set_bytes": r["peak_working_set_bytes"],
            })
        out["tables"].append(table)
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
    for t in out["tables"]:
        if "rows" not in t:
            print(t)
            continue
        print(f"{t['graph']} 2^{t['log2n']}  (setup {t['setup_label_all_s']:.2f} s, max fan-out {t['max_fanout']})")
        for r in t["rows"]:
            print(f"  {r['strategy']:7s} {r['param']:3d} keep {r['kept_fraction']:.4f} ({r['kept_bytes']:>9d} B) ok {r['correct']}/{r['challenges']}"
                  f"  med {r['latency_median_us']:10.1f} us  p90 {r['latency_p90_us']:10.1f} us  mean x{r['mean_ratio_to_honest']:9.1f}"
                  f"  hashes mean {r['labels_recomputed_mean']:9.1f} max {r['labels_recomputed_max']:7d}  peakWS {r['peak_working_set_bytes']}")
    print(f"failed runs: {len(failed)}")
    if "--markdown" in sys.argv:
        print("\n| Graph | n | Prover | Kept | Kept bytes | Correct | Median us | p90 us | Mean / honest mean | Labels recomputed, mean (max) | Peak working set MB |")
        print("|---|---|---|---|---|---|---|---|---|---|---|")
        for t in out["tables"]:
            for r in t.get("rows", []):
                who = "honest" if r["strategy"] == "honest" else f"{r['strategy']} 1/{r['param']}"
                print(f"| {t['graph']} | 2^{t['log2n']} | {who} | {r['kept_fraction']:.4f} | {r['kept_bytes']} | {r['correct']}/{r['challenges']}"
                      f" | {r['latency_median_us']:.1f} | {r['latency_p90_us']:.1f} | {r['mean_ratio_to_honest']:.3g}"
                      f" | {r['labels_recomputed_mean']:.1f} ({r['labels_recomputed_max']}) | {r['peak_working_set_bytes'] / 1e6:.1f} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
