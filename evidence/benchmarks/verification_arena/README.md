# evidence/benchmarks/verification_arena

Code: `benchmarks/verification_arena/`. Native Windows, Python 3.12.10, no GPU, unless a row says otherwise. Every run is kept.

## Files

| File | What | Tag |
|---|---|---|
| `logs/pytest.run1_8238cc1.log` | 25 passed at `8238cc1` | `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]` |
| `pruning_cost.json` | run 1 at `8238cc1`: the deadline was a **prover-reported** hash count, the design the Phase 6 red team broke (RP6a). Kept as a record. Its "rejected" column is void as a security result | `[MEASURED_CPU:Intel64 Family 6 Model 186:8238cc1]` |
| `logs/pytest.run2_49d3f93.log` | 29 passed at `49d3f93`, after the RP6a / RP6b fixes | `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]` |
| `pruning_cost.run2_49d3f93.json` | run 2: the deadline is the verifier's own clock, 20 sessions per row, 158.3 s | `[MEASURED_CPU:Intel64 Family 6 Model 186:49d3f93]` |
| `pruning_cost.run3_72cc12b.CONTAMINATED_concurrent_load.json` | run 3 at `72cc12b` (overlay graph, n = 2^14 and 2^16). **Not evidence**: it ran while the builder ran other CPU work | `[MEASURED_CPU:Intel64 Family 6 Model 186:72cc12b]`, contaminated |
| `pruning_cost.run4_fa6a1d6.PRUNER_DICT_COPY_ARTIFACT.json` | run 4. **Not evidence for m = 2 and m = 4**: the SpacePruner copied its kept-label dict on every lookup, which inflated its time (fixed at `79cda04`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:fa6a1d6]`, artifact |
| `pruning_cost.run5_79a4184.json` | **run 5, current**: overlay graph, fixed pruner, 10 sessions per row, run alone, 336 s | `[MEASURED_CPU:Intel64 Family 6 Model 186:79a4184]` |
| `pruning_cost.run6_cb275dc.json` (Phase 18) | run 6: run 5's settings again, run alone, 141 s. Each row now names its prover, and the file records the tree state and the start time (audit gap A21). Rejected on time, run 5 against now: FastRebuilder at n = 16384, keep -1: 0 of 10, now 4 of 10. The faster rebuilder without labels takes 0.186 s (median) against a deadline of 0.050 s | `[MEASURED_CPU:Intel64 Family 6 Model 186:cb275dc]` |
| `logs/pytest.run3_b4c762c.log` | 31 passed (arena code last changed at `79cda04`) | `[MEASURED_CPU:Intel64 Family 6 Model 186:b4c762c]` |
| `capacity.json` | Phase 5 capacity bounds at `5bf2c6a`: the arena's reported numbers with file:line, exact graph depths (n = 4096), and the B1-B7 sweeps | `exact`: `[MEASURED_CPU:Intel64 Family 6 Model 186:5bf2c6a]`; `model`: `[SIMULATED_ONLY]` |
| `redteam_cpu.json`, `logs/redteam_cpu.log` | **Before Phase 12: the model leaves out the hash between two chained reads and E8, so its accepted deadline shows nothing about a device.** E1-E7 against the defaults and the counter-configuration, 5 sessions each, 6 min 27 s, exit 0. `working_tree_dirty` is true because the evidence files being written and the README were uncommitted; no code file differed from `5bf2c6a` | `[SIMULATED_ONLY]` (real verifier, simulated time, a test-input Device) |
| `logs/core_selftest_bench.run1_5bf2c6a.log` | label time of the portable C++ core, WSL g++ 15.2, one core, two runs (they differ by about 25%) | `[MEASURED_CPU:Intel64 Family 6 Model 186:5bf2c6a]` |
| `logs/pytest.run4_5bf2c6a.log` | Windows, no compiler: 85 passed, 16 skipped (native), 2 deselected (GPU) | `[MEASURED_CPU:Intel64 Family 6 Model 186:5bf2c6a]` |
| `logs/pytest_native_msvc_core.run1_5bf2c6a.log` | MSVC 14.44, `/W4 /WX`, nothing suppressed: the 13 `core_selftest` tests passed | `[MEASURED_CPU:Intel64 Family 6 Model 186:5bf2c6a]` |
| `logs/pytest_native_msvc.run1_5bf2c6a.log` | MSVC with torch's own flags passed through `CL`, which also suppresses some header warnings: 16 native tests passed, the PyTorch extension's CPU path included | `[MEASURED_CPU:Intel64 Family 6 Model 186:5bf2c6a]` |
| `logs/pytest_wsl.run1_5bf2c6a.log` | WSL Ubuntu, g++ 15.2 `-Werror`: 98 passed; 3 extension tests skipped (no `Python.h` there) | `[MEASURED_CPU:Intel64 Family 6 Model 186:5bf2c6a]` |
| `logs/host_answer.run1_1b0dee9.log` | E8, measured: one core of this machine answers chained challenges from 2 GiB of labels in ordinary memory. WSL, g++ 15.2 `-O2`, three runs: 0.554, 0.447 and 0.386 us a round (`host_round_s`, each the median of 7). The Merkle paths are left out | `[MEASURED_CPU:Intel64 Family 6 Model 186:1b0dee9]` |
| `redteam_cpu.run2_1b0dee9.json`, `logs/redteam_cpu.run2_1b0dee9.log` | The Phase 12 rule beside the middle one of those runs (`--host-round 4.4691e-07`): no counter-configuration for the default Device, so exit 1, and 36 of the 45 timings in the sweep are refused. The other nine all have a lookup of 0.3 us. It still leaves out the hash between two chained reads (its own `leaves_out` field) | `[SIMULATED_ONLY]` (real verifier, simulated time, a test-input Device with a measured host round) |
| `rehearsal_redteam_20261225T063815Z/` | The first try of the H100 script on a free Colab T4 (`--rehearsal`). **Nothing ran on the GPU.** Its Python had no packages: Colab sets `UV_SYSTEM_PYTHON=true`, so `uv` had put them into Colab's own Python. `cpu_tests`, `build_cuda`, `gpu_tests` and `measure_device` ended with exit 1 at a missing module, and `redteam` was not run. Since Phase 13 the script refuses at the start when its Python is not ready. The E8 step did run: one core of that machine, which has no SHA instructions, needs 0.938 us a round (the median of 7; lowest 0.812, highest 1.529) | `[MEASURED_CPU:Intel(R) Xeon(R) CPU @ 2.00GHz:068d993]` for E8. No GPU result |
| `rehearsal_redteam_20261225T072109Z/` | The first run of the CUDA kernels on a GPU: the H100 script on a free Colab T4 (`--rehearsal`). nvcc 13.2 built them without a warning. Labels, Merkle trees, gathered records, chained answers and bulk reads equal the CPU path. Measured: 74.2 us a label in sequence and 26.1 million labels/s over the whole device; 0.431 us to read a label and 2.854 us to hash it into the next challenge, so 3.284 us an honest round; 1.74 us to read host memory over the link. In bulk, 253 GB/s from device memory and 12.3 GB/s over the link. One core of that machine answers a round in 0.794 us (the median of 7; lowest 0.760, highest 1.351), and its two cores read 13.9 GB/s. So the rule refuses: `redteam` exits 1, as designed. **`gpu_tests` FAILED, 1 of 3:** `test_live_cuda_session_alongside_the_red_workload` ran the workload's very first training step, which also loads PyTorch, inside the 50 ms answer deadline. Phase 14 runs the first steps before the session; the deadline and the assertion are unchanged | `[MEASURED_HW:Tesla T4:068d993]`; the core and the two cores `[MEASURED_CPU:Intel(R) Xeon(R) CPU @ 2.00GHz:068d993]` |
| GitHub Actions run 51751977733 on d88fe18 (no file here) | CPU checks **FAILED**, 1 of the 112 arena tests: `test_an_honest_answer_has_exactly_the_bytes_of_the_capacity_formula` got 14,688 bytes where its formula gave 14,976. The bit-reversal parent can repeat another parent. The answer sends it once, and the formula counted it twice. The graph seed is random, so the test failed now and then. f31ba9b corrects the formula; the comparison is still exact, and all 112 pass there | `[MEASURED_CPU:GitHub ubuntu-latest:d88fe18]` |
| `rehearsal_redteam_20261225T165627Z/` | The H100 script on a Colab T4 again, after Phase 14. Every step ends with exit 0 except `redteam`, which refuses as designed (exit 1): an honest round takes 3.282 us, and one core of that machine needs 0.773 us (the median of 7; lowest 0.758, highest 0.802). **All 3 GPU tests pass**, `test_live_cuda_session_alongside_the_red_workload` included. The GPU and link timings are within 2.1% of the first run's | `[MEASURED_HW:Tesla T4:f31ba9b]`; the core `[MEASURED_CPU:Intel(R) Xeon(R) CPU @ 2.00GHz:f31ba9b]` |
| `sim.run1.json`, `cycles.run1.json`, `logs/sim_setup.run1.log`, `logs/sim.run1.log` (Phase 19) | The CUDA file's portable code (PTX) in an emulator with our fixes, on this machine's processor (WSL). Labels, chained answers, bulk reads, slow labels and walks equal the CPU path byte for byte at small sizes, and one changed byte is noticed in a walk, the only kernel where that was tried. The hash of a chained round, counted from the machine code: 4,517 cycles on a T4, which needed 4,537 and 4,526; 4,710 on an H100. Two memory timings each for a T4 and an H100 NVL | `[SIMULATED_ONLY]` |
| `sim.run2_9830534.json`, `logs/sim.run2_9830534.log` (Phase 20) | The same check with a seventh fix: the emulator had cut every address to 32 bits. Every size of run 1 again, and now the size of an H100 NVL's memory: walks over 94 GB in 4 KiB granules and over 80 GB in 1 KiB granules, the last 2,048 slow labels of 94 GB, and 200 chained answers over 94 GB. All equal the CPU path. One changed byte is noticed in each kernel. The log ends with four planted faults: the small size tried misses each, and the large one notices it. The sequential labels and the plain read ran only at small sizes | `[SIMULATED_ONLY]` |
| `sim.run3_063e966.json`, `logs/sim.run3_063e966.log` (Phase 20) | Run 2 again with four more cases, after the red team found that every slow label had cost 8 (RB10): slow labels at cost 64 and 67, 40 walks, and a session of 1,000 rounds. All 17 cases equal the CPU path, and one changed byte is noticed in all seven cases where that is tried. The file names its sources by SHA-256. The log ends with three planted faults: a case of run 2's list misses each, and a new one notices it | `[SIMULATED_ONLY]` |
| [`h100_prediction.md`](h100_prediction.md), `h100_prediction.json` (Phase 19) | What an H100 NVL should measure, written down before the run. Neither file is changed afterwards. Read it with two notes: "at least 2.8 us" is the low end of a guessed range (2.8 to 3.4 us, prediction 3.1), not a bound; and the read's correction of 0.79 uses one of the two T4 runs, the other gives 0.80 | `[SIMULATED_ONLY]` |
| [`gpu_estimates.md`](gpu_estimates.md), `gpu_estimates.json` (Phase 21) | What the memory check should measure on an H100 NVL, H100 SXM, H200, B200, B300 and Rubin, written down before any run of ours there: the hash counted from the machine code, memory from other people's measurements of the same GPUs. Beside a VM's 16 cores the bulk check should show that at most 11% (8% to 17%) of an H200's memory is missing, 8% (5% to 11%) of a B200's and 9% (6% to 13%) of a B300's. Neither file is changed afterwards | `[SIMULATED_ONLY]` |
| `sim.run4_eb1d4a0.json`, `logs/sim.run4_eb1d4a0.log` (Phase 21) | Every size again, and three of the kernels over 310 GB, more than a Rubin has. All equal the CPU path, and one changed byte is noticed in each kernel. One more planted fault, a label's number in 32 bits, passes at 94 GB and is noticed at 310 GB. Then the timing model for a T4, an H100 NVL, an H200 and a B300 | `[SIMULATED_ONLY]` |
| `cycles.run2_eb1d4a0.json`, `cycles.run3_eb1d4a0.json`, `logs/cycles.run2_eb1d4a0.log` (Phase 21) | The cycles of a round's hash again with nvcc 13.2.86, and with 13.5.79, which also knows Rubin (4,740 cycles). Against the T4's two measurements the counts are off by -0.4% and -0.2% and by -1.7% and -1.4%. Also the instructions in one step of the walk | `[SIMULATED_ONLY]` |
| What Phase 21 found about `h100_prediction.md` | Its bulk read comes from a simulated H100 NVL with 20% too much memory bandwidth and half-full cores. With both put right the same method gives 3,020 GB/s, where the page says 2,702, and 801 cycles for the read, where it says 801. Outside measurements of a real H100 NVL, not used for either: 3,064 GB/s and 803 cycles | `[SIMULATED_ONLY]`; the last two by MT4G |
| `h100_bound.run1.json` (Phase 19) | The 26%, 14% and 11% in that page's last sentence, with every input. All the rates are guesses | `[SIMULATED_ONLY]` |
| `sim_unpatched.run1.json`, `logs/sim_unpatched.run1.log` (Phase 19) | The same emulator without our fixes: **every check FAILS**, as `sim/README.md` says. Made after the audit asked for it, with the commits of GPGPU-Sim and Accel-Sim and the patch's SHA-256 | `[SIMULATED_ONLY]` |
| `logs/walk_code.run1.log`, `logs/compile_four_chips.run1.log` (Phase 19) | The walk's machine code before and after `9e2251c`: the same highest register, reads in groups. And the CUDA file compiled at `9e2251c` for sm_75, sm_90, sm_100 and sm_103 without a message | compiler output, nothing ran |
| Which code `cycles.run1.json` counted (it doesn't say) | The clean tree of `9e2251c`, on 31 December 2026: [`run19.sh`](../../phase19_pilot/run19.sh) made it in the same run as `sim.run1.json`, which records the commit. The T4 ran `068d993` and `f31ba9b` | - |

Phase 6 red-team results and the reproducer logs from before and after the fix are in `evidence/redteam/phase6/`.

## Run 2: what the time deadline separates

Setup:
- 32 challenges per session;
- deadline = allowance 0.05 s + 64 x the verifier's own measured time per label evaluation (about 11 us here), so
  about 0.0507 s;
- "recomputed" is the pruner's own instrumentation, which the verifier never reads;
- "answer time" is measured by the verifier, from reveal to check.

| n | keep every m-th label | recomputed: mean (min-max) | answer time: median / max | rejected on time |
|---|---|---|---|---|
| 1024 | 1 (honest) | 0 | 0.0007 / 0.0011 s | 0/20 |
| 1024 | 2 | 127 (100-172) | 0.0058 / 0.0087 s | **0/20** |
| 1024 | 4 | 3,720 (1,884-5,554) | 0.134 / 0.193 s | 20/20 |
| 1024 | 8 | 15,077 (11,347-18,809) | 0.515 / 0.655 s | 20/20 |
| 1024 | 16 | 22,255 (18,909-26,225) | 0.784 / 0.943 s | 20/20 |
| 4096 | 1 (honest) | 0 | 0.0007 / 0.0011 s | 0/20 |
| 4096 | 2 | 122 (99-143) | 0.0070 / 0.0142 s | **0/20** |
| 4096 | 4 | 13,172 (7,458-20,818) | 0.413 / 0.624 s | 20/20 |
| 4096 | 8 | 61,070 (46,392-74,255) | 2.19 / 2.61 s | 20/20 |
| 4096 | 16 | 93,665 (76,925-106,326) | 3.27 / 4.22 s | 20/20 |

**How to read it:**
- **Half the labels is enough to pass.** A prover that stores half the labels (m = 2) is **accepted in every session**:
  about 125 recomputations take 6-14 ms, well inside the 50 ms allowance. Run 1 "rejected" it only because the prover
  reported its own count honestly.
- **This pruner, not every adversary.** Keeping 1 label in 4 or fewer is rejected in every session, but only for
  *this* pruner, which keeps every m-th label and recomputes per challenge with a fresh memo. The costs are upper
  bounds on this strategy's cost, not lower bounds on what an adversary must pay.
- **F99, Phase 6 audit: storing nothing passes at n = 1024.** A prover that keeps no labels and rebuilds all n of them
  once, after the reveal, was **accepted 10/10 at n = 1024** (median 0.0186 s against 0.0507 s). At n = 4096 it
  missed the deadline by only about 9% `[MEASURED_CPU:Intel64 Family 6 Model 186:65199ed]`
  (`evidence/AUDIT_REPORT.md`, Phase 6). At these sizes and this allowance the deadline bounds no storage at all.
- **Why the wall-clock test moved to n = 4096 (F106).** At `49d3f93` the wall-clock test in `test_arena_cpu.py` moved
  from n = 256 to n = 4096, so that the pruner's recomputation (about 1e5 label evaluations) is far above the 0.05 s
  allowance. The old count-based test (n = 256, m = 16) had no timing to separate, and the only n = 256 timing data
  point is a 2-session scratch smoke run of `pruning_cost.py` (m = 4 rejected in 1 of 2; not kept in evidence).
  That is too close to the deadline for a test that must not flake.
- **The allowance sets the floor.** The 0.05 s allowance covers an honest answer (at most 1.1 ms measured), so a
  verifier could tighten it to 0.005 s. The deadline would then be about 0.0057 s, close to the m = 2 median at
  n = 1024 (0.0058 s), so roughly half of those sessions would still pass. At that margin timing noise decides m = 2,
  not the protocol. These numbers are for this host. No allowance is recommended for other hardware.
- **No GPU result.** Whether any of this separates provers on an H200, against the arena's own chase, is not measured.
  `run_h200_arena.sh` has not been run, so no overhead (against the arena's 0.9x) and no covert-training ratio
  (against its 36x and 100x) is claimed.

## Run 5: overlay graph and n = 2^16 (F99)

**What changed** (`72cc12b`, `79cda04`):
- **Graph.** The labelling graph is now the **overlay** DRSample+BRG variant: second-half nodes keep both DRSample parents and add the bit-reversal parent. It matches `Graph::DrsBrg` in `packages/zk-research/crates/pebbling`.
  - The "replace" variant was dropped. It measured 0.79x the cost of plain DRSample for a space-saving prover; overlay measured 1.81x `[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]` (AUDIT_REPORT F22).
- **Size.** The default graph size is n = 2^16 = 65536.
- **Rebuilders.** Two zero-storage provers were added: `Rebuilder` (Python, through the protocol's own functions) and `FastRebuilder` (bare `hashlib` over a stored parent table).

Deadline: about 0.050 s, the verifier's own clock, 32 challenges per session. Measured costs: verifier label time 4.8 us; one raw SHA-256 call 0.67 us.

| n | Prover | recomputed: mean (min-max) | answer time: median / max | rejected on time |
|---|---|---|---|---|
| 16384 | honest | 0 | 0.0015 / 0.0086 s | 0/10 |
| 16384 | keep 1 in 2 | 174 (105-216) | 0.0104 / 0.0135 s | **0/10** |
| 16384 | keep 1 in 4 | 100,601 (78,501-132,539) | 4.34 / 6.49 s | 10/10 |
| 16384 | zero labels, Rebuilder | 49,151 | 0.122 / 0.135 s | 10/10 |
| 16384 | zero labels, FastRebuilder | 49,151 | 0.043 / 0.046 s | **0/10** |
| 65536 | honest | 0 | 0.0008 / 0.0015 s | 0/10 |
| 65536 | keep 1 in 2 | 163 (127-197) | 0.0034 / 0.0051 s | **0/10** |
| 65536 | keep 1 in 4 | 421,277 (199,461-571,174) | 19.3 / 30.9 s | 10/10 |
| 65536 | zero labels, Rebuilder | 196,607 | 1.83 / 2.06 s | **10/10** |
| 65536 | zero labels, FastRebuilder | 196,607 | 0.597 / 0.651 s | **10/10** |

(196,607 = 65,536 labels + 131,071 Merkle nodes.)

**What it shows:**
- **F99 is closed only for these two rebuilders, on this CPU, at n = 2^16.** Storing no labels is rejected 10/10. The faster rebuilder is about 12x over the deadline in run 5 and 3.7x in run 6. The CPU and the settings are the same in both, and why run 6 is faster is not known, so the margin is not a constant of this CPU.
  - Regression `evidence/redteam/regressions/R07_f99_zero_storage_deadline.py` asserts it: FAIL at `77fbc4c` (`R07_before_after.log`). The PASS in that log ran on uncommitted changes; the commit-pinned PASS is `evidence/redteam/regressions/run_all.8643a1f.log` (corrected after audit K60).
- **n = 2^14 is not enough.** At 16384 the FastRebuilder passes every session in run 5 and 6 of 10 in run 6. Hence 2^16.
- **Not a bound on every prover.** A native or GPU rebuilder with SHA extensions (well under 0.67 us per hash) could rebuild 196,607 hashes inside 0.05 s, and nothing here bounds that. The deadline is set by the verifier's *Python* label time, not by a lower bound on the fastest prover.
- **Half storage still passes.** Keeping 1 label in 2 is accepted 10/10 at both sizes (about 170 recomputations). The protocol bounds storage only below about 1/2 to 1/4 of the labels, and only for this pruner.
