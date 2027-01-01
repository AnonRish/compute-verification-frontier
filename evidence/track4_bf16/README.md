# Track 4, Step 4.1 (Phase 4, Track A): the bf16 true-SiLU verifier `cvf-bf16`

Source commit `1e45a37` on branch `worktree-agent-a861df115ae1ae06c` (base `main` = `9685dd0`).
This directory is added by the commit after it and changes nothing under `packages/`.

Host: Windows 11 Pro 10.0.26300, Intel64 Family 6 Model 186 (Intel Core 7 240H), 16 logical CPUs.
No GPU was used. Lean 4.36.0 (commit `611c117b`) on Windows (the user's elan 4.2.4) and in WSL2
Ubuntu 26.04 (kernel 6.18.33.2, the private elan 4.5.0 in `/var/tmp/cvf-elan`). Lake 5.0.0.
Windows Python 3.12.10, WSL Python 3.14.4, gcc 15.2.0. Record: `logs/env-windows-1.log`,
`logs/wsl-bf16-2.log`.

Tags:
- `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`: checked by the Lean 4.36.0 kernel. The axiom
  audit of every declaration lists no other axiom.
- `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]`: measured on this CPU with binaries built from
  `1e45a37`.
- `[SIMULATED_ONLY]`: a float64, mpmath or Python model. Not a proof.

There is no GPU or HBM claim here.

## 1. Results

| Item | Result | Tag | Evidence |
|---|---|---|---|
| Table theorem, all 65,536 codes (`ZkReal.siluTable_correct`) | NaN ↦ 0x7FC0, +Inf ↦ +Inf, -Inf ↦ -0; every finite code: \|T(x) - silu(x)\| ≤ 2^-8 \|silu(x)\| + 2^-120, with silu(x) = x/(1+exp(-x)) over ℝ | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | `logs/axiom-audit-real-2.log` |
| Tightness (max error / bound over finite codes) | in [0.996103, 0.996104]: ≤ 0.996104 everywhere (`siluTable_tight`), ≥ 0.996103 at 0x3C00 (`siluTable_attained`) | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | same |
| Tightness, numeric | 0.99610390268883045044 at 0x3C00 (mpmath, 400 bits); float64 0.996103902688842; 0 of 65,280 finite codes over the bound | `[SIMULATED_ONLY]` | `t2_silu_gap_bf16.json` |
| Byte decoder and canonical order | u32 LE round trip both ways, wrong lengths rejected, strictly increasing rows, byte-level uniqueness of accepted proofs | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | `logs/axiom-audit-core-2.log` |
| End to end on raw bytes (`ZkReal.decideBytes_true_silu`) | accepted on more than a 2^-128 fraction of challenge triples ⇒ claim bytes = encode (map T request) | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | `logs/axiom-audit-real-2.log` |
| Axiom audit | core 184/184 (59 old + 125 new), `main` of cvf-bf16 1/1, real 558/558. Union = {propext, Classical.choice, Quot.sound}. | `[LEAN_PROVED:propext,Classical.choice,Quot.sound]` | `axiom_audit_*-2.json` |
| Forbidden tokens | 44 files, 0 hits. 8 build logs, 0 `sorry`. The positive control finds all 11 planted patterns. | - | `scan_forbidden.txt`, `scan_forbidden_posctl.txt` |
| Builds from clean | core (Windows): exit 0, 58 jobs. real (Windows): 5 batches, all exit 0, 4,641 jobs. core (WSL, `git archive`): exit 0, twice, same SHA-256 | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | `logs/clean-build-*.log`, `logs/wsl-bf16-*.log` |
| Controls C1-C8, P1, P2 | 10/10 as expected. C1-C8 rejected, P1 `prover_failed`, P2 rejected (3,773 table entries and 24 of 512 positions differ) | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | `controls-2.json` |
| Tamper | honest proof accepted. 3/3 seeded trials and 512/512 single-position claim mutations rejected | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | `tamper-2.json` |
| Bit flips | n=64 case, exhaustive: 8,576 calls, 0 accepted, 0 without a verdict. n=512 case, 4,096 of 65,856 seeded flips: 0 accepted, 0 without a verdict | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | `t1/run2/` |
| Mutation families | 8,207 calls in 27 families, 0 accepted, 0 without a verdict | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | `t1/run2/families-summary.json` |
| Verify without weights (WSL, Linux build) | `cvf-bf16 verify`: YES. It opened only its four input files, plus libc and the loader files, `/dev/urandom` and three `/proc`/`/sys` files. 0 weight-like paths, 0 GPU device or driver paths, `CUDA_VISIBLE_DEVICES=""`. The positive control saw the model written and read. | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | `wsl/run2/trace.json`, `wsl/run2/tracectl.json` |
| A4: the same trace for `cvf-lookup` after the R01 fix | YES. 0 weight-like paths, 0 GPU paths. The positive control passes. | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | `wsl/a4-cvf-lookup/` |
| R01, R02 regressions | R01 PASS (Windows and Linux builds), R02 PASS | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | `logs/regressions-1.log`, `logs/r01-direct-*.log` |
| Pinned table | `cvf-bf16 dump-table` SHA-256 = `bf16PinnedHex` (`141dd709...3146`) on Windows (both builds) and Linux. The Python port of the Lean table matches all 65,536 entries. | `[SIMULATED_ONLY]` for the port | `logs/dump-table-win-2.log`, `silu_reference.json` |
| Timing | verifier median CPU: 0.22 s (n=512), 0.78 s (n=4,096), 8.73 s (n=65,536). Proof 4,128 / 31,936 / 331,296 bytes | `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` | `timing.json` |
| `.claude/hooks/verify_oracle.py` (empty stdin, worktree root) | exit 0 | - | `verify_oracle.log` |
| RMSNorm | NOT_RUN | - | - |

## 2. What is proved

Two Lake packages:
- **core** (`packages/zk-research`) has no dependency. It holds the executables and every
  integer-level theorem.
- **real** (`packages/zk-research/real`) depends on Mathlib. It proves the real-analysis statement
  about the core's definitions.

Section 4 says why Mathlib is needed.

### 2.1 The table theorem (`real/lean/ZkReal/Theorem.lean`)

`bf16val c` is the IEEE value of a finite code: ±`magU c`/2^133, with `magU c` = M if E = 0 and
(128+M)·2^(E-1) otherwise. `bf16val_ieee` proves it equals (-1)^s·2^-126·M/128 (subnormal) and
(-1)^s·2^(E-127)·(1+M/128) (normal). `silu x := x / (1 + Real.exp (-x))`.

```lean
theorem siluTable_correct (c : ℕ) (hc : c < 65536) :
    (isNaN c = true → siluTable c = canonNaN) ∧
      (c = posInf → siluTable c = posInf) ∧
      (c = negInf → siluTable c = negZero) ∧
      (isFin c = true → isFin (siluTable c) = true ∧
        |bf16val (siluTable c) - silu (bf16val c)| ≤ |silu (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120)

theorem code_cases (c : ℕ) (hc : c < 65536) :
    isFin c = true ∨ isNaN c = true ∨ c = posInf ∨ c = negInf

theorem siluTable_tight (c : ℕ) (hc : c < 65536) (hfin : isFin c = true) :
    isFin (siluTable c) = true ∧
      |bf16val (siluTable c) - silu (bf16val c)| ≤
        996104 / 1000000 * (|silu (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120)

theorem siluTable_attained :
    996103 / 1000000 * (|silu (bf16val 15360)| / 2 ^ 8 + 1 / 2 ^ 120) ≤
      |bf16val (siluTable 15360) - silu (bf16val 15360)|

theorem silu_tendsto_atTop : Tendsto silu atTop atTop
theorem silu_tendsto_atBot : Tendsto silu atBot (𝓝[<] 0)
```

The special codes are as follows.
- **NaN.** All 254 NaN codes, either sign and any payload, map to the canonical quiet NaN 0x7FC0.
- **±Inf.** +Inf ↦ +Inf and -Inf ↦ -0. These follow the two limits above. `code_cases_exclusive`
  proves the four cases are disjoint.
- **Finite codes.** ±0 and all 254 subnormals are finite codes, so the error bound covers them.
  The table maps +0 ↦ +0 and -0 ↦ -0 (`t2_silu_gap_bf16.json`). `negZero_fin` proves that -0 is
  finite and has value 0.

The bound is FlashProve-Next's `Elem_f` row for silu (`specs/06`, `@3f2bc4c`) with u = 2^-8 (the
bf16 `Store_k` roundoff) and η_silu = 2^-120. The code contract there sets `u_elem = 2^-21`,
`u_store = 2^-8` and `eta_silu_log2 = -120`. The proved bound uses only the store term and η.

