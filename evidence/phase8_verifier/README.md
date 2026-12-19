# evidence/phase8_verifier: TA-REF and A27 in `cvf_inspector_agent.py` (Phase 8)

What changed and why: the Phase 8 sections of
[`evidence/benchmarks/verifier_challenge/README.md`](../benchmarks/verifier_challenge/README.md) and
[`evidence/redteam/RESIDUALS.md`](../redteam/RESIDUALS.md). This is a builder fix: no isolated red team has
re-attacked it, and no audit has reviewed it.

| File | What it is |
|---|---|
| `logs/before_d86f789.log` | Both Verifier Challenge suites in a clean `git worktree` at `d86f789`, before any Phase 8 edit: 109 passed and 1 xfailed. The xfail is the TA-REF row: a poisoned reference plus omitted honest jobs pass a lie with verdict 1 |
| `logs/after_phase8.log` | The same suites on the Phase 8 working tree (base `d86f789`): first the former xfail alone, which passes; then both suites, 122 passed and 1 xfailed. The new strict xfail is the residual: without a capture key, a phase folder deleted from the capture is not seen |
| `logs/verifier_challenge_803571a.log` | Both suites at the clean commit `803571a`: 122 passed and 1 xfailed (the same strict xfail) |
| `logs/loho_run8_803571a.log` | The console output of leave-one-host-out run 8 (`evidence/benchmarks/verifier_challenge/inspector_agent_loho.run8.json`), clean at `803571a`: equal to run 7 in every case |
| `busy_frac_read.py`, `busy_frac_read.json` | The read behind `BUSY_FRAC = 0.05`, saved as a file. Over the 28 nvidia-smi streams of the v0.1 traces, 93.15-99.5 % of each job's rows lie above 5 % utilisation, and the median utilisation is 0.51-1.0. One gap between phases is about 302 s, the others 1.2-2.1 s. The threshold was chosen after this read, so it is in-sample |

Tags:
- The tests are synthetic runs `[SIMULATED_ONLY]`.
- `busy_frac_read.json` is `[MEASURED_CPU:Intel64 Family 6 Model 186:d86f789]` (dirty) over
  `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`.
- The leave-one-host-out runs are in `evidence/benchmarks/verifier_challenge/`. Run 7 is the dirty tree; run 8 is
  the clean commit `803571a`, with the same verdicts.

    python -I evidence/phase8_verifier/busy_frac_read.py <verifier-challenge-traces clone> evidence/phase8_verifier/busy_frac_read.json
