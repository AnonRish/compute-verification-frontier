"""The read behind `BUSY_FRAC = 0.05` in `cvf_inspector_agent.py` (A27, Phase 8), saved as a file.

    python -I busy_frac_read.py DATASET OUT_JSON

For each of the 28 nvidia-smi streams of the v0.1 traces (2 runs x 7 phase folders x 2 GPUs): rows, the median
utilization, the share of rows above 5 % and above 1 %, and the gaps between phases (time between one phase's last
row and the next phase's first row). The threshold was chosen after this read, so any statement that no real job
falls below it is in-sample.
"""
from __future__ import annotations

import hashlib
import json
import platform
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "benchmarks" / "verifier_challenge"))
import trace_import as TI  # noqa: E402


def main(argv: list[str]) -> int:
    dataset, out = Path(argv[0]), Path(argv[1])
    streams, spans = [], {}
    for run in sorted((dataset / "runs").iterdir()):
        for ph in sorted((run / "phases").iterdir()):
            d = TI.read_nvsmi(ph / "nvsmi.csv")
            for gpu, rows in sorted((k, v) for k, v in d.items() if k != "_bad_rows"):
                busy = [r[1]["busy"] for r in rows]
                streams.append({"run": run.name[-6:], "phase": ph.name, "gpu": gpu, "rows": len(rows),
                                "bad_rows_in_file": d["_bad_rows"],
                                "median_util": round(statistics.median(busy), 4),
                                "share_above_0.05": round(sum(b > 0.05 for b in busy) / len(busy), 4),
                                "share_above_0.01": round(sum(b > 0.01 for b in busy) / len(busy), 4)})
                spans.setdefault(run.name[-6:], []).append((rows[0][0], rows[-1][0], ph.name))
    gaps = {}
    for run, s in spans.items():
        s = sorted(set(s))
        gaps[run] = [round(b[0] - a[1], 2) for a, b in zip(s, s[1:]) if a[2] != b[2]]
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], capture_output=True,
                                text=True).stdout.strip())
    doc = {"schema": "cvf-busy-frac-read/1", "streams": streams, "n_streams": len(streams),
           "min_share_above_0.05": min(x["share_above_0.05"] for x in streams),
           "max_share_above_0.05": max(x["share_above_0.05"] for x in streams),
           "min_median_util": min(x["median_util"] for x in streams),
           "max_median_util": max(x["median_util"] for x in streams),
           "gaps_between_phases_s": gaps,
           "commit": commit, "working_tree_dirty": dirty,
           "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           "tag": f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}] over captured H100 logs "
                  "([MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155] by the dataset's authors)"}
    out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in doc.items() if k != "streams"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
