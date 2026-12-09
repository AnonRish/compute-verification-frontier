# Gate-level overhead of the governance logic [VERIFIED_IN_TOOL]

Generic two-input CMOS netlists (`synth -flatten; abc -g cmos2`); transistors are Yosys' `stat -tech cmos` estimate, logic depth the longest register-to-register / port path in gate levels (the critical path in unit gate delays). No PDK on this host: absolute area and timing are `[REQUIRES_FOUNDRY_AND_PHYSICAL_LAB]`.

Scope: every governance block of the repository against both baseline tiles. Every netlist comes from the recipe of the equivalence proofs (arithmetic leaves synthesized as kept modules, then flattened); an area-driven flow without those constraints may shrink them. Only the blocks marked proven are the very netlists the proofs sign off; the others are synthesized the same way but not equivalence-checked. `verif_native_tile` contains one `guaranteeable_mem_ctrl` (its local memory), so that baseline already includes governance logic.

| block | role | equivalence | cells | gates | flip-flops | transistors | logic depth |
|---|---|---|---|---|---|---|---|
| `cycle_auth_gate` | governance | proven | 36,363 | 31,650 | 4,713 | 112,256 | 142 |
| `vcad_hw_telemetry` | governance | proven | 36,881 | 31,620 | 5,261 | 114,224 | 106 |
| `guaranteeable_mem_ctrl` | governance | - | 12,588 | 10,104 | 2,484 | 38,824 | 44 |
| `conf_net_logger` | governance | - | 24,133 | 21,060 | 3,073 | 75,056 | 106 |
| `act_telemetry` | governance | - | 28,780 | 24,740 | 4,040 | 88,154 | 106 |
| `act_tile` | baseline compute tile | - | 16,863 | 15,212 | 1,651 | 57,292 | 67 |
| `verif_native_tile` | baseline compute tile | proven | 22,060 | 21,151 | 909 | 78,352 | 721 |

Governance total: 138,745 cells, 428,514 transistors, 19,571 flip-flops.

* against `act_tile`: 822.8 % of its cells, 747.9 % of its transistors, 1185.4 % of its flip-flops
* against `verif_native_tile`: 628.9 % of its cells, 546.9 % of its transistors, 2153.0 % of its flip-flops

## RTL vs netlist equivalence [GATE_LEVEL_EQUIVALENT]

Compositional, both halves proven: (1) each block around its arithmetic leaves, kept as modules, the same leaf netlists on both sides and cut out (their outputs shared inputs, their inputs compared outputs), (2) each leaf netlist, as synthesized inside the block, against the leaf's RTL. The resets are free inputs of the inductive step, so reset values are inside the proof; agreement from the first reset is checked by co-simulation in tests/ext_h_gatelevel.

| block | paired nets ($equiv) | proven | unproven | shared leaves | seconds |
|---|---|---|---|---|---|
| `cycle_auth_gate` | 11,097 | 11,097 | 0 | sha256_core | 430 |
| `vcad_hw_telemetry` | 11,449 | 11,449 | 0 | sha256_core | 878 |
| `verif_native_tile` | 2,294 | 2,294 | 0 | fp32_add, fp32_from_int | 249 |

| leaf (in block) | paired nets ($equiv) | proven | unproven | seconds |
|---|---|---|---|---|
| `sha256_core` (in `cycle_auth_gate`) | 2,639 | 2,639 | 0 | 183 |
| `sha256_core` (in `vcad_hw_telemetry`) | 2,639 | 2,639 | 0 | 257 |
| `fp32_add` (in `verif_native_tile`) | 408 | 408 | 0 | 5 |
| `fp32_from_int` (in `verif_native_tile`) | 34 | 34 | 0 | 0 |

Structural clock check before every proof (each flip-flop clocked by `clk` on the rising edge, no latch, no unknown cell): 0 offenders in the block and leaf netlists.

## Planted netlist edits (checklist item #27): each must be rejected

Every proof first checks the gate netlist's structure (each flip-flop clocked by `clk` on the rising edge, no latch, no unknown cell): Yosys' SAT model ignores clock pins.

| edit of `cycle_auth_gate` | verdict | caught by | evidence | seconds |
|---|---|---|---|---|
| `tamper_path_gate` | rejected | proof against the signed-off netlist | 2 unproven pairs (u_core.tamper_n_q, u_core.tamper_q) | 128 |
| `trigger_trojan` | rejected | proof against the signed-off netlist | 1 unproven pairs (tamper_fused) | 155 |
| `sha256_round_gate` | rejected | leaf proof | 7 unproven pairs (a_n, e_n, h_fin) | 42 |
| `tamper_latch_clock` | rejected | structural clock check | cycle_auth_gate._40829_: $_DFFE_PN0P_ clocked by floor_we, not clk | 0 |
