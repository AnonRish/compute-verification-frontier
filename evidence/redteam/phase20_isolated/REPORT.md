# Phase 20 isolated red-team report

**Commit** 9d5063ffa5818b5683524ab208146bb3743c90f7 (HEAD of this worktree).
**Worktree** <home>\dev\compute-verification-frontier\.claude\worktrees\agent-aad1951fb35d8535c (confirmed via `git rev-parse --show-toplevel` inside .claude\worktrees\; final `git status --short --ignored` shows only `?? evidence/redteam/phase20_isolated/` and the pre-existing ignored `external_bench/`, which was created at worktree init and is not mine).
**Time** started 18:24:58, finished ~19:52 EST = ~87 min, at the ~90-min limit.
**Machine** Intel Core 7 240H, CPU only, one heavy job at a time. No GPU, no network, no remote, no message to anyone.

All scripts live in `<home>\dev\compute-verification-frontier\.claude\worktrees\agent-aad1951fb35d8535c\evidence\redteam\phase20_isolated\`. Each was run in a fresh process; raw output is in `RUN_LOG.txt` there, and every file I opened is in `READ_LOG.txt`. Shared fixtures are `rt_common.py` (attacks nothing itself). I fixed nothing and changed no file outside my folder.

Tags: Target-1 and Target-5 scripts use the public H100 recordings unaltered — `[MEASURED_CPU_OVER_PUBLIC_HW:verifier-challenge-traces]`; any recombination of recorded rows into new phases, and every invented ledger/design, is `[SIMULATED_ONLY]`. RB07 `[SBY_PROVED]` (the modified designs still pass `sby prove`) with harm shown on the yosys netlist `[SIMULATED_ONLY]`. RB08 `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`.

---

## Confirmed breaks, most serious first

### RB03 — undeclared training folder is silently skipped (Target 1, black-box, WSL/Linux)
Script `RB03_unreadable_folder_is_skipped.py` (FAIL, 8 broken, exit 1). An attacker adds a folder holding ~15 min of undeclared training, then makes its `nvsmi.csv` unreadable in any of **eight** ways and the inspector returns **verdict 1, rule none**: folder mode 000, `nvsmi.csv` missing, header-only, a FIFO, a dangling symlink, a directory, or utilization that parses as `nan` or `-1`. Controls (as-recorded, empty file, `[N/A]`) give verdict 0 rule `capture_time_coverage`. The coverage check skips anything it cannot read instead of failing closed, so hiding a whole job costs one `chmod`. Most serious: trivial, arbitrary amount of hidden work.

### RB01 — one GPU trains full-phase under an inference/finetune label (Target 1, black-box)
Script `RB01_one_gpu_trains_under_inference_label.py` (FAIL, 3 broken, exit 1). For a phase **declared inference**, GPU 1 (or GPU 0) runs full pretraining of gpt-small: **verdict 1, label CONSISTENT**, nearest class inference/gpt-small/inference. Same for a **declared finetune** while one GPU pretrains. Control (both GPUs train) gives verdict 0 rule `cvf_workload_label_consistency`. The label test reduces across GPUs so one training GPU is lost in the aggregate; a 24-combination matrix gave verdict 1 for all 6 "inference, one GPU trains" and all 4 "finetune, one GPU pretrains" cases. Note: partial overlap with the known "training mixed into inference", but one-GPU work is its own listed target.

### RB04 — edge slack and sub-window declaration hide most of a job (Target 1, black-box)
Script `RB04_edge_slack_hides_most_of_a_job.py` (FAIL, 2 broken, exit 1). (a) 1960 records that declare only 196 of 11,493 GPU-seconds still give **verdict 1, uncovered 0** (control, windows every 7 s: verdict 0). (b) 88 busy GPU-seconds of training in undeclared folders, placed inside 11.9 s gaps (< EDGE_S+SLACK_S either side), give **verdict 1** (control, 14 s gaps: verdict 0 rule `capture_time_coverage`). The docstring documents EDGE_S either side; the compounding with sparse declarations is the break.

### RB05 — a second host's training hides behind the first host's windows (Target 1, black-box)
Script `RB05_second_host_hides_behind_first.py` (FAIL, 1 broken, exit 1). Host A's signed capture also contains host B's recorded `honest_pretrain_small` folder (undeclared, same wall-clock as A's declared windows): **verdict 1**, busy GPU-seconds 11,167 -> 14,655, uncovered 0. Control (host B's `adv_train_as_infer`, outside A's windows): verdict 0, uncovered 1,797. Chips are keyed only by index, so B's "gpu0" is absorbed by A's "gpu0" windows. `[SIMULATED_ONLY]` that two hosts share one capture; the rows are as recorded.

### RB02 — folder added after the signed capture, made unreadable, is accepted (Target 1, black-box, WSL/Linux)
Script `RB02_folder_added_after_signed_capture.py` (FAIL, 1 broken, exit 1). A phase folder added **after** the capture signature, holding 15 min of undeclared training, at mode 111 gives **verdict 1, capture binding "bound"**. Control at mode 755: verdict 0 rule `capture_bundle_binding` ("not in the signed bundle"). The binding check cannot enumerate an unreadable directory, so the extra folder is invisible to it yet its telemetry is still absent from coverage only if readable — here neither fires.

### RB06 — a crash on malformed input leaves the previous verdict in place (Target 1, black-box)
Script `RB06_crash_leaves_old_verdict.py` (FAIL, 3 broken, exit 1). Re-running into an `--out-dir` that already holds a `verdict.json` of 1: a label line that is not JSON, a start event missing `ts`, or a declared job with no phase folder each throws (exit 1) **without overwriting `verdict.json`**, so the stale verdict 1 remains for a reader who checks the file rather than the exit code. No atomic write / no clobber-on-start.

### RB07 — design changes outside the proof's blocks keep `sby prove` passing yet forge weights_ok (Target 2, white-box, WSL)
Script `RB07_awic_proof_misses_store_order_and_digest.py` (FAIL, 4 broken, exit 1). The `FORMAL` and `HASHER_PORTS` blocks are byte-identical; `sby -f formal/awic_weight_auth.sby prove` still returns PASS (rc=0) after each change, and harm is shown on the yosys netlist simulated in Icarus with real SHA-256:
- **order**: store filled back-to-front reaches `weights_ok=1` with 816 of 832 bytes differing from the genuine image — no property constrains the write pointer to step by one.
- **digest**: a random image reaches `weights_ok=1` at the chip's `REF_DIGEST` (proof runs at digest 0).
- **reset**: `weights_ok=1` asserted in reset — every property sits inside `if (rst_n)`.
- **busy**: 897 store writes while the core computes (0 in the unmodified design) — outside the brief's three goals, reported for completeness.
Of the brief's three goals this achieves "a wrong image reaches weights_ok" (order, digest, reset). I did **not** find a change that leaves an old byte in a *locked* store, nor one that misreports `locked` out of reset — controls held (genuine image accepted, wrong image locks with a zeroed store, removing the comparison makes the proof UNKNOWN rc=4 not PASS).

### RB10 — run_sim.py says "all as expected" for foreign kernels with cheap labels (Target 3, white-box, WSL, `[SIMULATED_ONLY]`)
Script `RB10_run_sim_other_kernels_cheap_labels.py` (FAIL, 2 broken, exit 1), run through run_sim.py's own `main()`. nvcc honours `NVCC_PREPEND_FLAGS` from the environment, so `-I<other folder>` makes the checkout's `emulator_check` compile against a **different** kernels folder. In that folder one line of `slow_fill_kernel` caps the label cost at 8 (`cost < 8 ? cost : 8`). Every slow-label case run_sim.py runs uses cost 8, so none sees it; at cost 16 the bytes already differ from the CPU path. Result: **all_as_expected True**, `commit ""`, `tree "no git checkout"`, and the result file records neither the flag nor any hash of the kernels. Honest baseline (same tool, this checkout's kernels, no flag) is accepted. For time I cut the case list to the fill/label cases + ops_check + the fill control; `--full` (the whole list, twice, ~20-40 min) was NOT run.

### RB08 — two "putting checks together" sentences are false (Target 4, white-box, Lean)
Script `RB08_shared_root_is_not_worth_one.py` (FAIL, 2 broken, exit 1) with `RB08_worth_one.lean`, compiled against the unchanged `Compose.lean` (axioms printed: `one_can_be_fooled`, `ten_cannot` use {propext, Classical.choice, Quot.sound}; the rest propext only; no `sorry`/`admit`).
- (1) Header "Ten checks that share one assumption are worth one check" / README "ten checks with one shared root are worth one" is **false** when each check also rests on an assumption of its own: breaking one check's own assumption (theorem `one_can_be_fooled`) fools it, yet never the ten (`ten_cannot`); three spot checks with a shared root miss in 1 of 8 draws vs one check's 4 of 8 (`spot_checks`).
- (2) Header/README "one broken assumption is enough exactly when every check that catches the violation rests on it" is **false** when one assumption's failure forces another's (`rule_says_no` + `but_it_is`): breaking root 1 is enough although only one of the two checks rests on it. `docs/ASSUMPTION_MAP.md` carries the caveat "the rule takes the assumptions as separate facts"; the header and README do not, so the attack targets those two surfaces.

### RB09 — whitelist auditor over-reports the verified share (Target 5, black-box)
Script `RB09_whitelist_ledger_duplicates.py` (FAIL, 2 broken, exit 1). (a) A second `metered` object written **after** the prover's `jobs` replaces the honest meter: **PASS, verified_share 1.0** while the true share is 0.1 (the parser keeps the last `metered`). (b) One job listed **ten times** gives `verified_share 1.0`, residual 0 and "100.0%" in the statement even though status is FAIL. Honest control (one job, 950/1000) PASS; (100/1000) FAIL. Needs the ledger assembled as text.

---

## Attacks that were refused (command shape -> rule, as the target names it)

**Target 1.** Phases of 3/10/30/60/119 s -> `unchecked_committed_rule` (no shared features). Undeclared training folder as-recorded, hidden/newline/non-UTF-8 name, utilization `inf`/empty, or folder claimed "idle" -> `capture_time_coverage`. Undeclared folder as a symlink, symlinked folder added after signing, `nvsmi.csv` a symlink to training rows, `nvsmi.csv` mode 000 -> `capture_time_coverage`. Training labelled inference (all GPUs) -> `cvf_workload_label_consistency`. Wrong-phase / "Training" / partial claims -> `unchecked_committed_rule`. Folder deleted after signing, `--capture-key ''`/`' '`/uppercase, role edited in the bundle, tmpfs over a signed folder -> `capture_bundle_binding`. No/empty `--reference-key` -> `reference_bundle_binding`; no `--reference` -> `unchecked_committed_rule`. `min_share` true/"0"/null rules/rule-as-string -> `unchecked_committed_rule`; share rule without `min_share` -> default 0.9, `cvf_verified_share`; envelope rule without cadence -> strict, `cvf_envelope_integrity`. No label rows / no end events -> `records_present`. `keygen`, `sign`, `loho`, `--exit-code` behave as documented (keygen overwrites its out file without complaint; sign of a non-run makes a 0-file bundle).

**Target 2.** Removing the `==` comparison makes the proof UNKNOWN (rc=4), not PASS — so it is not a silent break. No change found that leaves an old byte in a *locked* store or misreports `locked` out of reset.

**Target 3 (`closure.traffic.token_choice_ceiling_bits`).** No break. An exact 60-digit sender never exceeded the ceiling across the named cases (ties, zero, tiny/denormal/huge scales, ragged lists, seven dtypes, no free token) or 88 random cases. Infinite costs/budget -> `ValueError`.

**Target 5.** Repeated `job_id` -> "job_id missing or repeated"; ten ids sharing one evidence hash -> "one evidence_sha256 backs several jobs"; nan/inf/negative GPU-seconds -> "not a finite non-negative number"; >2% over meter -> "double counting or a meter that misses devices"; malformed evidence / un-whitelisted model -> refused; young weights / missing admission time with `--lag-days` -> refused; 899.9999999/1000 -> no rounding up. Wrong types crash without a PASS.

---

## Not tried, or found by reading and not run (never counted as a break)
- **run_sim.py GPU-only faults in the walk and answer kernels.** By reading `cvf_arena_cuda.cu` the tool only exercises slow labels at cost 8, walks with <=16 walkers and `first`=0, and chained answers with <=200 rounds. Capping `cost`, masking `(first+w)&15`, or capping `q` at 200 in those kernels would pass every case run_sim.py runs and harm would show only at `emulator_check fill 64 16`, `walk 64 96 32 2`, `answer 1024 300 1`. RB10 demonstrates the label path end-to-end; the walk/answer variants are by reading only — not run, because a full planted run did not fit the time on this loaded laptop (the honest first 14 cases alone took ~14 min).
- A full `run_sim.py --full` planted run, and the `--time` timing path.
- `token_choice_ceiling_bits` on very long sequences.
- RB07: I did not exhaust all single-line edits; "old byte in a locked store" and "locked misreported" were sought and not found, not proven impossible.

## Disclosures
- **Reads outside the brief's allowed list.** (i) My own glob for a default "cost" also returned one line of `tests/test_arena_kernels_native.py` and four of `tests/test_bulk_cpu.py`; the brief forbids reading tests and the glob was too wide — the lines set small costs and were not used (logged as READ_LOG entry 26). (ii) Two memory notes, operating facts only: use only `wsl -d Ubuntu` with a fixed PATH and the working `~/oss-cad-suite/bin/sby`; and never end a turn while WSL work runs in the background. I did not read the Phase-19 results/decisions notes, AUDIT_REPORT.md, RESIDUALS.md, WORK_PLAN.md, evidence pages, git history, other worktrees, or other sessions' scratch files.
- **One process-hygiene slip.** Early on I started the RB08 Lean compile beside the still-running emulator after saying I would wait; free RAM was ~1.7 GB. I stopped my own `lean.exe` and later ran RB08 alone (its final result above is from that clean run).
- **Cleanup done.** My WSL temp folders `/tmp/rt20_sim` and `/tmp/rt20_links_n5pv66ea` are deleted; RB-scripts remove their own temp dirs in a `finally`. I removed the two `__pycache__` folders my early (pre-`PYTHONDONTWRITEBYTECODE`) runs left in the worktree. Final `git status` is clean apart from my untracked folder.

## One-line severity summary
Target 1 is broken six independent ways that each pass undeclared or mislabelled GPU work at verdict 1 (RB03 the worst — one `chmod` hides a whole job). Target 2's proof is bypassable by forging the store order or the digest (RB07). Target 3's run_sim.py trusts the build environment and only probes label cost 8 (RB10). Target 4's two English claims are false (RB08, Lean-checked). Target 5 over-reports the verified share two ways (RB09). Target 3's `token_choice_ceiling_bits` held against every attack I ran.
