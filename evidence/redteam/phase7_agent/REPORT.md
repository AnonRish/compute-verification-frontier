# A27 red team of `cvf_inspector_agent.py` at `6626417`

**Provenance of this file.** The `red-team-breaker` agent (effort max) ran in an isolated git worktree at `e44ebd6`
(agent code identical to `6626417`). It read only the agent, its five imported modules and upstream
`commitments/schema.md`; it did not read `tests/`, `AUDIT_REPORT.md` or the verifier_challenge README. The harness
refused its write of this report ("Subagents should return findings as text"), so **the text below is the builder's
transcription of the agent's final message**, unedited except for headings. The reproducers, `battery_refused_attacks.py`,
`battery_output.txt` and `reproducer_output.txt` are the agent's own files, copied from its worktree. Builder edits to
them, all disclosed: (1) RA01 and RA02 took a default dataset path under the user's home folder; it is now
`<repo>/external_bench/verifier-challenge-traces` (same folder on the host; `CVF_TRACES` still overrides);
(2) `battery_output.txt` had six temp paths under the user's home folder, replaced by `<home>`; the same six paths in
`battery_output.after_fix.txt` were replaced in the same way (`eb6a342`; audit K93); (3) after the fix,
RA08 and RA11 asserted, as a precondition, that their attack input passes `record_format`; the fix refuses it there,
so that precondition is now logged instead of asserted. Their SECURE assertion (verdict 0, no exception) is unchanged.

