"""vcad_hw_telemetry ``RCP1`` receipts: envelope check, body decode and silicon MAC check (stdlib only).

Everything is driven by the contract files, not by constants in this module:

* ``schemas/vcad_hw_telemetry/rcp1_receipt.schema.json`` - the signed-receipt envelope (JSON Schema 2020-12;
  :func:`check_envelope` enforces the keywords that schema uses);
* ``schemas/vcad_hw_telemetry/rcp1_layout.json`` - the RCP1 body layout, copied verbatim from the silicon
  ``specs/protocol_schema.json`` (offsets, sizes, types, constraints, signing context, device binding).

The Ed25519 countersignature is not checked here (no crypto dependency in contracts): a consumer verifies it over
:func:`signed_message` with the envelope's ``attest_public_hex`` and then calls :func:`check_device_binding`.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
from functools import lru_cache
from typing import Any

from . import SCHEMAS

LAYOUT_PATH = SCHEMAS / "vcad_hw_telemetry" / "rcp1_layout.json"
ENVELOPE_SCHEMA_PATH = SCHEMAS / "vcad_hw_telemetry" / "rcp1_receipt.schema.json"
_INT = {"u8": 1, "u32": 4, "u64": 8}


class ContractError(ValueError):
    """A document or body does not meet its contract."""


@lru_cache(maxsize=1)
def layout() -> dict[str, Any]:
    return json.loads(LAYOUT_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def envelope_schema() -> dict[str, Any]:
    return json.loads(ENVELOPE_SCHEMA_PATH.read_text(encoding="utf-8"))


def check_envelope(doc: object) -> dict[str, Any]:
    """Validate ``doc`` against the envelope schema (object, required, additionalProperties false, type string,
    const, pattern: the only keywords the schema uses). Returns ``doc``."""
    schema = envelope_schema()
    used = {"$schema", "$id", "title", "description", "type", "additionalProperties", "required", "properties"}
    if set(schema) - used or any(set(p) - {"type", "const", "pattern"} for p in schema["properties"].values()):
        raise ContractError("envelope schema uses keywords this checker does not implement")
    if not isinstance(doc, dict):
        raise ContractError("receipt envelope is not a JSON object")
    if missing := [k for k in schema["required"] if k not in doc]:
        raise ContractError(f"receipt envelope lacks {', '.join(missing)}")
    if schema.get("additionalProperties") is False and (extra := sorted(set(doc) - set(schema["properties"]))):
        raise ContractError(f"receipt envelope has unknown keys {', '.join(extra)}")
    for key, value in doc.items():
        rule = schema["properties"][key]
        if rule.get("type") == "string" and not isinstance(value, str):
            raise ContractError(f"{key} must be a string")
        if "const" in rule and value != rule["const"]:
            raise ContractError(f"{key} must be {rule['const']!r}")
        if "pattern" in rule and not re.search(rule["pattern"], value):
            raise ContractError(f"{key} does not match {rule['pattern']}")
    return doc


def context() -> bytes:
    return layout()["message"]["context"].encode("ascii")


def signed_message(body: bytes) -> bytes:
    """What the device attestation key signs: ``context || body`` (hwgov.wire.sign)."""
    return context() + body


def decode_body(body: bytes) -> dict[str, Any]:
    """Decode an exact RCP1 body (big-endian) and enforce the layout's constraints."""
    msg = layout()["message"]
    if len(body) != msg["size"]:
        raise ContractError(f"RCP1 body is {len(body)} bytes, the layout says {msg['size']}")
    out: dict[str, Any] = {}
    for f in msg["fields"]:
        raw = body[f["offset"]: f["offset"] + f["size"]]
        t = f["type"]
        if t == "magic":
            if raw != f["value"].encode("ascii"):
                raise ContractError(f"bad magic {raw!r}")
            continue
        if t == "bytes":
            out[f["name"]] = raw
        elif t in _INT:
            out[f["name"]] = int.from_bytes(raw, "big")
        elif t == "u64[8]":
            out[f["name"]] = tuple(int.from_bytes(raw[i: i + 8], "big") for i in range(0, 64, 8))
        else:
            raise ContractError(f"field type {t!r} is not in this decoder")
    if sum(out["active_cycles"]) + out["whole_chip_idle_cycles"] > out["total_cycles"]:
        raise ContractError("constraint violated: sum(active_cycles) + whole_chip_idle_cycles <= total_cycles")
    if out["stalled_cycles"] > out["total_cycles"]:
        raise ContractError("constraint violated: stalled_cycles <= total_cycles")
    known = {"sum(active_cycles) + whole_chip_idle_cycles <= total_cycles", "stalled_cycles <= total_cycles"}
    if set(msg.get("constraints", [])) - known:
        raise ContractError("layout lists a constraint this decoder does not enforce")
    return out


def tag_ok(k_tel: bytes, body: bytes, tag: bytes) -> bool:
    """The silicon MAC: HMAC-SHA256(K_tel, body), compared in constant time."""
    return hmac.compare_digest(hmac.new(k_tel, body, hashlib.sha256).digest(), tag)


def device_id_of(attest_public: bytes) -> bytes:
    label = layout()["device_binding"]["label"].encode("ascii")
    return hashlib.sha256(label + attest_public).digest()


def check_device_binding(fields: dict[str, Any], attest_public: bytes) -> None:
    if not hmac.compare_digest(fields["chip_id"], device_id_of(attest_public)):
        raise ContractError("receipt chip_id is not the countersigning key's device ID")
