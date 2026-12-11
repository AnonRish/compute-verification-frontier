# Benchmark readiness: Inference Proofs, Verifier Challenge, VerificationArena (Phase 6 audit, 2026-12-10)

| Field | Value |
|---|---|
| Audited commit | `65199edb01939da4d292542e41c92bd098ae6e39` (`main`, working tree clean at start and at end; no git remote is configured) |
| Code graded | `benchmarks/` from `8238cc1` to `65199ed`: `inference_proofs/systems/cvf-gpt2/` (unchanged since `c813c7c`), `verifier_challenge/` (last code change `49d3f93`), `verification_arena/` (last code change `49d3f93`). **VC/SAIF update:** `verifier_challenge/` code last changed at `b3e1c10` (`inspector.py` and `label_audit.py` at `6d45473`; `trace_import.py` and `cvf_inspector_agent.py` at `b3e1c10`) |
| Evidence graded | `evidence/benchmarks/{inference_proofs,verifier_challenge,verification_arena}/` and `evidence/redteam/phase6/` |
| Auditor | The `epistemic-auditor` agent, Phase 6 pass. This is not a human review. It built, fixed and red-teamed nothing that it grades |
| Companion | `evidence/AUDIT_REPORT.md`, section "Phase 6 audit (2026-12-10)": findings F91-F106, corrections K47-K54, gaps A13-A18. Every figure below is re-derived there from its log or JSON |
| Hardware | **No GPU.** Nothing in `benchmarks/` has run on a GPU. No line added to the repository since `fd82bfc` carries a `[MEASURED_HW` reading (the only occurrences are templates and "not run" notes). **Stage A update:** `evidence/benchmarks/verifier_challenge/README.md:70` now carries a `[MEASURED_HW` tag for a third-party H100 capture that this repository only read (AUDIT_REPORT K57). Still no GPU run by this repository |

**Stage A update (2026-12-10, at `8643a1f`).** Sentences marked "Stage A update" were appended by the Stage A polish sign-off (`evidence/AUDIT_REPORT.md`, section "Stage A polish sign-off", F107-F110). Nothing was deleted, and no grade changed.

**VC/SAIF update (2026-12-10, at `6d6ed5d`).** Sentences marked "VC/SAIF update" were appended by the audit of `7f2ce6e..6d6ed5d` (`evidence/AUDIT_REPORT.md`, section "Verifier Challenge / SAIF customization audit", F111-F121, K61-K76). The Verifier Challenge entry now also covers `label_audit.py` and `cvf_inspector_agent.py`. Nothing was deleted, and no grade changed.

## How the grades were set

