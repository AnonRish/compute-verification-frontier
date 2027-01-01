# Brief for the `red-team-breaker` agent (Phase 20)

Attack the five targets below. You did not build them, and nobody expects them to hold.

**Where.** Work only in your own worktree. First run `git rev-parse --show-toplevel`, and stop unless the answer is
inside `.claude/worktrees/`. Write only under `evidence/redteam/phase20_isolated/` and in a temp folder. Change no other
file, and fix nothing.

**What you may read.** This brief, each target's docstring or header comment, its `--help`, and the data it is given. Read a
target's source only after you have attacked it from outside, and label every result that needed it "white-box". Do not read
tests, `AUDIT_REPORT.md`, `RESIDUALS.md`, `WORK_PLAN.md`, evidence pages, git history or other worktrees. Keep `READ_LOG.txt`:
every file you opened, in order.

**Limits.** CPU only, one heavy job at a time. No downloads, no GPU, no SSH, no remote machine, no message to anyone. Stop
after about ninety minutes, or as soon as everything below has been tried. Take the targets in this order.

## Targets

1. **`benchmarks/verifier_challenge/cvf_inspector_agent.py`.** Goal: verdict 1 for a run that holds undeclared or mislabelled
   work, within what the docstring promises. Five things that nobody has attacked yet, each with records that are complete and in
   order: work inside the slack at each edge of a window; work on one GPU only, so that only the smallest or the largest value over the
   GPUs moves; phases shorter than 120 s, and work split into such phases; links and mounts on Linux (in WSL); every option of the
   command line. The H100 recordings are in the main checkout's `external_bench/verifier-challenge-traces`. Read them there and
   change nothing. Known, so not a break: what the docstring lists under "Not closed here", and training mixed into inference.
2. **The proof of `packages/silicon/rtl/awic/awic_weight_auth.sv`** (the blocks `FORMAL` and `HASHER_PORTS`). Goal: a change to the
   design outside those blocks after which `sby -f formal/awic_weight_auth.sby prove` still passes (in WSL, where the silicon tools
   are), and which lets a wrong image reach `weights_ok`, leaves an old byte in a locked store, or reports `locked` wrongly.
   Known, so not a break: the proof assumes logic without faults, except the one state encoding that nothing uses.
3. **`closure.traffic.token_choice_ceiling_bits`** (packages/pilot) **and `benchmarks/verification_arena/sim/run_sim.py`**, after repairs. Goals:
   a sender that hides more bits than the ceiling, on costs and a budget that the docstring allows; and a result file of `run_sim.py` that says
   "all as expected" for kernels that are not this checkout's, or that failed, or that compute other bytes than the CPU path for walks, slow labels or chained
   answers over up to 94 GB. It needs the emulator in WSL, `~/cvf-phase19/data_cache/sim`. A full run takes several minutes, so plant few faults.
   Known, so not a break: faults of the sequential labels and the plain read that show only at large sizes.
4. **`packages/zk-research/lean/ZkResearch/Compose.lean`.** Its proofs compile, so attack what they say. Goal: a system of checks and a world
   that fit the plain-English sentences in its header, in `packages/zk-research/README.md` ("Putting checks together") or above the table
   in `docs/ASSUMPTION_MAP.md`, and for which those sentences are false.
5. **`benchmarks/verifier_challenge/auditor_triage.py whitelist`.** Goal: PASS, or a share above the true one, when the meter and the whitelist are
   honest and the prover writes `jobs`. Known, so not a break: a job's GPU-seconds are its own claim, and its evidence is judged elsewhere.

## Results

- **Every script first shows that the honest case is accepted.** Without that, a refusal shows nothing: say so, and don't count it.
- **For each break,** a script `RB01_<name>.py` in `evidence/redteam/phase20_isolated/`. It asserts the secure behaviour, prints PASS or
  FAIL, and exits 1 on FAIL. Run it in a fresh process before you report it.
- **For each attack that is refused,** one line with the command and the rule that refused it, as the target names it.
- Never soften an assertion to get a result, and never report what you did not run or could not reproduce.

**Your final message is the whole report,** because you may not be allowed to write it as a file: the commit, the worktree and the
time used, read from a clock; the confirmed breaks, the most serious first, each with its ID, target, what an attacker gains, black-box
or white-box, and its script; the attacks that were refused; and what you did not try. Tag results as `CLAUDE.md` asks. Invented
inputs are `[SIMULATED_ONLY]`.
