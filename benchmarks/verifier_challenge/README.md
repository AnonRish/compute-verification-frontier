# verifier_challenge/: inspector, auditor triage and a vendor-neutral telemetry envelope

Standard-library Python, plus numpy for trial folders and `cryptography` for Ed25519. Nothing here imports or edits
the scoring code: `inspector.py` runs `closure verify` as a subprocess and re-implements its binding checks on its
own. That gives two independent implementations of one rule; when they disagree, the inspector reports FAIL.

The challenge's own track rules and submission format were not read for this phase (see `../README.md`).

## Tools

| File | Input | What it decides |
|---|---|---|
| `edge_envelope.py` | any device's telemetry as CSV or inline values | `cvf-edge-envelope/1`: a JSON wrapper in which every stream and artifact carries its whole-file SHA-256 (64 lowercase hex). Paths may not escape the folder. Vendor extensions are `x-*` keys. `schema` prints the JSON Schema; `validate`, `wrap` and `from-trial` build or check an envelope |
| `inspector.py` | a closure trial folder (`--trial`), or an envelope (`--envelope`) | checks I1-I6 and E1-E3 (the docstring lists them, each with the finding or regression it comes from). The verdict is `FAIL`, `PASS_WITH_LIMITS` (something could not be decided, for example an unpinned key or no golden reference) or `PASS` |
| `auditor_triage.py` | a cluster ledger and a whitelist (`whitelist`); a request log (`traffic`) | `DeploymentLagWhitelistCheck`: the share of **independently metered** compute that ran whitelisted weights under an accepted verification with pinned evidence, and the unverified residual in GPU-seconds and as a FLOP ceiling. No more counts as verified than the meter saw. A job's GPU-seconds are its own claim, so its evidence has to cover them, and that is judged elsewhere. With `--lag-days`, the weights must also have been admitted at least that long before the metered period starts, by a pinned outside record. Traffic flags: four rollout heuristics, of which two must fire before a stream is flagged |
| `eval_suite.py` | nothing (it builds its own corpus) | TPR and FPR of the above. Results are in `evidence/benchmarks/verifier_challenge/` |
| `PROTOCOL_BREAKS.md` | — | the Track 2 adversarial protocol audit summary |
| `score_label_audit.py` | the committed leave-one-host-out label audit and the traces' phase events | AUROC, TPR at fixed FPR, false alarms per hour and detection latency of that audit, in `evidence/benchmarks/verifier_challenge/label_audit_metrics.json`; nothing is re-fitted |
| `hidden_share.py` | the published H100 traces | how much training the label audit misses when it is hidden beside inference: a host's own honest training recordings are mixed into its honest inference recording, one percent at a time, and the largest share that still passes as inference is reported. Results are in `evidence/benchmarks/verifier_challenge/` |
| `thermal_check.py` | the published H100 traces | whether a GPU's temperature fits the power that it reports: a small thermal network, fitted on the first three phases, predicts the later ones. The forged power is simulated. Its docstring lists what it can't show. Results are in `evidence/benchmarks/verifier_challenge/` |
| `declared_tokens.py` | the ML.ENERGY leaderboard's measurements | how much energy a declared number of tokens leaves open on a B200 and an H100, with and without the batch size. Results are in the same place |
| `avo_adapter.py` | the committed results in `evidence/benchmarks/public_h200/` and `evidence/redteam/phase2_slope/`, and a clone of `OpenLabAIVerification/workload-detectors` at `1c1c0b0` | detector cards in that benchmark's `templates/detector.md` format, with its adversary levels and a false alarm rate beside every detection rate; output in `evidence/benchmarks/avo_workload_detectors/`. The upstream repository was a scaffold (no trace format or scoring code yet), so the cards are what "compatible" can mean today; the adapter stops if the template changes |
| `tests/test_track4_redteam.py` | synthetic runs | Apart Track 4 red team of `cvf_inspector_agent.py`: injected instructions in records, labels, telemetry and the commitment; reordered and backdated timestamps; truncated windows; corrupt and poisoned references; swallowed violations. Before and after logs in `evidence/benchmarks/track4_redteam/`. Phase 8 adds the signed reference bundle (TA-REF, `cvf_inspector_agent.py keygen` and `sign`) and whole-capture coverage (A27); logs in `evidence/phase8_verifier/logs/` |

## Downstream edge hook (for example `edgeproof-soti`)

A fleet manager emits an envelope with no code from this repository:

    python edge_envelope.py schema > cvf-edge-envelope-1.schema.json      # the contract, once
    # the device side writes busy.csv / units.csv / level.csv (one value per line, or t_s,value)
    python edge_envelope.py wrap --device-id <opaque id> --device-class edge-accelerator --producer "<mdm> <ver>" \
        --start 2026-12-01T00:00:00Z --end 2026-12-01T01:00:00Z \
        --stream busy=busy:fraction:1.0:busy.csv --stream units=units:count:1.0:units.csv \
        --stream level=level:fraction:1.0:level.csv --out env.json
    python inspector.py --envelope env.json [--golden golden.json] --json report.json   # exit 1 on FAIL

The inspector never trusts a value it cannot hash. A stream without a valid hash, a file whose bytes differ, samples
missing against the declared window and period, and timestamps that go backwards are each a FAIL. The rate check
(I6) needs one `busy`, one `units` and one `level` stream on one time grid, plus a golden reference.

## The golden reference (assumption TA-GOLDEN)

`mimic_overlap` and slope poisoning raise busy-seconds per verified unit. In the repository's own trace model they are
invisible to the busy floor, and to energy at the power limit. A slower device looks the same as either attack unless
there is a trusted per-unit cost. `inspector.py golden --trial ...` builds one from honest devices of the same SKU, run
under the verifier's control. Its threshold includes the spread between devices, so a fleet whose chips differ by a
few percent hides hidden work of that size. The detection-limit table is in the evidence README.
What a token costs also depends on how many requests are served at once, on a B200 more than on an H100, so a reference has to name the batch size (`declared_tokens.py`).
