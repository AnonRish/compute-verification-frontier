"""Phase 2C clean pebbling re-benchmark at a committed revision (CPU only).

    python rebench.py --rev REV --sizes 16 --repeats 5 --count 100 --out DIR

Clean build: `git archive REV packages/zk-research/crates/pebbling` is extracted into a fresh temp
directory (no target/, no working-tree edits), built with `cargo build --release`, and the binary's
SHA-256 is recorded. Then `pebble_bench sweep` runs REPEATS times. Since Phase 2C every answer
process draws fresh OS-CSPRNG challenges after committing its kept set, so repeats are independent
challenge samples. The metric is labels recomputed per challenge (`hashes.mean`), which does not
depend on the clock.

Best-vs-best BRG delta at budget 1/d: min(spaced d, greedy d) on the BRG graph divided by the same
on plain DRSample, per repeat. Mean, min and max over the repeats are reported. Greedy-vs-greedy is
reported too. Every run, including failures, is appended to DIR/runs.jsonl.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
CRATE = "packages/zk-research/crates/pebbling"
GRAPHS = ["drsample", "drsample+brg", "drsample+brg-replace"]


def log(out: Path, rec: dict) -> None:
    with (out / "runs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def run(out: Path, label: str, cmd: list[str], cwd: Path, timeout: int) -> subprocess.CompletedProcess:
    t = time.time()
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        log(out, {"label": label, "cmd": cmd, "exit": "timeout", "wall_s": round(time.time() - t, 1)})
        raise SystemExit(f"{label}: timeout after {e.timeout}s")
    log(out, {"label": label, "cmd": cmd, "exit": r.returncode, "wall_s": round(time.time() - t, 1),
              "stderr_tail": r.stderr[-400:]})
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--sizes", default="16")
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--count", type=int, default=100)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    git = lambda *x: subprocess.run(["git", "-C", str(REPO), *x], capture_output=True, text=True, check=True).stdout.strip()  # noqa: E731
    commit = git("rev-parse", a.rev)
    tree = git("rev-parse", f"{a.rev}:{CRATE}")
    tmp = Path(tempfile.mkdtemp(prefix="cvf_rebench_"))
    try:
        tar = tmp / "crate.tar"
        subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", "-o", str(tar), commit, CRATE], check=True)
        with tarfile.open(tar) as tf:
            tf.extractall(tmp / "src", filter="data")
        crate = tmp / "src" / CRATE
        r = run(out, "cargo-build", ["cargo", "build", "--release", "--bin", "pebble_bench"], crate, 900)
        if r.returncode != 0:
            print(r.stderr[-2000:])
            return 1
        exe = crate / "target" / "release" / ("pebble_bench.exe" if os.name == "nt" else "pebble_bench")
        exe_sha = hashlib.sha256(exe.read_bytes()).hexdigest()
        rows = []
        for rep in range(a.repeats):
            sw = tmp / f"sweep{rep}"
            r = run(out, f"sweep-{a.sizes}-r{rep}", [str(exe), "sweep", str(sw), a.sizes, str(a.count)], tmp, 7200)
            src = sw / "pebbling.jsonl"
            dst = out / f"sweep_{a.sizes.replace(',', '-')}_r{rep}.jsonl"
            if src.exists():
                shutil.copyfile(src, dst)
            if r.returncode != 0:
                print(f"sweep r{rep} exit {r.returncode}")
                return 1
            for ln in dst.read_text().splitlines():
                d = json.loads(ln)
                d["_rep"] = rep
                rows.append(d)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [d for d in rows if d.get("phase") == "failed"]
    ans = [d for d in rows if d.get("phase") == "answer"]
    bad_correct = [d for d in ans if d["correct"] != d["challenges"]]
    sources = sorted({d.get("challenge_source") for d in ans})
    seeds = [d["challenge_seed"] for d in ans]

    def mean_h(rep, g, l2, st, p):
        for d in ans:
            if d["_rep"] == rep and d["graph"] == g and d["log2n"] == l2 and d["strategy"] == st and d["param"] == p:
                return d["hashes"]["mean"]
        return None

    sizes = [int(x) for x in a.sizes.split(",")]
    table = []
    for l2 in sizes:
        for p in (2, 4, 8, 16):
            row = {"log2n": l2, "budget": f"1/{p}"}
            for g in GRAPHS:
                sp = [mean_h(r, g, l2, "spaced", p) for r in range(a.repeats)]
                gr = [mean_h(r, g, l2, "greedy", p) for r in range(a.repeats)]
                row[g] = {"spaced_mean": statistics.fmean(sp), "greedy_mean": statistics.fmean(gr),
                          "best_per_rep": [min(x, y) for x, y in zip(sp, gr)],
                          "best_strategy_per_rep": ["spaced" if x <= y else "greedy" for x, y in zip(sp, gr)]}
            for g in GRAPHS[1:]:
                bvb = [b / max(d, 1e-9) for b, d in zip(row[g]["best_per_rep"], row["drsample"]["best_per_rep"])]
                gvg = [mean_h(r, g, l2, "greedy", p) / max(mean_h(r, "drsample", l2, "greedy", p), 1e-9) for r in range(a.repeats)]
                row[f"{g}/drsample"] = {"best_vs_best_mean": statistics.fmean(bvb), "best_vs_best_min": min(bvb),
                                        "best_vs_best_max": max(bvb), "greedy_vs_greedy_mean": statistics.fmean(gvg)}
            table.append(row)

    summary = {
        "schema": "cvf.phase2c.pebbling_rebench.v1",
        "tag": f"[MEASURED_CPU:Intel64 Family 6 Model 186:{commit[:7]}]",
        "commit": commit, "crate_tree": tree, "pebble_bench_sha256": exe_sha,
        "sizes": sizes, "repeats": a.repeats, "challenges_per_answer": a.count,
        "answer_lines": len(ans), "failed_lines": len(failed), "answers_not_all_correct": len(bad_correct),
        "challenge_sources": sources, "distinct_challenge_seeds": len(set(seeds)),
        "metric": "labels recomputed per challenge (hashes.mean); clock-independent",
        "table": table,
    }
    (out / f"summary_{a.sizes.replace(',', '-')}.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(f"commit {commit} crate tree {tree} pebble_bench sha256 {exe_sha}")
    print(f"answers {len(ans)}, failed {len(failed)}, not-all-correct {len(bad_correct)}, sources {sources}, "
          f"distinct seeds {len(set(seeds))}/{len(seeds)}")
    print("| n | budget | DRS spaced | DRS greedy | BRG-overlay spaced | BRG-overlay greedy | BRG-replace spaced | BRG-replace greedy |"
          " overlay best/best mean [min-max] | replace best/best mean [min-max] | overlay greedy/greedy | replace greedy/greedy |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for row in table:
        c = [row[g] for g in GRAPHS]
        o, rp = row["drsample+brg/drsample"], row["drsample+brg-replace/drsample"]
        print(f"| 2^{row['log2n']} | {row['budget']} | " + " | ".join(f"{x['spaced_mean']:.1f} | {x['greedy_mean']:.1f}" for x in c)
              + f" | {o['best_vs_best_mean']:.2f}x [{o['best_vs_best_min']:.2f}-{o['best_vs_best_max']:.2f}]"
              + f" | {rp['best_vs_best_mean']:.2f}x [{rp['best_vs_best_min']:.2f}-{rp['best_vs_best_max']:.2f}]"
              + f" | {o['greedy_vs_greedy_mean']:.2f}x | {rp['greedy_vs_greedy_mean']:.2f}x |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