**How the finite-code bound is proved.** One general lemma covers every code, and the kernel
evaluates a Boolean checker on all codes.
- `ZkResearch.Bf16.checkCode rn rd c` is a Nat-only Boolean entry checker (core, `Bf16.lean`). It
  tests the entry against both ends of an exact rational enclosure `encl c` of |silu(x)|.
- `ZkReal.checkCode_sound` is proved once, with Mathlib, for all codes:

  ```lean
  theorem checkCode_sound {rn rd c : ℕ} (hρ : rn ≤ 256 * rd) (hfin : isFin c = true)
      (h : checkCode rn rd c = true) :
      isFin (siluTable c) = true ∧
        (rd : ℝ) * |bf16val (siluTable c) - silu (bf16val c)| ≤
          rn * (|silu (bf16val c)| / 2 ^ 8 + 1 / 2 ^ 120)
  ```

  Its ingredients:
  - `encl_sound`: the enclosure contains |silu(x)|. The proof uses Taylor degree 11 with the
    remainder from `Real.exp_bound'`, `Real.exp_nat_mul` for the squarings, and explicit bounds for
    |x| ≥ 128, using `Real.exp_one_gt_d9` and `Real.add_one_le_exp`.
  - A convexity step, `between`: the bound holds at the true value if it holds at both enclosure
    ends.
