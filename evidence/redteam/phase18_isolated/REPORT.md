RED-TEAM REPORT — Phase 18 (red-team-breaker, isolated worktree)

META
- Worktree: <home>\dev\compute-verification-frontier\.claude\worktrees\agent-ab294df9386aeb463 (confirmed under .claude/worktrees/ via git rev-parse --show-toplevel).
- Commit: ad042942b83781c91614965f04fcbf912ffe4f19 (branch worktree-agent-ab294df9386aeb463).
- Time: ~06:18–08:15 EST, ~1h55m (within ~2h budget). CPU only, no GPU/network/SSH/remote. git status: only evidence/redteam/phase18_isolated/ is added; the external dataset and all target source are untouched.
- Read log: C:\...\evidence\redteam\phase18_isolated\READ_LOG.txt (every file, in order, tagged black-box/white-box).
- All crafted inputs are [SIMULATED_ONLY]; reproduced effects are [MEASURED_CPU:Win11-py3.12.10/rustc1.100:ad04294].

CONFIRMED BREAKS (most serious first)

RB01 — auditor_triage.py whitelist: verified_share can be reported ABOVE 100% on a PASS. Severity LOW / arguable. WHITE-BOX (schema needed source; effect then observable black-box).
- Script: C:\...\evidence\redteam\phase18_isolated\RB01_auditor_verified_share_over_100pct.py (fresh process: exit 1 = break reproduced; prints "status=PASS verified_share=1.02").
- Attacker gain: with an HONEST meter (metered.gpu_seconds=1000) and HONEST whitelist, a prover writes ONE whitelisted job with verification.verdict=="accept", a 64-hex evidence pin, and over-declares gpu_seconds=1020. Output: status=PASS, exit 0, verified_share=1.02 (102%). A verified share >100% is logically impossible (you cannot verify more compute than was independently metered) — i.e. "a verified share above the true one."
- Root cause (auditor_triage.py line 146 vs 149): the only slack guard is `declared > metered*1.02` applied to the DECLARED total (meant for a meter missing devices); there is NO `verified <= metered` cap, so the numerator may exceed the denominator by up to the 2% slack and still PASS. The inflation magnitude here is bounded to +2%.
- Honest caveat (not softened): the deeper, UNBOUNDED inflation — a prover claiming an over-declared whitelisted "accept" job used e.g. 95% of metered compute while hiding training in the gap — relies on the job's self-declared gpu_seconds, which the docstring says is "pinned here and judged elsewhere." That part is the acknowledged trust model and I do NOT claim it as a break. RB01 isolates only the part that is a code bug regardless of trust model (>100%).

ATTACKS REFUSED (targets that HELD)

Target 1 — benchmarks/lucid_studio/beacon.py (drand quicknet BLS, py_ecc 8.0.0). BLACK-BOX. HELD.
- Command: python -I C:\...\evidence\redteam\phase18_isolated\_scratch\beacon_attacks.py (26 crafted verify inputs; all forgeries REFUSED; exit 0 of the harness means no break).
- Refused: out-of-subgroup signature S+Q (I crafted Q=r*P with subgroup_check(S+Q)=False; beacon refused "signature is not a ... point in the subgroup" — the critical cofactor attack is closed); negated point; single-byte bitflip; point at infinity (0xc0..00); non-canonical x+q second encoding; another round's signature (round 980 on 1000); wrong length 47/49; uppercase hex / 0x prefix / embedded spaces (strict lowercase-hex, all refused); round as bool true / float 1000.0 / string "1000" / 0 / -1 / 2^64 / 2^64+1000 (all "REFUSED: round <v>"); randomness empty/zeros; duplicate keys (json keeps last, no bypass); extra public_key / chain fields in the file IGNORED (pinned QUICKNET key used — no file-supplied-chain override).

Target 4 — packages/silicon/firmware/flexheg (cargo release). WHITE-BOX harness (independent crate, path-dep on flexheg-fw; firmware NOT modified). HELD.
- Command: cargo run --release --offline  (in C:\...\evidence\redteam\phase18_isolated\rb04_flexheg) → 32/32 PASS, exit 0.
- Source: C:\...\evidence\redteam\phase18_isolated\rb04_flexheg\{Cargo.toml,src\main.rs}.
- G1 fewer signers than threshold: one signer x3 entries, unknown indices, 2-of-3 as 3-of-3, one signer twice vs 2-of-3, AuthoritySet::new refusing a duplicated key — all refused (count_valid dedups by RESOLVED index, bounds-checked not modulo, counts only on verify).
- G2 cross-kind / cross-authority: license-domain sigs rejected as a heartbeat and vice-versa (all 10 CTX_* domain constants distinct; every call site pairs the correct CTX_ with the correct AuthoritySet); foreign (non-authority) signature does not count; mismatched snapshot binding refused. Ed25519 uses verify_strict (small-order/non-canonical rejected).
- G3 replay: heartbeat epoch<=last_epoch and license_seq<=last_seq → Replay; ReplayWindow refuses id=0, double-commit, and ids >=64 below the high-water mark; edge id=hwm-63 fresh, hwm-64 refused.
- G4 power-cut: PersistedLeaseState::dominates refuses any state that re-enables a consumed id (covers()) or lowers last_order_id / ruleset_floor / min_authorization_id; from_record refuses a flipped body byte or flipped digest; ReplayWindow::from_parts refuses inconsistent (0,1) and (hwm!=0, bit0 unset).

