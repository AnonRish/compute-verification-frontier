# Phase 2C: red-team finding R01 (T1a-MALLEABILITY) closed in the Lean lookup verifier

Branch `worktree-agent-af945427b55b1c924`, base `da22735`. The code change is commit `dcc7aee`
(`dcc7aee0a4fc2306f6755af5f8f15470487a70a5`). Every run below that is not marked "before" or "dev"
ran on that commit with no uncommitted change under `packages/` (`packages_dirty: false` in
`runs.jsonl`). Environment (`environment.txt`): Intel Core 7 240H (Intel64 Family 6 Model 186),
Windows 11 Pro 10.0.26300, no GPU used; Lean 4.36.0, core only (Windows lake 5.0.0; WSL2 Ubuntu
26.04 with the private elan 4.5.0 in `/var/tmp/cvf-elan`); Windows Python 3.12.10, WSL Python 3.14.4.

Tags: `[LEAN_PROVED:<axioms>]` is a theorem checked by Lean 4.36.0 with the axioms that
`#print axioms` printed. `[MEASURED_CPU:Intel64 Family 6 Model 186:dcc7aee]` is a run on this CPU of
the code at `dcc7aee`. Counts of test outcomes carry the same tag.

## 1. The fix

`ZkResearch.decision` (`packages/zk-research/lean/ZkResearch/Verifier.lean`), the pure function
whose value `cvf-lookup verify` prints as `YES`:

```lean
def decision (fr : Framing) (xs ys : List Nat) (prf : LookupProof) (αs : List (Fin GP)) : Bool :=
  fr.commitmentOK && fr.sizeOK && fr.orderOK && multsPos prf && verifyHS xs ys prf αs
```

`multsPos prf := prf.all (fun e => decide (1 ≤ e.2))` (`Lookup.lean`) is computed from the proof
inside `decision`. It is not a Bool passed in through `Framing`. `Main.lean` prints
`NO: zero-multiplicity entry (non-canonical proof)` for it, after the commitment, size and order
messages. Nothing else in the verifier's code path changed.

## 2. What is proved

Every declaration below is in `scripts/AxiomAudit.lean`, which now also imports the executable's
`Main` module. All 59 audited declarations use only `propext`, `Classical.choice` and `Quot.sound`,
or a subset of them (`logs/final-axiom-audit.log`). That is the 33 from Phase 2A plus 26 new: the
defs `decision` and `multsPos`, and 24 theorems. The forbidden-token scan found 0 hits in the 13
`.lean` files and 0 `sorry` in both full build logs (`sorry-scan.txt`). The scanner has a positive
control: a scratch tree outside the repo with one planted token for each of its 7 patterns, plus a
build-log line reporting `sorry`. The scanner flagged 7/7 tokens and the log line.

