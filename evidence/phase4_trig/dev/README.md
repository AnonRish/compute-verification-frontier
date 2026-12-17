# Development builds of the cos and sin proofs (Phase 4, Priority B)

These are the builds made while the proofs were written, failures included, in the order they ran. They were made in
a WSL2 build copy of the working tree (`/var/tmp/cvf-p4b`), not from a commit, so they carry no measurement tag. The
evidence run is `../runs/run1-7065e1e/`. Every log was redacted with `cvf_contracts.redact`.

| Log | What ran | Result |
|---|---|---|
| `trig_smoke.log` | core `ZkResearch.Bf16Trig` (`#eval`): its build, six sample entries, and a checksum of each table over all 65,536 codes. Also `decide +kernel` on one 16-code block of each checker | pass. The samples and checksums equal the Python port's |
| `pib1.log` | first build of `PiBounds.lean` | **FAIL**: maximum recursion depth at both theorems |
| `pib2.log` | the same with `set_option maxRecDepth` placed after the doc comment | **FAIL**: parse error |
| `pib3.log` | the option placed before the doc comment | pass |
| `trig1.log` | first build of `Trig.lean` (`lake build`, 553 s) | **FAIL**: two type mismatches and unsolved goals in `checkCos_sound` and `checkSin_sound` |
| `trig2.log` | `Trig.lean` elaborated alone with the profiler (`lake env lean`) | **FAIL**, and stopped before it finished, so there is no exit line. Maximum recursion depth in the π lemmas and `trigRed_spec`, `linarith` failures, and a kernel "deep recursion" after 360 s of type checking. The leftover `lean` process was killed by name (`pkill -f 'lean .*ZkReal/Trig.lean'`) |
| `smoke3.log` | the core smoke test again, after a change to `Bf16Trig.lean` | pass, with the same samples and checksums |
| `trig3.log` | `Trig.lean` alone, profiled (405 s, peak 14.7 GiB) | **FAIL**. See the list below the table |
| `build4.log` | a sequential build script: `Trig` first, with `exponentiation.threshold 1000` and `push_cast; rfl` in `trigEncl_spec` | **FAIL** after 24 s: maximum recursion depth at lines 329–331. The script stops at the first failure |
| `build5.log` | the same script after the fix: `Trig`, the 32 chunk modules one at a time, `AllCodesCos`, `AllCodesSin`, `TrigTheorem`, then `lake build` (771 s in all) | pass, with warnings: an exponent-threshold notice in `Trig` and an unused `<;> ring` in `TrigTheorem`. The script drops progress lines and deprecation notices from what it logs (`grep -v`), so the deprecated `if_pos`/`if_neg` warnings of that source are not in the log |

The `trig3.log` errors were:

- maximum recursion depth in the π lemmas and `trigRed_spec`, where closed reals with 2^180 and 2^314 unfold
  Mathlib's `npowRec` one factor at a time;
- a linter failure that the same recursion caused;
- unsolved goals in `gtay_spec`;
- `simp made no progress` in `abs_signed`;
- kernel deep recursion in `checkCos_sound` and `checkSin_sound`. A case split on `cosEncl c` made the kernel
  evaluate the reduction of a symbolic code. The fix was `checkEncl_sound`, which takes the enclosure as a variable.

## Later rebuilds, not saved to a file

After `build5.log`, `Trig` and `TrigTheorem` were rebuilt several times while the warnings were removed:

- `if_pos`/`if_neg` became `ite_eq_left`/`ite_eq_right`;
- the unused `<;> ring` came out;
- the threshold notice was fixed by `unfold RB`, a `rw`-proved cast, and `exponentiation.threshold 1000` on
  `trigEncl_spec`;
- two precautionary `maxRecDepth` options in `TrigTheorem` were removed.

Those rebuilds printed to the console only, and their outputs were not saved. The last two printed:

- after the warning fixes: `ZkReal.Trig rc=0 36s`, `ZkReal.TrigTheorem rc=0 7s`, `Build completed successfully (4815 jobs).`, and no warning but Mathlib's module-system notice;
- after the two options were removed: `ZkReal.Trig rc=0 12s`, `ZkReal.TrigTheorem rc=0 24s`, `Build completed successfully (4815 jobs).`

That last source is what 2724188 commits.