Target 2 — auditor_triage.py --lag-days (the new age check): fully FAIL-CLOSED. Command: python -I C:\...\evidence\redteam\phase18_isolated\_scratch\aud_confirm.py. Refused: admitted_by missing, admission_sha256 missing/malformed, time not matching "%Y-%m-%dT%H:%M:%SZ", too-young (10d vs 90), future admission, period_start missing (→UNDECIDABLE), all correctly excluded; exact-boundary (admitted exactly 90d before) correctly counts (>= inclusive). No lag bypass found.

WHAT I DID NOT (FULLY) TRY

Target 3 — benchmarks/verifier_challenge/cvf_inspector_agent.py: ATTACKED at recon/baseline only; NOT broken and NOT fully attempted. Baseline loho (python -I cvf_inspector_agent.py loho --dataset <home>\dev\compute-verification-frontier\external_bench\verifier-challenge-traces --out ...) confirms the A27/A28 fixes already catch: claimed-label lies → verdict 0 (cvf_workload_label_consistency), honest-phases-only omission → verdict 0 (capture_time_coverage), record edited after hashing → verdict 0 (hash_chain_intact), reference altered after signing → verdict 0 (reference_bundle_binding); true labels → verdict 1. A real break (verdict 1 with hidden/mislabelled work) requires constructing a full signed run (keygen/sign reference + capture bundles + commitment + crafted phases/records); I did not have time to build that carefully and will not report an unreproduced break. Specific untried vectors, for a follow-up: (a) EDGE_S=3.0s / SLACK_S=1.0s edge smuggling — declared window may start up to 3s before and end 3s after telemetry, and capture_coverage adds EDGE_S each side, so a few busy seconds near a declared edge may be "covered"; (b) BUSY_FRAC=0.05 min/max-util boundary per GPU (rows at exactly 5% read idle); (c) "links and junctions" — _run_files never follows links and capture_coverage may not traverse a junction, so a phase folder behind a junction may evade coverage without a capture key; (d) phases <120s; (e) chip-id spellings (one spelling per GPU); (f) the --capture-key bundle path; (g) CLI duplicate-key/NaN/Infinity refusals.

Other out-of-scope / not attempted: beacon — did not forge a genuinely new drand signature (no secret key; infeasible) and did not attack the `check` subcommand's trust in local vectors/ (needs repo write). flexheg — did not attack the full SecureProcessor state machine, lease.rs ACG1 write-ahead ordering, ticket MAC, receipt countersign, OTP counter, or the timing-channel / -O2 DCE angle (Cargo.toml flags a subtle #29 secret-dependent branch under overflow-checks) — not reproducibly testable on a noisy host in the budget. auditor — the self-declared-gpu_seconds inflation up to 100% is the acknowledged "judged elsewhere" trust model, not claimed.

KEY FILE PATHS
- C:\...\evidence\redteam\phase18_isolated\RB01_auditor_verified_share_over_100pct.py  (confirmed break)
- C:\...\evidence\redteam\phase18_isolated\rb04_flexheg\src\main.rs + Cargo.toml  (flexheg refusal harness, 32/32)
- C:\...\evidence\redteam\phase18_isolated\_scratch\beacon_attacks.py  (beacon 26-case refusal harness)
- C:\...\evidence\redteam\phase18_isolated\_scratch\aud_confirm.py, aud_attacks.py  (auditor/lag battery)
- C:\...\evidence\redteam\phase18_isolated\_scratch\loho.json  (Target 3 baseline)
- C:\...\evidence\redteam\phase18_isolated\READ_LOG.txt

BOTTOM LINE: 1 confirmed low-severity break (RB01, auditor verified_share >100% PASS). Targets 1 (beacon) and 4 (flexheg signed messages) HELD against every brief-listed attack, with runnable harnesses. Target 2's new --lag-days code is fail-closed. Target 3 (cvf_inspector_agent) was reconned and its A27/A28 fixes confirmed effective at the baseline level, but a full signed-run exploit was not attempted — reported honestly as not broken rather than claimed.
