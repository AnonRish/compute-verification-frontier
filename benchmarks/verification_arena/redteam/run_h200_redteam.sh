#!/usr/bin/env bash
# One command on ONE rented H200 or H100: build the cvf_arena kernels with CUDA, measure the device, derive the blue
# counter-configuration from what was measured, play the red-team evasions against it, and run deterministic serving
# with the attestation kernels beside it.
# NOT RUN YET [GPU_REQUIRED_UNRUN]. Every number this writes is [MEASURED_HW:<gpu>:<sha>] only once its logs are
# committed under evidence/benchmarks/verification_arena/<h200|h100>_redteam_<utc>/ (append-only, failures included).
#
#   bash benchmarks/verification_arena/redteam/run_h200_redteam.sh [--model DIR]   # from the repository root
#
# Exit 3: not on an H200 or H100, or no nvcc; 4: a step failed (its log is kept). Runs beside run_h200_arena.sh and
# scripts/run_sidechannel_cloud.sh, not inside either; neither they nor the FREEZE_v4.json pins are read or changed.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
ARENA_URL="https://github.com/sg-ai-safety-hub/verification-arena.git"
ARENA_PIN="9dfbc91469c4c4e388fab4827f72da4813d04164"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
WORK="${WORK:-$HOME/cvf-redteam-$STAMP}"
MODEL_ARGS=("$@")

command -v nvidia-smi >/dev/null 2>&1 || { echo "REFUSE: nvidia-smi not found (run this on the H200 or H100 box)"; exit 3; }
GPU="$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"
case "$GPU" in *H200*) SKU=h200 ;; *H100*) SKU=h100 ;; *) echo "REFUSE: GPU is '$GPU', not an H200 or H100"; exit 3 ;; esac
OUT="$REPO/evidence/benchmarks/verification_arena/${SKU}_redteam_$STAMP"
command -v nvcc >/dev/null 2>&1 || { echo "REFUSE: nvcc not found (the CUDA toolkit is needed to build the kernels)"; exit 3; }

mkdir -p "$OUT" "$WORK"
exec 3>&1 4>&2 > >(tee -a "$OUT/session.log") 2>&1; TEE=$!
echo "# cvf run_h200_redteam.sh  utc=$STAMP  repo=$(git -C "$REPO" rev-parse HEAD)  dirty=$(git -C "$REPO" status --porcelain | grep -vE 'evidence/(phase8_lucid/runs|benchmarks/verification_arena/h[12]00_redteam_)' | wc -l)"
echo "# gpu: $GPU"; nvcc --version | tail -2; nvidia-smi -q | head -40 > "$OUT/nvidia-smi.txt" || true

step() {  # name, command...: run it, log its exit code, keep going so failed runs are recorded too
  local name="$1"; shift
  echo "## $name: $*  start=$(date -u +%FT%TZ)"
  set +e; "$@" > "$OUT/$name.log" 2>&1; local rc=$?; set -e
  echo "## $name: exit=$rc end=$(date -u +%FT%TZ)"
  echo "{\"step\": \"$name\", \"exit\": $rc, \"utc\": \"$(date -u +%FT%TZ)\"}" >> "$OUT/steps.jsonl"
  return 0
}

cp -r "$REPO/benchmarks/verification_arena/kernels" "$WORK/kernels"
step cpu_tests      python3 -m pytest -q "$REPO/benchmarks/verification_arena/tests"
step build_cuda     bash -c "cd '$WORK/kernels' && CVF_WITH_CUDA=1 python3 setup.py build_ext --inplace"
step gpu_tests      env CVF_RUN_GPU=1 CVF_ARENA_EXT_DIR="$WORK/kernels" python3 -m pytest -q -m gpu "$REPO/benchmarks/verification_arena/tests"
step measure_device python3 "$HERE/measure_device.py" --ext-dir "$WORK/kernels" --out "$OUT/device.json"
if [ -s "$OUT/device.json" ]; then
  read -r TAU LOOKUP RTT THETA < <(python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(d['tau_seq_s'], d['lookup_s'], d['rtt_host_s'], d['theta_labels_per_s'])" "$OUT/device.json")
  step redteam      python3 "$HERE/run_redteam.py" --tau "$TAU" --lookup "$LOOKUP" --rtt "$RTT" --theta "$THETA" --measured-on "$GPU" --out "$OUT/redteam.json"
fi
git clone --quiet "$ARENA_URL" "$WORK/arena" && git -C "$WORK/arena" checkout --quiet "$ARENA_PIN"
test "$(git -C "$WORK/arena" rev-parse HEAD)" = "$ARENA_PIN" || { echo "REFUSE: arena not at pin"; exit 4; }
if [ "${#MODEL_ARGS[@]}" -gt 0 ]; then
  step attest_serving python3 "$HERE/attest_serving.py" --arena "$WORK/arena" --ext-dir "$WORK/kernels" --out "$OUT/serving.json" -- "${MODEL_ARGS[@]}"
else
  echo "## attest_serving: not run (pass the arena's baseline arguments, e.g. --model DIR)"
fi

echo "# done. Commit $OUT (append-only). Quote no number before checking every step's exit code."
exec >&3 2>&4; wait "$TEE" || true   # session.log is complete: a line written after its checksum would break it
step redact         python3 -I "$REPO/packages/contracts/cvf_contracts/redact.py" "$OUT" "$REPO"
( cd "$OUT" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum > MANIFEST.sha256 )
grep -q '"exit": [1-9]' "$OUT/steps.jsonl" && exit 4 || exit 0
