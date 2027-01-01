# Track 2 ZK evidence: Phase 2A

This directory holds the evidence for three pieces of work:

- a Lean 4 lookup verifier with a proved 2^-128 bound;
- a bridge to FlashProve's `cp_verify`, which is tested and not proved;
- a CPU pebbling probe with DRSample and DRSample+BRG.

Runs are kept append-only. Failed runs are in `failed_runs.jsonl`, and what was not done is in `BLOCKERS.md`.

## Context

| | |
|---|---|
| Branch | `worktree-agent-ad813696bb8e7d4f6`, based on `7dbee66` |
| Commits | `346a48b` Lean library and executable; `51faf8d` controls harness; `6880328` pebbling crate; `d13ec72` bridge; `a036cc7`, `0c2bd26`, `e9ee6e8`, `557b2af`, `0220249` bridge fixes and the tracer's positive control; `6bd2d8a` markdown output of the pebbling summary; `6ef6e9d` provenance of the ported `tagged` helper; `93f2e27` the Linux Lean build script prints its whole output. Each run below names the commit it ran at. |
| CPU | Intel Core 7 240H: Intel64 Family 6 Model 186 Stepping 2, 10 cores, 16 logical CPUs (`Win32_Processor`). Windows 11 Pro 10.0.26300 |
| Linux | WSL2: Ubuntu 26.04 LTS, kernel 6.18.33.2-microsoft-standard-WSL2, g++ 15.2.0 (Ubuntu 15.2.0-16ubuntu1), Python 3.14.4 |
| Lean | 4.36.0 (`leanprover/lean4:v4.36.0`), core only, no Mathlib. Windows: lake 5.0.0. Linux: private elan 4.5.0 in `/var/tmp/cvf-elan` |
| GPU | None used, and none visible to any run here (see section 5) |

Upstream checkouts were read only, from the parent checkout's `external_bench/`:

| Repository | SHA |
|---|---|
| FlashProve | `9e2bdd8ff5bf9c62f18263d7dac189b0400b260c` |
| FlashProve-Next | `3f2bc4c9eedbfc8cc6fb103c85deee9d3268edae` |
| inference-proofs | `25769c4a10ae4e14681c886da0f64ef64e1d4db6` |
| poc-memory-exhaustion | `ad5a14aeda119c61ed01bd9fef619c64ae8083da` |
| verification-arena | `9dfbc91469c4c4e388fab4827f72da4813d04164` |
| zk-inference-prover | `eb95bfa887299d1637550228d42086c27cbb2b3b` |

### Tags

| Tag | Meaning |
|---|---|
| `[LEAN_PROVED:<axioms>]` | A theorem checked by Lean 4.36.0, with its printed axioms. `std` stands for `propext, Classical.choice, Quot.sound`; a subset is listed when fewer are used. |
| `[MEASURED_CPU:Intel64 Family 6 Model 186:<commit>]` | A run on this CPU of the code at `<commit>`. Counts of test outcomes carry the same tag. |
| `[SIMULATED_ONLY]` | Not used. Nothing is extrapolated. |

## 1. What is proved, and what is only tested

| Statement | Status |
|---|---|
| If any claimed output code differs from hard-SiLU of its request code, then for every proof and every framing, the pure function `decision` accepts at most a 2^-128 fraction of the p^3 challenge triples (p = 2^64 - 2^32 + 1). Our executable `cvf-lookup verify` (`packages/zk-research/lean/Main.lean`) prints `YES` exactly when `decision` returns true. That wiring is code that we read, not a theorem (see the list below). | `[LEAN_PROVED:std]` `ZkResearch.decision_sound` |
| F_p is a field: a Lucas certificate (generator 7) checked by the kernel. | `[LEAN_PROVED:std]` `instFiniteDomainGF`; `gen_pow_full` and `gen_pow_part` use `[propext, Quot.sound]` |
| cp_verify's challenge field E = F_p[x]/(x^3 - 2) is a field (2 is not a cube mod p), and \|E\| = p^3. | `[LEAN_PROVED:std]` `instFiniteDomainE3`, `two_not_cube`; `E3_card` uses `[propext]` |
| Our Lean model of cp_verify's lookup tie (bits, number of keys, Z = a·P_0 with the plane chain) is sound over E. If a key is neither a table row nor a padding key, at most #places of the p^3 challenges pass, which is at most 2^-128 of E for at most 2^63 places. | `[LEAN_PROVED:std]` `cpTie_count_le`, `cpTie_sound_E3`. This is a statement about the model, not about the C++ code. |
| The model's tie equals the multiplicity lookup of `Lookup.lean`, given that the bits are bits. | `[LEAN_PROVED:std]` `cpTie_iff_lookup` |
| The Lean model and cp_verify's own E arithmetic, with the tie equations transcribed onto it, give byte-identical outputs on 20,000 E operations and 1,203 tie instances (honest and mutated). | Tested only. `[MEASURED_CPU:Intel64 Family 6 Model 186:0c2bd26]`, section 4.4 |
| cp_verify (built here with g++ 15.2.0) accepts FlashProve's stored example 5/5 times, rejects 6/6 mutations of it, and rejects all 511 wrong next tokens while accepting the stored one. | Tested only. `[MEASURED_CPU:Intel64 Family 6 Model 186:0220249]`, sections 4.2 and 4.3 |

The proofs do not cover the following:

- The parser and the file reading in `Main.lean`. The theorem holds for every parsed proof, so parsing cannot raise the acceptance rate.
- The compilation of `decision` into the executable. Lean's compiler and runtime are trusted.
- The uniformity of the OS random source that draws the three challenges.
- The no-wrap claim at `vf_lookup_argument.h:129`. The model counts keys over `Nat`.
- The transcript, commitments, sumchecks, theta and masks of cp_verify. They are not modelled.

The verifier reads the request and the claimed output in the clear. The proof file holds only the multiplicities, and the verifier rebuilds the table rows from the Lean definition `hswish`. This is a reference verifier for the algebraic lookup check. It is not a succinct or zero-knowledge proof system.

FlashProve's own scope is the same for its C++ code. From `guide/what-is-proved.md:272-274` at `9e2bdd8`: "Nothing is proved of the C++ verifier that the examples and most users run, of the CUDA prover, or of the committer, and no theorem says that they run the protocol the Lean verifier checks: that rests on tests." `AGENTS.md:118-120` says the same: "the C++ verifier and the CUDA prover are written to follow the same protocol and are tested against it, not themselves proved".

## 2. Lean: build, axioms, forbidden tokens

All commands run from `packages/zk-research`.

| Check | Command | Result | Log |
|---|---|---|---|
| Build | `lake clean` then `lake build` | exit 0, "Build completed successfully (39 jobs)" | `lean/lake-build.log` |
| Axioms | `lake env lean scripts/AxiomAudit.lean` | 33 declarations. None uses an axiom outside `propext, Classical.choice, Quot.sound` | `lean/print-axioms.txt` |
| Forbidden tokens | scan of all 13 `.lean` files for `sorry`, `admit`, `native_decide`, `axiom` declarations, `implemented_by`, `extern`, `--unsound-skip-` | 0 hits | `lean/sorry-scan.txt` |

These three logs come from the tree that became `346a48b`, at 20:44-20:45 local time. All three checks were repeated at `93f2e27` with the same results: 39 jobs, the same 33 declarations with the same axiom sets, and 0 hits (`final/`, section 10). Lean files changed in between only in one docstring of `CpTie.lean`.

The axiom subsets from `print-axioms.txt`:

