"""The vendored harness against the vendored controls/1 golden examples: the summary and disclosure flag a
controls.json stores are the ones checks.controls recomputes, and a document the harness builds validates."""
import json
from pathlib import Path

import jsonschema
import pytest

from checks import controls as ctl
from cvf_contracts import SCHEMAS
from test_iproofs_schemas import registry

VALID = sorted((SCHEMAS / "iproofs" / "controls" / "examples" / "valid").glob("*.json"))
SCHEMA = json.loads((SCHEMAS / "iproofs" / "controls" / "1.schema.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_stored_summary_is_what_the_harness_recomputes(path: Path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    rebuilt = ctl.controls_document(doc["run_id"], doc["control_seed"], doc["image"], doc["verifier_profile"],
                                    doc["perturbed_commitment"], doc["controls"])
    assert rebuilt["summary"] == doc["summary"]
    assert rebuilt["disclosure_pending"] == doc["disclosure_pending"]


def test_expected_verdict_sets_are_rfc_0008s():
    assert ctl.SHARED_VERIFIER_CONTROLS == ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8")
    assert ctl.SHARED_PROVER_CONTROLS == ("P1", "P2")
    assert set(ctl.EXPECTED) == {*ctl.SHARED_VERIFIER_CONTROLS, *ctl.SHARED_PROVER_CONTROLS}
    assert all("accepted" not in v for v in ctl.EXPECTED.values())   # no control may expect acceptance


def test_a_harness_built_document_validates_and_a_rejected_twin_voids(tmp_path: Path):
    base = json.loads(VALID[0].read_text(encoding="utf-8"))
    twin_ok = ctl.VerifyResult("accept", 0, "ok", 0.1)

    def verify(call):
        return twin_ok if call.control_id == "twin" else ctl.VerifyResult("reject", 1, "reject", 0.1)

    proof = tmp_path / "req-0"
    proof.mkdir()
    (proof / "proof.bin").write_bytes(b"x")
    target = ctl.HonestProof("req-0", (1, 2, 3), (4,), "accept", 1, 0)
    c1 = ctl.c1(target, "c" * 64, proof, vocab_size=256)
    twin = ctl.honest_call(target, "c" * 64, proof)
    passed = ctl.control_record("C1", lambda: [c1], lambda: [twin], verify)
    voided = ctl.control_record("C1", lambda: [c1], lambda: [twin],
                                lambda call: ctl.VerifyResult("reject", 1, "no", 0.1))   # twin not accepted
    assert (passed["outcome"], passed["passed"]) == ("rejected", True)
    assert (voided["outcome"], voided["passed"], voided["note"]) == ("void", None, "honest twin not accepted")
    doc = ctl.controls_document(base["run_id"], base["control_seed"], base["image"], base["verifier_profile"],
                                base["perturbed_commitment"], [passed])
    jsonschema.Draft202012Validator(SCHEMA, registry=registry()).validate(doc)