- `ZkReal.checkCode_all (c) (hc : c < 65536) : checkCode 996104 1000000 c = true`. The Lean kernel
  evaluates the checker:
  - 256 theorems `chunk_000`..`chunk_255` of 256 codes each, every one by `decide +kernel`. They
    depend on no axiom.
  - The theorems are joined by the proved lemma `checkFrom_add`.

  `native_decide`, `Lean.ofReduceBool`, `implemented_by`, `extern`, `axiom` and `opaque` are not
  used anywhere (`scan_forbidden.txt`).

### 2.2 Byte decoding and canonical order (`lean/ZkResearch/Bytes.lean`, core)

```lean
theorem decodeWords_encode (vs : List Nat) (h : ∀ v ∈ vs, v < 2 ^ 32) :
    decodeWords (encodeWords vs) = some vs
theorem encode_of_decodeWords (bs : List UInt8) (vs : List Nat) (h : decodeWords bs = some vs) :
    encodeWords vs = bs
theorem decodeWords_none_of_mod (bs : List UInt8) (h : bs.length % 4 ≠ 0) : decodeWords bs = none
theorem decodeWords_length (bs : List UInt8) (vs : List Nat) (h : decodeWords bs = some vs) :
    bs.length = 4 * vs.length
theorem decodeCodes_some {bs : List UInt8} {xs : List Nat} (h : decodeCodes bs = some xs) :
    decodeWords bs = some xs ∧ ∀ x ∈ xs, x < 65536
theorem decodeCodes_inj (bs bs' : List UInt8) (xs : List Nat) (h : decodeCodes bs = some xs)
    (h' : decodeCodes bs' = some xs) : bs = bs'
theorem decodeMeta_length (bs : List UInt8) (m : Meta) (h : decodeMeta bs = some m) : bs.length = 48
theorem encode_of_decodeMeta (bs : List UInt8) (m : Meta) (h : decodeMeta bs = some m) :
    encodeMeta m = bs
theorem decodeEntries_length (bs : List UInt8) (es : List (Nat × Nat))
    (h : decodeEntries bs = some es) : bs.length = 8 * es.length
theorem encode_of_decodeEntries (bs : List UInt8) (es : List (Nat × Nat))
    (h : decodeEntries bs = some es) : encodeEntries es = bs
```

The executable runs the tail-recursive `decodeWords`. The theorems are stated about it, through
`decodeWords_eq` (it equals the structural `decodeWordsSpec`). Each format rejects inputs it does
not fully consume:
- A length that is not a multiple of 4 is rejected.
- `meta.bin` must be exactly 48 bytes: the magic, version 1, n, d and the 8 commitment words.
- `mult.bin` must be a whole number of 8-byte (row, multiplicity) entries.

Trailing bytes are therefore rejected, because decode followed by encode gives back the input.

### 2.3 The verifier over raw bytes (`lean/ZkResearch/Bf16Verifier.lean`, `TableLookup.lean`)

`decideBytes commitArg req claim metaB mult αs` is the verdict of `cvf-bf16 verify`. It decodes the
four byte strings. It then checks the framing:
- the command-line commitment and the proof's commitment both equal the pinned SHA-256 of the
  table file;
- the declared sizes match;
- the rows are strictly increasing.

Finally it runs `decisionF Bf16.siluTable`: positive multiplicities, the length guards and the
lookup argument over Goldilocks F_p with three challenges. `TableLookup.lean` proves the lookup
argument for any table f with `f j < 2^16`. `decisionF_sound` is the generic form of Phase 2's
`decision_sound`.

```lean
theorem decideBytes_sound (commitArg : String) (req claim metaB mult : List UInt8)
    (xs ys : List Nat) (hx : Bytes.decodeCodes req = some xs) (hy : Bytes.decodeCodes claim = some ys)
    (hwrong : ys ≠ xs.map Bf16.siluTable) :
    ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB mult)).length *
      2 ^ 128 ≤ GP ^ 3
theorem decideBytes_lengths {commitArg : String} {req claim metaB mult : List UInt8}
    {αs : List (Fin GP)} (h : decideBytes commitArg req claim metaB mult αs = true) :
    ∃ m : Bytes.Meta, Bytes.decodeMeta metaB = some m ∧ metaB.length = 48 ∧
      req.length = 4 * m.n ∧ claim.length = 4 * m.n ∧ mult.length = 8 * m.d
theorem decideBytes_rejects_zero_mult (commitArg : String) (req claim metaB mult : List UInt8)
    (αs : List (Fin GP)) (prf : LookupProof) (he : Bytes.decodeEntries mult = some prf) (j : Nat)
    (hj : (j, 0) ∈ prf) : decideBytes commitArg req claim metaB mult αs = false
theorem decideBytes_unique_whp (commitArg : String) (req claim metaB mult metaB' mult' : List UInt8)
    (hp : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB mult)).length * 2 ^ 128)
    (hq : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB' mult')).length * 2 ^ 128) :
    metaB = metaB' ∧ mult = mult'
```