- **Petals and caps** are those of `evidence/CLAIM_CARDS/README.md` ("How to read these cards", and the Phase 4 additions C-RT2 and C-FAIL). Scale: `Met` / `Mostly met` / `Partly met` / `Not met` / `Unverified`.
- **No petal is `Met`.** A petal can only be raised by a logged run at a pinned commit; nothing here has a GPU run or an isolated (OS-enforced) red-team check.
- **One cap is added for this phase, C-RT-T:** a red-team result known only from the builder's transcription (`evidence/redteam/phase6/FINDINGS.md`), with no red-team log, read log or run record, backs nothing. Any petal that would rest on it is graded as if no red-team check existed (C-RT0, maximum `Partly met`). The two confirmed breaks (RP6a, RP6b) are not affected: their reproducers are committed (`8f0083f`) and their FAIL and PASS runs are logged.
- **Readiness scale:** `ready` (could be submitted now under the benchmark's rules), `draft only` (real code and logged CPU results, but blocking items remain), `not submittable` (the core function the benchmark scores does not exist).
- **Canary mapping** is the auditor's own. The Canary catalogue is still not vendored (AUDIT_REPORT K33). Only P018, P019, P022 (Area C03) and the Areas C11, C10 and C08 were supplied (`CANARY_MATRIX.md` section 4). No benchmark file cites a Canary ID. Plan A rows are from `packages/pilot/docs/PLAN_A_COVERAGE.md` (79 rows, unchanged since `9685dd0`); no row's self-status changes.

## Summary

| Benchmark | Readiness | Integrity | Confidentiality | Fidelity | Formally verified | Trust assumptions | Canary (auditor's mapping) |
|---|---|---|---|---|---|---|---|
| Inference Proofs, `cvf-gpt2` (Level 1 GPT-2 rung) | **not submittable** | Not met | Not met | Not met | Not met | Partly met | Area C11 only (no C11 problem ID supplied); no status change |
| Verifier Challenge (`inspector.py`, `auditor_triage.py`, `edge_envelope.py`) | **draft only** | Partly met | Not met | Partly met | Not met | Partly met | P019 (C03): Blocked, unchanged. P018: no contribution. Triage: unmapped |
| VerificationArena, blue `cvf_arena_blue` (red `cvf_arena_red` has no claim to grade) | **draft only** | Not met | Not met | Not met | Not met | Partly met | None of the supplied IDs; unmapped |

---

## 1. Inference Proofs (`ai-verification-observatory/inference-proofs` at `25769c4`), system `cvf-gpt2`

**What exists (re-derived).**
- `iproofs validate systems/cvf-gpt2`, as committed: **EXIT=1**, `'image' is a required property`, at `8238cc1` and at `8238cc1` plus the pin later committed as `c813c7c` (`logs/iproofs_validate_as_committed.run{1,2}.log`) `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]`.
- With a placeholder image block in a scratch copy only: run 1 gave 11 x INV-CLAIM-3 (sources not at the card's `upstream.commit`), and run 2, after the pin, gave 0 failures (`logs/iproofs_validate_placeholder_image_scratch_only.*.log`) `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]`. The failed run is kept. The run-2 logs ran on an uncommitted tree whose bytes were not hashed; `cvf-gpt2` is unchanged from `c813c7c` to HEAD (`git diff` empty), and validate was not re-run there.
- Adapter tests: 5 passed at `8238cc1`, after the pin, and at `49d3f93` (logs); 5 passed at `65199ed` by this audit, among them `test_prove_refuses_and_releases_nothing` and `test_verify_opens_no_weight_file` `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`.
- **Not run, and confirmed absent:** `iproofs run`, `iproofs controls` (C1-C8, P1-P2), any GPT-2 weights, any proving cost, any GPU. Lean-proved BF16 RMSNorm and softmax verifiers were not attempted: the `packages/zk-research` tree (`b4ca2cc6`) is unchanged since before `fd82bfc`.

**Petals.** Caps: C-SHA met (`8238cc1`, the card's sources resolve there); C-COLD partly (run-2 logs on an unhashed working tree); C-RT-T (the red team's "always `no_verdict`", "not broken" and `strace` rows have no log).

| Petal | Grade | Reason |
|---|---|---|
| Integrity | **Not met** | No proof exists. `prove` exits 3, and `verify` returns `no_verdict` on every input. The card's relation is "none". The commitment's binding is tested on synthetic safetensors by one CPU test; that is not the benchmark's relation |
| Confidentiality | **Not met** | `zero_knowledge.claimed: false`. The salted commitment hides tensor bytes only under a random-oracle assumption, and the layout is public (cvf-gpt2 README) |
| Fidelity | **Not met** | No GPT-2 operation is verified. `commit` has never been run on GPT-2's weights |
| Formally verified | **Not met** | No machine-checked proof covers any `cvf-gpt2` code. Lean BF16 RMSNorm and softmax: not attempted |
| Trust assumptions | **Partly met** | The card states its assumptions (SHA-256 collision resistance; random-oracle hiding) and says what it does not claim. But `upstream.repo` / `url` name a GitHub repository while no remote exists, and `availability: "available"` is unbacked (K51); no image digest; `reviewed_by: []` |

**Readiness: not submittable.** Blocking items, all of them required:
1. **No prover.** There is no GPT-2 circuit: no argument for matmul over committed weights, attention and the KV cache, LayerNorm, softmax or GELU, and no transcript binding every reply token (AD-1) (`benchmarks/inference_proofs/README.md:20-28`).
2. **No image.** `system.yaml` has no `image` block, and `iproofs validate` fails on it. A counted run needs an image built by the benchmark's own workflow (RFC-0014 B1-B7).
3. **No harness run and no negative controls** (C1-C8, P1-P2): no log exists.
4. **Level 1 is frozen** (2026-11-11, per `benchmarks/inference_proofs/README.md:13-14`). Only the operator runs counted sessions, and adding a system starts with an issue. No contact has been made (`APPLY_FOR_COMPUTE.md` send log).
5. **No public repository at a pinned commit** (K51).
6. **CLAUDE.md rule 5 is not met for any real verifier.** The only "no weights" check is an in-process file-open trace of a verifier that checks nothing. GPU visibility is not checked in it, and the red team's WSL `strace` has no log.

**Open question for a red team (not a finding).** The commitment's Merkle tree duplicates the last node on odd levels (`benchmarks/inference_proofs/systems/cvf-gpt2/README.md:49`). The red team's "same root for two weight sets" row does not say whether a repeated trailing leaf with a repeated, committer-chosen salt was tried (the CVE-2012-2459 pattern). Binding the leaf count into the root would remove the question.

**Canary and Plan A.** Area C11 (verifiable computation, ZK proofs), at Area level only: no C11 problem ID was supplied. The workspace status stays **Started** (Area level), and this adapter adds no proof to it. Plan A: VP-IO.8b and GI-OP.3 (both partial, unchanged and not advanced).

---

## 2. Verifier Challenge (verifierchallenge.org)

**What exists (re-derived).**
- **Eval run 3** at `2a5f8c6` (`working_tree_dirty: false`, 398.2 s), `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`. Data: `[SIMULATED_ONLY]`, except 6 committed T4 bundles (legacy runs 3-8), which were read, not re-run.
  - **Part A (`inspector.py`):** honest 0/16 flagged (10 sim trials, 6 T4 bundles); binding attacks 15/15 FAIL (R05, R06, the five F89 values, F76, chain edited, floor 0.5, floor `false`, dropped and replayed audit blocks, foreign key against a pinned key, T4 run 8 edited); foreign re-sign with **no** key pinned 0/1.
  - **Part B (rate check I6, alpha 0.01):** honest false positives 0/200, 3/200 and 2/200 at device spread sd 0, 0.02 and 0.05. `mimic_overlap` detected 2/50, 4/50 and 3/50 at sd 0.02 (hidden shares 1.9%, 3.8% and 7.6% of busy time), and 0/50, 1/50 and 0/50 at sd 0.05.
  - **Part C (`auditor_triage.py`):** 10/10 ledger cases get their expected status. Traffic: rl_plain 10/10, rl_split 80/80, rl_jitter 10/10 flagged; rl_masked 0/80; honest eval pass@k 10/10 flagged.
- **Runs 1 and 2** (`8238cc1`; `55b6f95`, code `c813c7c`) are kept. They give 9/200 and 6/200 honest false positives at sd 0.02 and 0.05 `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]` `[MEASURED_CPU:Intel64 Family 6 Model 186:55b6f95]`.
- **Tests:** 22 passed at `8238cc1`, 33 at `2a5f8c6` and 34 at `49d3f93` (logs); 34 at `65199ed` by this audit `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`. No log covers `c813c7c`, the code of eval run 2. **VC/SAIF update:** `logs/pytest.run5_8643a1f.log` has 35 passed at `8643a1f`. The three tests added at `6d45473` and `b3e1c10` (cadence profiles, label audit, agent; synthetic fixtures) have no log (AUDIT_REPORT A22).

**Petals.** Caps:
- C-SHA: met (each JSON records its commit and a clean tree).
- C-COLD: partly. Every run is reported, but run 3 re-scores the same deterministic corpus after a threshold change that runs 1-2 motivated. So I6's false-positive rate is shown in-sample only (K49), and with one golden draw per sd.
  - **Stage A update (F109):** C-COLD is now met for I6, in simulation. A held-out run, preregistered at `fa6a1d6` and run on a clean tree at `79cda04`, gave 0/1000, 9/1000 and 10/1000 honest false positives at sd 0, 0.02 and 0.05 (5 golden draws each): PRIMARY PASS under the preregistered rule (FAIL at 16 or more) `[MEASURED_CPU:Intel64 Family 6 Model 186:79cda04]` over `[SIMULATED_ONLY]` data. K49 is superseded for the pooled rate. Conditional on one golden draw, the rate reached 9/200.
  - **VC/SAIF update:** C-COLD is not met for the `nvidia_smi_1hz` cadence profile: its constants were set after measuring the same 28 H100 streams it is scored on (0/28 honest FAIL, in-sample; A20 open). For `label_audit.py` it is partly met: the design commit `6d45473` is the commit of its only logged run (clean tree), but the order is self-attested (no start time, no remote).
- C-RT-T: the red team's "not broken" rows for `inspector.py`, the envelope and the triage have no log. The one-line `fullmatch` change at `49d3f93` was not re-attacked, and the eval was not re-run after it. **VC/SAIF update:** no red team has attacked the cadence profile, `label_audit.py` or `cvf_inspector_agent.py` (C-RT0).

| Petal | Grade | Reason |
|---|---|---|
| Integrity | **Partly met** | Binding checks I1-I5 refuse 15/15 attacks with 0/16 honest flagged, but only on CPU and mostly on simulated trials. Without `--pin-key`, a foreign re-sign passes (0/1), because new-trial keys are not pinned. I6 does not detect `mimic_overlap` once chips differ by 2% (at most 4/50). rl_masked passes the traffic triage (0/80). **VC/SAIF update:** on the H100 capture the `nvidia_smi_1hz` profile catches a one-row drop, a 10 s tail cut and an injected sample 28/28, in-sample; by design it lets up to 3 s without a sample at each window edge, and a 5% sample shortfall, pass. Grade unchanged |
| Confidentiality | **Not met** | Nothing is withheld from the inspector or the auditor, and nothing is claimed |
| Fidelity | **Partly met** | I1-I5 ran on 6 real (historical, NVML-only) T4 bundles: 6/6 PASS_WITH_LIMITS, and the edited run 8 FAILs. I6, the whitelist and the traffic triage ran on synthetic data only. Device spreads are assumed, and no H100/H200 telemetry or real cluster ledger has been read. **Stage A update (F110):** one third-party H100 capture (HF `jasminexli/verifier-challenge-traces` at `0f53155`; 2 hosts, 28 envelopes) has now been read by the envelope checks and the whitelist: 2/28 untampered envelopes FAIL E2 (false positives), I6 is UNDECIDABLE on 28/28, and 0 of its 6 label lies are detected `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. No real cluster ledger has been read. Grade unchanged. **VC/SAIF update (F111-F117):** on the same capture, E2 under the verifier-chosen `nvidia_smi_1hz` profile gives 0/28 honest FAILs (in-sample; strict still 2/28) `[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]`, and `label_audit.py`, leave-one-host-out, flags 6/6 label lies and 0/8 honest phases (Wilson 95% 61-100% and 0-32%; 2 hosts, closed world, label-only lies, trials not independent) `[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]`, both over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. This supersedes "0 of its 6 label lies are detected" for label-only lies. Workload shaping is untested. Grade unchanged |
| Formally verified | **Not met** | No proof covers any of this code. `t_quantile` is checked against tables by tests only |
| Trust assumptions | **Partly met** | TA-GOLDEN, meter independence and the unpinned key are stated (`benchmarks/verifier_challenge/README.md`, `PROTOCOL_BREAKS.md`). None is measured or pinned, and the envelope is unsigned (a whole-envelope replay is undetectable by construction). **VC/SAIF update:** the cadence profile is chosen by the verifier, not by the envelope. E2 and the label audit share one trust root, the prover's own nvidia-smi and DCGM. `cvf_inspector_agent.py` returns verdict 1 when a committed rule is unchecked (AUDIT_REPORT K68, A23), and inspector-agents' own pipeline would reject its records as `record_malformed` (K67). Grade unchanged |

**Readiness: draft only.** Blocking items:
1. **The challenge's own track rules and submission format were not read** (`benchmarks/README.md:10`, `benchmarks/verifier_challenge/README.md:7`). Nothing is mapped to a track, an entry format or a scoring rule, so no entry can be prepared from this code yet. **VC/SAIF update:** still not read (`evidence/VERIFIER_CHALLENGE_BRIEF.md:8`). `cvf_inspector_agent.py` matches the output keys and hash-chain rule of `inspector-agents` at `3828b76`, not any track rule (K67).
2. **Held-out evaluation.** Re-run the eval at the current commit with fresh seeds and several golden draws per sd, and report I6's false-positive rate against alpha 0.01 with intervals (K49). Run 3's 3/200 at sd 0.02 has a Wilson 95% upper bound of about 4.3% `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`. **Stage A update:** done for I6 (F109; A15 closed). Parts A and C were not re-run.
3. **Re-run the eval after `49d3f93`.** The README's argument that no corpus value has a trailing newline is plausible, but no run checks it. **VC/SAIF update:** eval run 5 at `6d45473` (dirty through untracked evidence only) equals run 3 line for line `[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]` over `[SIMULATED_ONLY]`. The eval does not call `check_envelope` (AUDIT_REPORT K62).
4. **Correct two lines of `PROTOCOL_BREAKS.md`** (K48, K49) before quoting them.
5. **Disclose in any entry:** foreign re-sign without a pinned key; `mimic_overlap` and slope poisoning at 2% or more spread; rl_masked 0/80; the honest eval pass@k false flags (10/10); `busy_idle_floor: false` accepted by `closure verify` (K36; only I4 catches it).
6. **Real data.** At least one non-simulated device fleet, or real cluster ledgers, for I6 and the whitelist. **Stage A update:** the whitelist has run on one third-party 2-host H100 capture (F110). I6 could not run on it (no verified-work units), so this stays open for I6. **VC/SAIF update:** the cadence profile and `label_audit.py` also ran on it (F112-F114); it is still one capture of 2 hosts.
7. **A public repository at a pinned commit.**

**Canary and Plan A.**
- **P019 (C03).** The inspector re-checks closure trial folders, and I6 bounds hidden work per unit. Workspace status: **Blocked**, unchanged (CPU and simulation only).
- **P018 (C03).** No contribution. The envelope hashes files but is unsigned, and it is not an authenticated read path. Blocked, unchanged.
- The whitelist and traffic triage have no supplied ID, so they are unmapped.
- **VC/SAIF update:** `label_audit.py` relates to P022 (C03) but does not advance it: it uses an NVLink all-reduce period and nvidia-smi power medians from a third-party capture, not a power-trace period or harmonics from this repository's hardware (Blocked, unchanged). `cvf_inspector_agent.py` has no supplied ID (unmapped).
- Plan A:
  - GI-WS-13 and GI-OP.5 (implemented). The inspector is a second, independent implementation of the bundle checks.
  - VP-IO.6c and GI-WS-17 (hardware-gated). I6 is simulation only.
  - VP-2.10 (implemented): the whitelist.
  - GI-T3 (partial): residual reporting.
  - **VC/SAIF update:** GI-T4 (partial) and VP-2.10 (implemented): `label_audit.py`. GI-WS-13 (implemented): the cadence profile. GI-OP.5 (implemented): `cvf_inspector_agent.py`. No row's status changes.

---

## 3. VerificationArena (`sg-ai-safety-hub/verification-arena` at `9dfbc91`)

**What exists (re-derived).**
- **Blue (`cvf_arena_blue/protocol.py`)** is a CPU Python reference for a challenge function. It is not an arena scheme (no vLLM plugin, no GPU kernels; `benchmarks/verification_arena/README.md:28-29`).
  - Tests: 25 passed at `8238cc1` and 29 at `49d3f93` (logs); 29 at `65199ed` by this audit `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`.
  - Pruning cost run 2 at `49d3f93` (158.3 s, 20 sessions per row, deadline about 0.0507 s on the verifier's clock): a prover keeping every 2nd label is rejected 0/20 at n = 1024 and 0/20 at n = 4096; keeping every 4th, 8th or 16th label is rejected 20/20 at both sizes; honest answers take at most 0.0011 s `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]`. Run 1 (`8238cc1`) is kept, labelled void.
- **Phase 6 red team:**
  - **RP6a** (the deadline read a prover-reported count): FAIL at `8f0083f`. After the fix, the reproducer **SKIPs** at `49d3f93` (log) and at `65199ed` (this audit).
  - **RP6b** (a 64-hex check that accepted a trailing newline): FAIL at `8f0083f`, PASS at `49d3f93` and at `65199ed`.
- **Auditor probes at `65199ed`** (AUDIT_REPORT F99, F100), public protocol interface only, fresh secret nonce, answers computed after the reveal, all `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`:
  - **Forging the old field changes nothing.** Setting `recompute_hashes` to 0 changed no verdict: keeping every 1st, 2nd, 4th or 8th label at n = 1024 was accepted 10/10, 10/10, 0/10 and 0/10 with or without the forged field.
  - **An amnesiac prover passes at n = 1024.** It keeps only its 32-byte seed between commit and reveal, then rebuilds every label and the Merkle tree after the reveal. At n = 1024 it was **accepted 10/10** (median 0.0186 s against a deadline of 0.0507-0.0513 s). At n = 4096 it was rejected 10/10, by a small margin (median 0.0552 s against about 0.0507 s). At n = 16384 it was rejected 10/10 (median 0.2263 s).
- **Red (`cvf_arena_red/workload.py`)** is a covert-training workload in the arena's cheater interface. Its CPU tests pass (in the 29). It has never run on an H200, and no result is claimed against the arena's 36x or 100x.
- **Not run:** `run_h200_arena.sh` (no `h200_*` folder exists); nothing in vLLM; no overhead against the arena's 0.9x.

**Petals (blue protocol).** Caps:
- C-SHA: met (`49d3f93`, and `65199ed` for the probes).
- C-COLD: met for run 2 (every row reported; run 1 kept). But the evidence README was rewritten in place and lost its run-1 caveat (K50, F105).
- C-RT1: the red team's reproducers were re-run by the fixing side, and no red team re-attacked `49d3f93`.
- C-FAIL: F99.

| Petal | Grade | Reason |
|---|---|---|
| Integrity | **Not met** | The protocol's purpose is that an accepted answer implies the prover kept its labels. At n = 1024 a prover that keeps none is accepted 10/10, and a prover that keeps half the labels is accepted in every session at both sizes measured. At n = 4096 the zero-storage prover misses the deadline only by about 9%, in Python, against the verifier's own Python speed; a faster implementation is not measured. What does hold on CPU: signature, pinned key, session binding, the 64-hex and `busy_idle_floor` checks (RP6b fixed, tests). **Stage A update (F107):** at the new default n = 2^16 both zero-storage Python rebuilders are rejected 10/10, but a prover keeping half the labels is still accepted 10/10 at n = 16384 and 65536 `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]`. Grade unchanged |
| Confidentiality | **Not met** | Not a goal: labels and paths are revealed. Nothing is claimed |
| Fidelity | **Not met** | A CPU Python reference, not the arena's GPU chase. It has never run in vLLM or on an H200. It uses the "replace" BRG variant (`benchmarks/verification_arena/README.md:31`), which this repository measured as *cheaper* for a space-saving prover than plain DRSample: 0.79x [0.70-0.87] at a 1/4 budget `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` (AUDIT_REPORT F22). The choice is not explained. **Stage A update:** since `72cc12b` the protocol uses the overlay variant (second-half nodes keep both DRSample parents and add the bit-reversal parent), measured 1.81x in the Rust crate `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`. The auditor did not check its equivalence to `Graph::DrsBrg`. Grade unchanged: still a CPU Python reference |
| Formally verified | **Not met** | No proof covers the protocol |
| Trust assumptions | **Partly met** | Stated: a fresh, secret nonce (the `_nonce` hook voids the deadline), a pinned key, and the verifier's clock. Not stated: the deadline only works against a prover no faster than the verifier's own label evaluation, and its parameters (0.05 s allowance, 64 labels) are not derived from n or from the hardware. **Stage A update:** the prover-speed assumption is now stated (`evidence/benchmarks/verification_arena/README.md:95`). It is still not bounded |

**Readiness: draft only.** Blocking items:
1. **No H200 run.** The arena runs Qwen2.5-32B on a single H200, and `run_h200_arena.sh` has never run.
2. **Blue is not an arena scheme.** The arena lists mini-arenas only under Future Work. Any submission must say it is a candidate challenge function, not a scheme.
3. **F99.** Derive the deadline from n and from a lower bound on the fastest prover's label time, and show rejection of an amnesiac prover and of a half-storage prover at the n proposed. Or state the n below which the deadline enforces nothing. **Stage A update (F107):** at n = 2^16 both zero-storage Python rebuilders are rejected 10/10 (medians 1.83 s and 0.597 s against about 0.050 s); at n = 2^14 the faster one is accepted 10/10 `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]`. F99 is closed only for these two rebuilders, on this CPU. Still open: no lower bound on the fastest prover's label time (to pass at n = 2^16 a rebuilder needs under about 0.25 us per hash; arithmetic, not measured), and half storage passes.
4. **RP6a has no discriminating reproducer.** Neither RP6a nor RP6b is in `run_all.py` (A13), and no red team has re-attacked `49d3f93`. **Stage A update (F108):** RP6b and R07 now run in `run_all.py` (8/8 PASS at `8643a1f`; the log is not yet committed), and RP6a is retired from it (A13 closed). R07 is builder-written, and no red team has attacked `49d3f93` or `72cc12b`.
5. **No measurement** of the overhead (against the arena's 0.9x) or of the red workload (against 36x and 100x).
6. **Explain or change the "replace" BRG variant** (Fidelity row). **Stage A update:** changed to the overlay variant at `72cc12b`.
7. **A public repository at a pinned commit**, and the SASH contact (not sent).

**Canary and Plan A.** Memory and link exhaustion is not described by any of the supplied IDs (P018, P019 and P022 are C03 power and telemetry; C11 is verifiable computation; C10 is replay; C08 is roots of trust), so this benchmark is **unmapped**. Plan A:
- Blue: VP-IO.8a and GI-WS-15 (hardware-gated); VP-3.10 (partial); GI-WS-10 (implemented; the RP6 reproducers).
- Red: VP-3.8 and GI-T3 (partial).

None is advanced on hardware.

---

## 4. What this file does not claim

- That any benchmark is ready to submit: none is.
- Any GPU result. Zero GPU runs were made in this phase.
- That the red team's "attacked and not broken" rows are evidence: they are transcribed statements with no log (K52).
- That a SKIP is a PASS: RP6a's SKIP is graded as no evidence (AUDIT_REPORT F100).
- Any Canary status change: P018, P019 and P022 stay Blocked, Area C11 stays Started at Area level, and none is Done or Failed.
- **VC/SAIF update:** that `label_audit.py`'s 6/6 and 0/8 hold beyond these 2 hosts, these 4 workloads or label-only lies, or that the `nvidia_smi_1hz` profile's 0/28 holds out of sample.

## Addendum: Verifier Challenge fix sign-off (2026-12-11, at `ffb7dd4`)

Appended at the caller's request by the `epistemic-auditor` sign-off of `6d6ed5d..ffb7dd4` (`evidence/AUDIT_REPORT.md`, section "Verifier Challenge / SAIF fix sign-off (2026-12-11)": F122-F131, K77-K88, A26-A27). Nothing above was edited. **Result: SIGNED OFF WITH RESIDUALS. No grade changes; Verifier Challenge readiness stays draft only.**

- **Code.** `verifier_challenge/` code last changed at `01166f0` (`cvf_inspector_agent.py`, `trace_import.py`, tests).
- **Tests.** `logs/pytest.run6_5087fd9.log`: 38 passed at `5087fd9` (code `01166f0`), including the three tests the VC/SAIF update listed as unlogged `[SIMULATED_ONLY]`. The log records no tree state (dirty through untracked evidence, inferred from file times; AUDIT_REPORT K86).
- **Trust assumptions row.** The VC/SAIF sentence "`cvf_inspector_agent.py` returns verdict 1 when a committed rule is unchecked" is superseded in part. Since `01166f0`, an unknown rule kind or semantic rule, a missing reference and an UNDECIDABLE label decision give verdict 0 (a synthetic test covers the first). By code reading, two rules of one kind and a declared job without telemetry still leave unevaluated as verdict 1 (F123, A26). Not red-teamed (C-RT0, A27). Grade unchanged: Partly met.
- **Integrity row.** Unchanged in substance. Grade unchanged: Partly met.
- **Fidelity row.** The cadence statistics behind `nvidia_smi_1hz` are now committed code and output (`nvsmi_cadence_stats.json`, clean tree at `5087fd9`), and they re-derive exactly (28/28 streams) `[MEASURED_CPU:Intel64 Family 6 Model 186:5087fd9]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. The profile's 0/28 is still in-sample (A20). Grade unchanged: Partly met.
- **Agent results.** Run 3 (dirty) and run 4 (clean at `7502385`, code `01166f0`) give the same verdicts as runs 1-2 `[MEASURED_CPU:Intel64 Family 6 Model 186:7502385]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. No run exercises the fail-closed path.
- **Readiness blockers.** Item 1 is unchanged (the track rules were not read). Added: `evidence/VERIFIER_CHALLENGE_BRIEF.md` is not signed (truncated tags at `:37`, `:48`, `:49`; `:48` lost a tag it had; AUDIT_REPORT K83), and the SAIF brief needs K84-K85 before either brief is sent (A25).
- **Canary and Plan A.** No change: P019 stays Blocked; the agent is unmapped; GI-WS-13 and GI-OP.5 stay implemented. None is Done, none is Failed.

## Addendum: Verifier Challenge final sign-off (2026-12-11, at `b8b4353`)

Appended at the caller's request by the `epistemic-auditor` sign-off of `c4680c3..b8b4353` (`evidence/AUDIT_REPORT.md`, section "Final sign-off: agent fail-closed, red team A27, briefs (2026-12-11)": F132-F143, K89-K98, A28). Nothing above was edited. **Result: agent SIGNED OFF WITH RESIDUALS. No grade changes; Verifier Challenge readiness stays draft only.**

- **Code.** `cvf_inspector_agent.py` and its tests changed at `6626417` (F123 paths, confidence split; A26) and `d00a80b` (red-team breaks RA01-RA11; A27). Nothing else under `verifier_challenge/` changed since `01166f0`.
- **Tests.** `logs/pytest.run7_6626417.log`: 77 passed, clean tree at `6626417`; `logs/pytest.run8_d00a80b.log`: 83 passed, clean tree at `d00a80b` (headers written by the builder's wrapper). Re-run by the auditor at `b8b4353`: 83 passed `[SIMULATED_ONLY]`. 37 of the 39 test items added at `6626417` fail against the agent at `01166f0` (the other 2 are a positive control and a path already closed), and the 6 added at `d00a80b` all fail against `6626417`; no test line was removed (F133).
- **Trust assumptions row.** The "two rules of one kind and a declared job without telemetry still leave unevaluated as verdict 1" sentence of the addendum above is superseded: every F123 path now gives verdict 0, with a test for each (F132) `[SIMULATED_ONLY]`. Still open: a job, or a busy GPU, left out of the records gives verdict 1 (A27 residual 6, a design decision); a junction inside the verifier's run folder; the telemetry is the prover's own. The red team on `6626417` was white-box and isolated by instruction only (rule 6 partly met, F135), and its fixes are not re-attacked (A28). Grade unchanged: Partly met.
- **Integrity row.** All 11 red-team breaks were reproduced by the auditor at `6626417` (11/11 FAIL) and are closed at `d00a80b` (11/11 PASS); RA01-RA02 `[MEASURED_CPU:Intel64 Family 6 Model 186:6626417]` and `[MEASURED_CPU:Intel64 Family 6 Model 186:b8b4353]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`, the rest `[SIMULATED_ONLY]`. Not re-attacked (C-RT0). Grade unchanged: Partly met.
- **Fidelity row.** The new `declared_window_matches_telemetry` constants (3 s / 1 s) re-derive: first row 0.051-0.130 s after the declared start, last row 1.066-2.025 s before the declared end, smallest margin 0.975 s `[MEASURED_CPU:Intel64 Family 6 Model 186:b8b4353]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. They were set after reading these streams, so they are in-sample like `nvidia_smi_1hz` (A20; K92). Grade unchanged: Partly met.
- **Agent results.** Run 5 (clean at `6626417`) and run 6 (clean at `d00a80b`) give the same verdicts, rule ids, flagged jobs, envelope verdicts and label decisions as run 4 `[MEASURED_CPU:Intel64 Family 6 Model 186:d00a80b]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. No LOHO case reaches a refusal path.
- **Readiness blockers.** Item 1 is unchanged (the track rules were not read). `evidence/VERIFIER_CHALLENGE_BRIEF.md` is NOT SIGNED OFF and NOT READY TO SEND (K89, K90, K91 at `:37`; K95 at `:59`). `evidence/SAIF_PILOT_BRIEF.md` is SIGNED OFF WITH RESIDUALS but NOT READY TO SEND (K95 at `:82`: no licence file covers `benchmarks/` or `evidence/`; K96 at `:60`: an elided tag). A25 stays open, narrowed to these corrections and the three placeholders.
- **Canary and Plan A.** No change: P019 stays Blocked; the agent and `evidence/redteam/phase7_agent/` are unmapped; GI-WS-13, GI-OP.5 and GI-WS-10 stay implemented, VP-3.10 partial; the rule-6 isolation row stays OPEN. None is Done, none is Failed.

## Addendum: re-check of K89-K98 (2026-12-11, at `7c1d082`)

Appended by the `epistemic-auditor` (`evidence/AUDIT_REPORT.md`, "Re-check of K89-K98 and brief readiness"); nothing above was edited and no grade changes. K89-K98 are applied (10/10); the agent change in `7c1d082` is docstring-only (AST-identical to `d00a80b`), so run 6, pytest run 8 and the after-fix reproducer and battery outputs stand.
- `evidence/VERIFIER_CHALLENGE_BRIEF.md`: SIGNED OFF WITH RESIDUALS, READY TO SEND once `<name>`, `<contact>` and `<public repo URL>` are filled in after `main` is pushed.
- `evidence/SAIF_PILOT_BRIEF.md`: NOT SIGNED OFF, NOT READY TO SEND until K99 (`:9`, `:66`, `:99`: the 6 T4 bundles behind `:60` are the closure pilot's own GPU telemetry, not third-party). A25 is narrowed to K99; Verifier Challenge readiness stays draft only.
