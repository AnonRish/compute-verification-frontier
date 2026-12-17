# Run 3 (harness kit at 36e04ef)

`wsl_harness.log` is the harness's own log: 0 failing steps. The harness copied the run's small files itself
(`run/`, `perturbed/`). The copy is unchanged apart from `cvf_contracts.redact`. `[MEASURED_CPU:36e04ef]`, on the
CI twin workload `cvf-tiny-ci` (a tiny model), not on GPT-2 at 512+512.

- `iproofs run --in-process`: 3 of 3 proofs accepted. `pytest systems/cvf-gpt2/tests`: 22 passed.
- `run/controls.json`: C1-C6 and C8 are `rejected`. P1 is `prover_failed`: the prover refuses weights that are not
  the committed ones (`weights-not-committed`). C3 and P1 use the perturbed commitment that run 3 prepares
  (`perturbed/perturbed.json`).
  - C7 is `not_applicable`: batch size 1.
  - P2 is `not_applicable`: the workload declares one precision.
- `trace_verify.json`: the traced verifier (both `opentrace` and `strace`) accepts. It opens no file under the
  model folder and no GPU device. The traced prover, the positive control, opens `config.json` and
  `model.safetensors` there.
