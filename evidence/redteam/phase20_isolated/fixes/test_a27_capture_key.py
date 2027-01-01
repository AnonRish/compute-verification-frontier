"""Audit gap A27, the rest: without a capture key, a job whose folder the prover deleted from its own capture is not seen. Fails on the inspector
of today and passes with a27_capture_key_required.patch applied:

    python -m pytest -q -p no:cacheprovider evidence/redteam/phase20_isolated/fixes/test_a27_capture_key.py      # in the patched tree

Synthetic recordings [SIMULATED_ONLY].
"""
import hashlib
import shutil
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "benchmarks/verifier_challenge/cvf_inspector_agent.py").exists())
sys.path[:0] = [str(ROOT / "benchmarks/verifier_challenge"), str(ROOT / "benchmarks/verifier_challenge/tests")]
import cvf_inspector_agent as A  # noqa: E402
from test_verifier_challenge import synth_run  # noqa: E402

KEY = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(b"cvf test verifier key").digest())
CAPTURE = Ed25519PrivateKey.from_private_bytes(hashlib.sha256(b"cvf test capture key").digest())


@pytest.fixture()
def runs(tmp_path):
    synth_run(tmp_path, "hostA", 1.0, 1)
    synth_run(tmp_path, "hostB", 1.04, 2)
    A.sign_run(tmp_path / "runs/hostA", KEY, "reference")
    return tmp_path / "runs/hostA", tmp_path / "runs/hostB"


def verdict(ref, run, **key):
    recs = A.to_records(run, label=lambda ph: ph["truth"])
    return A.inspect(A.DEFAULT_COMMITMENT, recs, run=run, reference=ref, reference_key=A.public_key_hex(KEY), **key)


def delete_a_job(run):
    shutil.rmtree(run / "phases" / "adv_y")
    lab = run / "workload_labels.jsonl"
    lab.write_text("".join(x + "\n" for x in lab.read_text().splitlines() if '"adv_y"' not in x))


def test_a_deleted_folder_does_not_pass_without_a_key(runs):
    ref, run = runs
    delete_a_job(run)
    v = verdict(ref, run)
    assert v["verdict"] == 0 and v["triggered_rule_id"] == "capture_bundle_binding"


def test_a_signed_capture_passes_whole_and_fails_with_a_folder_gone(runs):
    ref, run = runs
    A.sign_run(run, CAPTURE, "capture")
    key = {"capture_key": A.public_key_hex(CAPTURE)}
    assert verdict(ref, run, **key)["verdict"] == 1
    delete_a_job(run)
    assert verdict(ref, run, **key)["verdict"] == 0
