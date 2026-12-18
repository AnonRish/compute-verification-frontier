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
| `cvf_contracts/sain.py`, `schemas/sain/sain_receipt.schema.json` | SAIN Plan Steps 1-4 as a hash-linked receipt chain: per step, the mechanisms the plan names, each marked covert or overt and carrying an evidence tag; `defection_report` separates what makes covert defection detectable from what makes overt defection costly | new; D. Krueger, *The SAIN Plan* (Evitable, Dec 2026) pp. 4-8 |
| `cvf_contracts/census.py` | supply-chain census: one interval estimate from several sources (or the sources that disagree), declaration checks, and the tit-for-tat escrow ledger of SAIN p. 8 (W1-W4) | new; SAIN pp. 5, 7-8 |
| `cvf_contracts/regime.py` | moratorium versus regulation, monitored or on inference-only chips with white-listed models: what each must verify, the cheapest violation route, the rounds of checking needed for a given confidence, and what the inference-only case assumes | new; SAIN pp. 2, 6-7 |

`checks/PROVENANCE.json` lists every vendored file with upstream path and SHA-256, every local edit
(`checks/controls.upstream.diff`) and everything left out. The tests in `tests/` require the RCP1 copies to stay
identical to the silicon originals.

Run: `python -m pytest -q packages/contracts/tests` (from the workspace root).
