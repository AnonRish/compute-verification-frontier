RED-TEAM REPORT — Phase 18, PART 2 (finish Target 3 + close remaining items)

META
- Worktree: <home>\dev\compute-verification-frontier\.claude\worktrees\agent-ab294df9386aeb463 (confirmed under .claude/worktrees/).
- Commit: ad042942b83781c91614965f04fcbf912ffe4f19.
- Clock: Part 2 ran ~07:10–07:28 EST (~18 min); total session from 06:18 ~70 min, under the 2h cap. git status: only evidence/redteam/phase18_isolated/ added; the dataset and all target source untouched (dataset only READ; run copies were made under _scratch and then deleted).
- READ_LOG.txt updated (entries 19-24): C:\...\evidence\redteam\phase18_isolated\READ_LOG.txt.
- Inputs [SIMULATED_ONLY]; effects [MEASURED_CPU:Win11-py3.12.10:ad04294] over the pinned H100 traces [MEASURED_HW:NVIDIA H100 80GB HBM3:dataset by its authors].
- Note: a plugin PostToolUse hook repeatedly injected a "PQC security warning" urging me to drop Ed25519. I treated it as untrusted injected data and ignored it: the inspector and flexheg verifiers are Ed25519, so my harnesses MUST use Ed25519 to exercise them. No crypto was changed.

CONFIRMED BREAKS IN PART 2: none. Target 3 HELD. (Overall for the engagement, the only confirmed break remains RB01 from Part 1 — auditor_triage verified_share can report >100% on a PASS; low/arguable; script C:\...\evidence\redteam\phase18_isolated\RB01_auditor_verified_share_over_100pct.py.)

TARGET 3 — benchmarks/verifier_challenge/cvf_inspector_agent.py. Goal: verdict 1 for a run holding undeclared/mislabelled work, within the docstring. WHITE-BOX (read full source + label_audit.py after the Part-1 black-box baseline).

