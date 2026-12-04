# Residual register after Phase 2C

This register lists what is still open after Phase 2C (hardening, reference fidelity check,
sanitizer verification; CPU only). Each row states what was actually tested, what was not, and
where the evidence is. A row is never upgraded beyond its evidence. Status vocabulary:

- `CLOSED`: fixed, and the regression flipped FAIL -> PASS on `main`.
- `OPEN`: a known gap, with no fix in this phase.
- `OPEN_UNTESTED_ON_GPU`: the property depends on GPU or HBM behaviour, and no GPU exists in this
  environment (`evidence/ENVIRONMENT.json`: no nvidia-smi, nvcc or modal; torch is CPU-only).
- `OPEN_NO_TOOLS`: the check needs tools that are absent here (sby, yosys, clang, bpftool).
- `NOT_RUN`: planned, but not executed.

## Correction to Phase 2B wording: T4-POWERCAP and the time channel

`REDTEAM_REPORT.md` (lines 36, 93, 484, 487-488) and `regressions/README.md` (line 30) say the
deployed time-channel defence "was not broken", "held in my probe (T4-TIMECHANNEL / T4-DCBUS)" and
"held". **That overstates what was done.** In Phase 2B:

- No probe of the time channel exists. Nothing in `poc/` touches `closure/link.py` or the
  `criteria.py` H1.4 time bound. The section headed "T4-DCBUS / T4-TIMECHANNEL" simulated only
  the independent DC-bus **energy** channel (`closure.dcbus.align_offset`, `window_energy`) and
  is `[SIMULATED_ONLY]`. The report's own "What was NOT RUN" list says the same: "Target 4 direct
  attack on the `link.py` TIME channel ... NOT RUN".
- The 321/321 figure cited as mitigation is **the repo's own preregistered measurement, not a
  red-team result**. It is `packages/pilot/docs/DEVIATIONS.md:326`, a Kaggle "GPU T4 x2" shakedown
  (runs 6-7, NVML only, no independent meter, campaign `kaggle-20261111-195848`). It covers the
  repo's own non-adaptive hidden-load classes (constant, dilute, duty, idle_gap) on a 70 W **T4**,
  not an H100/H200 and not an adaptive adversary. It is a hardware measurement made by the repo
  (NVML on two T4s, bundles in `evidence/runs_t4/shakedown-2026-11-11-kaggle-t4-runs6-7/`).
  Phase 2B did not re-measure it.

So: **the repo designs a time-channel mitigation for T4-POWERCAP, and that defence was NOT red-team
tested. Status: `OPEN_UNTESTED_ON_GPU`.** The Phase 2B severity "Low (documented, HW-measured,
mitigated)" holds only if the time channel survives an adversarial test on the target GPU class.
Until that test runs, the energy channel's `hidden_ub` at the power cap is uninformative: it is
unbounded as covert work grows (`runs/t4-closure-sim.json`, `[SIMULATED_ONLY]`). The time channel
is the only bound on such work, and it is untested against an adversary. The text in
`REDTEAM_REPORT.md` and `regressions/README.md` is left unchanged (append-only); this section and
the Phase 2C addendum in `REDTEAM_REPORT.md` supersede it.

What a test would need: a GPU of the target class (H100/H200) with clock and power-limit control, an
adaptive hidden load that shapes its duty cycle against `link.py`'s busy-time residual (for example,
by filling the slack between verified slots, or by trading verified-work displacement against
busy-seconds), and the preregistered H1.4 criterion scored on that load.

## Register

