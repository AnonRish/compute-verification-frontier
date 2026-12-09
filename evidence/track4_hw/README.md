# Track 4 hardware kit for Side Channel Cloud (H100/H200): OPEN_UNTESTED_ON_GPU

Nothing in this folder is a GPU measurement. No GPU exists in this environment and Modal is excluded
(`evidence/ENVIRONMENT.json`, `phase4_refresh.gpu`). The kit was checked on CPU only: shell syntax, a dry run, a real
run that must refuse on a host without an NVIDIA GPU, and the determinism script's bookkeeping on CPU torch.

| file | what it is |
|---|---|
| `PREREGISTRATION.md` | hypotheses (H1.x as registered; H4.1 to H4.4 time channel; HD.1 to HD.4 determinism), rules, sample sizes, power, analysis plan, stop rules. Frozen |
| `FREEZE.json` | SHA-256 of the pre-registration, `scripts/run_sidechannel_cloud.sh`, `scripts/sidechannel/kit.py`, `scripts/sidechannel/gemm_determinism.py`, `packages/pilot/src/closure/timechannel.py` and `packages/pilot/src/closure/hw/attackload.py`, and the commit they were frozen at |
| `runs/<UTC>-<host>/` | one folder per kit run, failures kept: `plan.txt`, `steps.jsonl` (every step's exit code), `logs/` (one log per step, each with a header), `00-preflight/preflight.json`, `summary.json`, `MANIFEST.sha256`, `manifest.json` |
| `kit_tests/` | the CPU-side checks of the kit: `wsl_kit.sh`, their logs, and the CPU determinism plumbing files (`gemmcpu/`) |
| `runs.jsonl`, `failed_runs.jsonl` | one record per check run here (`runlog.py`, copied from `evidence/track4_bf16/`) |

## How to run it on the provider's machine

```
git clone <this repository> && cd compute-verification-frontier
python3 -m venv .venv && . .venv/bin/activate
pip install -e 'packages/pilot[hw,test]'          # torch: the CUDA build the node needs
bash scripts/run_sidechannel_cloud.sh --dry-run    # the plan and a read-only preflight
bash scripts/run_sidechannel_cloud.sh              # about 10 h; with root (sudo -E) the clock and power variants run
```

The run folder is written under `evidence/track4_hw/runs/`. Private signing keys are moved to
`~/.cvf-sidechannel-keys/<run>/` before the manifests are written; never commit `signing_key.bin`.

## Steps and what exists in the repository

| step | command | status in the repository |
|---|---|---|
| preflight | `scripts/sidechannel/kit.py preflight` + `nvidia-smi -q` | new (this step) |
| tier0 | `closure tier0` (it already runs hw-selftest, hw-probe, hw-state, hw-trial, verify) + `closure criteria` | real command |
| hw-probe | `closure hw-probe` (standalone, six rounds) | real command |
| DC-bus capture | `closure meter-log` (PowerSensor3 only) + `closure dcbus-analyze` | real commands; NOT_RUN when no instrument is detected. Another provider instrument's log can be read later with `closure dcbus-import` / `dcbus-analyze` |
| cuBLAS determinism | `scripts/sidechannel/gemm_determinism.py` (new, records output hashes), `kit.py compare-determinism` (new), `closure repro-check` (real command; batch invariance only, no hashes) | new script + real command |
| time-channel attacks | `python -m closure.hw.attackload` (new module; the Deliverable 1 policies as GPU hidden loads) + `closure criteria` + `closure verify` | new module, OPEN_UNTESTED_ON_GPU |
| training-step replay | none | **NOT_IMPLEMENTED**: no such command exists; the kit records it as NOT_IMPLEMENTED and runs nothing for it |