**End to end** (`real/lean/ZkReal/Theorem.lean`):

```lean
theorem decideBytes_true_silu (commitArg : String) (req claim metaB mult : List UInt8)
    (h : GP ^ 3 <
      ((tuples (List.finRange GP) 3).filter (decideBytes commitArg req claim metaB mult)).length *
        2 ^ 128) :
    ∃ xs : List ℕ, Bytes.decodeCodes req = some xs ∧
      Bytes.decodeCodes claim = some (xs.map siluTable) ∧
      ∀ x ∈ xs, x < 65536 ∧
        (isNaN x = true → siluTable x = canonNaN) ∧
        (x = posInf → siluTable x = posInf) ∧
        (x = negInf → siluTable x = negZero) ∧
        (isFin x = true → isFin (siluTable x) = true ∧
          |bf16val (siluTable x) - silu (bf16val x)| ≤ |silu (bf16val x)| / 2 ^ 8 + 1 / 2 ^ 120)
```

Read with uniform independent challenges, this says: a claim that is not the table's output, or
whose bytes are not the canonical encoding, is accepted with probability at most 2^-128.

### 2.4 What the executable runs

`MainBf16.main` calls `CvfBf16.run`. `CvfBf16.verifyCmd` does the following:
1. It reads the four files with `IO.FS.readBinFile`.
2. If the request or the claim file is unreadable, or does not decode by `Bytes.decodeCodes`, it
   prints `INVALID:` and exits 2. `decideBytes` is `false` on such input. A missing `meta.bin` or
   `mult.bin` gives `NO:` and exit 1.
3. It draws three challenges with `sampleGF`: rejection sampling from 8 bytes of
   `IO.getRandomBytes`.
4. It prints `YES` and exits 0 **exactly when** `decideBytes commitArg req claim metaB mult
   [a1, a2, a3]` is `true`. Otherwise `explain` prints a `NO:` diagnostic and the process exits 1.

`explain` only runs after a `false` verdict and cannot change it. Every check in the verdict is
inside the proved function `decideBytes`: decoding, framing, ordering, the multiplicity check and
the lookup check. `verifyCmd` calls nothing else to decide.

Not proved, established by reading the code:
- that `verifyCmd` maps `decideBytes = true` to `YES`/exit 0;
- that it passes the bytes it read and the three sampled challenges.

Not modelled at all:
- that `IO.FS.readBinFile` returns the file's bytes;
- that `IO.getRandomBytes` is uniform and independent;
- the Lean compiler, the C compiler and runtime, and the OS.

## 3. Tightness: why 0.9961 and not 0.5

The bound is relative: 2^-8·|silu(x)|, one bf16 unit roundoff times |f(x)|. A correctly rounded
result y' of y in the binade [2^e, 2^(e+1)) has |y' - y| ≤ half an ulp = 2^(e-8). Relative to |y|,
that is 2^-8·2^e/|y|. This tends to 2^-8 as |y| tends to 2^e from above.

So the ratio error / (2^-8 |y|) of correct rounding approaches 1/(1+2^-8) = 256/257 = 0.99610895.
That value is reached for y just above 1+2^-8 times a power of two. A ratio near 0.5 holds only for
y near the top of a binade, or for a bound stated in ulps.

At x = 2^-7 (0x3C00), silu(x) = 0.0039215087114527591... lies just below the midpoint
2^-8 + 2^-16 of its two bf16 neighbours:

| Neighbour | Ratio | Notes |
|---|---|---|
| 0x3B80 = 2^-8 | 0.99610390268883045044 | the table's entry, correctly rounded |
| 0x3B81 | 0.99611403557141306167 | the other neighbour |

These ratios are `[SIMULATED_ONLY]` (mpmath, `logs/tightness-neighbours-1.log`). No bf16-valued
table can do better at that code, so the measured maximum is the minimum any bf16 table can reach.
The proved bracket [0.996103, 0.996104] encloses it. Rounding the lower end of the enclosure with
`rne` gives the correctly rounded result here. On all 65,280 finite codes the table equals an
mpmath 400-bit correctly rounded reference: `correct_rounding_mismatches: 0` in
`silu_reference.json`, `[SIMULATED_ONLY]`.

## 4. Mathlib, and what the build needed

