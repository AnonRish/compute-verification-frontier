# benchmarks/: adapters and tools for external compute-verification benchmarks

Everything here is new code. It reads `packages/` (the `closure` CLI as a subprocess, and `closure.timechannel` /
`closure.sim` as read-only imports in the evaluation) and never edits it. No file pinned by
`evidence/track4_hw/FREEZE_v4.json` is touched. Nothing here has run on a GPU. Results and logs are in
`evidence/benchmarks/`.

| Folder | Target | State | Tag of its numbers |
|---|---|---|---|
| `verifier_challenge/` | The Verifier Challenge (verifierchallenge.org): `inspector.py`, `auditor_triage.py`, `edge_envelope.py`, `PROTOCOL_BREAKS.md`. The challenge's own track rules and submission format were **not read** for this phase; the tools target the checks named in the request | **Draft**: the tools run, with TPR/FPR measured on a labelled corpus that is synthetic (simulated trials, the trace model, generated ledgers and traffic) apart from 6 committed T4 bundles. The I6 false-positive rate after its fix is in-sample (see `PROTOCOL_BREAKS.md`) | `[MEASURED_CPU]` runs over `[SIMULATED_ONLY]` data and committed T4 bundles |
| `verification_arena/` | VerificationArena (`sg-ai-safety-hub/verification-arena`) | Blue: a CPU protocol reference. Red: a workload in the arena's interface. H200 script **not run** | `[MEASURED_CPU]` hash counts; no slowdown or overhead is claimed |
| `inference_proofs/` | Inference Proofs (`OpenLabAIVerification/inference-proofs`), Level 1 GPT-2 rung | A transparent prover and verifier for GPT-2 at 512 + 512 tokens, on a CPU. **Not zero-knowledge, and not submitted**: no image is built | real proofs of GPT-2, and the benchmark's own checks on a tiny twin ([evidence](../evidence/phase4_cvfgpt2/README.md)) |

Test commands (CPU only, a few seconds each):

    python -m pytest -q benchmarks/verifier_challenge/tests
    python -m pytest -q benchmarks/verification_arena/tests
    python -m pytest -q benchmarks/inference_proofs/systems/cvf-gpt2/tests
