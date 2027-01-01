# Pilot discussion brief for the Safe AI Forum (SAIF): checking declared compute use against measurements

- **Problem.** Checking an operator's declared compute use against measurements that the operator cannot rewrite.
- **Check it.** `python -I benchmarks/verifier_challenge/label_audit.py loho --dataset external_bench/vct --out
  loho.json`, after the one-line dataset clone at the end of the summary below (22 s in our run).
- **Biggest limitation.** Every result is from a CPU, and every telemetry stream used is the prover's own
  (nvidia-smi, DCGM). No independent meter has been read, and only two hosts were available.

## 60-second summary

**Ask.** A partner for the four-step pilot in section 5 (nothing is agreed yet):
1. re-run our CPU audits on the public H100 data;
2. red-team the label audit with workload shaping, the evasion of the report's footnote 39;
3. run the frozen v4 kit on one H100 and one H200, bare metal, with a DC-coupled power meter that does not depend
   on the GPU;
4. compare an anonymised ledger excerpt and a meter export with the self-reported allocation.

We need hardware access with an independent meter, a reviewer outside this project, and a named contact.

**Verified today.** These are CPU and formal results only. No GPU run by this project has passed as a whole (section 4).
- **Label audit,** on third-party H100 telemetry, leave-one-host-out: 6/6 label lies flagged, 0/8 honest phases
  flagged `[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]` over
  `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`. Only two hosts, and the lies change labels, not workloads.
- **Telemetry integrity,** on the same 28 nvidia-smi streams: each of six re-hashed tampers is caught 28/28, with 0/28
  honest streams failing. The constants were set on these streams
  `[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]`.
- **Signed trial chains:** 15/15 binding attacks refused, 0/16 honest folders flagged
  `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`.
- **What fails:**
  - with locked clocks, co-running beats the busy-time bound (74.7% coverage against 95%) `[SIMULATED_ONLY]`;
  - a prover storing half the labels passes the memory challenge `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]`;
  - training mixed into inference passes the label audit when it takes up to 7 to 44% of the time, depending on the host and the job, and up to 52 to 84% when links, memory and
    PCIe traffic are hidden too
    (mixes of the real recordings, `[SIMULATED_ONLY]`, at `cb275dc`);
  - every telemetry stream is the prover's own.

**What GPU hours unlock.** About 10 hours per GPU runs the whole kit (`scripts/run_sidechannel_cloud.sh`):
- the first energy and busy-time closure against a meter the prover does not control (H1.5);
- the first measurement of TA-BUSY (does the busy counter read 0 at idle?);
- the time-channel attacks as real hidden loads (H4.1-H4.4);
- GEMM determinism (HD.1-HD.4).

**Stop criteria.** They were fixed before any GPU data existed: `packages/pilot/docs/PREREGISTRATION.md` §3,
`evidence/track4_hw/PREREGISTRATION_v4.md` §5, with the deciding files pinned in `FREEZE_v4.json`.
- **PASS-primary** needs all of:
  - H1.1, calibration valid;
  - H1.2, false alarms at most 3 × alpha on at least 200 null blocks;
  - H1.4, the floor time bound covers the hidden seconds in at least 95% of non-slack hidden blocks;
  - a slack-inflated gap of at most 5%.
- **PASS-stretch** also needs the gap at most 2%. Anything else is **FAIL**, published in full.
- **H1.5** holds if the DC-bus closure gap is at most 1.5 × the NVML gap and the DC-bus false-alarm rate meets H1.2.
- **Runs that decide nothing:** a run not on an H100/H200, or with frozen files changed. No re-run replaces a run.

**Reproduce the H100 label audit** from a clone of this repository. It took 22 s in our run, including the dataset clone (about
81 MB on disk, into the git-ignored `external_bench/`):

```bash
GIT_LFS_SKIP_SMUDGE=1 git clone https://huggingface.co/datasets/jasminexli/verifier-challenge-traces external_bench/vct && git -C external_bench/vct checkout 0f53155 && python -I benchmarks/verifier_challenge/label_audit.py loho --dataset external_bench/vct --out loho.json
```

The full brief follows.


**Status: ready to send. Not sent as of the commit that holds this file.**

**What this version changes.** It supersedes the version at `7f2ce6e`, which is kept in git history.
- **Organisation name corrected.** The earlier version called SAIF "Secure AI Futures". The report cited below lists its corresponding author's affiliation (the cover marks one corresponding author) as "Safe AI Forum" (saif.org).
- **Mapped to the report.** This version maps the work onto the report's own structure.

