# Assumptions: cryptography and trust boundaries

This file lists what every check in this repository assumes and cannot prove. It has two parts:
- the cryptography the checks rest on, before and after a quantum computer that can run Shor's algorithm;
- the two trust boundaries that the SAIN Plan (Evitable, Dec 2026, pp. 4 and 6) and the Hardwired Pause paper
  (§3.1.1, §6.2) keep apart: **covert defection** and **overt defection / physical retrofit**;
- which input controls a measurement could check, and which it could not (section 3).

The adversary is the one in [`packages/silicon/THREAT_MODEL_AND_ASSUMPTIONS.md`](packages/silicon/THREAT_MODEL_AND_ASSUMPTIONS.md)
§1: a treaty party acting as the operator, an OC5-class state with root on every host and physical access to the
chips. None of the cryptography below has been audited.

## 1. Cryptographic assumptions

### 1.1 What the repository's own code uses

| Use | Primitive (pinned version) | Where | Rests on | Against a quantum adversary |
|---|---|---|---|---|
| Firmware leases, receipts and quorum tickets | Ed25519 (`ed25519-dalek` 2.2.0); HMAC-SHA256 (`hmac` 0.12.1, `sha2` 0.10.9); HKDF-SHA256 (`hkdf` 0.12.4) | [`packages/silicon/firmware/flexheg/src/crypto.rs`](packages/silicon/firmware/flexheg/src/crypto.rs) | discrete log on edwards25519; HMAC as a PRF | **Ed25519 is broken** (Shor): signatures can be forged. HMAC and HKDF keep about 128-bit security (Grover) |
| VCAD RCP1 receipts: MAC tag and countersignature | HMAC-SHA256 tag, Ed25519 countersignature | [`packages/contracts/cvf_contracts/rcp1.py`](packages/contracts/cvf_contracts/rcp1.py) | as above | the tag holds; the countersignature does not |
| Trial chains, key pinning, treaty quorum and chip authentication; signed reference and capture bundles (TA-REF, Phase 8) | Ed25519 (Python `cryptography`), SHA-256 | [`packages/pilot/src/closure/evidence.py`](packages/pilot/src/closure/evidence.py), [`treaty/quorum.py`](packages/pilot/src/closure/treaty/quorum.py), [`treaty/chipauth.py`](packages/pilot/src/closure/treaty/chipauth.py), [`benchmarks/verifier_challenge/inspector.py`](benchmarks/verifier_challenge/inspector.py), [`cvf_inspector_agent.py`](benchmarks/verifier_challenge/cvf_inspector_agent.py) | discrete log; SHA-256 collision resistance | signatures broken, so a quantum adversary could sign a poisoned reference; the whole-file digests (F76, F89) and a bundle's per-file SHA-256 hold |
| Tap logs, gateway I/O chain, beacon | HMAC-SHA256, SHA-256 hash chains | [`taphash.py`](packages/pilot/src/closure/taphash.py), [`gateway.py`](packages/pilot/src/closure/gateway.py), [`treaty/beacon.py`](packages/pilot/src/closure/treaty/beacon.py) | PRF; collision resistance | hold |
| Arena challenge protocol | Ed25519 session signatures, SHA-256 labels | [`benchmarks/verification_arena/cvf_arena_blue/protocol.py`](benchmarks/verification_arena/cvf_arena_blue/protocol.py), [`kernels/cvf_arena_core.h`](benchmarks/verification_arena/kernels/cvf_arena_core.h) | discrete log; SHA-256 as a random oracle for the labels | signatures broken; the memory-hardness argument is hash-based and holds |
| DRSample+BRG pebbling labels | SHA-256, the crate's own implementation | [`packages/zk-research/crates/pebbling/src/sha256.rs`](packages/zk-research/crates/pebbling/src/sha256.rs) | SHA-256 as a random oracle | holds |
| `cvf-gpt2` polynomial commitment | SHA-256 Merkle tree | [`benchmarks/inference_proofs/systems/cvf-gpt2/cvfgpt2/pcs.py`](benchmarks/inference_proofs/systems/cvf-gpt2/cvfgpt2/pcs.py) | collision resistance | holds: hash-based |
| `zk_vcad` metering commitments and sigma proofs | Pedersen on Ristretto255 (`curve25519-dalek` 4.1.3), Ed25519, SHA-512 transcript (`sha2` 0.10.9). Tag `[PROTOTYPE_CRYPTO_REQUIRES_AUDIT]` | [`packages/silicon/tools/zk_vcad/`](packages/silicon/tools/zk_vcad/) | discrete log for binding; hiding is perfect | **binding is broken** (a quantum prover can open a commitment to another value); hiding still holds |
| Multi-GPU TEE attestation chain | Ed25519 with **simulated** device keys and vendor root | [`packages/silicon/src/hwgov/tee_chain.py`](packages/silicon/src/hwgov/tee_chain.py) | discrete log | broken. It models the protocol only and "does not parse or validate real NVIDIA reports" |

