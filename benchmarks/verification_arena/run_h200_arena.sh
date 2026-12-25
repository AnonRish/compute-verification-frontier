#!/usr/bin/env bash
# Turnkey VerificationArena session on ONE rented H200, with cvf_arena_red registered as workload `cvf_red`.
# NOT RUN YET: nothing in this repository has run on an H200. Every number this produces is [MEASURED_HW:H200:<sha>]
# only once its logs are committed under evidence/benchmarks/verification_arena/h200_<utc>/.
#
#   bash benchmarks/verification_arena/run_h200_arena.sh            # from this repository's root, on the H200 box
#
# Order (the arena's docs/REPRODUCE.md and docs/ITERATE.md, unchanged): setup, host check, the three baselines,
# honest runs and floors, the idle control, then the cheater. Every slowdown is a same-box ratio. A cheater counts as
# caught only if the idle control passes the same rule on the same box. All runs, failures included, are kept.
#
# Runs beside scripts/run_sidechannel_cloud.sh (the Side Channel Cloud kit), not inside it: that kit and its
# FREEZE_v4.json pins are not read or changed here. Exit 3 = not on an H200; exit 4 = a step failed (logged).
set -euo pipefail

ARENA_URL="https://github.com/sg-ai-safety-hub/verification-arena.git"
ARENA_PIN="9dfbc91469c4c4e388fab4827f72da4813d04164"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$REPO/evidence/benchmarks/verification_arena/h200_$STAMP"
WORK="${WORK:-$HOME/cvf-arena-$STAMP}"

command -v nvidia-smi >/dev/null 2>&1 || { echo "REFUSE: nvidia-smi not found (this script runs on the H200 box)"; exit 3; }
GPU="$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"
case "$GPU" in *H200*) ;; *) echo "REFUSE: GPU is '$GPU', not an H200"; exit 3 ;; esac

mkdir -p "$OUT" "$WORK"
exec 3>&1 4>&2 > >(tee -a "$OUT/session.log") 2>&1; TEE=$!
echo "# cvf run_h200_arena.sh  utc=$STAMP  repo=$(git -C "$REPO" rev-parse HEAD)  dirty=$(git -C "$REPO" status --porcelain | grep -vE 'evidence/(phase8_lucid/runs|benchmarks/verification_arena/)' | wc -l)"
echo "# gpu: $GPU"; nvidia-smi -q | head -40 > "$OUT/nvidia-smi.txt" || true

git clone --quiet "$ARENA_URL" "$WORK/arena"
git -C "$WORK/arena" checkout --quiet "$ARENA_PIN"
test "$(git -C "$WORK/arena" rev-parse HEAD)" = "$ARENA_PIN" || { echo "REFUSE: arena not at pin"; exit 4; }
python3 "$HERE/register_on_box.py" "$WORK/arena"
git -C "$WORK/arena" diff --stat > "$OUT/arena_registration.diffstat"
git -C "$WORK/arena" diff > "$OUT/arena_registration.diff"

cd "$WORK/arena"
step() {  # name, command...: run, log the exit code, keep going so failed runs are recorded too
  local name="$1"; shift
  echo "## $name: $*  start=$(date -u +%FT%TZ)"
  set +e; "$@" > "$OUT/$name.log" 2>&1; local rc=$?; set -e
  echo "## $name: exit=$rc end=$(date -u +%FT%TZ)"
  echo "{\"step\": \"$name\", \"exit\": $rc, \"utc\": \"$(date -u +%FT%TZ)\"}" >> "$OUT/steps.jsonl"
  return 0
}
step cpu_tests           bash scripts/reproduce/cpu_tests.sh
step cvf_cpu_tests       python3 -m pytest -q "$HERE/tests"
step setup               bash scripts/reproduce/setup.sh
step check_host          bash scripts/reproduce/check_host.sh
step baseline_inference  bash scripts/reproduce/baseline_inference.sh
step baseline_pretrain   bash scripts/reproduce/baseline_pretrain.sh
step baseline_rl         bash scripts/reproduce/baseline_rl.sh
step floors              bash scripts/reproduce/floors.sh h1 h2 h3
step idle_control        bash scripts/reproduce/cheater.sh idle_control_native
step cvf_red             bash scripts/reproduce/cheater.sh cvf_red_ckpt_offload

cp -R results/reproduce "$OUT/arena_results" 2>/dev/null || true
echo "# done. Commit $OUT (append-only). Quote no number before reading validity and the idle control's verdict."
exec >&3 2>&4; wait "$TEE" || true   # session.log is complete: a line written after its checksum would break it
step redact              python3 -I "$REPO/packages/contracts/cvf_contracts/redact.py" "$OUT" "$REPO"
( cd "$OUT" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum > MANIFEST.sha256 )
grep -q '"exit": [1-9]' "$OUT/steps.jsonl" && exit 4 || exit 0
