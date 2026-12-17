# Red-team regression tests (Phase 2B)

There is one standalone failing test per CONFIRMED bypass. Each asserts the SECURE behaviour, so it
exits non-zero with `FAIL (bypass present)` while the bypass exists, and it is built to turn `PASS`
once the finding is fixed. Each test exercises the system under test (SUT) built from the current
checkout, not a pinned vulnerable binary or a red-team re-implementation. Each prints one result
line (plus `#` provenance lines), writes only to a temp directory, needs no network, and prints
`SKIP` (never `PASS`) if a prerequisite is missing or its own sanity check cannot discriminate. They
are named `R<nn>_<slug>.py` so that no `pytest` or `cargo` suite collects them.

Run all of them with `python run_all.py` (Windows Python 3.12 or WSL python3 3.14, stdlib only).
`run_all.py` exits non-zero while any regression FAILs, which is the intended state until the
findings are fixed. `runs/run_all.out.txt` holds the saved output at the final commit.

| Test | Finding | Asserts (secure behaviour) | SUT and prerequisites |
|---|---|---|---|
| `R01_lean_zero_mult_malleability.py` | T1a-MALLEABILITY (Medium) | `cvf-lookup verify` rejects an otherwise-honest proof padded with a multiplicity-0 entry for an unused table row | The verifier built from the current checkout. Resolution order: `$CVF_LOOKUP_EXE`; then `<repo>/packages/zk-research/.lake/build/bin/cvf-lookup[.exe]` (native); then, on Windows only, the WSL build via `wsl.exe` as a fallback. It prints the path and SHA-256 as provenance; the SHA is not pinned, so a fixed rebuild can PASS. Sanity: SKIP if `dump-table` does not give the pinned table commitment or the honest proof does not accept. |
| `R02_pebbling_predictable_challenges.py` | T3-CLAIRVOYANT (Medium; defeats the memory-hardness demonstration's premise) | the per-challenge results of `pebble_bench sweep` must NOT be reproducible from a public constant computed before any prover state exists | `pebble_bench` built from the current checkout (an isolated temp copy of `packages/zk-research/crates/pebbling`, so nothing under `packages/` is written), driven only by its CLI. It hashes the two public seed strings from `pebble_bench.rs`, runs `answer` (drsample, n=2^10, `spaced 8`, 32 challenges) with the public challenge seed, and compares the deterministic recompute fingerprint `(total, median, p90, max)` with the bench's own `sweep` line for the same config. Sanity: SKIP if a wrong seed gives the same fingerprint (not discriminating). It turns PASS once the bench draws challenges from fresh randomness or from a seed bound to a commitment made after setup. Needs `cargo`. |

Both FAIL at this commit, as expected. R01 FAILs on two independent builds: the WSL Linux build
(SHA-256 `fd48303a...`) and the native Windows build (`8961327c...`).

**T1a-MALLEABILITY fix status (Phase 2C): FIXED at `dcc7aee`; R01 PASSes.** `decision` now rejects
any proof entry of multiplicity 0 (`multsPos`, computed from the proof inside the pure function).
R01 PASSes on the native Windows build (SHA-256 `9fc825d4...`) and the WSL Linux build
(`d70fdb3a...`, reproduced bit-for-bit by a second build) of `dcc7aee`. It still FAILs on the
pre-fix builds: the native build of `da22735` (`f237d7ea...`) and the Linux build `fd48303a...`
above, which has the same Lean sources. Proofs, runs and logs: `../phase2c/r01/README.md`
`[MEASURED_CPU:Intel64 Family 6 Model 186:dcc7aee]`. (The R01 work did not re-run R02; R02 is covered
below.)

**T3-CLAIRVOYANT fix status (Phase 2C): FIXED at `c36ebe1`; R02 PASSes.** `pebble_bench answer`
hashes the kept set first. Only then does it draw a 32-byte OS-CSPRNG nonce, and the challenges come
from SHA-256("cvf-pebbling challenge seed v2" || nonce). `sweep` no longer passes a public seed. R02
was not modified. On the fixed checkout the bench's own sweep fingerprint `(9619, 326, 519, 683)` no
longer matches the fingerprint computed from the public constant `(7496, 185, 540, 644)`, which is
unchanged from Phase 2B. Logs: `../phase2c/r02/`; the run on `main` is in `../phase2c/README.md`
`[MEASURED_CPU:Intel64 Family 6 Model 186:c36ebe1]`.

Findings that are not verifier bypasses have no failing regression, by design. The reason for each
is stated in `../REDTEAM_REPORT.md`:

- T2-SILU: a spec gap. The Lean verifier soundly proves `hswish`, so a test of it would assert a
  property it already has.
- T4-OPERAND: a detection-floor capacity, not a bypass. `residual.audit` behaves as specified.
- T4-POWERCAP: reclassified as a documented, hardware-measured, already-mitigated limitation (Low).
  The deployed defence is the time channel, which held.
  **Phase 2C correction:** "which held" overstates it. The time channel was never red-team tested,
  and 321/321 is the repo's own non-adaptive T4 shakedown. Status: `OPEN_UNTESTED_ON_GPU`; see
  `../RESIDUALS.md`.
- T3-DOS: reclassified as a hardening note (Info). The SUT never reaches the n = 0 panic.

**F76 whole-file npz digest (Phase 4, `main` @ `e72b2c7`): `R05_f76_missing_whole_npz_digest.py` (FAILs).** The
bundle check binds `raw.npz` well (R04 `f70-busy-floor-allowlist-omit` now PASSes: the poison is caught, legacy
exemption revoked), but `closure verify` does not enforce the whole-file `raw_npz_sha256` the spec lists as mandatory
for new trials: a new trial whose chain omits that record is accepted (exit 0, `raw_digest_ok=true`) and scored by
every re-read path, re-signed with the trial's own key, with `hid`/`hs`/`warm_*` left unbound. R05 asserts verify must
refuse such a bundle and so FAILs at `e72b2c7`. Measured impact is a spec-conformance / over-stated-assurance gap, not
a hidden-compute concealment (those arrays did not move a scored decision on the sims tested). Full write-up and the
HELD results for the other attack families: `../phase4/f76_check/README.md`
`[MEASURED_CPU:Intel64 Family 6 Model 186:e72b2c7]`.

**F89 null file hash (Step 5 final sign-off, `main` @ `fd82bfc`): `R06_f89_null_raw_npz_sha256.py` (written by the
builder, FAILs before the fix).** The B1 fix (`092398d`) required the whole-file `raw_npz_sha256` key but not its value:
`"raw_npz_sha256": null` with `aud_hs` edited and the chain re-signed with the trial's own key passed `verify` and was
scored by `reanalyze` and `pool` (AUDIT_REPORT F89). R06 asserts that `verify`, `reanalyze`, `pool` and
`dcbus-analyze` refuse it, and that `verify` refuses 0, "", upper case, short hex and another file's hash. FAIL at
`fd82bfc`, PASS with the F89 fix: `../phase4/f89_fix/r06_before_after.log` `[MEASURED_CPU:Intel64 Family 6 Model 186]`.

**F99 zero-storage deadline, and the Phase 6 reproducers (Stage A polish pass): `R07_f99_zero_storage_deadline.py`.**
R07 was written by the builder, not by a red team. It drives only the public interface of
`benchmarks/verification_arena/cvf_arena_blue/protocol.py`.
- **What it asserts.** With the verifier's default settings and a fresh nonce every session, a prover that stores no
  labels between commit and reveal misses the deadline in 10 of 10 sessions: the plain rebuild, and `FastRebuilder`
  when the protocol has it.
- **Before and after.** It FAILs on the protocol at `77fbc4c` (default n = 2^10: rejected 0/10) and PASSes after the
  overlay / n = 2^16 change (10/10 for both). Log: `R07_before_after.log` `[MEASURED_CPU:Intel64 Family 6 Model 186]`.
- **RP6b.** `run_all.py` also runs `../phase6/RP6b_arena_hex64_newline.py`.
- **RP6a is not run.** It fixes the verifier's nonce through a test hook and replays precomputed answers, so against a
  wall-clock deadline it SKIPs, which is no evidence. R07 asserts its property with fresh nonces.

**R08 time-channel slope poisoning (Phase 2, 2026-12-16): `R08_timechannel_slope_poison.py`.** RESIDUALS.md
TC-POISON-SLOPE: the serial hidden load of R03, also in every reference block but paused at level 0 (`idle_gated`),
so the R03 anchor on the zero-work level changes nothing and the busy curve's slope absorbs the load; and a load
proportional to the verified share (`work_prop`), which looks like a slower GPU.
- **Asserts**, in both clock regimes, seeds 101 and 102, hidden share 0.2: for `idle_gated` the time-floor bound covers
  the hidden seconds (coverage >= 0.95); for `work_prop` the bound covers them or the trial is flagged; an honest trial
  is neither flagged nor refused. The decision tested is `closure.slope_anchor.evaluate` with a registered (simulated)
  sealed anchor; where that module is absent, the registered H1.4 alone.
- **Before and after.** FAIL with the registered H1.4 alone (`idle_gated` coverage 0.111-0.300, nothing flagged) and
  PASS with the anchored check (coverage 1.000, 4/4 flagged; `work_prop` 4/4 flagged; honest 0/4 flagged, 0 refused).
  Logs: `../phase2_slope/R08_before.log`, `R08_after.log` `[SIMULATED_ONLY]`. The frozen scoring code is not modified;
  the registered H1.4 of the v4 pre-registration is still poisonable. See `../phase2_slope/README.md`.