| ID | Item | Status | What was tested | What was NOT tested | Evidence |
|---|---|---|---|---|---|
| R01 / T1a-MALLEABILITY | Lean lookup verifier accepted zero-multiplicity padding | CLOSED (see the R01 run on `main` in `phase2c/README.md`) | `decision` now requires `multsPos prf` (every multiplicity >= 1). `decision_mults_pos`, `decision_rejects_zero_mult`, `canonical_unique` and `accepted_unique` (with the same per-value row counts, two accepted strictly increasing proofs are equal) are `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`: 59/59 declarations in the axiom audit, 0 `sorry`. `decision_sound` is unchanged. R01 FAIL -> PASS on the native and the WSL builds. Families 0/8083 accepted (Phase 2B: 205), flips 0/58,352, C1-C8 all rejected, P1 `prover_failed`, P2 `not_applicable`, 512/512 tamper rejected, diff_cp e3 20000/20000 and tie 1203/1203 `[MEASURED_CPU:Intel64 Family 6 Model 186:dcc7aee]` | The parser/IO of `Main.lean`, the compiler and the OS RNG are not modelled (as in Phase 2A). That `verifyCmd` sets `orderOK := increasing prf` and passes 3 challenges is established by reading the code only. Byte-level uniqueness of `mult.bin` (u32 decoding) is not proved | `phase2c/r01/` |
| R02 / T3-CLAIRVOYANT | `pebble_bench` challenges came from a public constant | CLOSED (see the R02 run on `main` in `phase2c/README.md`) | Challenges now come from a 32-byte OS-CSPRNG nonce (BCryptGenRandom / `/dev/urandom`), drawn after the kept set is hashed. R02 FAIL -> PASS. A crate test shows a prover that pre-knows the 100 old-constant challenges recomputes 0 labels on them, but about 1.4-2.0k labels per challenge on fresh ones `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` | This is a single-process benchmark: "commit" means the kept set is fixed and hashed before the nonce exists. There is no two-party protocol, no Merkle commitment the challenger could check, and no remote prover. An explicit seed is still accepted as a labelled `replay` (to reproduce a revealed run). Parallel-recompute latency is NOT_RUN | `phase2c/r02/`, `packages/zk-research/crates/pebbling/tests/pebbling.rs` |
| BRG fidelity (Phase 2A B5) | Our `drsample+brg` against [BHKLXZ19] | OPEN (narrowed) | Read-only check against the reference code (Antiparallel-DRS-BRG `d2fe11d`, `core.c` `index_alpha`): ours is an indegree-3 OVERLAY, while the reference REPLACES the long edge (indegree 2). Ours is now tagged as the overlay variant, and a replace variant was added and measured. Best-vs-best at the 1/4 budget, n = 2^16, 2 x 1,000 fresh challenges: overlay 1.81x (1.66x and 1.96x; this supersedes Phase 2B's single-seed 1.37x); replace 0.79x, i.e. cheaper than plain DRSample `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` | The paper's text was still not read (403 in Phase 2A; not retried here). The reference C was not compiled or run; the numbers come from a Python transcription, `[SIMULATED_ONLY]`. The reference itself has defects (18-bit hard-coded reversal with about 25% forward refs at m = 2^18; a per-call `srand` reseed) that were deliberately not reproduced | `packages/zk-research/crates/pebbling/PROVENANCE.md`, `phase2c/brg/` |
| T4-POWERCAP | `hidden_ub` blind at the power cap; the time-channel mitigation | **OPEN_UNTESTED_ON_GPU** | Energy-channel blindness at the cap, in simulation `[SIMULATED_ONLY]`; DC-bus energy channel lag/alignment `[SIMULATED_ONLY]` | The time channel (`link.py`, H1.4) has had no adversarial test at all. 321/321 is the repo's own non-adaptive T4 shakedown. Nothing ran on an H100/H200 | see the correction above |
| T4-OPERAND | Operand/precision slack doubles covert FLOPs under the detection floor | OPEN (detection-floor capacity, by design) | Simulation only `[SIMULATED_ONLY]`; the block-energy noise cv is unmeasured on H100 | No GPU measurement of cv or of INT8 vs BF16 energy | `runs/t4-closure-sim.json` |
| T2-SILU | hard-SiLU (h-swish, Q8.8) proved in Lean vs FlashProve-Next's true-SiLU `Elem_f` contract | OPEN (spec gap) | The excess over the full `u_f|f| + η_silu` bound is about 257x (bf16), 2056x (fp16) and 1.68e7x (fp32) over all 65,536 codes `[SIMULATED_ONLY]` (CPU float64 model) | No true-SiLU circuit or proof exists; the doc lint from the fix spec is not implemented. The Lean proof is about `hswish` only and must not be cited for a true-SiLU relation | `runs/t2-silu-gap.json` |
| T1d | Three `-Wdangling-reference` warnings at `lin_frame.h:176` | CLOSED as a false positive (runtime-verified on the sampled inputs) | The unmodified `cp_verify.cpp` was built one variant at a time in WSL g++ 15.2.0 (one TU, so -j1). UBSan: peak RSS 1.88 GB, 181 s. ASan with use-after-scope and use-after-return: 1.50 GB, 254 s. `-ftrivial-auto-var-init=pattern`: 1.37 GB, 116 s. Each build exited 0, and no OOM. Each variant ran on the honest proof plus 120 mutations: 0 sanitizer reports and 0 verdict divergences from stock. The only stdout byte difference was the stage-timing lines of the honest run. A `-O0 --coverage` build shows line 176 ran 48 times and its body 36 times over 12 recorded runs, so the warned loop is exercised `[MEASURED_CPU:Intel64 Family 6 Model 186:FlashProve 9e2bdd8 (code under test); driver committed in this Phase 2C bundle]` | 121 inputs, not the 6,580 of T1c. A sanitizer finds bugs only on executed paths. The warnings are still emitted (no source change was made; the hardening fix spec in REDTEAM_REPORT T1d stands) | `runs/t1d/phase2c/`, `phase2c/t1d/` |
| packages/silicon RTL | SystemVerilog FSM / replay / timing invariants | OPEN_NO_TOOLS | Nothing executable | `sby`, `yosys`, verilator and iverilog are absent on Windows and in both WSL distros (`ENVIRONMENT.json`). No `[SBY_PROVED]` claim exists or is possible here, and `verify.py --gate 1/2` cannot run its formal steps | `ENVIRONMENT.json` |
| packages/silicon eBPF | `netgw/pod_limiter.bpf.c` load/verify | OPEN_NO_TOOLS | Only its arithmetic core `tb_core.h` was executed (Phase 2B T5-TB) | No clang, bpftool or kernel load. The file stays `[UNEXECUTED_OFFLINE]` | `runs/t5-tb.json` |
| T5-FW quorum | Signature-list validation (duplicate signers, count vs length) in `lease.rs`/`quorum.rs`/`state.rs` | OPEN (CANDIDATE, static) | Static read; golden-vector `cargo test` | Not fuzzed | `REDTEAM_REPORT.md` T5-FW |
| GPU/HBM pebbling | Memory-exhaustion (DRSample/BRG) probes on GPU HBM | OPEN_UNTESTED_ON_GPU | CPU-process memory and labels recomputed only `[MEASURED_CPU]` | No HBM, GPU-latency or parallel-recompute measurement. Every pebbling memory figure is a CPU-process figure | `phase2c/r02/`, `evidence/track2_zk/pebbling/` |
| T3 parallel-recompute latency | Can a space-saving prover recompute in parallel within a latency budget? | NOT_RUN | n/a | Needs a wall-clock/parallel harness and a stated latency bound | `REDTEAM_REPORT.md` "What was NOT RUN" |
