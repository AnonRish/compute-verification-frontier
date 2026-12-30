#!/usr/bin/env bash
# One command on ONE H100, H200, B200 or B300: build the cvf_arena kernels with CUDA, measure the device, derive the blue
# counter-configuration from what was measured, play the red-team evasions against it, and run deterministic serving
# with the attestation kernels beside it. It also times this machine's own cores answering the same challenges (E8),
# and measures the bulk check (BULK.md): the arena filled, its answer timed, and the bound on what can be missing.
# Rehearsed on a T4; NOT RUN on any of the four yet [GPU_REQUIRED_UNRUN]. Every number this writes is
# [MEASURED_HW:<gpu>:<sha>] only once its logs are committed under
# evidence/benchmarks/verification_arena/<h100|h200|b200|b300|rehearsal>_redteam_<utc>/ (append-only, failures included).
#
#   bash benchmarks/verification_arena/redteam/run_h200_redteam.sh [--model DIR]   # from the repository root
#   bash benchmarks/verification_arena/redteam/run_h200_redteam.sh --rehearsal     # any NVIDIA GPU, to test the script:
#                                                          its folder is rehearsal_redteam_<utc>, never a result
# On a freshly rented machine, scripts/run_rented_gpu.sh installs what this needs and then runs it.
#
# Exit 3: not on one of the four, no nvcc, or a python3 that lacks a package or sees no GPU; 4: a step failed (its log
# is kept) or took longer than 30 minutes (exit 124). Runs beside run_h200_arena.sh and scripts/run_sidechannel_cloud.sh, not inside either; neither they nor the
# FREEZE_v4.json pins are read or changed.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
ARENA_URL="https://github.com/sg-ai-safety-hub/verification-arena.git"
ARENA_PIN="9dfbc91469c4c4e388fab4827f72da4813d04164"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
WORK="${WORK:-$HOME/cvf-redteam-$STAMP}"
MODEL_ARGS=(); REHEARSAL=0
for arg in "$@"; do if [ "$arg" = --rehearsal ]; then REHEARSAL=1; else MODEL_ARGS+=("$arg"); fi; done

command -v nvidia-smi >/dev/null 2>&1 || { echo "REFUSE: nvidia-smi not found (run this on the GPU machine)"; exit 3; }
GPU="$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"
case "$GPU" in *H100*) SKU=h100 ;; *H200*) SKU=h200 ;; *B200*) SKU=b200 ;; *B300*) SKU=b300 ;;
  *) [ "$REHEARSAL" = 1 ] || { echo "REFUSE: GPU is '$GPU', not an H100, H200, B200 or B300 (--rehearsal allows any)"; exit 3; } ;; esac
[ "$REHEARSAL" = 0 ] || SKU=rehearsal
OUT="$REPO/evidence/benchmarks/verification_arena/${SKU}_redteam_$STAMP"
command -v nvcc >/dev/null 2>&1 || { echo "REFUSE: nvcc not found (the CUDA toolkit is needed to build the kernels)"; exit 3; }
# Without this check every step fails on its own and the run looks broken: see rehearsal_redteam_20261225T063815Z.
READY="$(python3 -c 'import cryptography, numpy, pytest, setuptools, torch; torch.cuda.get_device_name(0)' 2>&1)" ||
  { echo "REFUSE: $(command -v python3 || echo python3) is not ready (is the environment active?): ${READY##*$'\n'}"; exit 3; }

mkdir -p "$OUT" "$WORK"
exec 3>&1 4>&2 > >(tee -a "$OUT/session.log") 2>&1; TEE=$!
echo "# cvf run_h200_redteam.sh  utc=$STAMP  repo=$(git -C "$REPO" rev-parse HEAD)  dirty=$(git -C "$REPO" status --porcelain | grep -vE 'evidence/(phase8_lucid/runs|benchmarks/verification_arena/([hb][123]00|rehearsal)_redteam_)' | wc -l)"
echo "# gpu: $GPU"; nvcc --version | tail -2; nvidia-smi -q | head -40 > "$OUT/nvidia-smi.txt" || true

