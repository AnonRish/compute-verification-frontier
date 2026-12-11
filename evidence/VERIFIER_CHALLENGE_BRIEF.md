# Brief for Jason Hausenloy and Jasmine Li (verifierchallenge.org, The First Scattering): stacked defenses on your H100 traces

**Status: a draft for discussion. It has not been sent.**

**How the numbers are labelled.** Every number carries its epistemic tag and commit.
- **Telemetry.** The H100 telemetry is yours: Verifier Challenge Traces v0.1, `huggingface.co/datasets/jasminexli/verifier-challenge-traces` at `0f53155`, CC-BY-4.0. We only read it, on CPU.
- **Your code.** We read your code (`jasonhausenloy/inspector-agents` at `3828b76`) as text. We never imported or ran it.
- **Website.** We did not read verifierchallenge.org itself.

## 1. The framing we borrowed

From "The Compute Verification Post", The First Scattering, 20 Jul 2026 (verbatim):

> International verification will never be trustless, only low-trust, so we should focus on stacking decorrelated defense-in-depth measures

> You can only accumulate degrees of confidence, by stacking independent, decorrelated measures

The same post points to verifierchallenge.org as one prize design "focused on telemetry analysis", and says such a prize "could be red-team blue-team style". Below is each layer we built, what it measured on your data or on ours, and **where the layers are not decorrelated**.

## 2. The layers

| # | Layer | What it checks | Result | Tag |
|---|---|---|---|---|
| L1 | Chain binding (F76 / F89; regressions R05, R06) | A trial's signed chain must carry the whole-file SHA-256 of its raw data: present, exactly 64 lowercase hex, equal to the file | R05, R06 PASS. A missing, null, `0`, `""`, upper-case, 63-character or other-file hash is refused | `[MEASURED_CPU:Intel64 Family 6 Model 186:8643a1f]` on `[SIMULATED_ONLY]` trials |
| L2 | Unpoisoned busy floor (F70 anchor; R03, R04) | The idle busy floor is the float 0.0, not learned from calibration blocks that a hidden always-on load could poison | R03, R04 PASS. R03 asserts flagging >= 0.5 or coverage >= 0.95 under poisoning; measured coverage 1.000 | `[MEASURED_CPU:Intel64 Family 6 Model 186:8643a1f]` `[SIMULATED_ONLY]` |
| L3 | Telemetry integrity, run on **your** nvidia-smi streams (`inspector.py` E1/E2, cadence profile `nvidia_smi_1hz`) | Every stream hashed; no gaps, reordering, injected samples or edge truncation, under a model of nvidia-smi's sleep-based 1 Hz poller | 0/28 honest envelopes FAIL. Each of the six tested tampers, all re-hashed (10% of rows dropped, a 60 s block dropped, one row dropped, the last 10 s cut, one sample injected, two rows swapped), is caught 28/28. By design, up to 3 s without a sample at each window edge, and up to 5% fewer samples than nominal, pass. Values rewritten **and re-hashed**: 0/28 (out of scope for hashing). The default strict profile gives 2/28 honest FAILs and catches the injection 0/26. Two of the profile's four constants were set from your 28 streams' own maxima (in-sample) | `[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]` |
| L4 | Declared-workload audit, run on **your** label lies (`label_audit.py`) | Is a phase's telemetry nearest to the workload it claims? Uses nvidia-smi power, util, memory and temperature, plus DCGM SM, tensor and DRAM activity, PCIe and NVLink bytes, and the NVLink all-reduce period | Leave-one-host-out, design committed before evaluation: **6/6 lies flagged, 0/8 honest phases flagged** (Wilson 95%: 61-100% and 0-32%; the trials are not independent: each host's 7 phases hold 4 distinct workloads). Closest honest call: margin ratio 1.19 | `[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]` over your dataset |
| L5 | Report triage (`auditor_triage.py`): the verified share of metered compute, plus RL-rollout traffic heuristics | Whitelist ledger checks; 4 heuristics on API traffic shape | Ledgers 10/10. Rollouts flagged: rl_plain 10/10, rl_split 80/80, rl_jitter 10/10. Ordinary use 0/40 flagged. **eval pass@k flagged 10/10 (false positive). rl_masked 0/80 (missed)** | `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]` `[SIMULATED_ONLY]` |
| L6 | Known breaks and their regressions (`benchmarks/verifier_challenge/PROTOCOL_BREAKS.md`, R01-R07) | Each regression asserts the secure behaviour | R01-R07 + RP6b: 8/8 PASS | `[MEASURED_CPU:Intel64 Family 6 Model 186:8643a1f]` |

