"""The optional vcad_hw_telemetry receipt adapter (closure.vcad_receipt) against the contracts' golden RCP1 vector
(packages/contracts/golden/vcad_hw_telemetry, a deterministic Python-reference vector: [SIMULATED_ONLY], no silicon).
Pure Python: no GPU, NVML, meter or capture device is touched."""
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from closure import vcad_receipt as V
from cvf_contracts import GOLDEN
from cvf_contracts import rcp1 as R

GOLDEN_RCP1 = GOLDEN / "vcad_hw_telemetry" / "rcp1_receipt.golden.json"


def golden():
    return json.loads(GOLDEN_RCP1.read_text(encoding="utf-8"))


def test_golden_receipt_verifies_with_and_without_k_tel(tmp_path):
    g = golden()
    r = V.verify(g["receipt"])
    assert not r.tag_checked
    exp = g["expected"]
    assert (r.chip_id.hex(), r.authorization_id, r.receipt_seq, r.total_cycles) == (
        exp["chip_id"], exp["authorization_id"], exp["receipt_seq"], exp["total_cycles"])
    assert list(r.active_cycles) == exp["active_cycles"]
    assert V.verify(g["receipt"], k_tel=bytes.fromhex(g["k_tel_hex"])).tag_checked
    p = tmp_path / "rcp1.json"
    p.write_text(json.dumps(g["receipt"]), encoding="utf-8")
    assert V.load(p) == r


@pytest.mark.parametrize("field, value, message", [
    ("body_hex", None, "countersignature invalid"),                   # one body bit flipped
    ("countersignature_hex", "00" * 64, "countersignature invalid"),
    ("attest_public_hex", "11" * 32, "countersignature invalid"),
    ("schema", "cvf.vcad_hw_telemetry.rcp1_receipt/0", "must be"),
])
def test_tampered_receipts_are_refused(field, value, message):
    env = dict(golden()["receipt"])
    if value is None:
        body = bytearray(bytes.fromhex(env["body_hex"]))
        body[60] ^= 0x01
        value = body.hex()
    env[field] = value
    with pytest.raises(V.ReceiptError, match=message):
        V.verify(env)


def test_wrong_k_tel_or_missing_tag_is_refused():
    g = golden()
    with pytest.raises(V.ReceiptError, match="silicon MAC"):
        V.verify(g["receipt"], k_tel=bytes(32))
    env = {k: v for k, v in g["receipt"].items() if k != "tag_hex"}
    V.verify(env)                                                    # the tag is optional for an auditor
    with pytest.raises(V.ReceiptError, match="no silicon tag"):
        V.verify(env, k_tel=bytes.fromhex(g["k_tel_hex"]))


def _signed(key, body: bytearray) -> dict:
    pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return {"schema": "cvf.vcad_hw_telemetry.rcp1_receipt/1", "message": "RCP1", "body_hex": bytes(body).hex(),
            "countersignature_hex": key.sign(R.signed_message(bytes(body))).hex(), "attest_public_hex": pub.hex()}


def _field(name):
    return next(f for f in R.layout()["message"]["fields"] if f["name"] == name)


def _set(body, name, value):
    f = _field(name)
    body[f["offset"]: f["offset"] + f["size"]] = value.to_bytes(f["size"], "big")


def test_chip_id_must_be_the_signers_device_id_and_deltas_are_monotonic():
    key = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    other = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
    body = bytearray(bytes.fromhex(golden()["receipt"]["body_hex"]))
    with pytest.raises(V.ReceiptError, match="device ID"):           # validly signed, but names another chip
        V.verify(_signed(key, body))
    pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    chip = _field("chip_id")
    body[chip["offset"]: chip["offset"] + 32] = R.device_id_of(pub)
    first = V.verify(_signed(key, body))
    later = bytearray(body)
    _set(later, "receipt_seq", first.receipt_seq + 1)
    _set(later, "total_cycles", first.total_cycles + 1_000)
    _set(later, "stalled_cycles", first.stalled_cycles + 10)
    second = V.verify(_signed(key, later))
    d = V.delta(first, second)
    assert (d["total_cycles"], d["stalled_cycles"], d["active_cycles"]) == (1_000, 10, [0] * 8)
    assert d["same_checkpoint"] and d["receipt_seq"] == [first.receipt_seq, first.receipt_seq + 1]
    with pytest.raises(V.ReceiptError, match="did not increase"):
        V.delta(second, first)
    with pytest.raises(V.ReceiptError, match="different chips"):
        V.delta(first, V.verify(golden()["receipt"]))
    with pytest.raises(V.ReceiptError, match="countersignature"):
        V.verify({**_signed(key, later), "attest_public_hex": other.public_key().public_bytes(
            Encoding.Raw, PublicFormat.Raw).hex()})
