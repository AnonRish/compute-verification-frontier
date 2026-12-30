#!/usr/bin/env bash
# Lucid Studio kit: one 8-GPU H200 or H100 node with confidential computing ON (Lucid VCF Research Access).
# STATUS: OPEN_UNTESTED_ON_GPU. Never run; nothing it would measure exists yet. Every number it writes becomes
# [MEASURED_HW:<gpu>:<commit>] only once its run folder is committed under evidence/phase8_lucid/runs/.
#
#   bash scripts/run_lucid_studio.sh --dry-run     the plan and a read-only preflight; no GPU work, nothing written
#   bash scripts/run_lucid_studio.sh               the run
#   bash scripts/run_lucid_studio.sh --gpus 1 --allow-cc-off     one GPU without confidential computing
#
# Options:
#   --gpus N          GPUs the node must have (default 8)
#   --python EXE      the Python (default: $PYTHON or python3); needs numpy, cryptography and pytest
#   --out DIR         the run folder (default evidence/phase8_lucid/runs/studio-<UTC>-<host>); must be new or empty
#   --allow-cc-off    run although confidential computing is not ON (recorded; such a run says nothing about
#                     chip binding, INTEGRATION.md section 6)
#   --allow-dirty     run from a checkout that differs from its commit (recorded)
#   --rehearsal       any NVIDIA GPU, to test this script: nothing in such a run is a result
#   --joint FILE      also run step 6. FILE is redteam/bulk_measure.py's output, for this machine's rates; without
#                     that file step 6 gives no bound
#
# Steps (each logged with a header and its exit code in steps.jsonl; a failed step is kept, never retried):
#   0 preflight    nvidia-smi -q and topo -m; GPU count and SKU; CC state (nvidia-smi conf-compute -f and -grs);
#                  git commit and a clean-tree check. Refuses with exit 3 (no NVIDIA GPU), 4 (not N H100, H200,
#                  B200 or B300), 5 (tree not clean), 8 (CC not ON).
#   1 cpu          TPoW-v1 against Lucid's vectors (benchmarks/lucid_studio/tpow_v1.py check) and the studio tests
#   2 telemetry    nvidia-smi at 1 Hz in the background through steps 3-6 (the prover's own telemetry: power,
#                  SM and memory utilisation, memory used, clocks)
#   3 tpow         Lucid-Computing/autoresearch-challenge-tpow at 7a440d1, cloned into ~/cvf-studio-<UTC>:
#                  ./setup.sh --track <track>, then ./benchmark.sh --track <track> --gpu-index i for every GPU
#                  (upstream's own trusted harness: it builds, sandboxes, times and audits the solver). A GPU that
#                  has no track of its own takes upstream's local-gpu track, which is never official
#   4 memory       H200 with 250 GB of memory or more: bash benchmarks/verification_arena/run_h200_arena.sh (the arena
#                  session, which writes its own folder under evidence/benchmarks/verification_arena/); else NOT_RUN
#   5 attestation  nvidia-smi conf-compute -grs (ready state); NVIDIA's local GPU attestation through
#                  nv-attestation-sdk (scripts/lucid_attest.py, which follows the calls of the vendored cuda-guard
#                  adapter) if the SDK is installed, else NOT_RUN
#   6 joint        only with --joint: benchmarks/lucid_studio/joint_measure.py, upstream's solver and the bulk memory
#                  check on GPU 0 at the same time, and what each costs the other; else NOT_RUN. The joint profile's
#                  own epoch (joint_profile.py) still has no GPU code
#   - finish       redact.py on the run folder, then its SHA-256 manifest
# This script prints no verdict.
set -u

GPUS=8; PY="${PYTHON:-python3}"; OUT=""; DRY=0; ALLOW_CC_OFF=0; ALLOW_DIRTY=0; SKUS="H100|H200|B200|B300"; JOINT=0; RATES=""
TPOW_URL="https://github.com/Lucid-Computing/autoresearch-challenge-tpow.git"
TPOW_PIN="7a440d132bea5e488c805c4e508d90baf5c7266e"
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --gpus) [ $# -ge 2 ] || { echo "--gpus needs a number" >&2; exit 2; }; GPUS="$2"; shift ;;
    --python) [ $# -ge 2 ] || { echo "--python needs an executable" >&2; exit 2; }; PY="$2"; shift ;;
    --out) [ $# -ge 2 ] || { echo "--out needs a folder" >&2; exit 2; }; OUT="$2"; shift ;;
    --allow-cc-off) ALLOW_CC_OFF=1 ;;
    --allow-dirty) ALLOW_DIRTY=1 ;;
    --rehearsal) SKUS=. ;;
    --joint) [ $# -ge 2 ] || { echo "--joint needs a file" >&2; exit 2; }; JOINT=1; RATES="$2"; shift ;;
    -h|--help) awk 'NR > 1 { if (!/^#/) exit; sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
    *) echo "unknown option: $1 (try --help)" >&2; exit 2 ;;
  esac
  shift
