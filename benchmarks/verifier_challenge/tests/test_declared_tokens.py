"""declared_tokens.py on made-up settings: a cost that follows the batch size is open without it and settled with it."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import declared_tokens as D  # noqa: E402


def test_the_batch_size_settles_what_tokens_leave_open(tmp_path):
    tasks = tmp_path / "public/data/tasks"; tasks.mkdir(parents=True)
    row = lambda b, e: {**dict.fromkeys(D.SAME, 1), "gpu_model": "B200", "avg_batch_size": b, "energy_per_token_joules": e}  # noqa: E731
    for t in D.TASKS:                                         # 8 / batch size, but one setting costs 10% more than that
        (tasks / f"{t}.json").write_text(json.dumps({"configurations": [row(b, 8 / b * (1.1 if b == 4 else 1)) for b in (16, 1, 2, 4, 8)]}))
    got = D.score(D.groups(tmp_path)["B200"])
    assert got["curves"] == 3 and got["settings"] == 15
    assert got["tokens_alone"]["settings"] == 12 and got["tokens_alone"]["p95"] > 6      # 16 times the cheapest, for a batch of one
    assert got["with_batch_size"]["settings"] == 9 and got["with_batch_size"]["p95"] == pytest.approx(0.1, abs=0.01)
