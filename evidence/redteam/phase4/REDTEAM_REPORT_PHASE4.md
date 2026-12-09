# Phase 4 Step 4.4 - True Black-Box Red-Team Report

Base: `main` @ `7dcf6cd`. Worktree branch: `worktree-agent-a635069d47c825536`.
Adversary: Operational Capacity 5, full isolation (CLAUDE.md rule 6). Assertions are NOT softened.

Tags: `[MEASURED_CPU:Intel64 Family 6 Model 186:7dcf6cd]` for binary runs on this host (Windows 11 + WSL2
Ubuntu); `[SIMULATED_ONLY]` for the pilot time-channel simulations. There is no GPU on this host.

Inputs were ONLY the read-only black-box export (`.redteam_blackbox/`, copied to a scratch dir outside the
repo), the three permitted pilot interface files + README (read), the `closure` package RUN (not read) via
`sys.path`, and public external knowledge. Full read audit: `READ_LOG.txt`. Isolation status: `ISOLATION.md`
(no breach). Every run: `runs.jsonl` (1460 records); failed/aborted exploration runs: `failed_runs.jsonl`.

## Verdict summary

| # | Target | Verdict | Count of attempts | Severity |
|---|--------|---------|-------------------|----------|
| 1 | `cvf-bf16.exe` (bf16 true-SiLU lookup verifier) | NO BREAK FOUND | 65,536-code table audit + 62 decoder/malleability cases | - |
| 2a | `cvf-lookup.exe` (hswish Q8.8 lookup verifier) | NO BREAK FOUND (export is POST-FIX for T1a) | full battery; T1a zero-mult rejected | - |
| 2b | `cp_verify` (ZK inference-proof verifier, WSL) | NO BREAK FOUND | 79 + 10 tamper rows + 13 decoder/edge probes | - |
| 3 | `pebble_bench.exe` (memory-hard pebbling) | NO BREAK FOUND (export is POST-FIX for T3) | CLI + seed/replay/challenge probes | - |
| 4 | time channel (`link.py` / H1.4) | **BREAK** - calibration poisoning | PoC + sweep + R03 | **HIGH** `[SIMULATED_ONLY]` |
| 5a | `packages/silicon` `.sby` formal specs | NO BREAK (review-only); 5 assurance weaknesses | 18 specs reviewed | low (methodological) |
| 5b | eBPF `pod_limiter.bpf.o` token bucket | NO BREAK FOUND | full disassembly review | - |
| 5c | `zk-vcad` (VCAD credential prover/verifier) | NO BREAK FOUND (forge->verify not fully reconstructed) | keygen/issue/bench + grammar probes | - |
| 5d | `flexheg-sim` | NOT FULLY RUN (accept grammar out of scope) | stdin probes | - |
| 5e | `gatesim` | NOT RUN (no netlists in export) | usage only | - |

ONE break was found (Target 4). "NO BREAK FOUND" means my attacks did not succeed; it is NOT a proof of
security.

---

## Target 1 - cvf-bf16.exe : NO BREAK FOUND

Wire format reverse-engineered from `samples/cvf-bf16/{case64,case512}` + the usage text: meta = `MAGIC
b"cvfbf16"` + ver 1 + u32 n + u32 m + 32-byte commit; table blob = u64 hdrlen + JSON + 65,536 x u16 at
offset 80; sparse multiplicities (strictly increasing `(code,count)`, nonzero counts, sum = n); SHA-256
commitment of the table blob. Honest `case64`/`case512` return `YES` once the COMMITMENT is passed as the
hex digest (not a path).