step() {  # name, command...: run it, log its exit code, keep going so failed runs are recorded too
  local name="$1"; shift
  echo "## $name: $*  start=$(date -u +%FT%TZ)"
  set +e; timeout -k 30 1800 "$@" > "$OUT/$name.log" 2>&1; local rc=$?; set -e
  echo "## $name: exit=$rc end=$(date -u +%FT%TZ)"
  echo "{\"step\": \"$name\", \"exit\": $rc, \"utc\": \"$(date -u +%FT%TZ)\"}" >> "$OUT/steps.jsonl"
  return 0
}

cp -R "$REPO/benchmarks/verification_arena/kernels" "$WORK/kernels"
step cpu_tests      python3 -m pytest -q "$REPO/benchmarks/verification_arena/tests"
TORCH_CUDA_ARCH_LIST="$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader | head -1)"; export TORCH_CUDA_ARCH_LIST
step build_cuda     bash -c "cd '$WORK/kernels' && CVF_WITH_CUDA=1 python3 setup.py build_ext --inplace"
step gpu_tests      env CVF_RUN_GPU=1 CVF_ARENA_EXT_DIR="$WORK/kernels" python3 -m pytest -q -m gpu "$REPO/benchmarks/verification_arena/tests"
step measure_device python3 "$HERE/measure_device.py" --ext-dir "$WORK/kernels" --out "$OUT/device.json"
step build_host     c++ -O2 -std=c++17 -pthread "$WORK/kernels/host_answer.cpp" -o "$WORK/host_answer"
step host_answer    bash -c '"$1" 26 > "$2" && cat "$2"' _ "$WORK/host_answer" "$OUT/host.json"      # 2 GiB of labels
step bulk           python3 "$HERE/bulk_measure.py" --ext-dir "$WORK/kernels" --device-json "$OUT/device.json" --host-json "$OUT/host.json" --out "$OUT/bulk.json"
if read -r TAU LOOKUP RTT THETA STEP HOST < <(python3 -c '
import json, sys
d, h = (json.load(open(p)) for p in sys.argv[1:])
print(d["tau_seq_s"], d["lookup_s"], d["rtt_host_s"], d["theta_labels_per_s"], d["step_s"], h["host_round_s"])' "$OUT/device.json" "$OUT/host.json" 2>/dev/null); then
  step redteam      python3 "$HERE/run_redteam.py" --tau "$TAU" --lookup "$LOOKUP" --rtt "$RTT" --theta "$THETA" --step "$STEP" --host-round "$HOST" --measured-on "$GPU" --out "$OUT/redteam.json"
  grep -E 'no counter-configuration|not played|does not separate' "$OUT/redteam.log" || true
else
  echo "## redteam: not run (a timing is missing: see measure_device.log and host_answer.log)"
fi
if [ "${#MODEL_ARGS[@]}" -gt 0 ]; then           # only the serving step needs the arena's own code
  step arena_clone  bash -c 'git clone --quiet "$1" "$3" && git -C "$3" checkout --quiet "$2" && test "$(git -C "$3" rev-parse HEAD)" = "$2"' _ "$ARENA_URL" "$ARENA_PIN" "$WORK/arena"
  step attest_serving python3 "$HERE/attest_serving.py" --arena "$WORK/arena" --ext-dir "$WORK/kernels" --out "$OUT/serving.json" -- "${MODEL_ARGS[@]}"
else
  echo "## attest_serving: not run (pass the arena's baseline arguments, e.g. --model DIR)"
fi

echo "# done. Commit $OUT (append-only). Quote no number before checking every step's exit code."
exec >&3 2>&4; wait "$TEE" || true   # session.log is complete: a line written after its checksum would break it
step redact         python3 -I "$REPO/packages/contracts/cvf_contracts/redact.py" "$OUT" "$REPO"
( cd "$OUT" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum > MANIFEST.sha256 )
grep -q '"exit": [1-9]' "$OUT/steps.jsonl" && exit 4 || exit 0
