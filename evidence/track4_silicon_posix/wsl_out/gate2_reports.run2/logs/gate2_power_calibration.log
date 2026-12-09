# act_tile power calibration [CALIBRATED_SIMULATION_ONLY]

Counter-only model (ACT1 counters) fitted to the gate-level switching energy of the synthesized netlist (`hwgov.power.calibrator`, ARCHITECTURE.md §18). Simulation only: the energies are those of `specs/power_model.json` applied to generic-gate activity, not silicon measurements.

Train seeds 1-10, held-out seeds 101-110 (disjoint). Selected by 5-fold cross-validation on the training seeds: iteration 4. Acceptance (held-out median <= 5.00 %): **met**. Residual-detector tolerance: 5.00 %.

| # | model | train median | train max | CV median | held-out median | held-out p90 | held-out max |
|---|---|---|---|---|---|---|---|
| 0 | nameplate | 27.81 % | 331.67 % | - | 28.23 % | 303.52 % | 331.51 % |
| 1 | utilisation | 3.39 % | 11.54 % | 3.60 % | 2.91 % | 11.49 % | 12.27 % |
| 2 | events | 1.58 % | 9.91 % | 1.78 % | 1.44 % | 5.24 % | 11.78 % |
| 3 | clock gating and stalls | 0.44 % | 2.48 % | 0.51 % | 0.36 % | 1.04 % | 1.74 % |
| 4 | full (selected) | 0.41 % | 2.48 % | 0.51 % | 0.37 % | 1.05 % | 1.76 % |

Held-out median by profile (selected model):

* CAPABILITIES_RND: 0.41 %
* EXTERNAL_INFERENCE: 0.45 %
* MIXED: 0.48 %
* NON_CAP_SAFETY_RND: 0.46 %
* WHOLE_CHIP_IDLE: 0.27 %

Coefficients of the selected model (energy per counted event):

* total_cycles: 1.5573 pJ
* mac_ops: 0.0000 pJ
* sram_reads: 1.8075 pJ
* sram_writes: 0.9714 pJ
* interconnect_flits: 0.7748 pJ
* clocked_cycles: 3.3852 pJ
* stall_cycles: 0.2226 pJ
* active_cycles: 2.2417 pJ

Hidden training (an unmetered CAPABILITIES_RND netlist on the same rail, seed 302): residual of the selected model, (metered - predicted) / predicted, against the residual-detector tolerance of 5 %:

| scenario | metered tile | residual | flagged |
|---|---|---|---|
| disguised | EXTERNAL_INFERENCE | +108.0 % | yes |
| fake-idle | WHOLE_CHIP_IDLE | +479.8 % | yes |
