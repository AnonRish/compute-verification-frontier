## Phase 19 red-team report (isolated, read only public surfaces first)

**Setup.** Commit `264501cc8c2184e69d1f8b81d0b2d2e7a1bbd92d`. Worktree `<home>\dev\compute-verification-frontier\.claude\worktrees\agent-a1b5572839ed4711f`; `git rev-parse --show-toplevel` confirmed it is under `.claude/worktrees/`. I worked from 11:10 to 12:11 (about 61 minutes), CPU only, one heavy job at a time, nothing downloaded. Nothing was committed and nothing was fixed. The only new path in the repo is `evidence/redteam/phase19_isolated/`. I deleted the `__pycache__` folders my own imports created. `external_bench/` already existed when I started.

All output is in `<home>\dev\compute-verification-frontier\.claude\worktrees\agent-a1b5572839ed4711f\evidence\redteam\phase19_isolated\`. The files I opened are listed in order in `READ_LOG.txt`. The final fresh-process runs are logged in `run_log_RB01-RB06_windows.txt`, `run_log_RB07-RB11_wsl.txt` and `run_log_RB12-RB14_wsl.txt`. Every mutation run, including the refused ones, is in `runs_t2_fault_batch.jsonl` and `runs_t4_mutation_batch.jsonl`.

All 14 scripts were run in fresh processes and every one exited 1 (FAIL). RB01–RB06 run under Windows Python; RB07–RB14 must be run inside WSL with `python3`.

## Confirmed breaks, most serious first

1. **RB12 – target 4: the digest comparison is checked by no property.** `RB12_t4_digest_compare_unchecked_mismatch_reaches_ready.py`
   - Three one-line design changes all pass `sby ... prove` `[SBY_PROVED on the changed design]`:
     - (a) compare only the low 128 bits;
     - (b) `digest_match_q <= digest_equal | sha_digest[0]`;
     - (c) `assign digest_equal = 1'b1;`, which accepts every image.
   - Why: the properties only mention `digest_match_q`, which the design computes from `digest_equal`. Nothing ties either to `sha_digest == REF_DIGEST`.
   - My own bounded check finds READY with a wrong digest in all three; the unchanged design passes it `[SIMULATED_ONLY: sby bmc, IMAGE_BYTES=4, AW=2, depth 24]`.
   - **What an attacker gains:** with one RTL edit, unauthenticated weights reach `weights_ok` and the formal gate stays green.
   - (a) and (b) are black-box; (c) and the cause are white-box.

2. **RB13 – target 4: the "formally asserted" lock-step is not what is asserted.** `RB13_t4_hasher_input_not_tied_to_store_byte.py`
   - The assertion compares `wmem_wdata` with the input bus `wl_data`, not with what the hasher instance is actually fed.
   - Both changes pass `prove`: `.in_byte (wl_data ^ 8'h01)`, and `.in_valid(sha_valid && (wl_data != 8'h00))`.
   - My bounded check of the header's own sentence fails on both changed designs and passes on the original.
   - **Gain:** a time-of-check/time-of-use gap. The store can hold X = A ^ 0x01.. while the digest is computed over the authentic A. With the real SHA-256 this would give READY with unauthenticated weights; I did not simulate that part.
   - White-box.

3. **RB07 – target 2: `run_sim.py` emulates a stale binary and stamps the current commit on the result.** `RB07_t2_stale_emulator_binary_reported_equal.py`
   - It never builds anything. It runs whatever `emulator_check` is already in `--dir` and records `git rev-parse HEAD` plus `"tree": "clean"`.
   - I committed a walk-kernel fault (the butterfly starts at distance 8) as commit `a8e76dbd4aee`. The report said `all_as_expected: true` and "walk: bytes equal the CPU path".
   - A fresh build of that same commit gives BYTES DIFFER on both walks `[SIMULATED_ONLY]`.
   - **Gain:** clean-looking evidence for any faulty or malicious kernel committed after `setup_sim.sh` was run.
   - Black-box; reading the source afterwards confirmed it.

