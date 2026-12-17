"""RFC-0014 §Adapter image build, rules B1 to B3, checked by the benchmark's own checker on this Dockerfile.

Runs where the benchmark harness (iproofs) is importable: `uv run pytest systems/cvf-gpt2/tests` in a benchmark
checkout with this folder copied to systems/cvf-gpt2. Skipped elsewhere."""
from pathlib import Path

import pytest

provenance = pytest.importorskip("iproofs.provenance")
HERE = Path(__file__).resolve().parents[1]


def test_dockerfile_follows_the_build_rules() -> None:
    lock = (HERE / "inputs.lock").read_text()
    assert provenance.dockerfile_problems((HERE / "Dockerfile").read_text(), lock) == []


def test_every_locked_input_is_fetched_by_checksum() -> None:
    text = (HERE / "Dockerfile").read_text()
    for line in (HERE / "inputs.lock").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            _, url, digest = line.split("\t")
            assert f"ADD --checksum={digest} {url} " in text