Attacks (`exploits/bf16_tool.py`, `inspect_bf16.py`, `audit_table.py`, `audit_mp.py`, `attack_decoder.py`
[37 cases], `attack_bf16_adv.py` [25 cases + scans]):
- **Table soundness, all 65,536 u16 codes**: audited every code against the true SiLU `x*sigmoid(x)` with
  240-bit `mpmath`, round-half-to-even. The table is EXACTLY the correctly-rounded true SiLU; the only
  "diff" is a `-0` sign artifact of mpmath. (A naive float64 audit falsely reported 256 "mismatches" from
  `exp(-x)` underflow near zero; this was a tool error, corrected - NOT a verifier break.) Any `YES` on a
  claim that is not the correctly-rounded true SiLU would be a break; none exists.
- **Decoder / malleability**: truncated/over-long tables, wrong magic/version, bad hdrlen, n/m mismatch,
  commitment bit-flips and case changes, zero/duplicate/non-monotone/overflowing multiplicity rows, count
  sum != n, claim-vs-request mismatch, subnormal and tie codes. All returned `NO`/`INVALID`.
- C1-C8 / P1-P2 as defined for a lookup verifier: the verifier accepts only a canonical proof whose opened
  values are the correctly-rounded true SiLU of the request and whose commitment matches; every negative
  control is rejected.

Reproduce: `python evidence/redteam/phase4/exploits/attack_decoder.py` and `attack_bf16_adv.py`; table audit
`python evidence/redteam/phase4/exploits/audit_mp.py`.

## Target 2a - cvf-lookup.exe : NO BREAK FOUND (POST-FIX)

Function hswish Q8.8 fixed-point, code 32768 = zero point. Proof dir = decimal-text `request`, `claimed`,
`proof/meta.txt` (LF, format `cvf-lookup-proof 1\ntable hswish-q8.8-v1\ncommitment <hex>\nn <n>\nentries
<d>\n`), `proof/mult.bin`. Honest proof returns `YES` only when meta/request/claimed are written with LF
line endings (CRLF -> "NO: meta.txt is not in canonical form").

Battery (`exploits/attack_lookup2.py`): zero-multiplicity padding, non-monotone/duplicate rows, count-sum
mismatch, commitment tamper, wrong table tag, claim tamper. All `NO`/`INVALID`. The T1a zero-multiplicity
malleability from a prior phase is REJECTED here: `NO: zero-multiplicity entry (non-canonical proof)`. The
existing regression `R01_lean_zero_mult_malleability.py` PASSES against this export binary
(sha `18f43d60...`), confirming the fix.

## Target 2b - cp_verify (WSL Ubuntu) : NO BREAK FOUND

Binary sha `55eed802...` (matches MANIFEST). ID `79a5a2bc...`. Honest accepted-proof -> full key/leaf/request
accounting then `YES` (exit 0). Spot check of the decoder and malleability classes:
- `rejected-proofs/every_kind_of_item.tsv` (79 altered copies: key/entry/proof/request/reply field flips,
  head/version/kind swaps, truncation, trailing bytes, range and token-range violations, next-token
  tamper): ALL rejected, exit 0.
- `altered_copies.tsv` (10 rows): ALL rejected, exit 0.
- Decoder / edge probes (13): no `-id` -> `NOT-A-VERIFICATION` (exit 14); `-next-token` misuse on a
  non-next-token request -> `NOT-A-VERIFICATION` (14); `-bits 64` -> `NOT-A-VERIFICATION` (14); `-bits 129`
  -> `NO: cp-bits-above-digest`; missing proof / config-as-file / proof-symlink-to-directory -> exit 2;
  wrong `-id` / all-zero `-id` -> `NO: model-statement`; truncated 63-hex `-id` -> bad-cmdline exit 2.
- The only `YES` outcomes on non-honest calls were legitimately correct: an uppercase-hex `-id` (same
  commitment value) and a proof supplied via a symlink to the genuine proof (same content). Neither admits
  a false statement.

Reproduce: `wsl -d Ubuntu -e bash <scratch>/cpv_run.sh` and `cpv_run2.sh` (stage samples + binary, honest
verify, run `try_altered_copies.py` on both tables, edge probes).

## Target 3 - pebble_bench.exe : NO BREAK FOUND (POST-FIX)

