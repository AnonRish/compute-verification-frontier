# evidence/track8_flashprove_v2: FlashProve 0.20.0 audit models (Phase 9)

Records of `python -I packages/zk-research/fp2_audit/run_all.py`. The scripts and what each checks are in
[`fp2_audit/README.md`](../../packages/zk-research/fp2_audit/README.md); the map they serve is
[`FLASHPROVE_V2_GAP_MAP.md`](../../packages/zk-research/FLASHPROVE_V2_GAP_MAP.md). Native Windows, Intel64 Family 6
Model 186, no GPU. FlashProve was read at `cb71ef0` (tag 0.20.0) in the gitignored `external_bench/`; nothing of it was
executed.

| File | Tag | Result |
|---|---|---|
| `a1_label_binding.json` | `[MEASURED_CPU:Intel64 Family 6 Model 186 Stepping 2, GenuineIntel:093e827]` (reads FlashProve's label and program lists) | `all_as_expected: true` |
| `a2_copy_counter.json`, `a3_signed_advice.json`, `b1_difr_grade.json`, `b2_judge.json`, `c1_exact_distance.json` | `[SIMULATED_ONLY]` | `all_as_expected: true` |
| `c2_crafted_curve.json` | `[MEASURED_CPU:Intel64 Family 6 Model 186 Stepping 2, GenuineIntel:093e827]` (runs our `cvf-bf16`) | `all_as_expected: true` |
| `run.log` | | `failed []` |

All seven records are at commit `093e827` with `working_tree_dirty: false`. The check leaves out this folder, the
run's own output (`dirty_check_excludes`).

**First run, kept: [`first_run_0aaf1fb/`](first_run_0aaf1fb/run.log).** At `0aaf1fb` every record after the first
said `working_tree_dirty: true`. The tree was clean before the run, and the dirt was this folder's own JSON files,
written one script at a time. `093e827` fixes the check. Apart from the run's own fields (commit, dirty flag, tag,
script hashes) and one wall-clock time (`weight3_wall_s` in C1), the two runs' results are identical.