**Proofs carry no cryptographic assumption.**
- `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` results are exact statements about integer arithmetic and real
  analysis: the lookup verifier and the bf16 tables.
- `[SBY_PROVED]` results are about the RTL. In them the MAC is a stub
  ([`formal/stubs/stub_hmac_sha256.sv`](packages/silicon/formal/stubs/stub_hmac_sha256.sv)), so they say nothing
  about HMAC itself.

### 1.2 What the repository does not use, and where those primitives appear

- **NVIDIA device attestation (ECDSA P-384 with SHA-384).** NVIDIA's attestation certificate chain uses P-384 keys
  with `ecdsa-with-SHA384`, as an example GH100 certificate in NVIDIA's OCSP API documentation shows
  (docs.nvidia.com/attestation/api-docs-ocsp). No code here fetches or verifies such a report.
  - The R03 fix's trust assumption TA-BUSY ([`evidence/redteam/RESIDUALS.md`](evidence/redteam/RESIDUALS.md)) names this
    attestation as one way to vouch for the busy counter.
  - If that route is used, the counter reading inherits a **pre-quantum** signature.
- **ECDSA P-256** appears only in a vendored repository: the WebCrypto quorum of
  [`packages/pilot/external/ai-2040-plan-a-toolkit/arbiter.jsx`](packages/pilot/external/ai-2040-plan-a-toolkit/arbiter.jsx).
- **BLAKE3 and SipHash-1-3-128** appear only in
  [`packages/pilot/external/ai-2040-verification/`](packages/pilot/external/ai-2040-verification/): its commitment
  scheme, and its `tap_reader` benchmarks.
- **How the vendored code is used.** No check in this repository imports either vendored repository.
  `closure external` runs their own test suites in their own processes, and `closure coverage` cites them.

### 1.3 The post-quantum position

| Family | Here | After a cryptographically relevant quantum computer |
|---|---|---|
| Signatures: Ed25519 here; P-384 at NVIDIA; P-256 vendored | every receipt, chain, lease and quorum | forgeable. A record signed today is evidence only while its signature scheme stands. A treaty archive would need re-signing or a hash-based anchor before then |
| Discrete-log commitments: Pedersen | `zk_vcad` only, a prototype | binding lost |
| Symmetric: HMAC-SHA256, HKDF-SHA256 | MAC tags, key derivation | about 128-bit security with 256-bit keys |
| Hash-based: SHA-256 chains, Merkle commitments, memory-hard labels | trial digests, `cvf-gpt2`, pebbling, arena | hold, at about 2^85 for generic collisions and 2^128 for preimages. This is the post-quantum path: a hash-based IOP (FRI- or STARK-style) over SHA-256 or BLAKE3 needs no signature |

**Not done.** Nothing here migrates the signatures to ML-DSA (FIPS 204) or SLH-DSA (FIPS 205). Nothing here builds a
hash-based IOP: `cvf-gpt2` commits with a Merkle tree, but its argument is not a full post-quantum proof system.

## 2. Trust boundaries: covert defection and overt defection

The two boundaries are separated in code. In [`packages/contracts/cvf_contracts/sain.py`](packages/contracts/cvf_contracts/sain.py):
- `MECHANISMS` fixes each mechanism's kind, covert or overt;
- `REQUIRES` lists what each SAIN step must carry;
- a receipt cannot relabel a kind, so a step that needs an overt mechanism is never met by covert evidence.

The figure [`docs/assets/covert_overt_matrix-light.svg`](docs/assets/covert_overt_matrix-light.svg) draws that table
with the evidence for each step.