- No axioms: `three_challenges_bound` and `cpChainFast_eq`.
- `[propext]`: `E3.length_all` and `E3_card`.
- `[propext, Quot.sound]`: `challenge_space_card`, `powMod_eq`, `gen_pow_full`, `gen_pow_part` and `cpTieAcceptFast_eq`.
- `[propext, Classical.choice, Quot.sound]`: every other declaration.

The headline theorems, verbatim. They live in `packages/zk-research/lean/ZkResearch/Verifier.lean` and `HSwish.lean`, in `namespace ZkResearch`.

```lean
/-- **Headline.** If any claimed output code is not hard-SiLU of its request code, then whatever
the proof and the framing, at most a 2^-128 fraction of the p^3 challenge triples is accepted. -/
theorem decision_sound (fr : Framing) (xs ys : List Nat) (prf : LookupProof) (i : Nat)
    (hi : i < xs.length) (hiy : i < ys.length) (hwrong : ys[i] ≠ hswish xs[i]) :
    ((tuples (List.finRange GP) 3).filter (decision fr xs ys prf)).length * 2 ^ 128 ≤ GP ^ 3

theorem hswish_lookup_sound (xs ys : List Nat) (prf : LookupProof) (i : Nat)
    (hi : i < xs.length) (hiy : i < ys.length) (hwrong : ys[i] ≠ hswish xs[i]) :
    ((tuples (List.finRange GP) 3).filter (verifyHS xs ys prf)).length * 2 ^ 128 ≤ GP ^ 3

theorem challenge_space_card : (tuples (List.finRange GP) 3).length = GP ^ 3

theorem three_challenges_bound (n : Nat) (hn : n ≤ 2 ^ 21) : n ^ 3 * 2 ^ 128 ≤ GP ^ 3

theorem cpTie_sound_E3 (T : Nat → E3) (nr J : Nat) (B : Nat → Nat → E3) (keys pads : List E3)
    (hbad : ∃ k ∈ keys, (∀ r, r < nr → T r ≠ k) ∧ (∀ p ∈ pads, p ≠ k))
    (hplaces : keys.length + pads.length ≤ 2 ^ 63) :
    (E3.all.filter (cpTieAccept T nr J B keys pads)).length * 2 ^ 128 ≤ GP ^ 3

theorem E3_card : E3.all.length = GP ^ 3
```

The definitions behind these statements:

- `GP = 18446744069414584321`.
- `decision fr xs ys prf αs = fr.commitmentOK && fr.sizeOK && fr.orderOK && verifyHS xs ys prf αs`.
- `verifyHS` is two checks joined. The guards: equal lengths, n ≤ 2^21, every code below 2^16. Then `verifyRep hsTable 65536 (List.zipWith pack xs ys) prf αs`, which runs the grand-product multiplicity check at each of the three challenges.

The bound comes from root counting. For a wrong pair, the key side minus the table side is a nonzero polynomial in α of degree at most n, so at most n of the p values of α pass. Three challenges pass together on at most n^3 of the p^3 triples. `three_challenges_bound` shows that n^3 · 2^128 ≤ p^3 for n ≤ 2^21. `[LEAN_PROVED:std]`

## 3. Our executable verifier: controls, tamper, timing, proof size

The binary is `cvf-lookup.exe`, built by `lake build`. Every Windows run in sections 3 and 4.4 used one file, linked at 20:44:35 local time from the tree that became `346a48b`, with SHA-256 `0bd396b168347dc82aca91d2964eab7a5111b4c794fd11ff7b8fb0f8324e0d94`.

- Later commits changed only a docstring in `CpTie.lean`, so lake never relinked that file.
- The final check's `lake clean` (section 10) deleted it.
- The Windows build is not bit-for-bit reproducible. Two clean builds at `93f2e27` differ in 4 bytes, the link timestamp in the COFF header and in the debug directory. They are identical once those are zeroed (`final/windows-rebuild.log`). So the SHA-256 above cannot be rebuilt, and the file is gone. (Since 31 December 2026 there are two settings with which it is reproducible: [`windows_builds`](../phase20_runs/README.md).) The Linux build is reproducible (section 5).

The model is the activation table that `cvf-lookup dump-table` writes:

- File: `hswish_q88.safetensors`, 131152 bytes, one U16 tensor of 65536 entries.
- Commitment: SHA-256 `10e8f2f3c623492e7df746dc98ab8e012d0840c10f0bb54c535a5aa6f8d4c77e`.
- The Linux build writes a byte-identical file (section 5).
- The perturbed model W' (`checks.controls.perturb_model`) has element 0 changed from 0x8000 to 0x8001. Its commitment is `019c19963d9baf52923905490d79e2d2eab379622696d5d9dd20015f4c9231b3` (`lookup/setup.json`).

### 3.1 RFC-0008 negative controls

`lookup/controls.json` `[MEASURED_CPU:Intel64 Family 6 Model 186:d13ec72]`.

- Command: `python harness/hswish_lookup.py controls work/head work/head/controls.json`.
- Control seed: `0x3933adfc9cbf84ff`.
- Honest proofs: four, each with n = 512 and batch size 2. All four were accepted, at 4214, 4214, 4214 and 4198 proof bytes.
- Controls: the shared ones from `packages/contracts/checks/controls.py`, unchanged (`run_shared_controls`, `prover_side_record`).
- Twins: every verifier control's honest twin was accepted.

| Control | Mutation | Expected | Outcome | Verifier's last line |
|---|---|---|---|---|
| C1 | last claimed code t becomes t+1 mod 65536 (position 511) | rejected | **rejected** | `NO: lookup check failed` |
| C2 | one request code changed at a seeded position (368) | rejected | **rejected** | `NO: lookup check failed` |
| C3 | verify against W' 's commitment | rejected | **rejected** | `NO: commitment is not the canonical table's, or not the proof's` |
| C4 | target's proof replayed for another request | rejected | **rejected** | `NO: lookup check failed` |
| C5 | largest part read (`mult.bin`) truncated to 2040 bytes | rejected / invalid_call | **rejected** | `NO: declared sizes do not match the claim or mult.bin` |
| C6 | 5 trials, one seeded bit flipped in a seeded part. All 5 landed in `meta.txt` (bit offsets 299, 776, 52, 826, 321) | rejected / invalid_call | **rejected 5/5** | `NO: meta.txt is not in canonical form` (3), `NO: commitment is not ...` (2) |
| C7 | two proofs of one batch swapped | rejected | **rejected** | `NO: lookup check failed` |
| C8 | one part (`mult.bin`) dropped | rejected / invalid_call | **rejected** | `NO: proof part mult.bin missing` |
| P1 | prove with W' under W's commitment | prover_failed / rejected | **prover_failed** | prover refused: "the model file's SHA-256 is not the commitment" |
| P2 | change of precision | prover_failed / rejected | **NotApplicable** | "one precision: the model is a single U16 table of Q8.8 codes" |

Summary as `checks.controls` writes it: run 10, passed 9, rejected 8, prover_failed 1, not_applicable 1, accepted 0.

C6 hit only `meta.txt`, so no bit flip landed in `mult.bin`. How the verifier treats a flipped bit in `mult.bin` was not measured here. The tamper runs in 3.2 change the claimed output instead.

### 3.2 Single-element tampering

`lookup/tamper.json` `[MEASURED_CPU:Intel64 Family 6 Model 186:d13ec72]`.

- Command: `python harness/hswish_lookup.py tamper work/head work/head/tamper.json`.
- Request: n = 512, request seed `0x9619003316f27988`.
- Honest verdict: accept.

| Trial | Seed (`new_control_seed`) | Index (`seeded_index`) | Claimed code | Verdict |
|---|---|---|---|---|
| 0 | `0x6dd51f72eb032e6c` | 383 | 32768 to 32769 | reject, `NO: lookup check failed` |
| 1 | `0x0b498e633108dd59` | 504 | 32768 to 32769 | reject, `NO: lookup check failed` |
| 2 | `0xebeeec868f3d2de3` | 30 | 32768 to 32769 | reject, `NO: lookup check failed` |