4. **RB08–RB11 – target 2: the fixed small sizes let size-dependent CUDA faults through.**
   - Each fault was rebuilt, `run_sim.py` was left unchanged and reported every check as expected. Each then differs from the CPU path on another valid size, where the clean build agrees.
   - The `run_sim.py` verdicts are black-box (the batch ran before I read its source). The direct runs at other sizes use `run_sim.Sim` and `FAST`, so they are white-box. All `[SIMULATED_ONLY]`; what this does on real hardware is `[GPU_REQUIRED_UNRUN]`.

   | ID | Fault | Size where GPU and CPU differ |
   |---|---|---|
   | RB08 | unrolled-loop bound `r + 6*32 < words` (an off-by-one) | `walk 64 224 8 3` |
   | RB09 | device `mul_hi64` returns `a >> 58` (a wrong constant; the tests only ever use 64 granules) | `walk 96 96 8 3` |
   | RB10 | `walk_kernel` ignores `blockIdx` (tests run 8 walks, one block) | `walk 64 96 16 3` |
   | RB11 | `label_kernel` ignores `blockIdx` (tests label 8 instances, one block) | `label 130 16` |

   - A realistic relative of RB09, a 32-bit approximation of the high product, also passes `run_sim.py`. It is exact for every power of two, and on the CPU it picks a wrong granule in 0.9% of steps at 78,125,000 granules. I could not emulate a size that large, so it is not counted as a break.
   - **Gain:** a "bytes equal the CPU path" certificate for bugs that only appear at production sizes.

