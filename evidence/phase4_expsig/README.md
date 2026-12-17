# Phase 4 (A): bf16 exp and sigmoid tables, clean runs

What was run: `wsl_expsig.sh`, three times, each from a `git archive` tarball of the committed tree (no
working-tree files), in WSL2 Ubuntu 26.04 (kernel 6.18.33.2-microsoft-standard-WSL2, 16 CPUs, Intel Core 7 240H),
with a private elan (Lean 4.36.0) and Mathlib's packages hard-linked from a local cache. Each run builds the core
library and `cvf-bf16` with `bridge/wsl_lean_build.sh`, builds every module of `real/` from source, audits every
theorem's axioms twice (`evidence/track4_bf16/axiom_audit.py check` and CI's `.github/scripts/axiom_check.py`),
dumps both tables, checks them against an independent reference, and runs the controls, the mutation battery,
the no-weights trace and the forbidden-token scan. Every step's exit code is in `runs/<run>/suite.log`.

| Run | Tree | Result |
|---|---|---|
| `runs/run0-a589c79/` | a589c79 | **3 failing steps** (kept as recorded). `axiom_audit.py check` was passed the audit file's path in the build copy, which is outside the source tree it resolves against: `ValueError: ... is not in the subpath of ...` (`suite.log` lines 34-66). Fixed in 620aa79, which reads the audit files from the source tree and adds CI's `axiom_check.py`. Every other step passed. |
| `runs/run1-620aa79/` | 620aa79 | 0 failing steps |
| `runs/run2-620aa79/` | 620aa79 | 0 failing steps |

`runs/run_twice.log` holds both 620aa79 runs' exit codes and the hashes compared below. Output paths are written
`<OUT>`, and machine-identifying text was removed with `cvf_contracts.redact`. The leak scan reports 0 leaks.

## Results (runs 1 and 2 agree on every verdict)

- **Theorems** `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`:
  - `expTable_tight`, `expTable_attained`, `sigTable_tight` and `sigTable_attained` are in
    `packages/zk-research/real/lean/ZkReal/ExpSigTheorem.lean`.
  - The kernel evaluates the entry checkers on all 65,536 codes (`ChunksExp/C00`..`C15` and `ChunksSig/C00`..`C15`, by `decide +kernel`).
  - `decideBytesExp_true_exp` and `decideBytesSig_true_sig` tie the byte verifier to the tables.
  - Audits [MEASURED_CPU:620aa79]: core 229 declarations, `MainBf16` 1, `real/` 1,624. Every declaration has an answer, none uses an axiom outside the three, and none uses `sorryAx`. Both checkers agree (`axiom_audit_*.json`, `logs/axiom-check-*.log`).
- **Builds** [MEASURED_CPU:620aa79]:
  - `lake build` of `real/` from source exits 0: 674 s wall in run 1 and 257 s in run 2. The machine was also downloading and running CPU tests during run 1.
  - `cvf-bf16` sha256 is `45a93265...b385e2` in both runs, so the binary is reproducible across two clean builds.
- **Tables** [MEASURED_CPU:620aa79]: the Lean dumps hash to the pinned values in both runs.

  | Table | Pinned SHA-256 |
  |---|---|
  | exp | `32dba5d4...4ce0b1` |
  | sigmoid | `55256ef3...4af3c3` |
  | silu | `141dd709...3a6146` |

- **Independent reference** [SIMULATED_ONLY]: `expsig_reference.py` is a standard-library port with an 80-digit `decimal` check.
  - It rebuilds both tables byte for byte, with 0 entries differing from Lean.
  - No code exceeds the bound.

  | Table | Worst error over the bound | At code | Entry |
  |---|---|---|---|
  | exp | 0.99415836498914476163 | 0x3b7f | 0x3f80 |
  | sigmoid | 0.99610390268883045044 | 0x3c00 | 0x3f00 |

  exp has 49,714 finite entries. Its 15,566 +Inf entries are all at codes whose true value is at least 2^128 - 2^119.
- **Controls** (RFC-0008 harness, per function) [MEASURED_CPU:620aa79]:
  - C1-C8 and P2 rejected, and P1 was `prover_failed`: 10 of 10 as expected, with seeds drawn fresh each run.
  - Tamper: all 3 trials and all 512 sweep positions rejected, while the honest proof is accepted.
- **Mutation battery** (`t1_bf16_mutate.py`) [MEASURED_CPU:620aa79]: 0 accepts in either run.

  | Battery | Calls per function | Selection |
  |---|---|---|
  | Every single-bit flip of a 64-entry case | 8,576 | exhaustive |
  | Seeded sample of flips in a 512-entry case | 4,096 | seed 45423 |
  | 27 structural mutation families | 8,209 | — |

  Every call ends `reject` or `invalid`; the honest case is accepted.
- **Verify without weights** (`opentrace`, a ptrace tracer) [MEASURED_CPU:620aa79]:
  - The verifier opens exactly the four case inputs and nothing weight-like.
  - No GPU device or driver path is opened, with `CUDA_VISIBLE_DEVICES=""`.
  - The WSL VM exposes `/dev/dxg` (its GPU paravirtualization device), but the traced verifier does not open it.
  - `tracectl.json` is the positive control.
- **Forbidden tokens**: 0 hits in sources and build logs; the positive control finds its planted token.
- **Timing** [MEASURED_CPU:620aa79], median of 7, `timing-*.json`.

  | Function | Prover CPU (n=512 / 4,096 / 65,536) | Verifier CPU (n=512 / 4,096 / 65,536) |
  |---|---|---|
  | exp | 0.010 / 0.013 / 0.048 s | 0.015 / 0.111 / 1.21 s |
  | sigmoid | 0.014 / 0.018 / 0.057 s | 0.023 / 0.163 / 1.65 s |

## Reproduce

```
git -c core.autocrlf=false -c core.eol=lf archive --format=tar 620aa79 packages/zk-research packages/contracts \
    evidence/track4_bf16 evidence/phase4_expsig .github/scripts/axiom_check.py > expsig.tar
bash evidence/phase4_expsig/wsl_expsig.sh expsig.tar WORK MATHLIB_PACKAGES OUT
```

`MATHLIB_PACKAGES` is a `real/.lake/packages` folder at the manifest's revisions, hard-linked into place. Only
the project's own modules are built from source.