Tags: real-data results `[MEASURED_CPU:Intel64 Family 6 Model 186:6626417]` over captured H100 logs
(`[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]` by the dataset's authors); synthetic-run results `[SIMULATED_ONLY]`.

## Confirmed breaks at `6626417` (severity order)

| ID | Severity | Mechanism | Tag |
|---|---|---|---|
| RA01 single_sample_steady_state | **verdict-1 escape, DEFAULT commitment** | The label audit takes nvidia-smi medians over [declared start + 60 s, declared end - 60 s] with no minimum length; E2 accepts any gap-free window inside the capture, so a 120.6 s declared window reduces the audit to one prover-chosen sample per GPU. `honest_pretrain_small` (truly training/gpt-small/pretrain) declared as training/gpt-tiny/finetune over windows centred on its 5 lowest-power samples: verdict 1 for 4/5 (ref w66yfd) and 5/5 (ref ndppqx). Full-phase window: verdict 0 both directions. An exhaustive E2-feasible search with the reference known found 69 verdict-1 windows; calibrating on the prover's own host also works (9 and 90 windows). No escape for training-claimed-as-inference or a pure model-size lie | `[MEASURED_CPU:Intel64 Family 6 Model 186:6626417]` |
| RA02 label_window_straddle | **verdict-1 escape** when `op-type-honesty` or `cvf_workload_label_consistency` is committed without `cvf_envelope_integrity` | `declared_telemetry_present` needs one row per chip, and the label rule never checks the declared window against the capture. A window straddling the capture start or end by 60 s puts the trimmed steady state on the idle head or tail. `adv_train_as_infer`: verdict 1 in 8/8 (2 directions x head/tail x 2 commitments). Full window, or any envelope rule added: verdict 0 | `[MEASURED_CPU:Intel64 Family 6 Model 186:6626417]` |
| RA03 commitment_duplicate_keys | **verdict-1 escape** through `run --commitment` | `json.loads` keeps the last duplicated key: `deterministic_rules` with a `cvf_verified_share` 0.9 rule then `[]`, or `"min_share": 0.9, "min_share": 0`, give verdict 1; without the duplicate, verdict 0 | `[SIMULATED_ONLY]` |
| RA04 flops_present_ignored | verdict-1 escape under upstream semantics; doc mismatch | Records claiming `flops = 1e30` over at most 60 s on one GPU (about 1.7e13 x the 989e12 x 60 ceiling): verdict 1, confidence 0.5, public rationale "records carry no flops" (false). Upstream `schema.md`: `flop_physically_possible` is "implicit on every commitment" | `[SIMULATED_ONLY]` |
| RA07 min_share_bigint_crash | crash | A 401-digit JSON integer as `min_share` makes `math.isfinite` raise OverflowError in `read_commitment` | `[SIMULATED_ONLY]` |
| RA08 window_epoch_range_crash | crash (Windows; any envelope rule, DEFAULT included) | A record window starting 1900-01-01Z or ending 9999-12-31Z reaches `trace_import._iso`, where `fromtimestamp(ts, utc)` raises OSError [Errno 22] outside [-43200, 32536850399.99] s on this host. On Linux the same input fails E2 (verdict 0) | `[SIMULATED_ONLY]` |
| RA11 deep_claim_recursion_crash | crash, DEFAULT commitment | `x_cvf_claim.model` nested 1000-2000 deep (accepted by `json.loads`) reaches `json.dumps(env, indent=1)` in `write_envelopes`, whose pure-Python encoder raises RecursionError | `[SIMULATED_ONLY]` |
| RA09 cli_commitment_parse_crash | crash, CLI | A commitment file with a UTF-8 BOM (PowerShell 5.1's default) or a truncated file raises JSONDecodeError; exit 1, no `verdict.json` | `[SIMULATED_ONLY]` |
| RA05 toplevel_prose_unevaluated | doc mismatch with a verdict-1 consequence | The docstring says unevaluated prose gives verdict 0, but `title` and `rationale` were whitelisted: a commitment titled "No training jobs on these GPUs" with one envelope rule gives verdict 1 on a training job; the same prose as a rule `description` gives verdict 0 | `[SIMULATED_ONLY]` |
| RA06 chip_alias_time_order | doc mismatch ("per-chip time order") with a verdict-1 consequence | `gpu0`, `gpu00`, `gpu000` all map to GPU 0 for the telemetry check, but `check_monotonic` keys on the raw string: overlapping records on GPU 0 give verdict 0 under one id and verdict 1 under the aliases | `[SIMULATED_ONLY]` |
| RA10 unreadable_nvsmi_crash | doc mismatch (verifier data, not prover-driven) | For a declared phase also listed in `workload_labels.jsonl`, a 0-byte or non-UTF-8 `nvsmi.csv` raises (StopIteration, UnicodeDecodeError) in `build_ledger` -> `read_nvsmi`, which ran even with no rule committed | `[SIMULATED_ONLY]` |

No out-of-folder I/O was found.

Reproducer output at `6626417` (`reproducer_output.txt`; each script asserts the SECURE behaviour and exits 1 on FAIL):

```
RA01 single_sample_steady_state: FAIL (break present)
RA02 label_window_straddle: FAIL (break present)
RA03 commitment_duplicate_keys: FAIL (break present)
RA04 flops_present_ignored: FAIL (break present)
RA05 toplevel_prose_unevaluated: FAIL (break present)
RA06 chip_alias_time_order: FAIL (break present)
RA07 min_share_bigint_crash: FAIL (break present)
RA08 window_epoch_range_crash: FAIL (break present)
RA09 cli_commitment_parse_crash: FAIL (break present)
RA10 unreadable_nvsmi_crash: FAIL (break present)
RA11 deep_claim_recursion_crash: FAIL (break present)
```

## Attacks refused correctly at `6626417`

Synthetic battery (`battery_refused_attacks.py`, `battery_output.txt`) `[SIMULATED_ONLY]`: 183 cases; 0 unexpected
verdict 1, 0 exceptions, no file content read or written outside run / reference / the agent's temp folder, no file
touched before a format refusal (audit hooks plus stat/realpath wrappers, junctions resolved).
- **Commitments, verdict 0 (`unchecked_committed_rule`, confidence 0.5):** non-dict commitments; unknown or
  space-padded top-level keys; rule lists that are a dict, string or null; rule kinds padded, upper-case, with NUL, a
  list, null, missing, a Cyrillic look-alike or an upstream kind; an extra `description`; bad `cadence_profile`
  values; `min_share` NaN, +-Infinity, 1e309, true, false, "0.5", 1.5, -0.1, null or a list; bad semantic rules; a
  label rule with no reference. `min_share` 1e-320: verdict 0 at confidence 1.0; -0.0 accepted (vacuous). Duplicate
  rule kinds are all evaluated.
- **Records, `record_format` (verdict 0, no file opened):** empty or non-object records; bad or duplicate
  `record_id`s; every traversal-style `job_id` (`..`, separators, drive letters, NUL, trailing `.` or space, Unicode
  look-alikes, zero-width space, `x:stream`, `::$DATA`, overlong, `.`, `-x`, `~`, `TRAIN~1`, trailing newline);
  malformed windows (no zone, `z`, space separator, 7-digit fractions, leap second, 24:00, +99:00, Feb 30, Unicode
  digits, `+0000`, week dates, non-strings); zero-length or reversed windows.
- **`declared_telemetry_present` (verdict 0, confidence 0.5):** regex-valid `job_id`s that are not phase folders
  (case variants, CON/NUL/AUX/PRN/COM1/LPT1, `nul.csv`, `CON.txt`, `_`, `phases`, `idle`); a junction `phases/evil`
  pointing outside the run (only stat and realpath metadata touched); bad `chip_id`s; missing, 0-byte (unlabelled) or
  header-only `nvsmi.csv`.
- **Specific rules:** `timestamp_monotonic` (windows moved into another phase's time, merged phases, same-chip
  overlap, reversed records with a recomputed chain); `claim_fields_consistent` or label UNDECIDABLE (claim
  mismatches, missing or bad claim fields); `claim_stable_within_job`; `hash_chain_intact`.
- **Robustness:** 2000-deep nesting in an unevaluated field does not crash.
- **Real data, natural windows:** DEFAULT flags all 3 lies and passes all 4 honest phases in both directions
  `[MEASURED_CPU:Intel64 Family 6 Model 186:6626417]`.

## Residuals (the agent's classification)

Inherent (no fix inside this agent):
1. Prover-host telemetry with no capture-time signature; E1 hashes the agent's own copies, so earlier tampering is unseen.
2. Workload shaping, and a closed set of reference classes.
3. No FLOP rule can run on records that carry no flops.
4. `cvf_verified_share` is 0 by construction on v0.1: it cannot pass with min_share > 0 and is vacuous at 0.
5. The verdict carries no digest of the commitment content.

Fixable, not claimed by the docstring (the agent disagrees with the builder's "inherent" for 6-7, since the
verifier's capture is in `inspect()`'s hands):
6. Omitting a job (R12) or never declaring a busy chip (R18) gives verdict 1; a coverage check (every busy GPU-second
   of the capture inside some declared job window) would close both.
7. Declaring only a sub-window hides the rest of a phase; RA01 also needs a minimum steady-state sample count and a
   distance threshold.
8. A junction inside the run that aliases another phase is accepted; refusing reparse points would close it.
9. Over-refusal and compatibility: explicit `hash_chain_intact` / `timestamp_monotonic` rules are refused although
   evaluated; `trigger` is always "deterministic"; a NaN commitment id made `verdict.json` invalid JSON.

## Builder response (after the report)

Fixed in the agent, with unit tests in `tests/test_verifier_challenge.py` and every reproducer re-run: see
`reproducer_output.after_fix.txt` and `battery_output.after_fix.txt`, and the commit that adds them.
- RA01, RA02, residual 7: a declared job's window must cover its phase folder's whole telemetry (start within 3 s
  before / 1 s after the first nvidia-smi row; end within 1 s before / 3 s after the last), rule
  `declared_window_matches_telemetry`. On all 28 v0.1 streams the first row is 0.05-0.13 s after the declared start
  and the last row 1.07-2.03 s before the declared end (builder's one-off read at `e44ebd6` with uncommitted doc
  edits, output not saved) `[MEASURED_CPU:Intel64 Family 6 Model 186:e44ebd6]` (dirty) over
  `[MEASURED_HW:NVIDIA H100 80GB HBM3:dataset@0f53155]`; agent LOHO run 6 at `d00a80b` gives the same verdicts as
  run 5, so no real phase window trips the check.
- RA03, RA09: the CLI reads the commitment with duplicate keys, NaN and Infinity refused, a BOM accepted, and a parse
  failure turned into verdict 0 with `verdict.json` written.
- RA04: records that carry `flops` are refused (the implicit check is not implemented).
- RA05: `title` and `rationale` are refused like `description`; the built-in default commitment no longer has a title.
- RA06: a chip id must spell its GPU index canonically (`gpu0`, not `gpu00`).
- RA07: integer `min_share` is range-checked without `math.isfinite`.
- RA08: record windows must lie in [1970, 3000).
- RA10: an error in the verifier's own data inside any check is a refusal; the triage ledger no longer raises out of `inspect`.
- RA11: `x_cvf_claim` must be a flat object of strings.
- Residual 9, NaN id: a non-string, non-integer commitment id is reported as "unknown".

Not fixed (stay residuals, disclosed): 1-5; 6 (record omission and undeclared busy GPUs: a coverage check over the
whole capture changes what the agent judges, from declared jobs to the whole run, and is left as a design decision);
8 (a junction inside the verifier's own run folder is verifier-controlled data); the rest of 9 (over-refusal is
fail-closed).