The seeded trials rejected 3/3. The sweep, which changed every one of the 512 positions in turn (code + 1 mod 65536), rejected 512/512.

### 3.3 Prover and verifier CPU time, proof size

`lookup/timing.json` `[MEASURED_CPU:Intel64 Family 6 Model 186:0220249]`. It ran after the pebbling sweep ended (21:38:29 local time) and finished at 21:38:47.

- Command: `python harness/hswish_lookup.py timing work/head work/head/timing.json`.
- Repetitions: 7 per size.
- Request: fixed by a seeded generator (`random.Random("timing:<n>")`).
- Machine: run after the pebbling sweep, with no other job of ours running.
- Prover time: Python `time.process_time()` around `prove()`. That covers reading the 131 KB model, hashing it, counting multiplicities and writing the proof.
- Verifier time: user plus kernel CPU of the whole `cvf-lookup verify` child process (`GetProcessTimes`), so startup, parsing, the three challenges and the lookup check.
- Clock resolution: Windows CPU times come in 15.625 ms steps (1/64 s), so small values are coarse.
- Proof size: the bytes of `meta.txt` plus `mult.bin`. `mult.bin` holds 8 bytes per distinct row used.

| n (codes) | Distinct rows | Proof bytes | Prover CPU s, median [min, max] | Verifier CPU s, median [min, max] | Verifier wall s, median [min, max] | Verifier peak working set |
|---|---|---|---|---|---|---|
| 512 | 510 | 4,214 | 0.031 [0.016, 0.047] | 0.109 [0.063, 0.125] | 0.097 [0.070, 0.679] | 12.7 MB |
| 4,096 | 3,986 | 32,024 | 0.031 [0.016, 0.031] | 0.109 [0.094, 0.172] | 0.215 [0.191, 0.270] | 13.7-13.8 MB |
| 65,536 | 41,406 | 331,386 | 0.078 [0.063, 0.141] | 1.094 [0.766, 1.266] | 1.199 [0.874, 1.381] | 32.7-32.8 MB |

All 21 verdicts were accept.

The pre-commit session (`lookup/precommit/timing-windows.json`, 18:52 local) measured the same sizes with the same proof bytes. Its verifier CPU medians were 0.047, 0.094 and 0.891 s, and its wall medians 0.073, 0.202 and 1.010 s.

- Session to session, the verifier median moved by up to 2.3x, at n = 512. Read these figures as a range, not as a point.
- The verifier time grows with the number of distinct rows. For each row it rebuilds the table value and raises a power, and it multiplies over every key, three times over.
- The proof is `meta.txt`, 134 to 138 bytes, plus 8 bytes per distinct row in `mult.bin`. It is not succinct: it grows with the rows used, up to 2^16.

## 4. Bridge to FlashProve's cp_verify (tested, not proved)

### 4.1 Build

`bridge/build.json`, `bridge/build-x.*` `[MEASURED_CPU:Intel64 Family 6 Model 186:a036cc7]`. The runner is ours at `a036cc7`. What it builds is FlashProve at `9e2bdd8`.

The source was `git -c core.autocrlf=false -c core.eol=lf archive 9e2bdd8` of FlashProve (tar SHA-256 `b4af4c30...6c48`), extracted to `/var/tmp/cvf-bridge/FlashProve` in WSL2. The build was FlashProve's own `bash verifier/build.sh`. The exact g++ call, from a second build under `bash -x` (`bridge/build-x.gxx-command.txt`):

```
g++ -O2 -fno-ipa-modref -D_GLIBCXX_ASSERTIONS -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=3 -fstack-protector-strong
  -fstack-clash-protection -ftrivial-auto-var-init=zero -fPIE -pie -Wl,-z,relro,-z,now,-z,noexecstack
  -fcf-protection=full -std=c++17 -Wall -Wextra -Wuninitialized -Werror=unused-result -Wno-misleading-indentation
  -pthread -I. -I../../blocks -I../../prover -DBLK_FIELD=2 -DBLK_COUNT_HASH_CALLS=1 -DSERVING_BUILD=1
  -DDIGEST_WORDS=8 '-DVF_SOURCE_DIGEST="93afdaf592393a54ebd17b681d1c03295eb883f0161ff0e6ab872a3b39939595"'
  -o <work>/cp_verify cp_verify.cpp            (cwd verifier/src; g++ 15.2.0)
```

Results:

- Exit 0, 116.7 s wall, 113.0 s user CPU and 2.6 s system CPU, peak RSS 1.37 GB (`ru_maxrss` of the children).
- `cp_verify` SHA-256 is `55eed8029abb2931e0ef0e1095382891d1c44a707ad899655a5f8b33d874ad3b`. The `bash -x` rebuild (109 s) gave the same bytes.
- g++ 15.2.0 printed 3 warnings, all `-Wdangling-reference` at `blocks/frame/lin_frame.h:176` (`bridge/build-x.stderr.txt`). FlashProve documents g++ 13. These warnings were not analysed further.
- Two runs before this one failed and are logged as F6 and F7 in `failed_runs.jsonl`: a harness bug, and CRLF line ends from a Windows `git archive`.

### 4.2 The stored accepted proof, and mutations of it

`bridge/example.json`, `bridge/honest0.out.txt` to `honest4.out.txt`, `bridge/mut0.out.txt` to `mut5.out.txt` `[MEASURED_CPU:Intel64 Family 6 Model 186:0220249]`. The runner is ours at `0220249`. The verifier is the cp_verify of 4.1. The runs were from 21:38:54 to 21:39:06 local time, after the timing run of 3.3, with no other job of ours running.

The call is `cp_verify examples/accepted-proof/config examples/accepted-proof/ivk example.req example.y example.proof -id 79a5a2bc...2183`, with the commitment ID taken from `ID.txt`. The example is a synthetic model: 8 layers, a vocabulary of 512, and a 64-token request with r = 60 and e = 64. In FlashProve's own words, a YES here "shows that the verifier builds and runs on your machine and that these files fit together. It says nothing about any model that anyone serves." Exit codes follow FlashProve's `verifier/docs/output.md`: 0 with `YES` accepts, and 1 with `NO: <name>` rejects.

The stored proof `example.proof` is 4,145,300 bytes. The runner made 5 calls on the unchanged files and 1 call for each of 6 mutations. The three flipped bits come from `random.Random(0x5EED_C0DE)` in `wsl_bridge.py`.

| Run | What changed | Exit | Last line | cp_verify's reason | Wall s | User CPU s |
|---|---|---|---|---|---|---|
| honest 0-4 | nothing | 0, 5 of 5 | `YES` | `result-v1 status=0 claim=exact-match ... y=yes` | median 1.35 [1.32, 1.52] | median 2.03 [2.01, 2.27] |
| mut0 | proof byte 717,165, bit 1 flipped | 1 | `NO: proof-refused` | a nonce does not give the proof of work that its round asks for | 0.78 | 1.64 |
| mut1 | proof byte 1,126,533, bit 1 flipped | 1 | `NO: proof-refused` | an opening does not lead to its root | 0.75 | 1.48 |
| mut2 | proof byte 132,444, bit 5 flipped | 1 | `NO: proof-refused` | an opening does not lead to its root | 0.69 | 1.37 |
| mut3 | claimed next token 199 to 200 | 1 | `NO: reply-differs` | the proof is about another reply | 1.37 | 2.03 |
| mut4 | request token 10, 117 to 118 | 1 | `NO: proof-refused` | a nonce does not give the proof of work that its round asks for | 0.77 | 1.79 |
| mut5 | first hex digit of the commitment ID, 7 to 0 | 1 | `NO: model-statement` | these are not the files of the commitment that you named; nothing in them was checked | 0.38 | 1.07 |

