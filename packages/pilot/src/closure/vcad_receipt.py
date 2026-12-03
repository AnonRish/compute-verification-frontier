"""Optional meter adapter: ingest vcad_hw_telemetry ``RCP1`` signed receipts (cycle meters MACed by silicon and
countersigned by the device attestation key), verified against the workspace contract in ``packages/contracts``.

Pure Python: the envelope, body layout, signing context and device binding come from ``cvf_contracts.rcp1`` (stdlib)
and the Ed25519 countersignature is checked with ``cryptography`` (already a dependency of this package). Nothing
here touches a GPU, NVML, a PowerSensor3 or a capture device, and nothing in ``closure`` imports this module unless
it is asked for. A verified receipt is a statement by the chip's attestation key, not a measurement made by this
kit; a receipt verified from the contracts' golden vector is simulated data.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


class ReceiptError(ValueError):
    """A receipt is malformed, mis-signed, or inconsistent with an earlier receipt of the same chip."""


def _contracts():
    try:
        from cvf_contracts import rcp1
    except ModuleNotFoundError as e:                       # optional adapter: say what is missing, never fake it
        raise ReceiptError("the vcad receipt adapter needs packages/contracts (module cvf_contracts) on the path, "
                           "e.g. PYTHONPATH=packages/contracts") from e
    return rcp1


@dataclass(frozen=True)
class Reading:
    """One verified RCP1 body: cumulative meters since power-on."""

    chip_id: bytes
    authorization_id: int
    receipt_seq: int
    ckpt_epoch: int
    ckpt_digest: bytes
    active_cycles: tuple[int, ...]
    whole_chip_idle_cycles: int
    stalled_cycles: int
    total_cycles: int
    tag_checked: bool


def verify(doc: dict, k_tel: bytes | None = None) -> Reading:
    """Check one signed receipt envelope: contract schema, Ed25519 countersignature over ``context || body``,
    body layout and partition constraints, chip ID bound to the countersigning key, and (only when ``k_tel`` is
    given) the silicon HMAC tag."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    R = _contracts()
    try:
        R.check_envelope(doc)
        body = bytes.fromhex(doc["body_hex"])
        pub = bytes.fromhex(doc["attest_public_hex"])
        try:
            Ed25519PublicKey.from_public_bytes(pub).verify(bytes.fromhex(doc["countersignature_hex"]),
                                                           R.signed_message(body))
        except (InvalidSignature, ValueError) as e:
            raise ReceiptError("receipt countersignature invalid") from e
        fields = R.decode_body(body)
        R.check_device_binding(fields, pub)
    except R.ContractError as e:
        raise ReceiptError(str(e)) from e
    if k_tel is not None:
        if "tag_hex" not in doc:
            raise ReceiptError("a K_tel was given but the receipt carries no silicon tag")
        if not R.tag_ok(k_tel, body, bytes.fromhex(doc["tag_hex"])):
            raise ReceiptError("silicon MAC (K_tel) does not match the receipt body")
    return Reading(tag_checked=k_tel is not None, **fields)


def load(path: str | Path, k_tel: bytes | None = None) -> Reading:
    return verify(json.loads(Path(path).read_text(encoding="utf-8")), k_tel)


def delta(older: Reading, newer: Reading) -> dict:
    """Cycles between two consecutive receipts of one chip. The meters are cumulative and monotonic; a different
    chip, a sequence number that does not increase, or a meter that decreases is refused (replay or tampering)."""
    if older.chip_id != newer.chip_id:
        raise ReceiptError("receipts from different chips")
    if newer.receipt_seq <= older.receipt_seq:
        raise ReceiptError("receipt sequence did not increase (replay or reorder)")
    pairs = [*zip(older.active_cycles, newer.active_cycles),
             (older.whole_chip_idle_cycles, newer.whole_chip_idle_cycles),
             (older.stalled_cycles, newer.stalled_cycles), (older.total_cycles, newer.total_cycles)]
    if any(b < a for a, b in pairs):
        raise ReceiptError("a hardware meter decreased between receipts")
    return {"chip_id": newer.chip_id.hex(), "authorization_id": newer.authorization_id,
            "receipt_seq": [older.receipt_seq, newer.receipt_seq],
            "active_cycles": [b - a for a, b in zip(older.active_cycles, newer.active_cycles)],
            "whole_chip_idle_cycles": newer.whole_chip_idle_cycles - older.whole_chip_idle_cycles,
            "stalled_cycles": newer.stalled_cycles - older.stalled_cycles,
            "total_cycles": newer.total_cycles - older.total_cycles,
            "same_checkpoint": older.ckpt_epoch == newer.ckpt_epoch and older.ckpt_digest == newer.ckpt_digest,
            "tag_checked": older.tag_checked and newer.tag_checked}
