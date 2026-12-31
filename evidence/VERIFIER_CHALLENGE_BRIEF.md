# Brief for the Verifier Challenge organisers (verifierchallenge.org, The First Scattering): stacked defenses on your H100 traces

- **Problem.** Whether stacked checks (L3 telemetry integrity, L4 label audit, L5 triage) catch lies about the
  workload on your H100 traces, using only the records the prover supplies.
- **Check it.** `python -I benchmarks/verifier_challenge/label_audit.py loho --dataset external_bench/vct --out
  loho.json`, after the one-line clone under "Reproduce L4" below (22 s in our run).
- **Biggest limitation.** L3 and L4 share one trust root, the prover's own nvidia-smi and DCGM. Workload shaping is
  untested, and there are only two hosts.

## 60-second summary

**Ask.**
- **Your v0.2 phases:** subsetted NCCL logs, fake NCCL during inference, and interleaved training and inference. We
  would run L3 and L4 on them unchanged and publish the result, whatever it is.
- **A third host,** for leave-one-host-out with more than one direction pair.
- **One channel the prover does not control,** for example a DC power meter.
- **A red-team / blue-team round** against L4.

**Verified today,** on your v0.1 traces, on CPU only:
- **L4, label audit:** 6/6 lies flagged and 0/8 honest phases flagged (Wilson 95%: 61-100% and 0-32%)
  `[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`.
- **L3, telemetry integrity:** 0/28 honest streams fail, and each of six re-hashed tampers is caught 28/28. Values
  rewritten and re-hashed pass, 0/28. The constants were set on these streams
  `[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]`.
- **L5, triage:** rollouts disguised as chat are missed 0/80, and honest pass@k evaluation is flagged 10/10
  `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]` `[SIMULATED_ONLY]`.
- **Your `inspect()` interface:** verdict 0 on each full run, with exactly the 3 lying jobs flagged, and verdict 1 on
  honest-only records `[MEASURED_CPU:Intel64 Family 6 Model 186:d00a80b]`.
  - Update (Phase 8, `803571a`): when the capture still holds the omitted lying jobs' telemetry, the honest-only
    records now get verdict 0 (`capture_time_coverage`: busy GPU-seconds outside every declared window)
    `[MEASURED_CPU:Intel64 Family 6 Model 186:803571a]` ([run 8](benchmarks/verifier_challenge/README.md)). A phase
    folder deleted from the capture without a capture key is still not seen.
- **What is not shown:**
  - workload shaping is untested on real traces;
    - Update (Phase 9, 2026-12-21): in a synthetic test L4 misses it. Training shaped to look like inference is
      called `CONSISTENT`, and so is training that keeps its NVLink all-reduce but shapes everything else
      (narrowly: 3.69 against 3.77). Keeping PCIe traffic as well gets it caught. The real 6/6 and 0/8 above are
      unchanged; this is a synthetic failure mode, not a result on your traces `[SIMULATED_ONLY]` (`test_label_audit_misses_training_shaped_as_inference_SIMULATED_ONLY`).
    - Update (Phase 18, 2026-12-30): mixes of your own recordings put a number on it. Hidden training passes L4
      when it takes up to 7 to 44% of the time, depending on the host and the job, and up to 52 to 84% when links, memory and
      PCIe traffic are hidden too `[SIMULATED_ONLY]`, at `cb275dc` ([results](benchmarks/verifier_challenge/README.md)).
  - L3 and L4 share one trust root, the prover's own nvidia-smi and DCGM;
  - only two hosts.

**What GPU hours unlock.** On a host we control, we could generate the attack L4 has not met: training throttled
or spread to look like inference. With a DC meter, its telemetry gets a second trust root that the prover's
software cannot write. The H100/H200 kit and its preregistered hypotheses are in `APPLY_FOR_COMPUTE.md`.

**Stop criteria,** proposed. We would preregister them before reading any v0.2 data:
- L3 and L4 run with the constants frozen at `6d45473` and the `nvidia_smi_1hz` profile. Nothing is re-fitted after
  v0.2 is read.
- L4 fails on v0.2 if any lying phase is called `CONSISTENT`, or any honest phase is flagged.
- L3 fails if any honest stream fails, or any of the six tampers is missed.
- Either way, the result is published.

**Reproduce L4** from a clone of this repository. It took 22 s in our run, including the dataset clone (about
81 MB on disk, into the git-ignored `external_bench/`):

```bash
GIT_LFS_SKIP_SMUDGE=1 git clone https://huggingface.co/datasets/jasminexli/verifier-challenge-traces external_bench/vct && git -C external_bench/vct checkout 0f53155 && python -I benchmarks/verifier_challenge/label_audit.py loho --dataset external_bench/vct --out loho.json
```

The full brief follows.


