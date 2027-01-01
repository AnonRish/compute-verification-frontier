"""How much energy does a declared number of tokens leave open? Measured on B200 and H100 by the ML.ENERGY benchmark.

    python -I benchmarks/verifier_challenge/declared_tokens.py --leaderboard <clone of github.com/ml-energy/leaderboard> --out <json>

A check that compares energy with declared work needs to know what a token costs. The leaderboard has the energy per output token of the same model, task and
number of GPUs at several limits on the requests served at once. Two questions about it:

  tokens alone      how far above the cheapest setting the other settings are. An operator who declares only tokens can claim any of them.
  with batch size   how far each setting is from the line between its neighbours, when the mean number of requests in flight is declared too.

One published average for each setting, from one laboratory and one kind of server software, and the line goes through settings of the same model on the same kind
of GPU: a verifier would need such a reference for every model. The tokens and the batch size have to be checked by other means. Their repository states no
licence, so its files are read here and not copied.
"""
from __future__ import annotations

import argparse
import collections
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

TASKS = ("gpqa", "lm-arena-chat", "sourcegraph-fim")          # the three tasks that generate text from text
SAME = ("model_id", "num_gpus", "weight_precision", "tensor_parallel", "expert_parallel", "data_parallel")


def groups(folder: Path) -> dict:
    """{GPU: [[(batch size, joules per token), ...], ...]}, one inner list for each model, task and layout."""
    out: dict = collections.defaultdict(lambda: collections.defaultdict(list))
    for task in TASKS:
        for c in json.loads((folder / f"public/data/tasks/{task}.json").read_text(encoding="utf-8"))["configurations"]:
            out[c["gpu_model"]][(task, *(c[k] for k in SAME))].append((c["avg_batch_size"], c["energy_per_token_joules"]))
    return {gpu: [sorted(v) for v in g.values()] for gpu, g in out.items()}


def score(curves: list) -> dict:
    above, off = [], []
    for v in curves:
        best = min(e for _, e in v)
        above += [e / best - 1 for _, e in v if e > best]
        x, y = np.log([b for b, _ in v]), np.log([e for _, e in v])
        for i in range(1, len(v) - 1):                        # leave one out, never beyond the ends
            rest = np.arange(len(v)) != i
            off.append(abs(np.exp(y[i] - np.interp(x[i], x[rest], y[rest])) - 1))
    quant = lambda z: {"settings": len(z), **{f"p{q}": round(float(np.percentile(z, q)), 3) for q in (50, 90, 95)}}  # noqa: E731
    return {"curves": len(curves), "settings": sum(map(len, curves)), "tokens_alone": quant(above), "with_batch_size": quant(off)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--leaderboard", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    head = lambda d: subprocess.run(["git", "rev-parse", "HEAD"], cwd=d, capture_output=True, text=True).stdout.strip()  # noqa: E731
    res = {"schema": "cvf-declared-tokens/1", "commit": head(Path(__file__).resolve().parent), "leaderboard_commit": head(a.leaderboard),
           "gpus": {g: score(c) for g, c in sorted(groups(a.leaderboard).items())}}
    a.out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