Result: 5/5 honest calls accepted and 6/6 mutations rejected, PASS.

- Each call is one cp_verify process. It is multi-threaded, so its user CPU time exceeds its wall time.
- System CPU of the honest calls: median 0.12 s.
- Peak RSS of any call: 157,704 KiB (`ru_maxrss` of the runner's children).

The honest calls also print cp_verify's own account of its soundness. Its words: "proof of work: up to 32 bits counted in 38 rounds; with it the least round has 128.00 bits, without it 96.23 bits". It also prints "commitment: 49 closeness rounds of the one-time files rest on another source than the bound within a third of the distance; the table has a record: the binding of the weights rests on the theorem on codes (ePrint 2025/2055, Theorem 4.6), taken as given". These are FlashProve's statements about its protocol, printed by its verifier, and nothing here checks them. Our 2^-128 bound in section 1 is about our lookup verifier only, and it has no proof-of-work term.

### 4.3 Every claimed next token: 512 calls

`bridge/ysweep.json`, `bridge/ysweep-last-lines.tsv` `[MEASURED_CPU:Intel64 Family 6 Model 186:0220249]`.

How it ran:

- Command: `python3 bridge/wsl_bridge.py ysweep /var/tmp/cvf-bridge 8`.
- Calls: one cp_verify call on the stored example for each of the 512 possible next tokens (the example's vocabulary is 512). The request and the proof are unchanged, and 8 calls run at a time.
- Scoring, from `verifier/docs/output.md`: a call is accepted only with exit 0 and the last line `YES`. It is rejected only with exit 1 and a last line that starts `NO: `. Anything else counts as neither.
- `ysweep-last-lines.tsv` lists every token with the size of cp_verify's output and its last line. The exit codes are counted in `ysweep.json`.

| Claimed token | Calls | Exit 0 and `YES` | Exit 1 and `NO: reply-differs` | Neither |
|---|---|---|---|---|
| 199, the stored reply | 1 | 1 | 0 | 0 |
| each of the other 511 values in 0-511 | 511 | 0 | 511 | 0 |

Result: 512/512 verdicts as expected, PASS. Every rejected call printed 100 bytes. The accepted call printed the same 16,359 bytes as the honest calls in 4.2.

When it ran:

- From 21:49:16 to 21:56:58 local time (458.3 s for 512 calls), right after the laptop restart (section 7).
- Only light work of ours ran alongside it: file reads and edits, two git commits, a dump of the WSL2 logs, and `pebbling_summary.py`.
- With 8 multi-threaded calls at a time on a machine that had just booted, 458 s is a throughput figure for that moment. It is not a per-call latency.

### 4.4 Differential test: Lean model against cp_verify's own E arithmetic

`bridge/diff_cp.json`, `bridge/accepted_mutated.json` `[MEASURED_CPU:Intel64 Family 6 Model 186:0c2bd26]`.

The two sides:

- **Reference.** `packages/zk-research/bridge/cp_ref.cpp` includes FlashProve's `verifier/src/vf_common.h`, so `Ex`, `operator*`, `ePow`, `eInv` and `isZ` are cp_verify's own code. The product comes from `blocks/field/field.h`. On top of that arithmetic, `tieLine()` transcribes the tie's check equations from `vf_lookup_argument.h`: 201-202, 207-217, 258, 263-271, 306 and 374. That transcription is ours.
- **Lean side.** `cvf-lookup eval-e3` and `eval-tie` evaluate `Ext.mul`/`add`/`sub`, `pwFast`, the adjugate inverse, and `cpTieAcceptFast`. `cpTieAcceptFast_eq` proves that `cpTieAcceptFast` equals the proved `cpTieAccept`.

How it ran:

- Command: `python harness/diff_cp.py --seed c333bf0c7ed23c66e877d72849810492 --lean .lake/build/bin/cvf-lookup.exe --ref "wsl.exe -e /var/tmp/cvf-bridge/tools/cp_ref" --work work/diff --out work/diff/diff_cp.json`.
- `cp_ref` was built with FlashProve's test-build flags: `g++ -std=c++17 -O2 -fno-ipa-modref -pthread -Wall -Wextra -DDIGEST_WORDS=8 -DBLK_FIELD=2 -DBLK_HASH=1 -I . -I ../../blocks -I ../../prover`. Its SHA-256 is `cd8613616b24...e4e5` (`bridge/tools.json`).
- The inputs come from the seed alone. They are kept out of git: `e3.in` (1.26 MB, SHA-256 `fc70b121...aad6`) and `tie.in` (2.96 MB, SHA-256 `487a1072...c788`).

| Suite | Cases | Byte-identical outputs | Lean / reference accepts |
|---|---|---|---|
| E3 `mul` | 5676 | 5676 | n/a |
| E3 `add` / `sub` | 2837 / 2838 | all | n/a |
| E3 `pow` (exponents up to 2^64 - 1, including p - 2, p - 1, p, p + 1) | 2872 | 2872 | n/a |
| E3 `inv` (including 0, base-field elements, multiples of x and of x^2) | 5777 | 5777 | n/a |
| tie, honest (J = 32, 16 or 8; 1 to 48 rows; up to 159 keys; padding) | 602 | 602 | 602 / 602 |
| tie, key outside the table (multiplicities unchanged) | 90 | 90 | 14 / 14 |
| tie, alpha set at the bad key | 80 | 80 | 0 / 0 |
| tie, one plane bit flipped | 94 | 94 | 0 / 0 |
| tie, an entry that is no bit (2, 3, p - 1, random) | 87 | 87 | 0 / 0 |
| tie, a multiplicity moved between rows (count unchanged) | 72 | 72 | 10 / 10 |
| tie, a used table row changed | 98 | 98 | 10 / 10 |
| tie, an extra key (count off by one) | 77 | 77 | 0 / 0 |
| tie, malformed lines | 3 | 3 (both `ERR`) | 0 / 0 |

Totals: 20,000/20,000 E3 lines and 1,203/1,203 tie lines agree. The output files are byte-identical: e3 output SHA-256 `8fec64c4...510a` on both sides, tie output `331cf451...17d8` on both sides. Verdict: PASS.

Both sides accepted 34 mutated instances. `packages/zk-research/harness/diff_accepts.py` checked every one of them. In all 34, the challenge was a root that the bound counts: Z = 0, and either a = 0 (alpha equal to a padding key) or P_0 = 0 (alpha equal to a used row). The generator puts alpha at 0, at a key or in the base field in 30% of the instances, on purpose. Agreement on these inputs is a test result about these inputs only.

What the differential test does not cover:

- The transcript, commitments and sumchecks.
- Theta, which shifts the keys of several calls.
- Non-canonical inputs. cp_verify's `Ex` assumes components below p (`vf_common.h:804-806`), and `cvf-lookup` reduces mod p, so no input at or above p was compared.
- The `tieLine` transcription. It is ours, so the test checks the Lean model against our reading of cp_verify's equations computed with cp_verify's arithmetic, not against cp_verify's running code path.

## 5. CPU-only verification with no weights on disk

`bridge/trace.json`, `bridge/opentrace.jsonl`, `bridge/tracectl.json`, `bridge/tracectl-read.jsonl`, `bridge/tracectl-write.jsonl` `[MEASURED_CPU:Intel64 Family 6 Model 186:557b2af]`. `bridge/lean-linux-build.txt` `[MEASURED_CPU:Intel64 Family 6 Model 186:93f2e27]`.

**The Linux verifier.** `packages/zk-research/bridge/wsl_lean_build.sh` built `packages/zk-research` at `e9ee6e8` under WSL2, at 21:11 local time. That binary is the one traced below. The script then printed only the last lines of `lake build`, and its output was not saved. At `93f2e27` the script prints the whole output. It built a fresh `git archive` of `93f2e27` into a new directory, and `bridge/lean-linux-build.txt` holds that log:

- Toolchain: Lean 4.36.0 (x86_64-unknown-linux-gnu, commit 611c117b), from `elan-init.sh` (SHA-256 `a620ff16...bf53`).
- Build: `lake build`, exit 0, 39 jobs, 8 s wall. No line of the output reports `sorry`.
- Binary: `cvf-lookup` SHA-256 `fd48303a76b53a53bf38fde777783f40f9725ada18ecdd0105857119010c130d`, byte-identical to the `e9ee6e8` build used by the trace.
- Dynamic links: libc, libm, libpthread, libdl, librt only.

**The tracer.** `packages/zk-research/bridge/opentrace.c` is a ptrace tracer that we wrote, because strace is not installed. It follows forks, vforks, clones and execs. It logs every open, openat, openat2, creat, open_by_handle_at, execve and execveat, with the resolved path and the return value. Resolved paths are cut at 4095 bytes, and gcc warns about that cut (`-Wformat-truncation`). Every path in these runs is under 100 bytes.

**The case.** `python harness/hswish_lookup.py case work/head work/case-noweights` wrote the verifier's input on the prover side and copied no model. The case holds exactly `claimed.txt`, `commit.txt`, `proof/meta.txt`, `proof/mult.bin` and `request.txt`, with n = 4096 and 31,864 proof bytes. No model file exists anywhere under the run directory. The run:

```
env PATH=/usr/bin:/bin CUDA_VISIBLE_DEVICES= HOME=<trace dir> LC_ALL=C \
  opentrace opentrace.jsonl -- cvf-lookup verify 10e8f2f3...c77e request.txt claimed.txt proof
```

| Item | Result |
|---|---|
| Verdict | `YES`, exit 0. Wall 0.085 s, user 0.033 s, sys 0.040 s, peak RSS 20,768 KiB (tracer included) |
| Events traced | 19, across 3 processes and threads |
| Opened, successfully | `/etc/ld.so.cache`, the five libraries above, `/dev/urandom`, `/proc/sys/vm/overcommit_memory`, `/sys/devices/system/cpu/online`, `/sys/kernel/mm/transparent_hugepage/enabled`, `<case>/request.txt`, `<case>/claimed.txt`, `<case>/proof/meta.txt`, `<case>/proof/mult.bin` |
| Attempted and failed | `/proc/version_signature` |
| Weight-like paths opened (`.safetensors .gguf .pt .pth .ckpt .onnx .npz .npy .h5`, or containing `model` or `weight`) | **0** |
| GPU device or driver paths opened (`/dev/nvidia*`, `/dev/dxg`, `/dev/dri`, `/dev/kfd`, `libcuda`, `libnvidia`, `/usr/lib/wsl`) | **0** |

**Positive control** (`bridge/tracectl.json`). The same tracer and filter ran on two commands:

- `cvf-lookup dump-table model/hswish_q88.safetensors`, which writes the model.
- `sh -c 'cat model/hswish_q88.safetensors > /dev/null'`, which reads it.

Each run reported exactly one weight-like open, of `<dir>/model/hswish_q88.safetensors` (`bridge/tracectl-write.jsonl`, `bridge/tracectl-read.jsonl`). The model written on Linux has SHA-256 `10e8f2f3...c77e`, the same as on Windows. So a weight-file open is visible to this tracer when it happens.

**GPU visibility.**

- WSL2: no `/dev/nvidia*`, no `/dev/dri`, no `nvidia-smi` on PATH, and `CUDA_VISIBLE_DEVICES` was set empty for the run. `/dev/dxg`, WSL's paravirtual GPU interface, exists, and the verifier did not open it.
- Windows: `nvidia-smi` is not on PATH, and `torch 2.13.0+cpu` reports `cuda.is_available() = False` with device count 0. The only display adapter is "Intel(R) Graphics", the integrated GPU (driver 32.0.101.7088), which no run here uses.

## 6. Pebbling: DRSample and DRSample+BRG on CPU (Deliverable B)

`pebbling/pebbling.jsonl`, `pebbling/summary.json`, `pebbling/pilot-12-14-count20.jsonl` `[MEASURED_CPU:Intel64 Family 6 Model 186:6880328]`. `pebbling/cargo-test.log` `[MEASURED_CPU:Intel64 Family 6 Model 186:93f2e27]`. The crate's code is the same at both commits. Since `6880328` only a doc comment in `src/lib.rs` changed (`6ef6e9d`).

**Code.** The crate is `packages/zk-research/crates/pebbling` (`cvf-pebbling`, no dependencies). `cargo test` runs 8 tests and all pass (`pebbling/cargo-test.log`). They cover:

- SHA-256 vectors;
- the DRSample parent rule;
- the BRG overlay as a permutation of the first half;
- label determinism and seeding;
- honest answers verify with 0 hashes;
- space-saving answers verify and cost at least one hash per label not kept;
- greedy selection;
- the memory probe.

**Graphs.**

- DRSample: Algorithm 1 of ePrint 2017/443, zero-based.
  - The parent rule (`uniform`, `drs_parents`) is ported from `poc-memory-exhaustion@ad5a14a`, `src/drsample.rs`. The `tagged` hash helper is ported from its `src/main.rs`. See `packages/zk-research/crates/pebbling/PROVENANCE.md`.
  - That repository has no licence file, and the licence question is open (`BLOCKERS.md`, B6).
- DRSample+BRG: the same graph plus a bit-reversal parent on the second half, node n/2 + j gets parent bitrev_(k-1)(j). This is our reading of ePrint 2018/944 and was not checked against the paper (`BLOCKERS.md`, B5).
- Labels: label(i) = SHA-256(0x4c ‖ seed ‖ i ‖ parent labels), 32 bytes each.
- Seeds: the graph seed is SHA-256("cvf-pebbling graph seed v1"). The 100 challenges per configuration are uniform in [0, n), drawn from SHA-256("cvf-pebbling challenge seed v1").

**Provers.**

- honest: keeps every label.
- spaced 1/k: keeps every k-th label.
- greedy 1/d: keeps the n/d labels with the most children.

A label that is not kept is recomputed on challenge, depth-first with a memo. Every answer was checked against the true label.

**Measurement.**

- Command: `target/release/pebble_bench sweep work/pebbling 16,18,20 100` (release build).
- Process: one process per configuration (`pebble_bench answer`), so each peak working set (`K32GetProcessMemoryInfo`) is that configuration's alone.
- Clock: `std::time::Instant`. One latency is one call of `recompute` for one challenge, with the kept labels already in memory.
- What the latency includes: deriving each visited node's parents on the fly. `recompute` calls `parents` twice per recomputed node, and each call takes at least two SHA-256 evaluations. A prover that stored the parent lists (8 bytes per node) would not pay this. "Labels recomputed" counts only label hashes and is the cleaner measure of work.
- Kept bytes: 36 per label (32 for the label, 4 for its index).
- No core pinning: Windows chose the core.
- Other load. From 21:00:45 to 21:12:48 local time, about 12 of the sweep's 49 minutes, other jobs of ours ran on the same machine (times from the files they wrote):
  - the setup, controls, tamper and case runs of section 3, 21:00:45-21:03:56;
  - the two failed WSL2 build attempts F6 and F7 (section 7), 21:01:37-21:03:02;
  - the two WSL2 g++ builds of cp_verify, each a single g++ process of about 2 minutes (about 21:04:00-21:05:57 and 21:06:21-21:08:10), and the builds of `cp_ref` and `opentrace` (21:06:22-21:06:26);
  - the differential test, 21:08:09-21:08:53;
  - `lake build` on Windows and in WSL2, a few seconds each, 21:11:12-21:11:48;
  - the traced verifier runs, 21:12:47-21:12:48.

  Nothing else of ours ran from 21:12:48 until the sweep ended at 21:38:29. The JSON lines carry no timestamps, so which configurations overlapped these jobs is not known. The multi-threaded cp_verify runs of section 4 started after the sweep ended.

**Run.** The sweep ran from 20:49:04 to 21:38:29 local time. It ended normally with 60 of 60 lines: 6 setups and 54 answer runs, 0 failed, and every challenge answered correctly. There was also a pilot at sizes 2^12 and 2^14 with 20 challenges (`pebbling/pilot-12-14-count20.jsonl`), at the same commit. The table comes from `python harness/pebbling_summary.py pebbling.jsonl summary.json --markdown`. The columns:

- Median and p90 are of the 100 single-challenge latencies.
- "Mean / honest mean" compares to the honest prover at the same graph and size.
- "Labels recomputed" is per challenge.

| Graph | n | Prover | Kept | Kept bytes | Correct | Median us | p90 us | Mean / honest mean | Labels recomputed, mean (max) | Peak working set MB |
|---|---|---|---|---|---|---|---|---|---|---|
| drsample | 2^16 | honest | 1.0000 | 2359296 | 100/100 | 0.7 | 1.0 | 1 | 0.0 (0) | 7.7 |
| drsample | 2^16 | spaced 1/2 | 0.5000 | 1179648 | 100/100 | 0.7 | 15.8 | 7.86 | 1.0 (9) | 6.5 |
| drsample | 2^16 | spaced 1/4 | 0.2500 | 589824 | 100/100 | 6664.7 | 78693.9 | 3.06e+04 | 4147.5 (17732) | 7.6 |
| drsample | 2^16 | spaced 1/8 | 0.1250 | 294912 | 100/100 | 95799.7 | 239986.5 | 1.36e+05 | 18954.0 (48924) | 10.0 |
| drsample | 2^16 | spaced 1/16 | 0.0625 | 147456 | 100/100 | 145845.5 | 260924.2 | 1.78e+05 | 26965.7 (57791) | 13.8 |
| drsample | 2^16 | greedy 1/2 | 0.5000 | 1179648 | 100/100 | 0.9 | 2323.3 | 2.46e+03 | 319.3 (7676) | 6.8 |
| drsample | 2^16 | greedy 1/4 | 0.2500 | 589824 | 100/100 | 21.6 | 40199.1 | 1.68e+04 | 2346.8 (23297) | 7.6 |
| drsample | 2^16 | greedy 1/8 | 0.1250 | 294912 | 100/100 | 99430.9 | 233448.9 | 1.29e+05 | 18263.8 (49858) | 10.0 |
| drsample | 2^16 | greedy 1/16 | 0.0625 | 147456 | 100/100 | 129809.7 | 264693.6 | 1.72e+05 | 25645.5 (58299) | 13.8 |
| drsample | 2^18 | honest | 1.0000 | 9437184 | 100/100 | 1.4 | 2.0 | 1 | 0.0 (0) | 14.7 |
| drsample | 2^18 | spaced 1/2 | 0.5000 | 4718592 | 100/100 | 1.2 | 17.2 | 4.55 | 1.0 (6) | 10.0 |
| drsample | 2^18 | spaced 1/4 | 0.2500 | 2359296 | 100/100 | 75466.9 | 279113.9 | 7.98e+04 | 21394.8 (73532) | 16.1 |
| drsample | 2^18 | spaced 1/8 | 0.1250 | 1179648 | 100/100 | 509022.3 | 924621.3 | 3.3e+05 | 86905.2 (193515) | 23.0 |
| drsample | 2^18 | spaced 1/16 | 0.0625 | 589824 | 100/100 | 699653.5 | 1136502.4 | 4.55e+05 | 119725.8 (228649) | 22.4 |
| drsample | 2^18 | greedy 1/2 | 0.5000 | 4718592 | 100/100 | 4.1 | 8596.4 | 4.6e+03 | 1169.6 (29078) | 14.4 |
| drsample | 2^18 | greedy 1/4 | 0.2500 | 2359296 | 100/100 | 19.5 | 174235.6 | 3.21e+04 | 8350.8 (89129) | 16.1 |
| drsample | 2^18 | greedy 1/8 | 0.1250 | 1179648 | 100/100 | 481570.1 | 900013.3 | 3.3e+05 | 88186.1 (195582) | 23.0 |
| drsample | 2^18 | greedy 1/16 | 0.0625 | 589824 | 100/100 | 695603.1 | 1202427.7 | 4.62e+05 | 117050.9 (230206) | 38.5 |
| drsample | 2^20 | honest | 1.0000 | 37748736 | 100/100 | 2.5 | 3.2 | 1 | 0.0 (0) | 43.1 |
| drsample | 2^20 | spaced 1/2 | 0.5000 | 18874368 | 100/100 | 1.7 | 16.4 | 2.64 | 0.9 (6) | 24.2 |
| drsample | 2^20 | spaced 1/4 | 0.2500 | 9437184 | 100/100 | 163470.8 | 1265145.6 | 1.77e+05 | 74396.4 (295370) | 47.5 |
| drsample | 2^20 | spaced 1/8 | 0.1250 | 4718592 | 100/100 | 1963525.1 | 3862007.1 | 7.72e+05 | 330405.6 (772911) | 74.9 |
| drsample | 2^20 | spaced 1/16 | 0.0625 | 2359296 | 100/100 | 2684256.2 | 4681925.1 | 1.06e+06 | 452978.7 (911689) | 72.5 |
| drsample | 2^20 | greedy 1/2 | 0.5000 | 18874368 | 100/100 | 6.1 | 5702.5 | 1.37e+04 | 5355.8 (106187) | 32.6 |
| drsample | 2^20 | greedy 1/4 | 0.2500 | 9437184 | 100/100 | 20.6 | 933313.1 | 8.23e+04 | 34014.1 (338363) | 47.5 |
| drsample | 2^20 | greedy 1/8 | 0.1250 | 4718592 | 100/100 | 1599225.6 | 3838969.7 | 7.21e+05 | 311366.1 (772949) | 75.0 |
| drsample | 2^20 | greedy 1/16 | 0.0625 | 2359296 | 100/100 | 2756422.2 | 4777678.9 | 1.08e+06 | 443561.9 (913150) | 72.6 |
| drsample+brg | 2^16 | honest | 1.0000 | 2359296 | 100/100 | 0.6 | 1.0 | 1 | 0.0 (0) | 7.7 |
| drsample+brg | 2^16 | spaced 1/2 | 0.5000 | 1179648 | 100/100 | 0.9 | 41.4 | 22.7 | 1.4 (14) | 6.5 |
| drsample+brg | 2^16 | spaced 1/4 | 0.2500 | 589824 | 100/100 | 13985.7 | 87543.8 | 3.79e+04 | 4623.8 (20523) | 7.6 |
| drsample+brg | 2^16 | spaced 1/8 | 0.1250 | 294912 | 100/100 | 125031.2 | 328217.3 | 2.04e+05 | 19400.6 (51163) | 10.0 |
| drsample+brg | 2^16 | spaced 1/16 | 0.0625 | 147456 | 100/100 | 162570.0 | 324885.4 | 2.43e+05 | 27116.3 (58818) | 13.5 |
| drsample+brg | 2^16 | greedy 1/2 | 0.5000 | 1179648 | 100/100 | 7.5 | 19203.7 | 7.08e+03 | 767.5 (13414) | 6.8 |
| drsample+brg | 2^16 | greedy 1/4 | 0.2500 | 589824 | 100/100 | 455.1 | 312308.1 | 1.36e+05 | 11830.6 (46438) | 10.3 |
| drsample+brg | 2^16 | greedy 1/8 | 0.1250 | 294912 | 100/100 | 106938.0 | 349069.0 | 2.1e+05 | 19921.9 (56550) | 10.0 |
| drsample+brg | 2^16 | greedy 1/16 | 0.0625 | 147456 | 100/100 | 153060.3 | 385871.4 | 2.53e+05 | 26629.5 (60707) | 13.9 |
| drsample+brg | 2^18 | honest | 1.0000 | 9437184 | 100/100 | 1.6 | 2.1 | 1 | 0.0 (0) | 14.8 |
| drsample+brg | 2^18 | spaced 1/2 | 0.5000 | 4718592 | 100/100 | 1.3 | 40.7 | 9.37 | 2.0 (24) | 10.0 |
| drsample+brg | 2^18 | spaced 1/4 | 0.2500 | 2359296 | 100/100 | 132111.7 | 348294.5 | 9.21e+04 | 24035.3 (85248) | 16.1 |
| drsample+brg | 2^18 | spaced 1/8 | 0.1250 | 1179648 | 100/100 | 538844.0 | 1156497.7 | 3.5e+05 | 89368.7 (201284) | 23.0 |
| drsample+brg | 2^18 | spaced 1/16 | 0.0625 | 589824 | 100/100 | 794280.3 | 1313196.7 | 4.69e+05 | 120979.7 (231552) | 38.5 |
| drsample+brg | 2^18 | greedy 1/2 | 0.5000 | 4718592 | 100/100 | 10.3 | 63870.8 | 1.4e+04 | 2802.2 (52148) | 14.4 |
| drsample+brg | 2^18 | greedy 1/4 | 0.2500 | 2359296 | 100/100 | 318541.8 | 1133946.3 | 2.81e+05 | 61900.9 (182150) | 24.1 |
| drsample+brg | 2^18 | greedy 1/8 | 0.1250 | 1179648 | 100/100 | 657297.5 | 1468164.9 | 4.25e+05 | 95619.0 (222978) | 23.0 |
| drsample+brg | 2^18 | greedy 1/16 | 0.0625 | 589824 | 100/100 | 896832.1 | 1600984.8 | 5.33e+05 | 121646.7 (239738) | 38.5 |
| drsample+brg | 2^20 | honest | 1.0000 | 37748736 | 100/100 | 1.4 | 1.8 | 1 | 0.0 (0) | 43.1 |
| drsample+brg | 2^20 | spaced 1/2 | 0.5000 | 18874368 | 100/100 | 1.4 | 27.6 | 8.09 | 1.2 (16) | 24.2 |
| drsample+brg | 2^20 | spaced 1/4 | 0.2500 | 9437184 | 100/100 | 294325.6 | 1470105.3 | 4.33e+05 | 84224.4 (341346) | 47.3 |
| drsample+brg | 2^20 | spaced 1/8 | 0.1250 | 4718592 | 100/100 | 2101444.6 | 4735056.0 | 1.7e+06 | 339232.1 (803133) | 74.9 |
| drsample+brg | 2^20 | spaced 1/16 | 0.0625 | 2359296 | 100/100 | 3256695.6 | 6559312.4 | 2.65e+06 | 457168.7 (921572) | 136.4 |
| drsample+brg | 2^20 | greedy 1/2 | 0.5000 | 18874368 | 100/100 | 9.7 | 208599.1 | 9.01e+04 | 12705.6 (196794) | 40.7 |
| drsample+brg | 2^20 | greedy 1/4 | 0.2500 | 9437184 | 100/100 | 227.7 | 5513705.7 | 1.36e+06 | 209939.0 (721501) | 79.6 |
| drsample+brg | 2^20 | greedy 1/8 | 0.1250 | 4718592 | 100/100 | 1630460.3 | 6246095.4 | 1.8e+06 | 351823.9 (884102) | 75.0 |
| drsample+brg | 2^20 | greedy 1/16 | 0.0625 | 2359296 | 100/100 | 1452377.2 | 3218961.8 | 1.19e+06 | 469223.7 (951724) | 136.9 |

What the table shows. These are CPU measurements of this implementation, and nothing below is about GPU or HBM memory.

1. **Keeping every other label costs almost nothing.** Spaced 1/2 recomputes 0.9 to 2.0 labels per challenge on average, at every size and on both graphs.
2. **Keeping a quarter or less costs a share of the whole graph per challenge.** For the spaced prover on DRSample, the mean is 6.3%, 8.2% and 7.1% of n at 1/4 (n = 2^16, 2^18, 2^20). At 1/8 it is 28.9%, 33.2% and 31.5%, and at 1/16 it is 41.1%, 45.7% and 43.2%. At n = 2^20 that is 74,396, 330,406 and 452,979 labels per challenge. The share does not fall as n grows, so the work per challenge grows about linearly with n over these three sizes.
3. **Which labels to keep matters, and BRG changes the answer.**
   - At 1/2, keeping the high fan-out labels (greedy) is worse than spacing: 319 to 12,706 labels per challenge against 0.9 to 2.0.
   - At 1/4 on plain DRSample, greedy is the cheaper prover: 2,347, 8,351 and 34,014 labels against 4,148, 21,395 and 74,396 for spacing.
   - At 1/4 with the BRG overlay, greedy costs 11,831, 61,901 and 209,939 labels: 5.0x, 7.4x and 6.2x its cost on plain DRSample, and 2.5x to 2.6x the spaced prover on the same graph. BRG raises the spaced prover's cost by only 11% to 13% at 1/4, and by 2% to 3% at 1/8.
   - At 1/8 and 1/16 the two provers are within 10% of each other on both graphs.
4. **The honest baseline is in microseconds, so the latency ratios are very large.** At 2^20, for 1/4 and below, the mean latency is 8.2x10^4 to 2.6x10^6 times the honest mean. The honest median itself was 2.5 us on one graph and 1.4 us on the other, for the same operation: a binary search over the kept indices and a 32-byte copy. So treat the ratios as orders of magnitude. The labels-recomputed column does not depend on the clock.
5. **Peak working set.** The space-saving provers hold fewer bytes: 2.4 MB to 18.9 MB of kept labels at 2^20, against 37.7 MB for the honest prover.
   - At 1/2 their peak working set is also lower: 24.2 to 40.7 MB, against 43.1 MB for the honest prover at 2^20.
   - At 1/4 and below it is higher: 47.3 to 136.9 MB at 2^20. Each answer memoises every label it recomputes for that challenge in a hash map, so the peak follows the largest single recomputation, up to 951,724 labels. It also moves in steps. A largest recomputation of 911,689 labels peaked at 72.5 MB, and one of 921,572 labels at 136.4 MB. That is consistent with the hash map doubling its capacity, which was not checked further.
   - A prover with a bounded recomputation memory would trade more time for less peak memory. No such prover was built or measured.
6. **Scope.** The probe is a CPU analogue of the recomputation side of memory exhaustion, as in `verification-arena`'s Memory Exhaustion scheme (Qwen2.5-32B on one H200). Nothing here measures or predicts HBM behaviour (`BLOCKERS.md`, B1).

## 7. Failed runs

All are in `failed_runs.jsonl`, each with its command, its result and its fix. None was retried with a weaker test.

| Id | What failed |
|---|---|
| F0 | Probe files outside the repository. `decide` on `powMod` facts hit maxRecDepth; fixed with `decide +kernel`. |
| F1 | First `Ext3.lean`, with grind inside long proofs over `Fin p`. Stopped by hand after about 22 min, about 800 s CPU and about 33.7 GB of private bytes. |
| F2, F3 | `Ext3.lean` compile errors: `ext` went into `Fin.ext`, numeral and cast elaboration failed, and `(kernel) excessive memory consumption` hit `length_all`. |
| F4 | `Main.lean`: application type mismatch (missing parentheses). |
| F5 | The first `cvf-lookup dump-table` evaluated `List.finRange p` at module initialisation. Stopped by hand at 24.4 GB and 181 s CPU. |
| F6 | WSL2 build step: the harness opened a log file before creating its directory. |
| F7 | WSL2 build step: a tarball with CRLF line ends, from `git archive` on Windows, made `build.sh` exit 2. |

The cp_verify build that followed F7, and the `bash -x` rebuild after it, both finished: exit 0 at 21:05:57 and 21:08:10, with the same binary (4.1).

**Laptop restart.** The laptop restarted at 21:41:52 local time (Windows boot time) after a Wi-Fi loss. No run was in flight then:

- The last run before it, the example of 4.2, ended at 21:39:06.
- The pebbling sweep had ended at 21:38:29 with all 60 lines (section 6). The timing run had ended at 21:38:47.
- The y-sweep of 4.3 had not started. It ran after the restart.
- The WSL2 work directories in `/var/tmp` survived.

So the restart cut off no run, and nothing was re-run because of it.

## 8. Pre-commit runs

`lookup/precommit/` holds the first Windows runs of controls, tamper and timing, from 18:51-18:52 local time. They ran before the first commit, on the working tree that became `346a48b` and `51faf8d`. The binary hash was not recorded then.

- Controls: the same outcome as 3.1.
- Tamper: 3/3 seeded trials and 512/512 sweep positions rejected. The request seed was `0x32c4a1e05d352903`, and the trial seeds were `0x548b5ac42822be17`, `0x1cf080f18936288d` and `0x50818ee68a866e32`.
- Timing: superseded by 3.3.

## 9. Reproduce

On Windows PowerShell, from `packages/zk-research`:

```
lake build ; lake env lean scripts/AxiomAudit.lean
python harness/hswish_lookup.py setup work/head
python harness/hswish_lookup.py controls work/head work/head/controls.json
python harness/hswish_lookup.py tamper   work/head work/head/tamper.json
python harness/hswish_lookup.py timing   work/head work/head/timing.json
python harness/hswish_lookup.py case     work/head work/case-noweights
cargo test ; cargo build --release
target/release/pebble_bench sweep work/pebbling 16,18,20 100
python harness/pebbling_summary.py work/pebbling/pebbling.jsonl work/pebbling/summary.json --markdown
```

Inside WSL2. The `<repo>` paths are the `/mnt/c/...` path of this worktree.

```
git -c core.autocrlf=false -c core.eol=lf -C external_bench/FlashProve archive --format=tar -o fp.tar 9e2bdd8   (Windows side)
python3 <repo>/packages/zk-research/bridge/wsl_bridge.py build   fp.tar /var/tmp/cvf-bridge
python3 <repo>/packages/zk-research/bridge/wsl_bridge.py tools   <repo>/packages/zk-research/bridge /var/tmp/cvf-bridge
python3 <repo>/packages/zk-research/bridge/wsl_bridge.py example /var/tmp/cvf-bridge
python3 <repo>/packages/zk-research/bridge/wsl_bridge.py ysweep  /var/tmp/cvf-bridge 8
bash    <repo>/packages/zk-research/bridge/wsl_lean_build.sh zk.tar /var/tmp/cvf-lean   (zk.tar: git -c core.autocrlf=false -c core.eol=lf archive --format=tar HEAD packages/zk-research)
python3 <repo>/packages/zk-research/bridge/wsl_bridge.py trace    /var/tmp/cvf-bridge /var/tmp/cvf-lean/packages/zk-research/.lake/build/bin/cvf-lookup <repo>/packages/zk-research/work/case-noweights
python3 <repo>/packages/zk-research/bridge/wsl_bridge.py tracectl /var/tmp/cvf-bridge /var/tmp/cvf-lean/packages/zk-research/.lake/build/bin/cvf-lookup
```

Then, on Windows, the differential test: `python harness/diff_cp.py --seed c333bf0c7ed23c66e877d72849810492 --lean .lake/build/bin/cvf-lookup.exe --ref "wsl.exe -e /var/tmp/cvf-bridge/tools/cp_ref" --work work/diff --out work/diff/diff_cp.json`, followed by `python harness/diff_accepts.py work/diff work/diff/accepted_mutated.json`.

## 10. Final checks and the oracle

`final/` `[MEASURED_CPU:Intel64 Family 6 Model 186:93f2e27]`.

- When: from 22:00 local time, from the worktree root, at `93f2e27`.
- State: no uncommitted change under `packages/` or `.claude/`. Only this evidence directory was untracked.
- How: one small wrapper ran each command once and wrote the header of each log (command, directory, commit, start time, exit code, wall time). It replaced the account and host names with `<user>` and `<host>`.
- Summary: `final/final-checks.json`.

| Check | Command | Exit | Result | Log |
|---|---|---|---|---|
| Lean, clean | `lake clean` in `packages/zk-research` | 0 | | `final/lake-clean.log` |
| Lean, build | `lake build` in `packages/zk-research` | 0 | "Build completed successfully (39 jobs)", 52.3 s. No line reports `sorry` or a warning | `final/lake-build.log` |
| Axioms | `lake env lean scripts/AxiomAudit.lean` | 0 | 33 declarations. None uses an axiom outside `propext, Classical.choice, Quot.sound`. The subsets are those of section 2 | `final/print-axioms.txt` |
| Forbidden tokens | the scan of section 2 over the 13 `.lean` files | n/a | 0 hits | `final/sorry-scan.txt` |
| Rust | `cargo test` in `packages/zk-research` | 0 | 8 passed, 0 failed | `pebbling/cargo-test.log` |
| Contracts | `python -m pytest -q packages/contracts/tests` | 0 | 144 passed | `final/pytest-contracts.log` |
| Oracle | `python .claude/hooks/verify_oracle.py`, empty stdin | **0** | No output, so no FAIL line | `final/verify-oracle.log` |
| Windows rebuild | a second `lake clean` and `lake build` | 0 | The two binaries differ only in the link timestamp (section 3) | `final/windows-rebuild.log` |
| Oracle, again | the same oracle call, at 22:07, once every other evidence file and the rest of this README were written | **0** | No output | `final/verify-oracle-after-readme.log` |

What the oracle covers:

- It scans `packages/zk-research/lean` for `sorry`, `admit` and `--unsound-skip-`.
- It runs the contracts tests, `lake build` and `cargo test`.
- It checks that `evidence/**/*.md` files that report rates or slowdowns carry an epistemic tag.
- It skips the pilot suite, because nothing under `packages/pilot` or `packages/contracts` changed.

## 10. After the merge: licence rewrite and worktree cleanup (2026-12-03)

See `housekeeping/README.md`.

- Section 6 says the DRSample parent rule is ported. That is no longer true at HEAD. The rule was rewritten, and the random choices changed with it, so HEAD builds different graphs and challenges.
- Every pebbling number in section 6 remains tagged `[MEASURED_CPU:Intel64 Family 6 Model 186:6880328]` and is reproducible only at `6880328`.
- The pebbling sweep was not re-run at HEAD.