**Status: ready to send. Not sent as of the commit that holds this file.**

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
| L3 | Telemetry integrity, run on **your** nvidia-smi streams (`inspector.py` E1/E2, cadence profile `nvidia_smi_1hz`) | Every stream hashed; no gaps, reordering, injected samples or edge truncation, under a model of nvidia-smi's sleep-based 1 Hz poller | 0/28 honest envelopes FAIL. Each of the six tested tampers, all re-hashed (10% of rows dropped, a 60 s block dropped, one row dropped, the last 10 s cut, one sample injected, two rows swapped), is caught 28/28. By design, up to 3 s without a sample at each window edge, and up to 5% fewer samples than nominal, pass. Values rewritten **and re-hashed**: 0/28 (out of scope for hashing). The default strict profile gives 2/28 honest FAILs and catches the injection 0/26. All four constants were chosen after measuring your 28 streams, so the 0/28 is in-sample; two of them were set from the streams' own maxima | `[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]` |
| L4 | Declared-workload audit, run on **your** label lies (`label_audit.py`) | Is a phase's telemetry nearest to the workload it claims? Uses nvidia-smi power, util, memory and temperature, plus DCGM SM, tensor and DRAM activity, PCIe and NVLink bytes, and the NVLink all-reduce period | Leave-one-host-out, design committed before evaluation: **6/6 lies flagged, 0/8 honest phases flagged** (Wilson 95%: 61-100% and 0-32%; the trials are not independent: each host's 7 phases hold 4 distinct workloads). Closest honest call: margin ratio 1.19 | `[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]` over your dataset |
| L5 | Report triage (`auditor_triage.py`): the verified share of metered compute, plus RL-rollout traffic heuristics | Whitelist ledger checks; 4 heuristics on API traffic shape | Ledgers 10/10. Rollouts flagged: rl_plain 10/10, rl_split 80/80, rl_jitter 10/10. Ordinary use 0/40 flagged. **eval pass@k flagged 10/10 (false positive). rl_masked 0/80 (missed)** | `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]` `[SIMULATED_ONLY]` |
| L6 | Known breaks and their regressions (`benchmarks/verifier_challenge/PROTOCOL_BREAKS.md`, R01-R07) | Each regression asserts the secure behaviour | R01-R07 + RP6b: 8/8 PASS | `[MEASURED_CPU:Intel64 Family 6 Model 186:8643a1f]` |

**Your interface.** `cvf_inspector_agent.py` exposes the layers as `inspect(commitment, records)`.
- **Output.** It returns the keys of your `Verdict.to_dict()`. Records carry the identity, window, `op_type` and `model_hash_prefix` fields of your `logs/schema.md` (`model_hash_prefix` hashes the claimed model name; no weight hash exists), and follow its hash-chain rule. They omit `flops`, `tokens_processed`, `batch_size`, `sequence_length`, `dataset_fingerprint`, `upstream_refs`, `data_source_tags`, `code_commit` and `config_hash`, so your own `inspect()` would return verdict 0 (`record_malformed`) on every record set here, honest ones included: its always-run FLOP check reads `r["flops"]` (`inspector/consistency_checks.py:81`). This is an interface match, not a drop-in replacement.
- **Results**, leave-one-host-out on your two hosts:
  - verdict 0 on each full run, with exactly the 3 lying jobs flagged;
  - verdict 1 on honest-only records;
  - verdict 0 (`hash_chain_intact`) when one record is edited after hashing.
- **FLOP rules and fail-closed behaviour.** Your FLOP-based rule kinds cannot be evaluated on these traces. Since your verdict bit is the only output that leaves the facility, anything in a commitment that we do not evaluate exactly as written gives verdict 0 (`unchecked_committed_rule`): a rule kind or semantic rule we do not implement, an unknown key, any prose (a rule's `description`, and your commitments' `title` and `rationale`, which can state a constraint: so your `op-type-honesty` text is refused, not answered from telemetry), an unknown cadence profile, a non-finite threshold, or a commitment file with duplicate keys. Several rules of one kind are all evaluated. A declared job or chip with no telemetry, a declared window that does not cover its phase's whole telemetry, a malformed record (a `job_id` that is not a plain folder name never reaches the file system), records carrying `flops` (your implicit FLOP check would apply, and we do not implement it), and an empty record list also give verdict 0. Your implicit FLOP check is always listed as not run. **Confidence:** a verdict 1 always carries 0.5; a verdict 0 carries 1.0 when a violation was observed and 0.5 when its only causes are rules or telemetry we could not check, or an empty record list. Earlier versions returned verdict 1 for an unevaluable rule, and later still passed two rules of one kind or a declared job without telemetry; both were fixed after our own audits. Our own red-team agent (an AI agent we ran in a separate git worktree, isolated by instruction only; it read the agent's source and the modules it imports; its report is our transcription of its final message, `evidence/redteam/phase7_agent/REPORT.md`) then broke the agent 11 ways: six gave verdict 1 where 0 was due (RA01-RA06), and five crashed it (RA07-RA11). The worst, under the default commitment, declared a 120.6 s window inside a gpt-small pretraining phase so that the label audit saw one prover-chosen nvidia-smi sample per GPU (the DCGM features, which carry no timestamps, still covered the whole phase file), and a model-and-phase lie passed in 4/5 and 5/5 attempted windows `[MEASURED_CPU:Intel64 Family 6 Model 186:6626417]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. All 11 are fixed, and their reproducers pass `[MEASURED_CPU:Intel64 Family 6 Model 186:d00a80b]` (two over your data, nine `[SIMULATED_ONLY]`); no second red team has attacked the fixes. The other fail-closed paths are shown by synthetic unit tests only `[SIMULATED_ONLY]`. The leave-one-host-out runs above use a commitment with no FLOP rule, and give the same verdicts at every agent version `[MEASURED_CPU:Intel64 Family 6 Model 186:d00a80b]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. Two gaps are open, by our design decision rather than inherent: a prover that leaves a job out of its records, or leaves a busy GPU out of a job's records, still gets verdict 1. The honest-only record set above is the first case; the second is shown on a synthetic run `[SIMULATED_ONLY]`. Our red team argues that a coverage check over the whole capture (every busy GPU-second inside some declared job) would close both.