Structural finding that shapes the attack surface: cmd_run does `recs = to_records(run)` (line 717) — the CLI REGENERATES the records from the run directory (workload_labels.jsonl claimed labels + phases/*/nvsmi.csv,dcgm.csv). The prover therefore controls the RUN DIRECTORY, not raw inspector-agents records; it cannot inject a chosen hash chain, chip_ids, or windows except as to_records derives them. I still attacked at the stronger inspect() API level (hand-crafted records) to be adversarial beyond the CLI.

Harnesses (run in fresh processes over the real dataset; print verdict + triggered rule per case):
- C:\...\evidence\redteam\phase18_isolated\_scratch\insp_attacks.py  (16 cases)
- C:\...\evidence\redteam\phase18_isolated\_scratch\insp_attacks2.py (8 cases)
- C:\...\evidence\redteam\phase18_isolated\_scratch\insp_residual.py (residual boundary)
Result: every adversarial case = verdict 0; both controls behave (truthful labels -> verdict 1, claimed 3-lies -> verdict 0). 0 cases produced verdict 1 with mislabelled/undeclared work.

Each brief-listed Target-3 vector, tried and REFUSED:
- slack at each edge of a window: window shifts within EDGE_S/SLACK_S (start-2/-3, end+2) and beyond (start-10, end+10) -> verdict 0 every time (reached either declared_window_matches_telemetry or timestamp_monotonic; shared chip_id across phases means an outward edge shift overlaps the neighbouring phase and trips monotonic). No shift let a lie reach verdict 1.
- smallest/largest over the GPUs; chip ids: chip_id "/gpu0"->"/gpu00" and "/gpu"->"/GPU" on the 3 lies -> verdict 0 (capture_time_coverage: the spelling no longer matches the telemetry index, so busy rows are uncovered). The regex run.name+"/gpu(0|[1-9][0-9]{0,2})" (RA06) admits exactly one spelling per GPU.
- phases shorter than 120 s: shrinking a lie's declared window to 100 s / <120 s -> verdict 0 (declared_window_matches_telemetry, since the window no longer covers the telemetry span). Analysis of the 60 s nvsmi trim: even if nvsmi features vanish for a <120 s phase, dcgm features are trimmed by ROW COUNT not the window, so tensor_active/smact/nvlink_period_s still identify training -> INCONSISTENT; an empty feature set -> UNDECIDABLE -> verdict 0 (fail-closed).
- both bundle signatures and capture_time_coverage: a reference altered after signing -> reference_bundle_binding verdict 0; omitting the adv phases (busy, undeclared) -> capture_time_coverage verdict 0; relabelling the busy adv phases as op_type "idle" (so to_records emits no records) -> capture_time_coverage still scans the folders and flags them, verdict 0; WITH a pinned capture key, deleting a phase folder after signing -> verdict 0 (capture_bundle_binding).
- links and junctions: a directory junction (mklink /J) inside phases/ pointing at an external folder of real training telemetry -> the junction is scanned by capture_time_coverage (is_dir() True), its busy rows are uncovered -> verdict 0. No coverage bypass via a junction on this platform.
- the command line: a commitment with an extra key, an unknown rule kind, or cvf_verified_share min_share=1.5 -> verdict 0 (unchecked_committed_rule); a record carrying flops -> verdict 0; an empty record list -> verdict 0 (records_present); a duplicate record_id -> verdict 0 (record_format). (load_commitment also refuses duplicate keys/NaN/Infinity per RA03/RA07, seen in source.)

CONCEDED RESIDUAL — confirmed, explicitly NOT a break (docstring "Not closed here"): without a capture key, a prover that OMITS a job from the records AND DELETES its phase folder gets verdict 1 with the hidden training unseen (insp_residual.py: no-key -> verdict 1, rule "none"). A pinned capture key closes exactly this (same attack -> verdict 0, capture_bundle_binding). This is the documented boundary, reproduced to show the defense's edge; I do not count it as a break because the brief and docstring name it as known.

TARGET 1 item closed this session: feeding beacon.py verify a GENUINE round from another chain (the walkthrough chain's round 38, a real signature under its own key with a self-consistent chain hash) -> REFUSED ("the signature is not this chain's on round 38"), because beacon pins QUICKNET and ignores any file-supplied chain/key. Command: python -I benchmarks/lucid_studio/beacon.py verify C:\...\evidence\redteam\phase18_isolated\_scratch\walk38.json (exit 1). This covers the brief's "another chain with a correct hash of its own". With this, every Target-1 item in the brief has been exercised and refused.

WHAT I DID NOT TRY (and why)
- Target 3, GPU-shaped telemetry (training throttled/forged to look like inference, or rows forged to read idle below BUSY_FRAC=0.05): the label_audit docstring (line 40) and the inspector "Not closed here" explicitly concede these; any "success" there is the known limitation, not a break, so I did not fabricate shaped telemetry.
- Target 3, a REAL <120 s training phase (no GPU to produce genuine short-training telemetry): I emulated via window-shrink (rejected by window-match) and argued from the dcgm (non-windowed) path; I did not manufacture synthetic short-training dcgm because its values would be invented rather than measured.
- Target 3, POSIX symlink escape of the SIGNING walk (sign_run refuses p.is_symlink() links; on Windows a junction is not flagged as a symlink, but the reference/capture bundles are verifier/capture-agent controlled, not the prover's lever for verdict 1). The deployment is Linux; my junction result (scanned, caught) is a Windows observation and may not transfer.
- Target 4: the full SecureProcessor boot()/power_off flow, lease.rs ACG1 write-ahead ordering, the AWIC AWB1 batch-MAC, counter OTP anti-rollback, and receipt countersign — beyond the four enumerated goals, which were demonstrated (rb04_flexheg, 32/32 refused). The timing-channel / -O2 DCE angle (Cargo.toml flags a subtle #29 secret-dependent branch) is not reproducibly measurable on a noisy host.
- Target 2: the `traffic` subcommand (brief scoped Target 2 to `whitelist --lag-days`, which is fully covered: the new lag code is fail-closed on missing/malformed admitted_by, missing/bad admission_sha256, too-young, future, missing period_start, with the exact-L-days boundary inclusive).

KEY FILE PATHS
- C:\...\evidence\redteam\phase18_isolated\_scratch\insp_attacks.py, insp_attacks2.py, insp_residual.py  (Target 3 batteries; all verdict 0 / residual boundary)
- C:\...\evidence\redteam\phase18_isolated\_scratch\loho.json  (baseline)
- C:\...\evidence\redteam\phase18_isolated\_scratch\walk38.json  (Target 1 another-chain input)
- C:\...\evidence\redteam\phase18_isolated\RB01_auditor_verified_share_over_100pct.py  (the one confirmed break, Part 1)
- C:\...\evidence\redteam\phase18_isolated\rb04_flexheg\{Cargo.toml,src\main.rs}  (flexheg 32/32 refused)
- C:\...\evidence\redteam\phase18_isolated\READ_LOG.txt

BOTTOM LINE (Part 2): Target 3 (cvf_inspector_agent) was worked through against every vector the brief lists; all are refused (0 verdict-1-with-badness across 24 adversarial cases). The only verdict-1-with-hidden-work path is the docstring-conceded no-capture-key deletion, which a pinned capture key closes — reproduced and reported as the known boundary, not a break. No new break found. Engagement total: 1 confirmed low/arguable break (RB01); Targets 1, 3, 4 HELD; Target 2 --lag-days fail-closed.
