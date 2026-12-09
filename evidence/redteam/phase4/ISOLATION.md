# Phase 4 Step 4.4 - Isolation statement

Base `main` @ `7dcf6cd`. Worktree branch `worktree-agent-a635069d47c825536`, root confirmed under
`.claude/worktrees/` via `git rev-parse --show-toplevel` =
`C:/Users/rishu/dev/compute-verification-frontier/.claude/worktrees/agent-a635069d47c825536`.

## Isolation status: NO BREACH

I kept a complete append-only read audit in `READ_LOG.txt` (every path opened via Read / Get-Content /
Select-String / Glob / Grep, with a UTC timestamp). Running a binary is not a read; disassembling the eBPF
object with `llvm-objdump` and mining a binary's own embedded strings are binary analysis, not source
reads, and are logged as such.

## The ONLY inputs used

1. The read-only black-box export `.redteam_blackbox/`, copied READ-ONLY to a scratch dir OUTSIDE the repo
   (`<scratch>/blackbox/`, WSL `/mnt/c/.../blackbox`) and worked from the copy:
   - `MANIFEST.json` (per-file SHA-256; used to verify every binary before running and for run logs);
   - `bin/win/` (`cvf-bf16.exe`, `cvf-lookup.exe`, `pebble_bench.exe`), `bin/linux/` (`cp_verify`,
     `flexheg-sim`, `zk-vcad`, `gatesim`) - RUN, not read;
   - `usage/`, `samples/` (cvf-bf16 case64/case512 + commit.txt; cp_verify accepted-proof + rejected-proofs
     tables and `try_altered_copies.py`);
   - `contracts/` (schemas + RFCs);
   - `silicon/README.md`, `silicon/formal_properties/*.sby` (18), `silicon/reports/{gate2.md,gate_level.md}`,
     `silicon/netgw/pod_limiter.bpf.o` (disassembled only);
   - `pilot_interface/` (`closure/link.py`, `closure/criteria.py`, `closure/timechannel.py`,
     `TIMECHANNEL_README.md`) - the only pilot source READ.
2. To RUN (not read) the pilot time channel: `packages/pilot/src` was put on `sys.path` and `closure` was
   imported. No pilot source other than the three interface files above was opened.
3. Public external knowledge (IEEE-754 bf16 / round-half-to-even, logUp/lookup arguments, Schnorr /
   range-proof structure, eBPF ISA, token-bucket semantics).

## Forbidden paths - deliberately NOT read

None of the following were opened, grepped, globbed or read at any point:
- any `.lean` file; anything under `packages/zk-research/` (src, lean, real, crates, bridge, harness);
- `packages/silicon/rtl`, `firmware`, `src` (only the exported `.sby` configs, README, reports and the
  compiled `pod_limiter.bpf.o` were used);
- `external_bench/`;
- prior evidence READMEs describing internals: `evidence/track4_bf16/README.md`,
  `evidence/redteam/phase2c/**`;
- `silicon/reports/redteam_findings.md` and `silicon/reports/redteam_extensions_findings.md` - I saw these
  referenced in `silicon/README.md` and deliberately did NOT open them, because they describe prior internal
  red-team findings and would spoil the black-box premise.

The ALLOWED repo-side files I read are limited to the regression harness the brief permits:
`evidence/redteam/regressions/{run_all.py, R01_lean_zero_mult_malleability.py,
R02_pebbling_predictable_challenges.py}` (to match style and add R03), plus my own exploit scripts under
`evidence/redteam/phase4/exploits/`.

## Confirmations

- No GPU on this host; no weight files were opened; the time-channel work is `[SIMULATED_ONLY]`.
- Scoring code (`link.py`, `criteria.py`, `timechannel.py`) was RUN unchanged; nothing under
  `packages/` was patched. No implementation code was modified anywhere.
- New failing regression(s) live in `evidence/redteam/regressions/`, which `verify_oracle.py` does not run.