**How the numbers are labelled.** Every measured or simulated number carries its epistemic tag and the commit it came from. **No number in this brief comes from a GPU run made since the closure pilot was merged into this repository, except the two runs in point 1 of section 4: the memory kernels, another part of this repository, on a Tesla T4. No GPU run of ours has passed as a whole.** GPU telemetry from two sources is used, only read, on CPU: two 2 x H100 hosts captured and published by a third party, the Verifier Challenge Traces v0.1 dataset (`huggingface.co/datasets/jasminexli/verifier-challenge-traces` at `0f53155`); and the 6 committed bundles of the closure pilot's own Tesla T4 shakedowns (runs 3-8, Colab and Kaggle, 8-12 November 2026, NVML only, before the merge), none of which passed.

## 1. The report this brief responds to

**Citation:** S. Shih, Song Y., S. Siddiqui, Lu C., Zhang X., S. Ó hÉigeartaigh et al., *US-China Verification of Frontier AI: Precedents, Approaches, and Paths Forward*. Safe AI Forum, with Peking University, Tsinghua University and others; PDF dated 2026-11-24.
- **How it was read.** The PDF was downloaded from saif.org and its text extracted. Page numbers below are PDF pages. Quotes are verbatim. PDF SHA-256 `fb1a25e2da690f3271749c1c6179ad0b3980c9de16b791131019e298e282b180`, 44 pages. This brief was written from `evidence/` at `6d6ed5d` and corrected after the audits (K66, K71-K75; K84, K85; K95-K97; K99).
- **Not a call to adopt.** The report says its inclusion of mechanisms "should not be read as a recommendation for immediate adoption" (PDF p. 2). This brief does not read it as one.

**How the report is organised.** §5.2 sets out three mechanism paradigms: oversight-based, proof-based and infrastructure-based. §6.2 lists ways to manage trade-offs:
- joint development;
- open-source designs and crowd-sourced stress-testing;
- tabletop exercises and simulations;
- gradual implementation;
- voluntary pilot programmes;
- red teaming;
- neutral intermediaries.

§7 sets priorities.

**The four headings we use for our own work.** The report has **no** sections with these names, so the table shows where each sits in the report.

| Our heading | Closest place in the report | What the report says there (verbatim) |
|---|---|---|
| Compute accounting (our `vcad_hw_telemetry` receipts, the closure pilot) | §5.2 infrastructure-based verification, PDF pp. 25-27; §6.2 simulations, p. 29 | sensors "can distinguish broad categories of activity, such as training versus inference or active versus idle, without accessing proprietary software, model weights, or training data" (p. 26) |
| Declared-workload verification (`label_audit.py`, `auditor_triage.py`) | §5.2 infrastructure-based worked example, p. 27; oversight "record review", p. 22 | "If sensor data shows sustained frontier-scale utilisation that committed logs do not account for, this flags a potential undeclared training run" (p. 27) |
| Inference-only operation / compartmentalisation | **No section.** The report addresses it only through the training-vs-inference distinction above. Its footnote 39 is the caveat | "detecting training runs is a very hard challenge when efficiency is sacrificed to attempt evasion, such as distributing training across a small fraction of compute in patterns that resemble normal inference" (p. 26, fn. 39) |
| Small-scale pilot kit | §6.2 "Pilot programmes with voluntary corporate participation", "Tabletop exercises and verification simulations" and "Red teaming and adversarial testing", pp. 29-30 | "Voluntary pilots involving AI labs or cloud providers can precede or supplement government-to-government verification to generate early, empirical insights about what works in practice." (p. 30) |

The report also asks, in its infrastructure worked example, the question our error rates answer: "What is an acceptable error rate for the algorithms flagging anomalous compute usage patterns?" (p. 27).

## 2. Context: California SB 27 (not enacted; secondary sources only)

**Status of the bill.** SB 27, the "Keeping Human Control of AI Act", was introduced around 7-8 December 2026. It is not enacted, and the draft has blanks. The official bill page returned HTTP 403 and was not read. The dates below are copied, unchanged, from `APPLY_FOR_COMPUTE.md`, which cites the two sources.

**The provisions those sources describe:**
- **April 1, 2027:** a cap on the share of a very large frontier developer's compute used for covered R&D, plus a deployment lag.
- **May 5, 2027:** monthly compute-allocation reports ("frontier visibility reports"). Each covers total compute used for serving customers, for covered safety and security work, for covered R&D and for other activities, including third parties. Each developer chooses and discloses its own methodology.
- **October 1, 2028:** independent verification. Until then the reports are self-reported.

**Update (2026-12-21): the dates checked against the bill text.** All three dates appear in the introduced text as
reproduced at https://humancontrolact.org/text/. That page headers it "Introduced Dec 7, 2026" and "Retrieved
December 8, 2026", and calls it the authoring office's latest known version. The site is run by Encode and Secure AI
Project, not by the Legislature. The official leginfo page it links to still returned HTTP 403, so this is not the
official record. In that text:
- **April 1, 2027:** "Beginning April 1, 2027, a very large frontier developer shall not use more than ____ percent
  of the total computing power" (proposed Bus. & Prof. Code section 22757.22(a)(1)). The same date applies to the
  deployment lag in 22757.22(b). The percentage and the lag are blank.