| Theorem | Statement (a summary; the exact Lean is in the source file) | Axioms |
|---|---|---|
| `decision_sound` (a) | Statement and proof unchanged. If a claimed output is wrong, then for every proof and framing at most 2^-128 of the p^3 challenge triples are accepted. | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |
| `decision_mults_pos` (b) | `decision fr xs ys prf αs = true → ∀ e ∈ prf, 1 ≤ e.2`, for every framing, claim and challenge list | `[LEAN_PROVED:propext,Quot.sound]` |
| `decision_rejects_zero_mult` (b) | `(j, 0) ∈ prf → decision fr xs ys prf αs = false` | `[LEAN_PROVED:propext,Quot.sound]` |
| `canonical_unique` (c) | For any table `T` injective on rows `< tsize`, two proofs with `indicesOK`, strictly increasing rows (`List.Pairwise (·.1 < ·.1)`), `multsPos`, and `∀ t, (expand T p).count t = (expand T q).count t` are equal. `canonical_unique_perm`: the same with `(expand T p).Perm (expand T q)`. | `[LEAN_PROVED:propext,Quot.sound]` |
| `hsTable_inj` (c) | `i < CODES → j < CODES → hsTable i = hsTable j → i = j` (`CODES` = 2^16 rows) | `[LEAN_PROVED:propext,Quot.sound]` |
| `decision_canonical_unique` (c) | Two proofs accepted by `decision`, each at a nonempty challenge list (any framings and claims), with strictly increasing rows and equal per-value counts of `expand hsTable`, are equal. | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |
| `CvfMain.increasing_pairwise` (c) | Main's own order check: `increasing l = true → l.Pairwise (·.1 < ·.1)` | `[LEAN_PROVED:propext,Quot.sound]` |
| `CvfMain.accepted_unique` (c) | Takes the shape of `verifyCmd`'s call: `fr.orderOK = increasing prf` and challenges `[a1, a2, a3]`. Two accepted proofs with equal per-value counts of `expand hsTable` are equal. No order hypothesis is needed. | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |
| `decision_sound_perm` (extension) | `¬ (expand hsTable prf).Perm (zipWith pack xs ys)` implies at most 2^-128 of the p^3 triples are accepted, under any framing. This holds for a true claim too. | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |
| `decision_unique_whp` (extension) | Fix a claim. If two proofs with strictly increasing rows are each accepted on more than 2^-128 of the triples, they are equal. `CvfMain.accepted_unique_whp`: the same with `fr.orderOK = increasing prf` and no order hypothesis. | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` |

The audit also covers these helpers: `rowMult_cons`, `rowMult_eq_zero`, `eq_of_rowMult_eq`,
`count_expand`, `decision_indicesOK`, `length_of_mem_tuples`, `prodR_perm`,
`zero_mem_of_prodR_eq_zero`, `perm_of_prodR_eq` (over a domain with more than n elements, ∏(x - v)
determines the multiset), `verifyAt_count_le_of_not_perm`, `verifyRep_count_le_of_not_perm`,
`hswish_lookup_sound_perm` and `decision_accepts_some`.

Stretch goal (c) was achieved. Two proofs with strictly increasing rows, no multiplicity 0 and
expansions with equal per-value counts are equal. This is proved for any table injective on its
rows, and for the executable's `decision` together with Main's own order check. The extension was
not asked for: with `decision_sound_perm`, for each claim at most one proof with increasing rows is
accepted with probability above 2^-128.

What is not proved. The Phase 2A scope still applies: the parser and IO of `Main.lean`, the
compiler, and the uniformity of the OS random source. In addition:

- `verifyCmd` sets `fr.orderOK := increasing prf` and calls `decision fr xs ys prf [a1, a2, a3]`.
  We know this by reading `verifyCmd`, which is IO and is not modelled.
- The theorems prove that the entry lists (`LookupProof`) are equal. They do not prove that equal
  lists give equal `mult.bin` bytes (the u32 little-endian decoding in `entries` and `u32At`).
- `decision` checks that indices are in range only inside the per-challenge loop. That is why
  `decision_canonical_unique` assumes `αs ≠ []`. The executable always passes 3 challenges.

## 3. What was run `[MEASURED_CPU:Intel64 Family 6 Model 186:dcc7aee]`

| Check | Result | Evidence |
|---|---|---|
| R01 before: native build of unmodified `da22735`, `cvf-lookup.exe` SHA-256 `f237d7ea...044b` | FAIL (bypass present), as expected: `zero-multiplicity-padded proof ACCEPTED (exit 0, 'YES')` | `logs/baseline-R01-native.log` |
| R01 after: native Windows build of `dcc7aee`, SHA-256 `9fc825d4...2f89` | **PASS**: `padded proof rejected (exit 1, 'NO: zero-multiplicity entry (non-canonical proof)')` | `logs/final-R01-native.log` |
| R01 after: WSL Linux build of `dcc7aee`, SHA-256 `d70fdb3a...fb6a`, run in WSL (`CVF_LOOKUP_EXE`) | **PASS**, same line | `logs/final-R01-wsl.log` |
| `lake clean` then `lake build`, native Windows | exit 0, "Build completed successfully (39 jobs)", no warning, no `sorry` | `logs/final-lake-build-native.log` |
| `bridge/wsl_lean_build.sh` on the `git archive` of `dcc7aee` (tar SHA-256 `2256cb79...3279`) | exit 0, 39 jobs, no warning, no `sorry`. ELF links only libc, libm, libpthread, libdl and librt. | `logs/final-wsl-lean-build.log` |
| `lake env lean scripts/AxiomAudit.lean` | 59 declarations, the same number as the script's `#print axioms` commands; 0 outside the standard three | `logs/final-axiom-audit.log` |
| Forbidden-token scan (13 files + 2 build logs), and its positive control | 0 hits. The control flagged 7/7 planted tokens and the planted log line. | `sorry-scan.txt`, `logs/scan-forbidden-positive-control-2.log` |
| `hswish_lookup.py controls` (seed `0x26757e2c5dabb514`) | C1-C8 rejected, P1 prover_failed, P2 not_applicable. Summary: run 10, passed 9, accepted 0. Every honest twin and 4/4 honest proofs were accepted. | `controls.json`, `logs/final-controls.log` |
| `hswish_lookup.py tamper` (request seed `0x8636eb5e2bf79bab`) | Honest proof accepted. 3/3 seeded trials rejected. Sweep 512/512 rejected, no other verdict. | `tamper.json`, `logs/final-tamper.log` |
| `diff_cp.py`, the Phase 2A invocation. The Lean side is the native `cvf-lookup.exe`. The reference is `cp_ref` (cp_verify's arithmetic), run in WSL2. Its SHA-256, measured after the run, is `cd861361...e4e5`, the same as Phase 2A's `bridge/tools.json`, and the file's mtime is 2026-12-03. | PASS: 20,000/20,000 E3 lines and 1,203/1,203 tie lines agree. All six input and output SHA-256s are identical to Phase 2A's `bridge/diff_cp.json`. | `diff_cp.json`, `logs/final-diff-cp.log`, `logs/final-cp-ref-sha.log` |
| Red-team `t1_lean_mutate.py case`, in WSL on the Linux build | Byte-identical to Phase 2B's case (four SHA-256s). Honest proof accepted. | `case512.json` |
| Red-team `t1_lean_mutate.py families`, in WSL on the Linux build | 8,083 calls, **0 accepted** (Phase 2B: 205), 0 neither. `insert-zero-mult` 200/200 and `insert-many-zero-mult` 5/5 now rejected with the new message. `move-mass-to-neighbour` (510) and `zero-mult-row-2^16` (1) were already rejected by the lookup check. They are now rejected earlier, by the new zero-multiplicity check. Every other family has the same reasons as in Phase 2B. | `families-summary.json` |
| Red-team `t1_lean_mutate.py flips`, in WSL on the Linux build | Every single-bit flip of `mult.bin`, `meta.txt` and `claimed.txt`: 58,352 calls, **0 accepted**, 0 neither. `mult.bin` 32,704 reject, `meta.txt` 1,072 reject, `claimed.txt` 7,956 reject + 16,620 invalid: the same counts as Phase 2B. The only change in reasons is in `mult.bin`: 511 flips that set a multiplicity to 0 are now caught by the new check rather than the grand product. | `flips-summary.json`, `logs/final-t1a-flips-wsl.log` |
| R01 before, on Linux: the Phase 2A Linux build `fd48303a...c130d`, from Lean sources identical to `da22735` | FAIL (bypass present), as expected | `logs/baseline-R01-wsl-old-build.log` |
| Linux reproducibility: a second `wsl_lean_build.sh` of the same tarball into a fresh directory | The same `cvf-lookup` SHA-256, `d70fdb3a...fb6a` | `logs/final-wsl-lean-rebuild.log` |
| `python .claude/hooks/verify_oracle.py` (empty stdin, worktree root), run at 19:36 and 19:43 UTC | exit 0 both times, no FAIL line. It covers forbidden tokens, contracts pytest, `lake build`, `cargo test` and the tag lint. | `logs/final-verify-oracle.log`, `logs/final-verify-oracle-2.log` |

`summary.json` is derived from these files by `summarize.py`. Wall-clock times are perturbed:
another task's AddressSanitizer runs of cp_verify were active in WSL during the WSL steps. The
Windows build is not bit-reproducible (link timestamps, Phase 2A section 3), so its SHA-256
identifies this build only.

## 4. Run log

`runs.jsonl` is append-only, with one line per run. That includes the dev builds and probes, and
the failures. `logs/` holds the full output of each run. `runlog.py` wraps each command and records
the git HEAD and whether `packages/` was dirty. Runs that ended non-zero:

- `dev-build-all-2`: a compile error, `decide` on a goal with a free variable. Fixed with `simp`.
- `dev-probe4`: a scratch probe of a name that does not exist (`reduceIte`).
- `baseline-R01-native` and `baseline-R01-wsl-old-build`: the expected FAILs before the fix.
- `scan-forbidden-positive-control` and `scan-forbidden-positive-control-2`: the expected exit 1.
  The first ran on the uncommitted tree and planted only 6 of the 7 patterns: there was no
  `--unsound-skip-` token, although its note says "each kind". The second ran at `dcc7aee` and
  planted all 7. The table cites the second.

`dev-build-lookup-1-correction` corrects that run's `packages_dirty` flag. The flag was false
because of a pathspec bug in `runlog.py`, fixed before the next run. One `git commit` call failed
because PowerShell split the message into extra pathspecs, so nothing was committed. It was retried
with `-F`, and the failure is recorded by hand in the `git-commit-1-failed` line.

`final-diff-cp`'s note quotes the SHA-256 of `cp_ref` from Phase 2A. `final-cp-ref-sha` then
measured it. `final-summarize` counted 50 audited declarations, because it read `runlog.py`'s
matched lines, which are capped at 50. `final-summarize-2` reads the whole log, finds 59 and checks
that against the script, so `summary.json` comes from the second run.
