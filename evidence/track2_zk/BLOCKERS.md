# Track 2 (Phase 2A): what was not done, and why

Nothing listed here was stubbed, faked or reported as passing. Anything that did not run is marked NOT RUN.

| # | Item asked for | State | Why |
|---|---|---|---|
| B1 | HBM/GPU port of the DRSample+BRG memory-exhaustion probes (latency, proof bytes and slowdown on an accelerator) | NOT RUN | No GPU is visible here: `nvidia-smi` is absent on Windows and in WSL2, there are no `/dev/nvidia*` nodes, and `torch.cuda.is_available()` is False (`evidence/ENVIRONMENT.json`, `evidence/BLOCKER.md`). Modal is not installed. Every pebbling number in `README.md` section 6 is `[MEASURED_CPU:Intel64 Family 6 Model 186:6880328]`, a CPU measurement of Windows processes. No HBM or GPU figure exists here, and nothing is extrapolated to HBM. |
| B2 | Lean-proved RMSNorm, SiLU (full precision), softmax, folded sumcheck, Circle-STARK | NOT DONE | Phase 2A proves one component: the hard-SiLU (h-swish) lookup on Q8.8 codes against a public 2^16-row table, plus a model of cp_verify's lookup tie. The other components have no Lean code here. |
| B3 | A theorem about FlashProve's C++ `cp_verify` | NOT POSSIBLE in this phase | Our Lean theorems are about our Lean model of the check equations (`CpTie.lean`) and about our own executable's decision (`Verifier.lean`). The C++ verifier is only tested against the model. FlashProve's own docs say the same of their Lean verifier and the C++ one (README, "Scope"). |
| B4 | P2 (precision change, prover side) | NOT APPLICABLE | The model is one U16 table of Q8.8 codes at one precision. The harness raises `checks.controls.NotApplicable` with that reason. |
| B5 | BRG overlay checked against the paper | NOT DONE | The DRSample+BRG overlay is our reading of ePrint 2018/944. The paper's text was not available to check it in this run (`packages/zk-research/crates/pebbling/PROVENANCE.md`). |
| B6 | Licence for the ported lines of DRSample parent sampling: about 25 lines of `uniform` and `drs_parents`, plus the 7-line `tagged` helper, which was found to be ported too after the first commit | OPEN | poc-memory-exhaustion has no licence file at `ad5a14a` (`crates/pebbling/PROVENANCE.md`). The orchestrator should decide. |

## Updates

| Date | Item | New state | Detail |
|---|---|---|---|
| 2026-12-03 | B6 | RESOLVED at HEAD | At the user's request, the ported `uniform`, `tagged` and `drs_parents` were removed. They were replaced by new code written from the statement of Algorithm 1: `WordStream`, `drs_long_edge` and `drs_parents`, with a different sampling construction. This is a rewrite by someone who had read the port, not a clean room. The ported lines are still in git history before the rewrite commit. The paper's PDF returned HTTP 403 from eprint.iacr.org and from dl.acm.org, so the rule was not re-read against the paper (see B5 for the same limit). See `crates/pebbling/PROVENANCE.md` and `housekeeping/README.md`. |
