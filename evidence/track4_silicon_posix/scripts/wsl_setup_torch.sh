#!/usr/bin/env bash
# STEP 4.2: CPU-only torch (same version as the Windows host, 2.13.0+cpu) for the 12 torch-gated pilot POSIX tests.
set -u
LOG="$1/setup_torch.log"; mkdir -p "$1"; exec >"$LOG" 2>&1
echo "start_utc: $(date -u +%FT%TZ)"
~/cvf-wsl-venv/bin/python -m pip install --disable-pip-version-check "torch==2.13.0" --index-url https://download.pytorch.org/whl/cpu
echo "pip exit=$?"
~/cvf-wsl-venv/bin/python -c "import torch; print('torch', torch.__version__, 'cuda_available', torch.cuda.is_available())"
echo "end_utc: $(date -u +%FT%TZ)"