**Why Mathlib.** The required statement is about the real function x/(1+exp(-x)). Core Lean 4 has no
real numbers and no exp. Mathlib supplies ℝ, `Real.exp`, the Taylor remainder bound
`Real.exp_bound'`, `Real.exp_one_gt_d9` and the limit API. These are definitions and theorems
checked by the same kernel, with the same three axioms (the audit covers every declaration of
`real/`).

Mathlib is kept out of the executables. The core package (`lakefile.toml` comment) has no
dependency: `cvf-lookup`, `cvf-bf16` and every core theorem build without Mathlib and without
network, as before.

**Pin.** `real/lakefile.toml` requires Mathlib `v4.36.0`. `real/lake-manifest.json` pins the
following revisions:

| Package | Revision |
|---|---|
| mathlib | `fc4f59e577feb1a4956671bc04ac18aaaf8cd842` |
| batteries | `b4b25a38` |
| aesop | `66ff77cf` |
| Qq | `ff055a2f` |
| proofwidgets | `2f0f3520` |
| plausible | `054b228c` |
| importGraph | `8370c640` |
| LeanSearchClient | `4fb58e74` |
| Cli | `50810f72` |

**Cache, not source.** The prebuilt `.olean` files came from `lake exe cache get`. 11 of the cache
files did not decompress, because Windows paths exceed 260 characters (`logs/mathlib-cache-get-2.log`;
the first attempt, `mathlib-lake-update-1`, failed on 4,851 files). The retry ran from the
`subst Q:` drive. None of the 11 modules is in the import closure of `real/lean`:
`mathlib_closure.json` lists 1,989 Mathlib modules in the closure and an empty intersection. No
build log has a `Built Mathlib.` line, so Mathlib was not built from source.

**Options.** `ZkReal/Silu.lean` sets `set_option exponentiation.threshold 512`. Without it the
elaborator refuses to evaluate the literal 2^399 that appears in the large-|x| enclosure. This is an
elaborator limit and does not affect the kernel.

**Warning.** The only build warning is Lake's: "imports `Mathlib.Analysis.Complex.ExponentialBounds`
... designed for use with the module system".

**Generated sources.** `real/scripts/gen_chunks.py` and `axiom_audit.py gen` regenerate the
committed chunk files and audit inputs byte for byte: `git status` is clean after each run
(`logs/gen-chunks-repro-1.log`, `logs/axiom-audit-gen-repro-1.log`).

## 5. Battery details

Two batteries ran:
- **Battery 1**, before the source commit. Tree `9685dd0` plus the then-uncommitted sources.
  Binary `cvf-bf16.exe` `0e2bfb8a...f40b`, linked at 06:53:04 UTC. Every core `.lean` file and the
  lakefile were last written before that time, and they are byte-identical to `1e45a37`.
- **Battery 2**, on the clean Windows build of `1e45a37`. Binary `3394785c...2425`.

Battery 1's binary was deleted by `lake clean`. Windows builds are not bit-reproducible, so its
SHA-256 cannot be regenerated, and the whole battery was re-run on the clean build. Both batteries
gave the same verdict counts and the same per-family rejection reasons. The tables below quote
battery 2. Every count and time in this section is
`[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]` unless it is marked otherwise.

**Controls** (`packages/contracts/checks/controls.py` through `harness/bf16_silu_lookup.py`; n = 512):

| Control | What it does | Result |
|---|---|---|
| C1 | change the last claimed code | rejected |
| C2 | change one request code | rejected |
| C3 | the perturbed model's commitment | rejected |
| C4 | replay for another request | rejected |
| C5 | truncate the largest part | rejected |
| C6 | 5 seeded bit flips | rejected |
| C7 | swap two proofs | rejected |
| C8 | drop a part | rejected |
| P1 | perturbed model | `prover_failed`: the model's SHA-256 is not the commitment |
| P2 | other precision: binary32 silu truncated to bf16 | rejected: 3,773 of 65,536 entries differ, 24 of 512 request positions differ |

Result: 10/10 as expected (`controls-1.json`, `controls-2.json`).

**Tamper** (`tamper-2.json`). Honest proof accepted. 3/3 seeded trials rejected. 512/512 positions
of a 512-code claim with the claimed code +1 mod 2^16 rejected.

**Bit flips** (`t1_bf16_mutate.py`; cases in `t1/case64`, `t1/case512`). Regenerating the cases in
battery 2 gave byte-identical files (`t1/*-run2.json`).

Every single-bit flip of `request.bin`, `claimed.bin`, `meta.bin` and `mult.bin` of the n=64 case:

| File | Flips | Result |
|---|---|---|
| total | 8,576 | 6,528 `NO`, 2,048 `INVALID` |
| request.bin | 2,048 | the 1,024 flips in a code word's high half are `INVALID` (code ≥ 2^16); the other 1,024 are `NO` |
| claimed.bin | 2,048 | the same split |
| meta.bin | 384 | all 384 `NO` |
| mult.bin | 4,096 | all `NO`: 2,615 lookup check, 1,417 order, 64 zero multiplicity |

