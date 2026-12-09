# Gate 2 results

Generated 2026-12-09T19:07:28+00:00 by `python tools/verify.py --gate 2`. Status values come from the
tools' own output; full logs are in `reports/logs/`, parsed counts in `reports/gate2.json`.

| Check | Command | Status | Observed | Seconds |
|---|---|---|---|---|
| gate_level | `yosys equiv_make/equiv_simple/equiv_induct/equiv_status -assert + overhead (reports/gate_level.md)` | PASS | cycle_auth_gate 11097/11097, vcad_hw_telemetry 11449/11449, verif_native_tile 2294/2294 pairs proven; leaves: cycle_auth_gate/sha256_core 2639/2639, vcad_hw_telemetry/sha256_core 2639/2639, verif_native_tile/fp32_add 408/408, verif_native_tile/fp32_from_int 34/34; 4/4 planted edits rejected | 923.6 |
| pytest | `python -m pytest -q --junitxml reports/pytest-junit.xml` | FAIL | 657 passed, 6 failed, 0 errors, 0 skipped | 796.3 |
| cargo_test | `cargo test --release` | PASS | 34 passed, 0 failed | 0.2 |
| gatesim_test | `cargo test --release --offline (tools/gatesim)` | PASS | 5 passed, 0 failed | 2.1 |
| zk_vcad_test | `cargo test --release --offline (tools/zk_vcad)` | PASS | 21 passed, 0 failed | 2.3 |
| zk_vcad_bench | `zk-vcad bench 12 2 64 40 5 (reports/zk_vcad_bench.md)` | PASS | quota: 24864 B, prove 58 ms, verify 28 ms; lag: 126720 B, prove 243 ms, verify 131 ms | 2.4 |
| native_tb_core | `build/netgw/test_tb_core.exe` | PASS | 29 passed, 0 failed | 0.6 |
| power_calibration | `hwgov.power.calibrator on the calibration set (reports/power_calibration.md)` | PASS | 100 windows; selected iteration 4; held-out median 0.37 % (max 1.76 %); nameplate 28.2 %; hidden-training residual disguised +108.0 %, fake-idle +479.8 % (tolerance 5 %) | 5.9 |
| lean_contracts | `lake build + #print axioms (formal/contracts)` | ERROR | ToolchainError: lake (Lean 4) not found: install elan, or set HWGOV_LAKE | 0.1 |
| smt_contracts | `z3 -smt2 -in < formal/contracts/smt/*.smt2` | PASS | 21/21 checks as expected | 4.8 |
| sby_awic_weight_auth_prove | `sby -f formal/awic_weight_auth.sby prove` | PASS | PASS (1 s) | 0.7 |
| sby_awic_weight_auth_cover | `sby -f formal/awic_weight_auth.sby cover` | PASS | PASS (1 s) | 0.7 |
| sby_awic_batch_gate_prove | `sby -f formal/awic_batch_gate.sby prove` | PASS | PASS (1 s) | 0.9 |
| sby_awic_batch_gate_cover | `sby -f formal/awic_batch_gate.sby cover` | PASS | PASS (4 s) | 4.3 |
| sby_awic_core_prove | `sby -f formal/awic_core.sby prove` | PASS | PASS (3 s) | 2.7 |
| sby_awic_core_cover | `sby -f formal/awic_core.sby cover` | PASS | PASS (55 s) | 54.8 |
| sby_awic_top_prove | `sby -f formal/awic_top.sby prove` | PASS | PASS (6 s) | 5.9 |
| sby_flexheg_zeroize_fsm_prove | `sby -f formal/flexheg_zeroize_fsm.sby prove` | PASS | PASS (1 s) | 1.0 |
| sby_flexheg_zeroize_fsm_cover | `sby -f formal/flexheg_zeroize_fsm.sby cover` | PASS | PASS (1 s) | 0.8 |
| sby_monotonic_counter_prove | `sby -f formal/monotonic_counter.sby prove` | PASS | PASS (2 s) | 1.8 |
| sby_monotonic_counter_cover | `sby -f formal/monotonic_counter.sby cover` | PASS | PASS (1 s) | 0.5 |
| sby_pod_rate_limiter_prove | `sby -f formal/pod_rate_limiter.sby prove` | PASS | PASS (117 s) | 116.5 |
| sby_pod_rate_limiter_cover | `sby -f formal/pod_rate_limiter.sby cover` | PASS | PASS (1 s) | 1.0 |
| sby_cycle_lease_core_prove | `sby -f formal/cycle_lease_core.sby prove` | PASS | PASS (43 s) | 43.1 |
| sby_cycle_lease_core_cover | `sby -f formal/cycle_lease_core.sby cover` | PASS | PASS (3 s) | 3.0 |
| sby_cycle_auth_gate_prove | `sby -f formal/cycle_auth_gate.sby prove` | PASS | PASS (1 s) | 1.0 |
| sby_cycle_auth_gate_cover | `sby -f formal/cycle_auth_gate.sby cover` | PASS | PASS (2 s) | 1.5 |
| sby_acg1_receiver_prove | `sby -f formal/acg1_receiver.sby prove` | PASS | PASS (1 s) | 1.1 |
| sby_acg1_receiver_cover | `sby -f formal/acg1_receiver.sby cover` | PASS | PASS (2 s) | 2.0 |
| sby_vcad_meter_prove | `sby -f formal/vcad_meter.sby prove` | PASS | PASS (175 s) | 174.9 |
| sby_vcad_meter_cover | `sby -f formal/vcad_meter.sby cover` | PASS | PASS (2 s) | 1.6 |
| sby_link_latency_floor_prove | `sby -f formal/link_latency_floor.sby prove` | PASS | PASS (2 s) | 1.8 |
| sby_link_latency_floor_cover | `sby -f formal/link_latency_floor.sby cover` | PASS | PASS (1 s) | 0.5 |
| sby_op_limits_gate_prove | `sby -f formal/op_limits_gate.sby prove` | PASS | PASS (1 s) | 0.8 |
| sby_op_limits_gate_prove_rate | `sby -f formal/op_limits_gate.sby prove_rate` | PASS | PASS (294 s) | 294.4 |
| sby_op_limits_gate_cover | `sby -f formal/op_limits_gate.sby cover` | PASS | PASS (1 s) | 0.8 |
| sby_guaranteeable_mem_ctrl_prove | `sby -f formal/guaranteeable_mem_ctrl.sby prove` | PASS | PASS (1 s) | 1.4 |
| sby_guaranteeable_mem_ctrl_cover | `sby -f formal/guaranteeable_mem_ctrl.sby cover` | PASS | PASS (5 s) | 5.3 |
| sby_conf_net_logger_prove | `sby -f formal/conf_net_logger.sby prove` | PASS | PASS (1 s) | 1.4 |
| sby_conf_net_logger_cover | `sby -f formal/conf_net_logger.sby cover` | PASS | PASS (1 s) | 1.1 |
| sby_act_tile_prove | `sby -f formal/act_tile.sby prove` | PASS | PASS (127 s) | 127.1 |
| sby_act_tile_cover | `sby -f formal/act_tile.sby cover` | PASS | PASS (1 s) | 1.1 |
| sby_verif_native_tile_prove | `sby -f formal/verif_native_tile.sby prove` | PASS | PASS (3 s) | 2.5 |
| sby_verif_native_tile_cover | `sby -f formal/verif_native_tile.sby cover` | PASS | PASS (61 s) | 60.7 |
| sby_gov_compose_prove | `sby -f formal/gov_compose.sby prove` | PASS | PASS (17 s) | 17.0 |
| sby_gov_compose_cover | `sby -f formal/gov_compose.sby cover` | PASS | PASS (39 s) | 39.2 |
| adversarial_1_34 | `map items 1-34 onto JUnit + SBY results` | FAIL | 33/34 items covered by passing tests/proofs | 0.0 |