done
case "$GPUS" in ''|*[!0-9]*) echo "--gpus needs a number (got '$GPUS')" >&2; exit 2 ;; esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)" || exit 2
[ -f "$ROOT/benchmarks/lucid_studio/tpow_v1.py" ] || { echo "$ROOT is not a compute-verification-frontier checkout" >&2; exit 2; }
command -v "$PY" >/dev/null 2>&1 || { echo "'$PY' not found: name a Python with --python" >&2; exit 2; }
"$PY" -c 'import cryptography, numpy, pytest' 2>/dev/null || { echo "'$PY' lacks numpy, cryptography or pytest: activate the environment, or name a Python with --python" >&2; exit 2; }
UTC="$(date -u +%Y%m%dT%H%M%SZ)"; HOST="$(hostname -s 2>/dev/null || hostname)"
[ -n "$OUT" ] || OUT="$ROOT/evidence/phase8_lucid/runs/studio-$UTC-$HOST"
WORK="$HOME/cvf-studio-$UTC"   # outside the run folder: git commits a clone inside it as an empty link

# shellcheck source=scripts/lucid_common.sh
. "$ROOT/scripts/lucid_common.sh"

plan() {
  cat <<EOF
Lucid Studio kit, run studio-$UTC-$HOST
  repository  $ROOT    python $PY    run folder $OUT
  0 preflight    nvidia-smi -q; nvidia-smi topo -m; nvidia-smi conf-compute -f / -grs; $GPUS x $SKUS
  1 cpu          $PY -I benchmarks/lucid_studio/tpow_v1.py check --out $OUT/01-cpu/tpow_vectors.json
                 $PY -m pytest -q -p no:cacheprovider benchmarks/lucid_studio/tests
  2 telemetry    nvidia-smi --query-gpu=... -lms 1000 > $OUT/02-telemetry/nvsmi.csv (background, steps 3-6)
  3 tpow         git clone $TPOW_URL @ ${TPOW_PIN:0:7} into $WORK/tpow; ./setup.sh --track <h200-sxm|h100-nvl|h100-sxm|local-gpu>;
                 ./benchmark.sh --track <track> --gpu-index i --note cvf-lucid-studio, i = 0..$((GPUS - 1))
  4 memory       H200 with 250 GB of memory: bash benchmarks/verification_arena/run_h200_arena.sh; else NOT_RUN
  5 attestation  nvidia-smi conf-compute -grs; scripts/lucid_attest.py if nv-attestation-sdk is installed
  6 joint        $( [ "$JOINT" = 1 ] && echo "$PY benchmarks/lucid_studio/joint_measure.py on GPU 0, with the rates in '$RATES'" || echo "NOT_RUN without --joint" )
EOF
}

if [ "$DRY" = 1 ]; then
  echo "DRY RUN: nothing below runs on a GPU and nothing is written."; plan; echo
  lucid_preflight "$GPUS" "$SKUS" 1 "$ALLOW_CC_OFF" "$ALLOW_DIRTY" ""; rc=$?
  echo "dry run finished: preflight exit $rc; no GPU work was done and no file was written"; exit 0
fi

lucid_start_run "$OUT" || exit 2
plan > "$OUT/plan.txt"
mkdir -p "$OUT/00-preflight"
lucid_preflight "$GPUS" "$SKUS" 1 "$ALLOW_CC_OFF" "$ALLOW_DIRTY" "$OUT/00-preflight" > "$OUT/00-preflight/preflight.txt" 2>&1
PF=$?; lucid_record preflight "$PF"; cat "$OUT/00-preflight/preflight.txt"
[ "$PF" = 0 ] || { lucid_finish "$OUT"; exit "$PF"; }
SKU="$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"
case "$SKU" in *H200*) TRACK=h200-sxm ;; *H100*NVL*) TRACK=h100-nvl ;; *H100*) TRACK=h100-sxm ;; *) TRACK=local-gpu ;; esac
CUDA_LIB="$(dirname "$(dirname "$(readlink -f "$(command -v nvcc)")")" 2>/dev/null)/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
if [ "$TRACK" = local-gpu ]; then
  export TPOW_BUILD_SANDBOX=off     # it hides the GPU that nvcc -arch=native asks for, and a default build can't run on Blackwell
  if ! bwrap --unshare-all --ro-bind / / true 2>/dev/null; then                      # a notebook's container has no sandbox
    export TPOW_UNSAFE_NO_SANDBOX=1 TPOW_WORKER_LD_LIBRARY_PATH="$CUDA_LIB"
  fi