The n=512 case, 4,096 seeded flips (seed 0xB16F) out of 65,856: 3,089 `NO` and 1,007 `INVALID`.
Neither case has any accepted flip or any flip without a verdict.

The runs.jsonl note of `t1-flips-case512-sample-1` says the population is 65,792. The summary
JSON's 65,856 is correct: 511 distinct rows.

**Mutation families** (`t1/run2/families-summary.json`): 8,207 calls, 0 accepted, 0 without a
verdict. The families:
- truncated and extended `mult.bin`;
- rows and multiplicities pushed past 2^16 / 2^31;
- mass moved to a neighbour row;
- swapped, duplicated and split rows, and dropped entries;
- 200 single and 5 bulk zero-multiplicity insertions;
- 15 `meta.bin` variants: magic, version, n±1, d±1, other and perturbed commitments, truncated,
  extended, big-endian, text;
- 5 command-line commitment variants;
- request/claim framing: extend, truncate, +2^16, swapped;
- another NaN payload claimed;
- sign flips;
- dropped and empty parts.

**Verify without weights** (WSL2, `wsl_bf16.sh` + `wsl_trace_bf16.py`; the method and filters of
`bridge/wsl_bridge.py` `trace`/`tracectl`). The Linux build is from `git archive` of `1e45a37`
(core.autocrlf=false, core.eol=lf; tar SHA-256 `8cede5cd...8441`) with `bridge/wsl_lean_build.sh`.

The case dir held only `commit.txt`, `request.bin`, `claimed.bin`, `proof/meta.bin` and
`proof/mult.bin`, made on Windows by `harness/bf16_silu_lookup.py case` (n = 4,096). The work dir
held 0 weight-like files. `opentrace` (from `bridge/opentrace.c`) ran `cvf-bf16 verify` with
PATH=/usr/bin:/bin, `CUDA_VISIBLE_DEVICES=""`, LC_ALL=C:
- Verdict: exit 0, YES.
- 19 events.
- Opened: exactly the four input files, `/dev/urandom`, the loader cache, libc/libm/libdl/libpthread/
  librt, `/proc/sys/vm/overcommit_memory`, `/sys/devices/system/cpu/online` and
  `/sys/kernel/mm/transparent_hugepage/enabled`.
- Attempted without success: `/proc/version_signature`.
- 0 weight-like paths and 0 GPU paths. `/dev/dxg` and `/usr/lib/wsl/lib` exist in this WSL but were
  not opened. There is no `/dev/nvidia*` and no `nvidia-smi`.

Positive control: `cvf-bf16 dump-table model/silu_bf16_table.safetensors` and `cat` of it each show
one weight-like open, and the written file's SHA-256 is the pinned one.

`wsl/run1/` holds the same result from the first run. That run's log lost its environment section:
`wsl.exe` wrote the Linux stdout and stderr into the Windows log file at separate offsets, so the
gcc warnings overwrote it. Run 2 adds `exec 2>&1`.

The only compiler output is gcc's `-Wformat-truncation` warning on `opentrace.c:99`, which is in the
log.

**A4** (`wsl_a4_lookup.sh`). `bridge/wsl_bridge.py trace` and `tracectl` were run on the Linux
`cvf-lookup` of `1e45a37`, which carries the R01 fix, with a `harness/hswish_lookup.py case` input
(n = 4,096):
- YES.
- The only case files opened were `request.txt`, `claimed.txt`, `proof/meta.txt` and
  `proof/mult.bin`.
- 0 weight-like paths and 0 GPU paths.
- The positive control passes, and the model SHA-256 = the pinned hswish table `10e8f2f3...c77e`.

**Timing** (`timing.json`, `logs/timing-1.log`). Run alone, with no build or battery running.
Windows, `cvf-bf16.exe` `3394785c`, 7 repetitions per size. Verifier = the `cvf-bf16 verify`
process.

| n | distinct rows | proof bytes | verifier CPU median [min, max] s | verifier wall median [min, max] s | peak RSS |
|---|---|---|---|---|---|
| 512 | 510 | 4,128 | 0.219 [0.188, 0.250] | 0.262 [0.220, 0.330] | ≤ 13.2 MB |
| 4,096 | 3,986 | 31,936 | 0.781 [0.547, 0.906] | 0.928 [0.688, 1.035] | ≤ 15.3 MB |
| 65,536 | 41,406 | 331,296 | 8.73 [8.13, 10.05] | 9.47 [8.46, 10.46] | ≤ 47.3 MB |

All 21 verdicts were accept. `[MEASURED_CPU:Intel64 Family 6 Model 186:1e45a37]`.

The verifier recomputes every distinct row from the exact definition, at about 0.2 ms per row at
n = 65,536. The single traced Linux run at n = 4,096 used 0.18 s user CPU under ptrace. It is one
run, not a benchmark.