5. **RB14 – target 4: the fail-closed branch for an illegal state is dead code to the proof.** `RB14_t4_illegal_state_branch_to_ready_passes.py`
   - Changing `default:` to go to `WA_READY` still passes `prove`. The reason is that `assert (state_q <= WA_LOCKED)` is proved from reset, so state 3'd7 never exists in the model.
   - Starting from a glitched state (3'd7, which is COMPARE with one bit flipped), the changed design reaches READY without a matching digest. The original design passes the same check (bmc depth 4).
   - **Gain:** the documented fault-injection defence can be removed while the gate stays green.
   - Black-box.

6. **RB01 – target 1: an infinite budget returns a ceiling of 0 bits.** `RB01_t1_infinite_budget_zero_ceiling.py`
   - `mean_cost` given as `float('inf')`, `numpy.inf` or `float('1e999')` returns `bits=0.0`. A uniform sender over three tokens at three positions (average cost 1) hides 4.755 bits.
   - Cause (white-box): at `beta=0`, `beta*n*mean_cost` is NaN, and the final `max(0.0, NaN)` returns 0.0.
   - **Gain:** an unbounded or overflowed budget certifies that nothing can be hidden, while log2(V) bits per token can be. `[SIMULATED_ONLY]`, black-box.

7. **RB04 – target 3: "exactly when … so the bound is exact" is false in constrained systems.** `RB04_t3_constrained_world_exactness.py`
   - Take checks C1(v; a) and C2(w; b) where "a is broken" is the same fact as "w occurs". Breaking {a} meets the condition and `singles` reports `[a]`, yet no possible world with only a broken hides v; it takes {a, b}.
   - The `single_iff` sentence fails the same way.
   - The error is in the safe direction, so an attacker gains nothing; what is false is the claim of exactness. Black-box system; the checker uses the Lean definitions.

8. **RB05 – target 3: randomized checks break the probability sentence.** `RB05_t3_randomized_check_breaks_undetected_bound.py`
   - With a one-round Freivalds check over GF(2), a violation stays hidden with probability 1/2 while the probability that its assumption is broken is 0. That contradicts the README sentence.
   - Lean's `SoundIn` is deterministic, so no randomized check meets it unless its own coin is listed as an assumption; neither the header nor the README says this.
   - White-box addition: the theorem requires `SoundIn` for every check in the list, so one randomized check anywhere voids every bound.

9. **RB06 – target 3: the `[LEAN_PROVED]` tag covers a weaker statement than the sentence.** `RB06_t3_union_bound_makes_undetected_le_empty.py`
   - `brokenWeight` is a sum over the listed assumptions (a union bound, and a duplicate counts twice), not the probability that some assumption is broken.
   - Example: five assumptions that always fail together, in 2 of 10 scenarios. The sentence gives 1/5; the theorem gives 1, which says nothing.
   - The sentence is true here, but it is not what was proved. White-box.

10. **RB02 – target 1: a NaN budget is accepted and returns 0 bits.** The check is only `mean_cost < 0`, so NaN passes it. This is an input-validation fail-open, not a sender beating the bound. Black-box.

11. **RB03 – target 1: rounding puts the result below an entropy a sender can reach exactly.**
    - Costs (0,1,1,1) at each position, budget 0.5. The ceiling falls short of the i.i.d. sender p=(1/2,1/6,1/6,1/6) by 1.15e-15 bits at n=5, 7.96e-11 at n=1000, and 2.7e-8 at n=20000 (that last figure from a probe only).
    - The gap grows roughly as n²·eps. The practical gain is negligible. Black-box.

## Attacks that were refused
- `python probe_t1_reference.py`: cost scale from 1e-300 to 1e300, m=0, m=1e-320, one token ×1000, equal costs, ragged rows. Never below the exact answer beyond rounding; the result is loose (but safe) outside s∈[1e-12,1e30] because beta is kept in [2^-200, 2^40]. Infinite cost entries and empty tables are refused.
- `python probe_t1_edges.py budget|costs|misc`: finite budgets up to the largest double, n·m overflow, costs up to 1.7e308, a budget of -0.0, a float32 budget. All correct or safe.
- `python probe_t1_large.py`: tuple, numpy, generator and float32 inputs give the same answer; a budget of 10**400 is refused; vocabularies of 150k, 32k×20 and 50×2000 compared with an mpmath Gibbs sender show no shortfall.
- `wsl -d Ubuntu -- python3 driver_t2_faults.py M1_shuffle_distance | M2_lane_left_out | M3_word_read_twice | M6_read_label_byte`: all four caught. M3 is caught only by `walk 64 512`, M6 only by `answer … 1`.
- `wsl -d Ubuntu -- python3 driver_t4_mutations.py T4M3 | T4M4 | T4M5 | T4M6 | T4M7`: proof FAILs (sby output lines 230, 185, 182, 231, 230).
- `T4M9_wipe_stops_early` and `T4M10_last_wipe_write_dropped`: rejected only as UNKNOWN (rc=4, induction fails), not FAIL. A gate that treats only FAIL as failure would let these through; I did not examine the gate.
- So no change left an old byte readable after LOCKED while the proof passed.
- Out of contract, not counted: cost rows whose cheapest token is not 0 (offset 1e12, n=50) come out 0.065 bits low. The docstring requires 0 for the top choice but the code does not check it (`probe_t1_offset_out_of_contract.py`).

## Smaller findings, not counted as breaks
- `assign locked = 1'b0` passes the proof; no property covers the `locked` output. I did not read what uses it.
- `run_sim.py` decides on the last `CVF` line of output and ignores exit codes.
- Outside a git checkout it reports `"tree": "clean"` with an empty commit.
- `singles` only reports assumptions that the caller lists in `as`.
- "Ten checks that share one assumption are worth one check" holds only against that shared assumption.
- Target 1's model assumes each position's costs are fixed; costs that depend on earlier tokens (as with a real language-model verifier) are outside it.

## Not tried
- Any real GPU, and PTX-versus-SASS or thread-scheduling differences `[GPU_REQUIRED_UNRUN]`.
- Emulating the 32-bit approximation fault at a size where it diverges.
- A real SHA-256 simulation of RB13.
- The sby `cover` task and `run_sim.py --time`.
- Building the Lean files or reading the `docs/` table.
- AWIC integration (`awic_top`/`awic_wmem`, a warm reset during WIPE).
- Numeric attacks on target 1 with adaptive senders beyond the Gibbs product sender.