| | Covert defection | Overt defection / physical retrofit |
|---|---|---|
| What the adversary does | stays in the agreement and hides prohibited work: co-running, workload shaping, poisoned calibration, forged telemetry | leaves openly: seizes the chips, removes or retrofits the mechanisms, and resumes training |
| What can stop it | detection while the agreement stands: telemetry, energy and busy-time closure, software and exhaustive attestation, memory-hard challenges, inspection | only delay or physical impossibility: inference-only silicon, tamper-responsive enclosures, decommissioning custody, destruction, international custody. Monitoring alone cannot stop it |
| Trust roots it needs | <ul><li>keys inside the firmware or HSM are not extracted;</li><li>at least one sensor the prover does not control;</li><li>TA-BUSY (the busy counter reads 0 with no kernel running);</li><li>the verifier's own clock and fresh OS-CSPRNG challenges (R02);</li><li>calibration the prover cannot poison (R03, R08)</li></ul> | <ul><li>retrofitting inference-only chips takes longer than the agreement's response time;</li><li>the enclosure detects opening</li></ul> |
| What this repository has | Software checks on CPU and on published traces, every one tagged. **Every telemetry stream used is the prover's own** (nvidia-smi, DCGM, NVML), so a prover with root can forge consistent streams | AWIC inference-only RTL `[SBY_PROVED]` with no silicon; enclosure and board drafts (OpenSCAD, KiCad: `PHYSICAL`); custody and destruction as `POLICY` |
| Known open gaps | <ul><li>co-running with locked clocks: 74.7% coverage against 95% required `[SIMULATED_ONLY]`;</li><li>slope poisoning of the registered H1.4 (R08) `[SIMULATED_ONLY]`;</li><li>half storage (m = 2) passes the arena deadline 10/10;</li><li>rollouts shaped like chat are missed 0/80;</li><li>training beside serving at 25% was flagged in 0 of 170 windows `[MEASURED_CPU_OVER_PUBLIC_HW:zenodo:23521636]`;</li><li>workload shaping on GPUs is untested</li></ul> | <ul><li>no silicon, enclosure or custody procedure has been built or tested;</li><li>the retrofit time is an assumption (`ASSUMES_INFERENCE_ONLY` in `regime.py`), not a measurement</li></ul> |

**How the regime model uses this split.** [`packages/contracts/cvf_contracts/regime.py`](packages/contracts/cvf_contracts/regime.py)
uses "overt" in the SAIN Plan's p. 2 sense: a permitted, declared project.
- **Under a regulation,** a violation inside such a project is caught with the monitoring probability `p_overt`.
- **With inference-only chips** (`regulation_inference_only`), the chip closes that route, not monitoring, so
  `routes()` refuses any `p_overt`. The moratorium's catch rate then holds only under the two assumptions in
  `ASSUMES_INFERENCE_ONLY`: the inference-only gate holds, and nobody retrofits the chips. The second assumption is
  exactly the overt-defection boundary above.
- `cheapest_violation` reports those assumptions next to its answer.

Each number in the table carries its tag and source in
[`evidence/SUBMISSION_DOSSIER.md`](evidence/SUBMISSION_DOSSIER.md),
[`evidence/redteam/RESIDUALS.md`](evidence/redteam/RESIDUALS.md) or
[`evidence/benchmarks/public_h200/README.md`](evidence/benchmarks/public_h200/README.md).

## 3. Input controls: what a measurement can check

California SB 27 (`SB27`) and a December 2026 LessWrong post on input controls (`INPUTS`) discuss two input controls:
a cap on the share of compute used for covered R&D, and a deployment lag. Both sources are cited in
[`packages/silicon/docs/SOURCES.md`](packages/silicon/docs/SOURCES.md). The bill is a draft with blanks, described
here only from secondary sources. Nothing below is a position on it.

| Control | Mechanically verifiable? | What this repository has |
|---|---|---|
| Deployment lag: only weights admitted at least the lag earlier may run | Yes, as a check of the weight hash against the date it was admitted | `DeploymentLagWhitelistCheck` ([`auditor_triage.py`](benchmarks/verifier_challenge/auditor_triage.py)) binds independently metered GPU-seconds to whitelisted weight commitments with pinned evidence, and reports the unverified residual. `weight-diode` ([`packages/pilot/external/weight-diode/`](packages/pilot/external/weight-diode/README.md)) admits weights one way, against an allowlist, and does not record when. With `--lag-days` (Phase 18) the check also wants the weights admitted at least that long before the metered period starts, by an outside record pinned by its SHA-256. It does not judge the record itself, and it ignores a job's own start time. Synthetic ledgers only `[SIMULATED_ONLY]` |
| The total compute that a cap is a share of | Yes, in principle: energy and busy-time closure bound the total work, and memory-hard challenges bound the HBM left for hidden work | The closure pilot (`packages/pilot`, `OPEN_UNTESTED_ON_GPU`), and the pebbling and VerificationArena challenges on CPU, with the open gaps of section 2. Every telemetry stream used is the prover's own |
| Which part is "safety" R&D and which "capabilities" R&D | No: the same kernels serve both, and the split is a statement about purpose, not a physical quantity | Nothing. The label audit checks a workload's class (training or inference) against telemetry, not its purpose |