**Binaries (SHA-256).** Windows builds differ between links. The relink probe (`pe_diff.py`,
`logs/pe-diff-1.log`) relinked `cvf-bf16.exe` from the same objects and got exactly 2 differing
bytes: the COFF header TimeDateStamp and the CodeView debug-directory TimeDateStamp, i.e. the link
time. This is a cause of AUDIT_REPORT A3. The Linux builds reproduce.

| Binary | SHA-256 | Source |
|---|---|---|
| `cvf-bf16.exe`, battery 1 (pre-commit tree) | `0e2bfb8a589668c45b71c2b1a7b5aa6c5f804bdfb5fba10d325c6f1e205cf40b` | `logs/sha-preclean-1.log` |
| `cvf-lookup.exe`, pre-commit tree | `ca399719a6fee363c3457ed497ca600f3748e649a0dded7f7f12a6e0c01db6db` | same |
| `cvf-bf16.exe`, clean build of `1e45a37` | `85fc5540d8995b42ad36d575656d0119877e5b77d1a5d0dcd88dd8baa5d32121` | `logs/clean-build-core-1.log` |
| `cvf-bf16.exe`, relinked (battery 2, timing) | `3394785c87bc53ad8b613c5a5d92913b961589e3253c203939bf3541ef2f2425` | `logs/relink-cvf-bf16-1.log` |
| `cvf-lookup.exe`, clean build of `1e45a37` (R01) | `9a6765803c49cbe863275fdaebceadef032536d2348cc6387b360a07250c800a` | `logs/clean-build-core-1.log` |
| `cvf-bf16`, Linux, `1e45a37` (both WSL builds) | `cc4c171e68e49ad065e9d2e8eb93809264bc74c8f6d9d0ad1a0f4aff4d8fae64` | `logs/wsl-bf16-1.log`, `-2.log` |
| `cvf-lookup`, Linux, `1e45a37` (both WSL builds) | `773248224659aecae9d694dc10d87d01e0565e725215ad1b0f66046a0f1a35b4` | same |
| `opentrace`, Linux (from `opentrace.c` `4a5ae5b1...5a8a`) | `6f6a20b17376b326e51ad7cbed72104e842518824b204ba623ff01545aad9670` | same |

`cvf-lookup`'s Lean source did not change, but its binaries did: its root module `ZkResearch` now
imports the new modules, so more code is linked. R01 and the A4 trace were re-run on these binaries.

**WSL Lean provisioning.** Nothing was installed or downloaded in this step.
- `/var/tmp/cvf-elan` already held elan 4.5.0 (`36ddaff58 2026-11-30`; files dated Dec 3 21:09) and
  the toolchain `leanprover--lean4---v4.36.0`.
- `bridge/wsl_lean_build.sh` runs `elan-init.sh` only if `$ELAN_HOME/bin/elan` is missing.
- `lean --version`: Lean 4.36.0, x86_64-unknown-linux-gnu, commit `611c117bfaf7b7ae1cfcf246ce6fba31e8f509e9`,
  Release.
- The build wall time was 16 s for 58 jobs, both times.

## 6. NOT proved / NOT run

- **NOT proved:**
  - IO: `IO.FS.readBinFile` returns the file's bytes.
  - The uniformity and independence of `IO.getRandomBytes`. `sampleGF`'s rejection sampling makes a
    uniform F_p element only if the bytes are uniform.
  - That `verifyCmd` maps `decideBytes = true` to `YES`/exit 0 and passes its inputs unchanged
    (code reading only).
  - The Lean compiler, clang/gcc, the C runtime, Windows and Linux.
  - The Python prover and harness.
  - FlashProve-Next's composite contract beyond the silu `Elem_f` row.
- **NOT proved for `cvf-lookup`:** its text formats are parsed by unproved code, as before.
  Section 7 explains why the R01 residual is unchanged for `cvf-lookup`.
- **NOT run:**
  - RMSNorm: the SiLU work used the step's time, so `NOT_RUN`.
  - No GPU or HBM work. No CUDA. No Modal.
  - The real package was built only on Windows. In WSL only the core was built, because a Mathlib
    cache download in WSL was not attempted.
  - No red-team run: Blue/Red isolation needs a separate worktree reading public interfaces only.
- **Limits of the battery:** the bit-flip run on the n=512 case is a 4,096-flip sample, not
  exhaustive. The timing figures are Windows-only.

## 7. Effect on R01, T2-SILU, A4 and A3

