# Run 4 (9f58c4b: the card pinned to 0acfc72)

The harness kit is unchanged since 36e04ef. This run checks the system and claim files once `upstream.commit` and
every claim-card source are pinned to 0acfc72 (until 9f58c4b they were 40 zeros). It is `[MEASURED_CPU:9f58c4b]`,
on the CI twin workload `cvf-tiny-ci`, not on GPT-2 at 512 + 512.

`wsl_harness.log` is the harness's own log: 0 failing steps. The harness copied the run's small files itself (`run/`,
`perturbed/`), and the copy is unchanged apart from `cvf_contracts.redact`.

- `iproofs validate`:
  - the committed system fails only `'image' is a required property` (no image is built);
  - with a placeholder image in the scratch tree, the whole tree validates with 0 failures, so every source passes
    INV-CLAIM-3 at the new pin;
  - the twin and its workload validate;
  - the positive control (a corrupted `availability`) is caught.
- `pytest systems/cvf-gpt2/tests`: 22 passed. `iproofs run --in-process`: 3 of 3 proofs accepted.
- `run/controls.json`:
  - C1-C6 and C8 are `rejected`;
  - P1 is `prover_failed` (`weights-not-committed`);
  - C7 (batch size 1) and P2 (one precision) are `not_applicable`;
  - 8 passed, 0 accepted.
- `trace_verify.json`: the traced verifier (`opentrace` and `strace`) accepts, and opens no file under the model folder
  and no GPU device. The traced prover, the positive control, opens `config.json` and `model.safetensors`.