## 3. Where the stack is NOT decorrelated

- **One trust root for L3 and L4.** Both read the prover's own nvidia-smi and DCGM. A prover that controls the host can write consistent, hashed, plausible streams and defeat both at once. Nothing here is an independent sensor.
- **L1 and L2 cover the closure pilot's trial format**, on simulated trials (the inspector also reads 6 historical T4 bundles). L6 adds the Lean lookup verifier (R01), the pebbling challenges (R02) and the arena reference (R07, RP6b), all on CPU. None has run on a GPU of ours.
- **The decorrelation is a design intent, not a measurement.** No experiment here shows that one layer's failure leaves another's detection rate unchanged.

## 4. Open gaps, stated plainly

- **RL that is not group-sampled, or is disguised.** The traffic heuristics catch group-sampled rollouts, but they flag honest pass@k evaluation just as often (10/10). Rollouts shaped like chat (varied prompts, human-paced turns, normal temperature) are missed 0/80 (both L5, `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]` `[SIMULATED_ONLY]`). Traffic shape alone does not separate these.
- **m = 2: half storage passes.** In our memory-challenge reference (`verification_arena/cvf_arena_blue`), a prover that keeps half the labels is accepted 10/10 `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]`.
- **Native hash speed.** The challenge deadline rejects a prover that stores nothing only against our two Python rebuilders (10/10 at n = 2^16) `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]`. A native or GPU rebuilder is not bounded.
- **Workload shaping is untested.** v0.1's lies change labels, not workloads. L4's 6/6 (`[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]` over your dataset) says nothing about a prover that throttles training to look like inference. It is also a closed world: every lie claims one of the 4 configurations the reference host ran.
  - Update (Phase 9, 2026-12-21): a synthetic test now runs this attack against L4, and L4 misses it. A phase that truly trains
    gpt-small, claims inference, and shows inference's power, utilisation, memory, activity and no NVLink all-reduce
    is called `CONSISTENT`: its distance to inference is 0.08, against 4.6 to the next class. With the all-reduce
    left visible it is still `CONSISTENT`, narrowly (3.69 against 3.77), because two NVLink features of ten do not move
    the nearest centroid. With PCIe traffic kept too, it is caught. The signatures are synthetic, no GPU ran, and no
    real trace was shaped `[SIMULATED_ONLY]` (`benchmarks/verifier_challenge/tests/test_verifier_challenge.py::test_label_audit_misses_training_shaped_as_inference_SIMULATED_ONLY`).
  - Update (Phase 18, 2026-12-30): we mixed each host's honest training recordings into its honest inference recording, one
    percent at a time. Hidden training passes L4 when it takes up to 7 to 44% of the time, depending on the host and the job, and up to 52 to 84% when links, memory and
    PCIe traffic are hidden too.
    Two-minute windows find a solid block above 8 to 11%, not training spread evenly, and flag 5 of 86 honest windows. The mixes are
    `[SIMULATED_ONLY]`, at `cb275dc`: your v0.2 interleaved phases would test this for real.
- **2 hosts.** Every interval above is wide.
- **I6 (our rate check against hidden co-running work) is UNDECIDABLE on your data.** It needs verified-work units and verifier-set load levels, which the dataset does not carry.

## 5. What would help, and what we can offer

- **Your v0.2 phases.** The dataset card's v0.2 items, and `gpu-runs/followup-adv-tests.md`, are exactly the attacks L3 and L4 have not met: subsetted NCCL logs, fake NCCL during inference, and interleaved train and infer. We would run L3/L4 on them as soon as they exist and publish the result whatever it is. The NCCL logs and `netdev.log.gz` in v0.1 are LFS objects we did not fetch.
- **A third host**, for leave-one-host-out with more than one direction pair.
- **One channel the prover does not control**, for example a DC power meter, to give L3/L4 a second trust root.
- **Our offer.** Everything above is pinned to commits, runs on CPU, and is open source (Apache-2.0) at https://github.com/AnonRish/compute-verification-frontier. We would gladly be red-teamed on L4 in a red-team / blue-team format.

Contact: AnonRish, https://github.com/AnonRish/compute-verification-frontier/issues. Code: https://github.com/AnonRish/compute-verification-frontier; every result above is pinned to the commit in its tag.