- **R01 residual** ("Byte-level uniqueness of `mult.bin` (u32 decoding) is not proved"; "that
  `verifyCmd` sets `orderOK` ... and passes 3 challenges is established by reading the code only"):
  - **Closed for `cvf-bf16`.** Its formats are binary and the decoders are proved:
    `encode_of_decodeWords`, `decodeWords_encode`. Framing and ordering are computed inside the
    proved `decideBytes`. `decideBytes_unique_whp` proves byte-level uniqueness of accepted
    `meta.bin`/`mult.bin` `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`.
  - What remains is only that `verifyCmd` passes the read bytes and three sampled challenges to
    `decideBytes` (code reading) and the unmodelled IO/RNG.
  - **Unchanged for `cvf-lookup`** (text formats, `Main.lean` not modified).
  - The R01 regression still PASSes on the rebuilt `cvf-lookup` (Windows and Linux).
- **T2-SILU:**
  - **Closed for `cvf-bf16`.** The proved statement is about the real silu, for every bf16 code,
    with FlashProve-Next's silu `Elem_f` bound (u = 2^-8, η = 2^-120): max ratio ≤ 0.996104
    `[LEAN_PROVED:propext,Classical.choice,Quot.sound]`.
  - The re-run of the T2 measurement gives 0.99610390 and 0 of 65,280 finite codes over the bound
    `[SIMULATED_ONLY]`. Phase 2A's hard-SiLU table gave 257.0 and 36.4 % over the bound, on the Q8.8
    code space.
  - **Still OPEN for `cvf-lookup`**: hard-SiLU on Q8.8, unchanged. Its proof must still not be cited
    for true SiLU.
- **A4** (verify-without-weights after the R01 fix): **run** on the Linux build of `1e45a37`. The
  result is 0 weight-like and 0 GPU paths for both `cvf-lookup` and `cvf-bf16`, with passing positive
  controls.
- **A3** (Windows reproducibility): still not reproducible bit for bit. The observed cause, for a
  relink, is the two link timestamps. (Since 31 December 2026 there are two settings with which the
  Windows builds are reproducible: [`windows_builds`](../phase20_runs/README.md).)

## 8. Failed runs and anomalies

`runs.jsonl` holds every run (84 lines, including 3 hand-recorded `"manual": true` lines for runs
not made through `runlog.py`). `failed_runs.jsonl` holds the 8 non-zero exits:

| Run | Cause | Resolution |
|---|---|---|
| `dev-build-bytes-1` | `if_pos` deprecation and a `rw` mismatch | fixed: `ite_eq_left`/`ite_eq_right` |
| `mathlib-lake-update-1` | 4,851 cache files failed: MAX_PATH | retried |
| `mathlib-cache-get-2` | 11 cache files failed: MAX_PATH | outside the import closure (section 4) |
| `dev-build-cvf-bf16-1` | "unknown module prefix CvfBf16" | added the `CvfBf16` `lean_lib` |
| `dev-build-silu-1`, `-2`, `-3` | proof errors while developing `ZkReal.Silu` | fixed in the source, `dev-build-silu-4` OK |
| `mathlib-closure-1` | the closure script read `import` lines inside doc comments, and so reported all of Mathlib as the closure | `mathlib-closure-2` parses the header only |

Other anomalies:
- **`wsl-bf16-1`:** the log lost its environment section (section 5). The run's results are in
  `wsl/run1/`.
- **Battery 1 vs battery 2 wall times:** battery 2's bit-flip and family runs ran next to the
  clean `real/` build. Their wall times (e.g. 478 s against 150 s) are not performance figures.
- **Clean `real/` build:** it ran in 5 batches to bound memory, with peak process-tree RSS
  ≤ 2.18 GB. It deleted `real/.lake/build` only. The Mathlib cache in `real/.lake/packages` was kept.
- **Unlogged commands:** `lake --help` and a few read-only inventories are not tests. The
  hand-recorded ones are in `runs.jsonl`.

## 9. Files

| Path | What |
|---|---|
| `runlog.py` | the run wrapper |
| `logs/` | one log per run, each with a header and footer |
| `axiom_audit.py` | generates the audit inputs and checks the logs |
| `scan_forbidden_bf16.py` | the forbidden-token scan and its positive control |
| `silu_reference.py`, `t2_silu_gap_bf16.py` | `[SIMULATED_ONLY]` cross-checks |
| `t1_bf16_mutate.py` | bit flips and mutation families |
| `wsl_bf16.sh`, `wsl_trace_bf16.py`, `wsl_a4_lookup.sh` | WSL build and traces |
| `mathlib_closure.py` | missing oleans vs the import closure |
| `pe_diff.py` | PE byte diff |
| `artifacts/silu_bf16_table.safetensors` | `dump-table` output, SHA-256 = pinned |
| `verify_oracle.log` | `.claude/hooks/verify_oracle.py` before the commit |

Reproduce:
1. Core: `cd packages/zk-research && lake build && lake env lean scripts/AxiomAudit.lean`.
2. Real: `cd packages/zk-research/real && lake exe cache get && lake build && lake env lean scripts/AxiomAudit.lean`.
   On Windows, run these from a short path (e.g. a `subst` drive) because of MAX_PATH.
3. Battery: the commands are in each `runs.jsonl` record.