fi

lucid_cpu_steps "$PY" "$OUT/01-cpu"
lucid_telemetry_start "$OUT/02-telemetry"

mkdir -p "$OUT/03-tpow"
lucid_step tpow-clone "$OUT/03-tpow" -- bash -c "git clone -q '$TPOW_URL' '$WORK/tpow' && git -C '$WORK/tpow' checkout -q $TPOW_PIN && git -C '$WORK/tpow' rev-parse HEAD"
if [ "$(lucid_last)" = 0 ]; then
  lucid_step tpow-setup "$OUT/03-tpow" -- bash -c "cd '$WORK/tpow' && ./setup.sh --track $TRACK"
  for i in $(seq 0 $((GPUS - 1))); do
    lucid_step "tpow-bench-gpu$i" "$OUT/03-tpow" -- bash -c "cd '$WORK/tpow' && ./benchmark.sh --track $TRACK --gpu-index $i --note cvf-lucid-studio"
    lucid_step "tpow-results-gpu$i" "$OUT/03-tpow/gpu$i" -- cp "$WORK/tpow/results/$TRACK"/* "$OUT/03-tpow/gpu$i/"
  done
fi

mkdir -p "$OUT/04-memory"
MEM_GB="$(awk '/MemTotal/ { printf "%d", $2 / 1e6 }' /proc/meminfo)"
case "$SKU" in
  *H200*) if [ "$MEM_GB" -ge 250 ]; then lucid_step arena-session "$OUT/04-memory" -- bash "$ROOT/benchmarks/verification_arena/run_h200_arena.sh"
          else lucid_not_run memory "$OUT/04-memory" "the arena's docs/REPRODUCE.md asks for 256 GB of host memory; this machine has $MEM_GB"; fi ;;
  *) lucid_not_run memory "$OUT/04-memory" "run_h200_arena.sh runs on an H200 only; this node is '$SKU'" ;;
esac

mkdir -p "$OUT/05-attestation"
lucid_step cc-ready-state "$OUT/05-attestation" -- nvidia-smi conf-compute -grs
if "$PY" -c "import nv_attestation_sdk" >/dev/null 2>&1; then
  lucid_step nras "$OUT/05-attestation" -- timeout 300 "$PY" "$ROOT/scripts/lucid_attest.py" --out "$OUT/05-attestation/nras.json"
else
  lucid_not_run nras "$OUT/05-attestation" "nv-attestation-sdk is not installed in $PY"
fi

mkdir -p "$OUT/06-joint"
SOLVER="$WORK/tpow/build/$TRACK/solver"
if [ "$JOINT" = 0 ]; then
  lucid_not_run joint "$OUT/06-joint" "run without --joint"
elif [ ! -x "$SOLVER" ]; then
  lucid_not_run joint "$OUT/06-joint" "upstream's solver was not built (steps tpow-setup and tpow-bench)"
else
  cp -R "$ROOT/benchmarks/verification_arena/kernels" "$WORK/kernels"
  CAP="$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader | head -1)"
  lucid_step joint-build "$OUT/06-joint" -- env TORCH_CUDA_ARCH_LIST="$CAP" CVF_WITH_CUDA=1 bash -c "cd '$WORK/kernels' && '$PY' setup.py build_ext --inplace"
  lucid_step joint "$OUT/06-joint" -- env CUDA_VISIBLE_DEVICES=0 LD_LIBRARY_PATH="$CUDA_LIB" "$PY" "$ROOT/benchmarks/lucid_studio/joint_measure.py" \
    --solver "$SOLVER" --ext-dir "$WORK/kernels" --out "$OUT/06-joint/joint.json" --bulk-json "$RATES"
fi
lucid_telemetry_stop
lucid_finish "$OUT"
echo "run folder: $OUT (no verdict is printed; read steps.jsonl and the logs)"
