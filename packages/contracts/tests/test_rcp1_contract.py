"""The vcad_hw_telemetry RCP1 contract: identical to the silicon spec it was copied from, and the golden receipt
decodes (with this package's stdlib decoder) to what the silicon Python reference decoded. [SIMULATED_ONLY]"""
import hashlib
import json
from pathlib import Path

import jsonschema
import pytest

from cvf_contracts import GOLDEN, SCHEMAS
from cvf_contracts import rcp1 as R

WS = Path(__file__).resolve().parents[3]
SILICON = WS / "packages" / "silicon"
GOLDEN_RCP1 = GOLDEN / "vcad_hw_telemetry" / "rcp1_receipt.golden.json"


def golden() -> dict:
    return json.loads(GOLDEN_RCP1.read_text(encoding="utf-8"))


def test_layout_is_the_silicon_rcp1_entry_verbatim():
    spec_raw = (SILICON / "specs" / "protocol_schema.json").read_bytes()
    spec = json.loads(spec_raw)
    assert R.layout()["message"] == spec["messages"]["RCP1"]
    assert R.layout()["provenance"]["source_sha256"] == hashlib.sha256(spec_raw).hexdigest()


def test_golden_receipt_is_the_silicon_golden_vector():
    raw = (SILICON / "specs" / "golden" / "annexc_vectors.json").read_bytes()
    src, g = json.loads(raw), golden()
    assert g["provenance"]["source_sha256"] == hashlib.sha256(raw).hexdigest()
    assert g["receipt"]["body_hex"] == src["receipt"]["body"]
    assert g["receipt"]["tag_hex"] == src["receipt"]["tag"]
    assert g["receipt"]["countersignature_hex"] == src["receipt"]["countersignature"]
    assert g["receipt"]["attest_public_hex"] == src["kdf"]["attest_public"]
    assert g["k_tel_hex"] == src["kdf"]["k_tel"] and g["device_id_hex"] == src["kdf"]["device_id"]


def test_golden_envelope_meets_the_json_schema_and_the_stdlib_checker():
    schema = json.loads((SCHEMAS / "vcad_hw_telemetry" / "rcp1_receipt.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    env = golden()["receipt"]
    jsonschema.Draft202012Validator(schema).validate(env)
    assert R.check_envelope(env) is env


@pytest.mark.parametrize("change", [
    {"schema": "cvf.vcad_hw_telemetry.rcp1_receipt/2"},
    {"message": "ACT1"},
    {"body_hex": "00"},
    {"countersignature_hex": "AB" * 64},          # upper-case hex is not the canonical form
    {"extra": "x"},
])
def test_bad_envelopes_fail_both_checkers(change):
    schema = R.envelope_schema()
    env = {**golden()["receipt"], **change}
    assert not jsonschema.Draft202012Validator(schema).is_valid(env)
    with pytest.raises(R.ContractError):
        R.check_envelope(env)


def test_golden_body_decodes_to_the_reference_values_and_tag_and_binding_hold():
    g = golden()
    body = bytes.fromhex(g["receipt"]["body_hex"])
    f = R.decode_body(body)
    exp = g["expected"]
    assert f["chip_id"].hex() == exp["chip_id"] and f["ckpt_digest"].hex() == exp["ckpt_digest"]
    assert list(f["active_cycles"]) == exp["active_cycles"]
    for k in ("authorization_id", "receipt_seq", "ckpt_epoch", "whole_chip_idle_cycles", "stalled_cycles",
              "total_cycles"):
        assert f[k] == exp[k], k
    assert R.tag_ok(bytes.fromhex(g["k_tel_hex"]), body, bytes.fromhex(g["receipt"]["tag_hex"]))
    assert not R.tag_ok(bytes(32), body, bytes.fromhex(g["receipt"]["tag_hex"]))
    R.check_device_binding(f, bytes.fromhex(g["receipt"]["attest_public_hex"]))
    assert R.device_id_of(bytes.fromhex(g["receipt"]["attest_public_hex"])).hex() == g["device_id_hex"]
    assert R.signed_message(body) == b"HWGOV-VCAD-RECEIPT-v1" + body


def test_partition_and_size_violations_are_refused():
    body = bytearray(bytes.fromhex(golden()["receipt"]["body_hex"]))
    total = R.layout()["message"]["fields"][-1]
    assert total["name"] == "total_cycles"
    body[total["offset"]: total["offset"] + 8] = (1).to_bytes(8, "big")     # total below active + idle
    with pytest.raises(R.ContractError, match="sum\\(active_cycles\\)"):
        R.decode_body(bytes(body))
    with pytest.raises(R.ContractError, match="bytes"):
        R.decode_body(bytes(body[:-1]))
    with pytest.raises(R.ContractError, match="magic"):
        R.decode_body(b"XXXX" + bytes(body[4:]))