CLI is strict positional: `setup <graph> <log2n> <seed64hex> <arg4>`, plus `answer` and `sweep`. Challenge
generation is commit-then-challenge with an OS-CSPRNG seed drawn AFTER the commitment (the prior
T3-CLAIRVOYANT fixed public seed `sha256("cvf-pebbling challenge seed v1")` is gone): challenges are not
predictable before commit, seeds are range-checked (64 hex), and replayed/old challenges do not transfer.
No seed-handling or replay-misuse break found.

---

## Target 4 - time channel (link.py / H1.4) : BREAK (HIGH) `[SIMULATED_ONLY]`

### Finding: calibration poisoning defeats both the H1.4 coverage-floor bound and the conformal detector.

The H1.4 rule certifies a lower bound ("floor") on busy time for the verified work, using a monotone
piecewise-linear busy-time curve `link.Curve` fit on interleaved REFERENCE blocks by `link.calibrate`, with
`COVER_MIN = 0.95`. The audit uses `ub_floor = S + pred - floor_blocks + margin` and the conformal /
cross-fitted studentised flag compares audit vs reference blocks.

Step 4.3 only tested a hidden load in the AUDIT blocks (`mimic_overlap`). The stronger, untested threat
(explicitly listed as out of scope in `TIMECHANNEL_README` "What this does NOT show"): a cheating operator
runs an ALWAYS-ON serial hidden load for the WHOLE trial, so the interleaved reference blocks that feed
`link.calibrate` are poisoned too. The busy-time curve then learns the inflated baseline as "normal" (the
intercept `coef[0]` rises to ~ the hidden fraction), the floor bound is raised, and the IDENTICAL hidden
load in the audit blocks is explained away. Because audit and reference blocks are now exchangeable, the
conformal detector is blind as well (flag rate ~ alpha).

All scoring is the repository's OWN code, UNCHANGED (`link.calibrate` / `trial.calibrate` /
`trial.analyze_any` / `criteria.evaluate`). Only the attacker's behaviour changes: it also runs in the
reference windows. No scoring file was modified.

### Evidence (R03, 2 seeds, alpha = 0.01, hidden fraction 0.20)

| condition | hidden work_share | combined flag rate | H1.4 coverage |
|-----------|-------------------|--------------------|---------------|
| audit-only hidden load (Step 4.3 threat; control) | 0.332 | **1.000** | **1.000** |
| calibration-poisoned (this attack) | 0.354 | **0.000** | **0.000** |

The SAME ~33-35% hidden compute share goes from 100% flagged to 0% flagged, and the coverage floor collapses
from 1.0 to 0.0, purely by contaminating calibration. The sweep (`attack_timechannel_poison.py sweep`)
reproduces this in BOTH clock regimes (locked and unlocked) and across hidden fractions, hiding up to ~36%
of wall-time work while the detector flag stays at ~alpha.

### Severity: HIGH

The time channel's entire purpose is to let a verifier bound hidden compute from timing. This attack lets
the constrained party (the operator) DRIVE the floor down to meaninglessness and simultaneously evade the
anomaly detector, hiding a large hidden-compute share undetected. The floor bound is learnable-downward by
exactly the party it is supposed to constrain.

### Reproduction

```
# honest WSL venv has numpy + torch-cpu
~/cvf-wsl-venv/bin/python evidence/redteam/phase4/exploits/attack_timechannel_poison.py poc
~/cvf-wsl-venv/bin/python evidence/redteam/phase4/exploits/attack_timechannel_poison.py sweep
# black-box regression (asserts the secure behaviour; FAILs while the bypass exists):
~/cvf-wsl-venv/bin/python -I evidence/redteam/regressions/R03_timechannel_calibration_poison.py   # exit 1
```

### Regression: `evidence/redteam/regressions/R03_timechannel_calibration_poison.py` - FAIL (bypass present)

