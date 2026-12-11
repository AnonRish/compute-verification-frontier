# `scripts/`: the H100/H200 hardware kit

**Status: `OPEN_UNTESTED_ON_GPU`.** This kit has never run on a GPU. On a machine without an NVIDIA GPU it refuses to start, with exit code 3.

One command runs the closure pilot's preregistered hardware test on a Linux host with an NVIDIA H100 or H200. It was built for Side Channel Cloud's bare-metal machines and reads a DC-bus power meter when one is attached (PowerSensor3; another meter's log can be imported afterwards). It writes one run folder of logs, signed trials and SHA-256 manifests, and prints no verdict: the preregistration decides from the files.

| File | What it is |
|---|---|
| [`run_sidechannel_cloud.sh`](run_sidechannel_cloud.sh) | The whole run: preflight, the tier0 pilot, the GPU probe, the DC-bus capture, GEMM determinism and the time-channel attacks. `--help` lists every option |
| [`sidechannel/kit.py`](sidechannel/kit.py) | The kit's helpers: preflight, run records, determinism comparison, key handling, busy-idle check |
| [`sidechannel/gemm_determinism.py`](sidechannel/gemm_determinism.py) | Records output hashes of repeated cuBLAS GEMMs, to test run-to-run and GPU-to-GPU determinism |

## Frozen files: do not edit

These three files, the preregistration [`PREREGISTRATION_v4.md`](../evidence/track4_hw/PREREGISTRATION_v4.md) and seven files of the pilot's scoring code are pinned by SHA-256 in [`FREEZE_v4.json`](../evidence/track4_hw/FREEZE_v4.json), fixed before any GPU data exist. A real run checks all eleven before it starts and is designed to refuse, with exit code 6, if any differs. Changing any of them needs a new preregistration version and a new FREEZE file. New files in this folder, such as this README, are not pinned.

## Running it

On the provider's machine (Linux, an NVIDIA H100 or H200, Python 3.10 or newer):

```bash
git clone -c core.autocrlf=false https://github.com/AnonRish/compute-verification-frontier
cd compute-verification-frontier
python3 -m venv .venv && . .venv/bin/activate
pip install -e 'packages/pilot[hw,test]'          # with the CUDA build of torch the node needs
bash scripts/run_sidechannel_cloud.sh --dry-run    # the plan and a read-only preflight; nothing runs on the GPU
bash scripts/run_sidechannel_cloud.sh              # about 10 hours; run with root (sudo -E) for the clock and power variants
```

The run folder is written under `evidence/track4_hw/runs/`. Private signing keys are moved to `~/.cvf-sidechannel-keys/<run>/` before the manifests are written. Never commit `signing_key.bin`.

## Exit codes at preflight

| Code | Meaning |
|---|---|
| 2 | A bad option, or not run from a checkout of this repository |
| 3 | No NVIDIA GPU |
| 4 | The GPU is not an H100 or H200 (override with `--allow-sku`; such a run decides no hypothesis) |
| 5 | The checkout differs from its commit (override with `--allow-dirty`, recorded) |
| 6 | A frozen file differs from `FREEZE_v4.json` (override with `--allow-unfrozen`, recorded as exploratory) |
| 7 | Required Python modules are missing |

The full step list, hypotheses and stop rules are in [`evidence/track4_hw/README.md`](../evidence/track4_hw/README.md) and [`PREREGISTRATION_v4.md`](../evidence/track4_hw/PREREGISTRATION_v4.md). Requests for hardware access are in [`evidence/APPLY_FOR_COMPUTE.md`](../evidence/APPLY_FOR_COMPUTE.md).
