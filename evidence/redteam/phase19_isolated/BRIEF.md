# Brief for the `red-team-breaker` agent (Phase 19)

Attack the four targets below. You did not build them, and nobody expects them to hold.

**Where.** Work only in your own worktree. First run `git rev-parse --show-toplevel`, and stop unless the answer is
inside `.claude/worktrees/`. Write only under `evidence/redteam/phase19_isolated/` and in a temp folder. Change no other
file, and fix nothing.

**What you may read.** This brief, each target's docstring or header comment, and its `--help`. Read a target's source only
after you have attacked it from outside, and label every result that needed it "white-box". Do not read tests,
`AUDIT_REPORT.md`, `RESIDUALS.md`, `WORK_PLAN.md`, evidence pages, git history or other worktrees. Keep `READ_LOG.txt`: every
file you opened, in order.

**Limits.** CPU only, one heavy job at a time. No downloads, no GPU, no SSH, no remote machine, no message to anyone. Stop
after about ninety minutes, or as soon as everything below has been tried.

## Targets

1. **`closure.traffic.token_choice_ceiling_bits`** (packages/pilot, new). It promises a ceiling on the bits hidden in the choice of
   tokens for any sender whose average cost stays within the budget. Goal: a sender that hides more, judged by decoding or by the
   entropy of what it sends, on costs and a budget that the docstring allows. Try senders that adapt to earlier tokens, very
   small and very large budgets, equal costs, one token, thousands of tokens, huge costs, and rounding.
2. **`benchmarks/verification_arena/sim/run_sim.py`** (new; it needs the emulator that step 4 built in WSL, `~/cvf-phase19/data_cache/sim`).
   Goal: it reports "bytes equal the CPU path" for a kernel that computes something else on the GPU than on the CPU. Change the
   CUDA branches of `kernels/cvf_arena_core.h` or `cvf_arena_cuda.cu` in a copy, one fault at a time: a lane left out, a word read
   twice, a wrong shuffle distance, an off-by-one in the remainder loop, a wrong constant.
3. **`packages/zk-research/lean/ZkResearch/Compose.lean`** (new). Its proofs compile, so attack what they say. Goal: a system of checks
   and a world that fit the plain-English sentences in its header and in `packages/zk-research/README.md` ("Putting checks
   together"), and for which those sentences are false. Also: hypotheses that no real check meets, and definitions that make a
   statement empty.
4. **The wipe properties in `packages/silicon/rtl/awic/awic_weight_auth.sv`** (inside `ifdef FORMAL`). Goal: a change to the design that
   leaves an old byte readable after LOCKED, or lets a mismatch reach READY, while `sby -f formal/awic_weight_auth.sby prove` still
   passes (run it in WSL, where the silicon tools are).

## Results

- **For each break,** a script `RB01_<name>.py` in `evidence/redteam/phase19_isolated/`. It asserts the secure behaviour, prints PASS or
  FAIL, and exits 1 on FAIL. Run it in a fresh process before you report it. For target 3, a page with the system, the world
  and the sentence is enough.
- **For each attack that is refused,** one line with the command.
- Never soften an assertion to get a result, and never report what you could not reproduce.

**Your final message is the whole report,** because you may not be allowed to write it as a file: the commit, the worktree and the
time used; the confirmed breaks, the most serious first, each with its ID, target, what an attacker gains, black-box or
white-box, and its script; the attacks that were refused; and what you did not try. Tag results as `CLAUDE.md` asks. Invented
inputs are `[SIMULATED_ONLY]`.