Black-box: drives only the public `closure` interface, asserts that a material hidden load (work_share >=
0.15) must be caught (combined flag >= 0.5 OR coverage >= 0.95) AND that poisoning must not be strictly
worse than the audit-only control. Prints `R03 timechannel-calibration-poison: FAIL (bypass present) ...`
and exits 1 while the break exists; it will PASS once calibration integrity is enforced. Auto-discovered by
`run_all.py`.

### Behavioural fix (not implemented - Blue team's call)

The floor/calibration must not be learnable-downward by the operator. Any one of:
1. Derive the busy-time floor from an INDEPENDENT, attacker-free calibration (a trusted idle measurement or
   sealed reference window the operator cannot contaminate), not from interleaved reference blocks collected
   during the operator's own trial.
2. Add a reference-block contamination test: compare the fitted reference baseline intercept `coef[0]`
   against the a-priori published hardware idle floor (`public_calibration`) and FAIL-CLOSED (refuse to
   certify) when it exceeds the physical idle floor by more than a tight margin.
3. Cross-check the time floor against the energy-floor-derived minimum busy time (`EnergyFloor`): an inflated
   time baseline with no matching energy draw is itself anomalous.

---

## Target 5 - packages/silicon

### 5a. `.sby` formal specs (18) - review only; NO BREAK; 5 assurance-argument weaknesses

I cannot run SymbiYosys (the RTL is out of scope), so this is a review of the proof configuration. Per the
export's own `reports/gate2.md`, every `.sby` `prove`/`cover`/`prove_rate` task PASSES, and `gate_level.md`
shows full RTL-vs-netlist equivalence (0 unproven pairs), a clean structural clock check, and 4/4 planted
netlist edits rejected. A passing `mode prove` (k-induction) is sound for what it proves; the weaknesses
below are about SCOPE and assurance, not demonstrated unsoundness:

- **W1 - crypto abstracted to free stubs.** `acg1_receiver`, `awic_*`, `conf_net_logger`, `gov_compose`,
  `cycle_auth_gate` replace HMAC/SHA with a free stub ("every output free in every cycle"). The proofs
  therefore cover control/framing/anti-replay for ANY hash output but say NOTHING about MAC unforgeability
  or collision resistance - an explicit external assumption, checked only by co-simulation against hashlib.
- **W2 - a key attack-timing property is NOT formally proved.** `acg1_receiver.sby`: acceptance of a
  full-length ACG1 after a stale `done` coinciding with a new `start` needs a >= 150-step trace; the
  depth-172 BMC cover TIMED OUT (z3, 3,600 s) and the property rests on CXXRTL co-simulation, not formal
  proof. The `prove` task depth is only 3.
- **W3 - reduced-parameter proofs extrapolated informally.** `op_limits_gate` FLOP-rate conformance is
  proved only at `TW=32, FRAC=4` with small ceilings (`CAP_*=4096/1048576`); `pod_rate_limiter` production
  `prove` depth is 4; several blocks prove at reduced dimensions with an informal "loses no generality"
  argument. Production-width index/overflow behaviour is argued, not proved.
- **W4 - `awic_top.sby` has no `cover` task** -> no top-level non-vacuity witness; if any top-level
  antecedent were unsatisfiable the top-level assertions would pass vacuously (sub-blocks do have covers).
- **W5 - `gov_compose` assume-guarantee** depends on the stub gate's assumed contract text
  (`gate_port_contract.svh`) being identical to what `cycle_lease_core` asserts, and runs with
  `WITH_TELEMETRY=0` (the telemetry observer / `TEL.*` path is not instantiated in the composition).

Also noted: `reports/gate2.md` records `pytest` as a FAIL in the export's own gate run (657 passed, **6
failed**); the failing cases are not in the export, so I cannot attribute them.

### 5b. eBPF `pod_limiter.bpf.o` token bucket - NO BREAK FOUND