- **May 5, 2027:** the first frontier visibility report is due "On or before May 5, 2027", then monthly on the fifth
  (proposed 22757.20(a)(1)).
- **October 1, 2028:** "Beginning October 1, 2028, a frontier visibility report shall not be deemed compliant ...
  unless its contents have been verified by an independent verification organization" (proposed 22757.20(a)(2)).
- The bill is introduced, not enacted. Nothing read shows it passed either house.

Neither source mentions hardware-based verification. This brief claims no policy impact, and it is not a legal reading of the bill.

## 3. What the evidence shows today

Each row maps to one of the report's paradigms.

| Paradigm (report §5.2) | Result | Tag |
|---|---|---|
| Infrastructure: do activity signatures match declared workloads? | On real third-party H100 telemetry, leave-one-host-out (calibrate on one host's honest phases, test on the other): **6/6 label lies flagged, 0/8 honest phases flagged** (Wilson 95%: 61-100% and 0-32%). Only 2 hosts, 7 phases each, and not independent trials: each host's 7 phases hold 4 distinct workloads. A closed world: every lie claims a configuration the reference host ran. The lies change labels, not workloads; footnote 39's evasion is **not tested on a real mixed run**. In mixes of the real recordings, hidden training passes when it takes up to 7 to 44% of the time, depending on the host and the job, and up to 52 to 84% when links, memory and PCIe traffic are hidden too `[SIMULATED_ONLY]` ([results](benchmarks/verifier_challenge/README.md)) | `[MEASURED_CPU:Intel64 Family 6 Model 186:6d45473]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]` |
| Infrastructure: is the telemetry complete and unedited? | 28 real nvidia-smi streams, with a cadence model of the 1 Hz poller: 0/28 honest FAIL. Each of the six tested tampers, all re-hashed (10% of rows dropped, a 60 s block dropped, one row dropped, the last 10 s cut, one sample injected, two rows swapped), is caught 28/28. By design, up to 3 s without a sample at each window edge, and up to 5% fewer samples than nominal, pass. Values rewritten and re-hashed are **not** detectable this way (0/28). The default strict profile gives 2/28 honest FAILs and catches the injection 0/26. All four constants were chosen after measuring these 28 streams, so the 0/28 is in-sample; two of them were set from the streams' own maxima | `[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]` |
| Infrastructure: report-level triage | On synthetic ledgers, 10/10 get their expected status. Since Phase 18 the same check can also ask for a deployment lag: weights admitted at least so many days before the metered period starts. On the real H100 hosts, the verified share is 0% by construction (no phase carries verification evidence). Rollouts disguised as chat evade the traffic heuristics (0/80) | `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]` `[SIMULATED_ONLY]`; `[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]` over `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]` |
| Infrastructure: the rate check against hidden co-running work | Held-out, preregistered at `fa6a1d6`: honest false positives 0, 9 and 10 per 1000 at device spreads 0, 2% and 5% (PASS against the rule). Co-run hidden work is detected 0-4/100 once chips differ by 2% | `[MEASURED_CPU:Intel64 Family 6 Model 186:79cda04]` `[SIMULATED_ONLY]` |
| Proof-based: commit, then challenge (the report: "the first step is to commit, then to challenge and verify", p. 23) | Signed trial-folder chains: 15/15 binding attacks refused, 0/16 honest folders flagged. Regressions R01-R07 + RP6b: 8/8 PASS | `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]` / `[MEASURED_CPU:Intel64 Family 6 Model 186:8643a1f]`, on `[SIMULATED_ONLY]` trials plus 6 committed T4 bundles |
| Proof-based: a memory-hard challenge (arena reference) | A prover storing **no** labels misses the deadline 10/10, but only against two Python rebuilders on one CPU at n = 2^16. **A prover storing half the labels (m = 2) passes 10/10.** A native or GPU rebuilder is not bounded | `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]` |
| Hardware | **No hardware pass.** None of the historical Tesla T4 shakedowns (runs 1-8) passed. Nothing from this project has run on an H100 or H200 | `[MEASURED_HW:Tesla T4 (NVML only, spoofable):aeb765c/1437be4/8735b11]` (commits of the pilot's history before its merge into this repository; mapped in `packages/pilot/docs/COMMIT_HISTORY.md`) |

## 4. Disclosures that must accompany any discussion

1. **No GPU run of what this pilot would use, and no GPU pass.** None has been made of the frozen v4 kit or the F89 fix. The closure pilot's GPU runs on record are its eight Tesla T4 shakedowns of 8-12 November 2026, before the merge (section 3, "Hardware"); none passed. Since the merge only the memory kernels of another part of this repository ran on a GPU, twice on a T4 on 25 December 2026: the bytes were right, a GPU test failed in the first run and all three passed in the second, and their timing rule refuses on that card `[MEASURED_HW:Tesla T4:068d993]` `[MEASURED_HW:Tesla T4:f31ba9b]`. The kit refuses to run without a GPU (exit 3) `[MEASURED_CPU:WSL Ubuntu 26.04, Intel64 Family 6 Model 186:bcbf8ed]`. The H100 results above re-analyse someone else's published capture.
2. **All telemetry used is the prover's own.** That means nvidia-smi and DCGM on the measured host, not the independent, jointly designed off-chip sensors the report describes (p. 26). A prover who controls the host can forge consistent streams.
3. **Half storage passes the arena deadline (m = 2).** The memory challenge bounds storage only below about 1/2 to 1/4 of the labels, and only for the pruner measured `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]`.
4. **New-trial signing keys are not pinned.** A foreign re-sign is caught 0/1 without `inspector.py --pin-key`, and 1/1 with it `[MEASURED_CPU:Intel64 Family 6 Model 186:2a5f8c6]`.
5. **Red-team isolation is by instruction only** (AUDIT_REPORT A8). It is not enforced by the OS.
6. **TA-BUSY is unmeasured on any GPU.** It assumes the busy counter reads 0 with no kernel running, and that this reading can be attested.
7. **Locked clocks.** With clocks locked, co-running evades the busy-time bound: pooled coverage 109/146 = 74.7% against the 95% required `[SIMULATED_ONLY]` (code at `ec2cddb`; `track4_timechannel/README.md:69`).
8. **Slope poisoning** still defeats the registered `FREEZE_v4` test (H1.4, in the frozen `link.py`, `trial.py` and
   `criteria.py`). The separate `slope_anchor` check, a secondary analysis outside the pre-registration, closes it in
   simulation only, under the trust assumption TA-SLOPE, which no GPU has measured `[SIMULATED_ONLY]`.
9. **Public repository:** https://github.com/AnonRish/compute-verification-frontier. Every result above is pinned to the commit in its tag.
10. **The Phase 6 red team's results exist only as the builder's transcription.** Its "not broken" rows are statements, not evidence.
11. **Status.** The Canary problems this work targets (P018, P019, P022) remain **Blocked** on hardware.

## 5. A pilot we could run with a partner

This is a proposal; nothing is agreed. It is shaped by the report's §6.2.

1. **Simulation first** ("simulated or virtualised data centre environments", p. 29). The declared-workload audit, the telemetry-integrity checks and the triage run on CPU, and are open source (Apache-2.0) at https://github.com/AnonRish/compute-verification-frontier. A partner can re-run the first two rows of section 3 from the public dataset in minutes (the trace scoring took 87.8 s `[MEASURED_CPU:Intel64 Family 6 Model 186:3a5caf9]`); the other rows re-run from this repository's simulations and committed bundles.
2. **Red teaming** (p. 30: "whether analogue sensors can be spoofed"). We would invite the partner, or a team it nominates, to defeat the label audit with **workload shaping**: training throttled or spread to look like inference (footnote 39). In a synthetic test it already passes the audit `[SIMULATED_ONLY]`; no real trace has been shaped.
3. **A small hardware pilot with an independent meter.** Run the frozen v4 kit on an H100 and an H200, bare metal, with a DC-coupled power meter that is independent of the GPU. This is the first step from prover-side telemetry toward the independent sensors the report describes. Register the kit's signing key with the partner before any data exist. Publish every result, failures included.
4. **Report triage on partner data.** Take an anonymised ledger excerpt and an independent meter export for the same period, and compare the verified share and the unverified residual with the self-reported allocation.

**What we would need:**
- hardware access with an independent meter;
- a reviewer outside this project;
- a named contact.

**What we commit to:**
- pre-register each step;
- keep every run;
- publish the bundles and the analysis whatever they show.

## 6. What this brief does not claim

- Any GPU pass by this project, or that TA-BUSY holds on any GPU.
- That the label audit's 6/6 and 0/8 generalise beyond these 2 hosts, these 4 configurations, or label-only lies.
- That any method here can verify an SB 27 report today, or will by the dates in section 2.
- That the report endorses this work. It is cited for its framework only.
- Any policy impact.

Contact: AnonRish, https://github.com/AnonRish/compute-verification-frontier/issues. Code: https://github.com/AnonRish/compute-verification-frontier; every result above is pinned to the commit in its tag.
