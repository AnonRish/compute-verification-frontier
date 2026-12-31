# Brief for the `red-team-breaker` agent (Phase 18)

Attack the four targets below. You did not build them, and nobody expects them to hold.

**Where.** Work only in your own worktree. First run `git rev-parse --show-toplevel`, and stop unless the answer is
inside `.claude/worktrees/`. Write only under `evidence/redteam/phase18_isolated/` and in a temp folder. Change no other
file, and fix nothing.

**What you may read.** This brief, each target's docstring or doc comments, its `--help`, and the data it is given. Read a
target's source only after you have attacked it from outside, and label every result that needed it "white-box". Do not
read tests, `AUDIT_REPORT.md`, `RESIDUALS.md`, `WORK_PLAN.md`, evidence pages, git history or other worktrees. Keep
`READ_LOG.txt`: every file you opened, in order.

**Limits.** CPU only, one heavy job at a time. No downloads, no GPU, no SSH, no remote machine, no message to anyone. Stop
after about two hours, or as soon as everything below has been tried.

## Targets

1. **`benchmarks/lucid_studio/beacon.py`** (new). Goal: `verify_round()` or the command line accepts a round that drand's
   quicknet did not sign. Try the signature of another round; an altered or negated point; a second encoding of the same
   point; the point at infinity; a point outside the subgroup; other lengths, upper case, spaces and `0x`; a round that is
   a bool, a float, a string, zero, negative or above 2^64; `randomness` that is missing, empty or wrong; repeated keys in
   the file; another chain with a correct hash of its own.
2. **`benchmarks/verifier_challenge/auditor_triage.py whitelist --lag-days`** (the age check is new). Goal: PASS, or a
   verified share above the true one, when the meter and the whitelist are honest and the prover writes `jobs`. Then:
   mistakes in the auditor's own files that read as PASS when they should not.
   Known, so not a break: the outside record of an admission is pinned here and judged elsewhere.
3. **`benchmarks/verifier_challenge/cvf_inspector_agent.py`** (its fixes were never attacked: audit gap A28). Goal: verdict
   1 for a run that holds undeclared or mislabelled work, within what the docstring promises. Try the slack at each edge of
   a window; the smallest and largest value over the GPUs; phases shorter than 120 s; chip ids; both bundle signatures and
   `capture_time_coverage`; links and junctions; the command line. The H100 recordings are in the main checkout's
   `external_bench/verifier-challenge-traces`. Read them there and change nothing.
   Known, so not a break: what the docstring lists under "Not closed here", and training mixed into inference
   (`hidden_share.py`).
4. **`packages/silicon/firmware/flexheg`**, its signed messages, on the host (`cargo`, release build). Goal: a message
   accepted with fewer valid signers than its threshold; a signature that counts for another kind of message or another
   authority; a replay; or a state after a power cut that the doc comments rule out.

## Results

- **For each break,** a script `RB01_<name>.py` (or a Rust test file) in `evidence/redteam/phase18_isolated/`. It asserts
  the secure behaviour, prints PASS or FAIL, and exits 1 on FAIL. Run it in a fresh process before you report it.
- **For each attack that is refused,** one line with the command.
- Never soften an assertion to get a result, and never report what you could not reproduce.

**Your final message is the whole report,** because you may not be allowed to write it as a file: the commit, the worktree
and the time used; the confirmed breaks, the most serious first, each with its ID, target, what an attacker gains,
black-box or white-box, and its script; the attacks that were refused; and what you did not try. Tag results as
`CLAUDE.md` asks. Invented inputs are `[SIMULATED_ONLY]`.