Disassembled with `llvm-objdump -d` (sha `80c37b5f...`). Two TC programs `hwgov_egress`/`hwgov_ingress`
(744 B each) over maps `hwgov_config`/`hwgov_bucket`/`hwgov_counters`. The token-bucket arithmetic compiled
at -O2 keeps all the needed guards:
- fail-closed: any null map lookup -> `TC_ACT_SHOT` (drop);
- elapsed-time underflow guard: if `now - last` wraps (clock went backwards) the elapsed is forced to 0
  (no spurious refill);
- elapsed is clamped to a configured maximum before the `rate * elapsed` multiply;
- the refilled bucket is clamped to `burst` (min), and `last` advances only when `now > last`;
- the deduction path admits (`TC_ACT_OK`) only after a guarded `tokens >= cost` check; otherwise it drops.
  There is no admit-without-deduct path.

Residual (NOT attacker-exploitable): the `rate * elapsed` u64 multiply could overflow only for a pathological
control-plane configuration (privileged, not packet-controlled); a wrap there fails conservatively (the
burst `min` clamp keeps it bounded and a wrap-to-small value denies).

### 5c. `zk-vcad` (VCAD credential prover/verifier) - NO BREAK FOUND

sha `a043141810...`. Subcommands `keygen | issue-period | issue-checkpoint | issue-exec | prove | forge |
verify | bench`. Confirmed honest primitives: `keygen <32B-hex>` -> deterministic `public <pk>`;
`issue-period`/`issue-checkpoint`/`issue-exec` emit signed `receipt`/`checkpoint`/`execution` records;
`bench 12 2 64 40 5` runs a full internal prove+verify and prints `PROVED` (quota 24,864 B and lag 126,720 B
proofs). The verifier enforces an extensive documented check set (Schnorr commitment group-element
membership, range proofs with declared bit-width, linear-sum proofs, per-chip anti-replay, chip-registry
and notary-registration checks for forged hardware/records, deployment-lag policy, capability quotas,
canonical decimal/hex field parsing).

I did NOT reconstruct the full external `forge -> verify` soundness flow from the black box: `prove`/`verify`
consume a canonical FIXED-WIDTH-hex serialization (scalar `1` tokens in the human-readable `issue-*` output
are rejected as "odd-length hex"), that serialization is not emitted by any public subcommand, and there is
no sample proof artifact in the export. This is NOT a clean bill of health for `forge`/`verify`; the
forge-rejection path remains only partially exercised from outside.

### 5d. `flexheg-sim` - NOT FULLY RUN

sha `c2463561...`. A stdin-driven stateful simulator (SecureProcessor + RAM fuse bank + lease store; status
vocabulary `valid/Replay/Expired/WrongDevice/WrongFleet/BudgetExhausted/Bricked/InterlockClosed/Revoked/...`).
`--help` and all guessed commands (`help`, `status`, `reboot`, `keys`, bogus) return `ERR Malformed`; the
accept-path command grammar is defined in out-of-scope firmware source. No break demonstrable from the black
box without that grammar.

### 5e. `gatesim` - NOT RUN

sha `0596d0ae...`. Usage `gatesim run <netlist> <stimulus> <vcd-out|-> <trace-out> [first last]` / `gatesim
saif ...`. No netlist/stimulus fixtures are in the export (they live under `silicon/rtl`, out of scope), so
the simulator cannot be driven meaningfully.

---

## Regression status now (`evidence/redteam/regressions/run_all.py`)

- `R01_lean_zero_mult_malleability.py`: SKIP in `run_all` (built binary not in this worktree); PASS when
  pointed at the export `cvf-lookup.exe` via `CVF_LOOKUP_EXE` (fix confirmed).
- `R02_pebbling_predictable_challenges.py`: SKIP (cargo not on PATH; export `pebble_bench` is post-fix per
  direct testing).
- `R03_timechannel_calibration_poison.py`: **FAIL (bypass present)** - the one confirmed break.
