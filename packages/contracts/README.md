# packages/contracts

Zero-heavy-dependency wire contracts shared by `packages/pilot` and `packages/silicon` (runtime: Python stdlib only;
tests also use `pytest`, `jsonschema`, `pyyaml`).

| Path | What | Source |
|---|---|---|
| `schemas/vcad_hw_telemetry/rcp1_layout.json` | `RCP1` receipt body layout (verbatim copy of the silicon spec entry) + device binding | `ai-hardware-governance@25eaacc` `specs/protocol_schema.json` `/messages/RCP1` |
| `schemas/vcad_hw_telemetry/rcp1_receipt.schema.json` | signed-receipt envelope (body, silicon HMAC tag, Ed25519 countersignature, attestation key) | new (this workspace) |
| `golden/vcad_hw_telemetry/rcp1_receipt.golden.json` | golden receipt, `[SIMULATED_ONLY]` Python-reference vector | `ai-hardware-governance@25eaacc` `specs/golden/annexc_vectors.json` |
| `cvf_contracts/rcp1.py` | stdlib envelope check, body decode, MAC check, device binding | new |
| `cvf_contracts/redact.py` | stdlib redaction of the repository root, home folders, host and user names before anything is written into an artifact (`OPSEC_NOTES.md`) | new |
| `schemas/iproofs/` | `claim/1` (Claim Card), `controls/1`, `controls-seed/1`, `controls-part/1`, `manifest/1`, `quantity/1` + upstream examples | `inference-proofs@25769c4` `schema/` (Apache-2.0) |
| `spec/inference-proofs/rfcs/` | RFC-0002, 0004, 0007, 0012 texts | `inference-proofs@25769c4` `rfcs/` (CC BY 4.0) |
| `checks/` | RFC-0008 negative controls C1-C8, P1-P2 (`controls.py`, `errors.py`, spec text) | `inference-proofs@25769c4` `harness/src/iproofs/` |

`checks/PROVENANCE.json` lists every vendored file with upstream path and SHA-256, every local edit
(`checks/controls.upstream.diff`) and everything left out. The tests in `tests/` require the RCP1 copies to stay
identical to the silicon originals.

Run: `python -m pytest -q packages/contracts/tests` (from the workspace root).