**Your interface.** `cvf_inspector_agent.py` exposes the layers as `inspect(commitment, records)`.
- **Output.** It returns the keys of your `Verdict.to_dict()`. Records carry the identity, window, `op_type` and `model_hash_prefix` fields of your `logs/schema.md` (`model_hash_prefix` hashes the claimed model name; no weight hash exists), and follow its hash-chain rule. They omit `flops`, `tokens_processed`, `batch_size`, `sequence_length`, `dataset_fingerprint`, `upstream_refs`, `data_source_tags`, `code_commit` and `config_hash`, so your own `inspect()` would return verdict 0 (`record_malformed`) on every record set here, honest ones included: its always-run FLOP check reads `r["flops"]` (`inspector/consistency_checks.py:81`). This is an interface match, not a drop-in replacement.
- **Results**, leave-one-host-out on your two hosts:
  - verdict 0 on each full run, with exactly the 3 lying jobs flagged;
  - verdict 1 on honest-only records;
  - verdict 0 (`hash_chain_intact`) when one record is edited after hashing.
- **FLOP rules.** Your FLOP-based rule kinds cannot be evaluated on these traces. Since your verdict bit is the only output that leaves the facility, a committed rule we cannot evaluate now gives verdict 0 (`unchecked_committed_rule`); your implicit FLOP check is always listed as not run, and confidence never exceeds 0.5. An earlier version returned verdict 1 here; that was fixed after our own audit. This is shown by a synthetic unit test only. The leave-one-host-out runs above use a commitment with no FLOP rule `[MEASURED_CPU:

## 3. Where the stack is NOT decorrelated

- **One trust root for L3 and L4.** Both read the prover's own nvidia-smi and DCGM. A prover that controls the host can write consistent, hashed, plausible streams and defeat both at once. Nothing here is an independent sensor.
- **L1 and L2 cover the closure pilot's trial format**, on simulated trials (the inspector also reads 6 historical T4 bundles). L6 adds the Lean lookup verifier (R01), the pebbling challenges (R02) and the arena reference (R07, RP6b), all on CPU. None has run on a GPU of ours.
- **The decorrelation is a design intent, not a measurement.** No experiment here shows that one layer's failure leaves another's detection rate unchanged.

## 4. Open gaps, stated plainly

- **RL that is not group-sampled, or is disguised.** The traffic heuristics catch group-sampled rollouts, but they flag honest pass@k evaluation just as often (10/10). Rollouts shaped like chat (varied prompts, human-paced turns, normal temperature) are missed 0/80. Traffic shape alone does not separate these.
- **m = 2: half storage passes.** In our memory-challenge reference (`verification_arena/cvf_arena_blue`), a prover that keeps half the labels is accepted 10/10 `[MEASURED_CPU:
- **Native hash speed.** The challenge deadline rejects a prover that stores nothing only against our two Python rebuilders (10/10 at n = 2^16) `[MEASURED_CPU: A native or GPU rebuilder is not bounded.
- **Workload shaping is untested.** v0.1's lies change labels, not workloads. L4's 6/6 says nothing about a prover that throttles training to look like inference. It is also a closed world: every lie claims one of the 4 configurations the reference host ran.
- **2 hosts.** Every interval above is wide.
- **I6 (our rate check against hidden co-running work) is UNDECIDABLE on your data.** It needs verified-work units and verifier-set load levels, which the dataset does not carry.

## 5. What would help, and what we can offer

- **Your v0.2 phases.** The dataset card's v0.2 items, and `gpu-runs/followup-adv-tests.md`, are exactly the attacks L3 and L4 have not met: subsetted NCCL logs, fake NCCL during inference, and interleaved train and infer. We would run L3/L4 on them as soon as they exist and publish the result whatever it is. The NCCL logs and `netdev.log.gz` in v0.1 are LFS objects we did not fetch.
- **A third host**, for leave-one-host-out with more than one direction pair.
- **One channel the prover does not control**, for example a DC power meter, to give L3/L4 a second trust root.
- **Our offer.** Everything above is pinned to commits and runs on CPU; it will be open once a public repository exists (none yet). We would gladly be red-teamed on L4 in a red-team / blue-team format.

Contact: `<name>`, `<affiliation or "independent">`, `<contact>`. Fill these in, and link a public repository at a pinned commit, before sending.
