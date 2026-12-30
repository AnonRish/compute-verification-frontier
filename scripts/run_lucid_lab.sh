#!/usr/bin/env bash
# Lucid Lab kit: 4 H100 or RTX PRO 6000 GPUs, wall power meters, 100G network TAPs, no NVLink and no InfiniBand
# (Lucid Lab Access). STATUS: OPEN_UNTESTED_ON_GPU. Never run. Every number it writes becomes
# [MEASURED_HW:<gpu>:<commit>] only once its run folder is committed under evidence/phase8_lucid/runs/.
#
#   bash scripts/run_lucid_lab.sh --dry-run --tap-iface IF --meter-cmd CMD    plan and read-only preflight
#   bash scripts/run_lucid_lab.sh --tap-iface IF --meter-cmd CMD              the run (root, for the capture)
#
# Options:
#   --gpus N          GPUs the host must have (default 4)
#   --python EXE      the Python (default: $PYTHON or python3); needs numpy, cryptography and pytest
#   --tap-iface IF    the interface the 100G TAP's monitor port feeds (required): captured with tcpdump, headers
#                     only (snaplen 128), for the whole run
#   --meter-cmd CMD   a command that prints one wall-meter reading per line with its own timestamps, run for the
#                     whole run (required: this repository has no driver for the lab's meters; the lab names it)
#   --out DIR         the run folder (default evidence/phase8_lucid/runs/lab-<UTC>-<host>); must be new or empty
#   --allow-dirty     run from a checkout that differs from its commit (recorded)
#
# Steps (each logged, exit codes in steps.jsonl; a failed step is kept, never retried):
#   0 preflight    as the studio kit, without the CC requirement, plus: no NVLink in nvidia-smi topo -m and no
#                  InfiniBand device (/sys/class/infiniband), the TAP interface is up, tcpdump exists, the meter
#                  command runs. Refuses with exit 3, 4, 5, or 9 (NVLink or InfiniBand present), 10 (no TAP or
#                  meter)
#   1 cpu          TPoW-v1 against Lucid's vectors and the studio tests
#   2 telemetry    for steps 3-4: nvidia-smi at 1 Hz, the wall meter, and the TAP capture
#   3 tpow         upstream's harness on every GPU (./benchmark.sh --track T --gpu-index i): h100-sxm or h100-nvl
#                  on H100; on RTX PRO 6000 upstream's unofficial local-gpu track ("never official ... no hardware
#                  or power checks"), which builds the h100-sxm solver for the native architecture. Whether that
#                  builds on Blackwell is not known here: a failed build is recorded, not retried. Its numbers have
#                  no leaderboard R_max (INTEGRATION.md 10: R_max belongs to one GPU model and function version)
#   4 idle         120 s with nothing launched, all three recorders on: the honest-idle baseline for the meters
#                  and the TAP
#   5 joint        NOT_IMPLEMENTED: the joint profile has no GPU code
#   - finish       redact.py on the run folder, then its SHA-256 manifest
# This script prints no verdict.
set -u

GPUS=4; PY="${PYTHON:-python3}"; OUT=""; DRY=0; ALLOW_DIRTY=0; TAP=""; METER=""
TPOW_URL="https://github.com/Lucid-Computing/autoresearch-challenge-tpow.git"
TPOW_PIN="7a440d132bea5e488c805c4e508d90baf5c7266e"
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --gpus) [ $# -ge 2 ] || { echo "--gpus needs a number" >&2; exit 2; }; GPUS="$2"; shift ;;
    --python) [ $# -ge 2 ] || { echo "--python needs an executable" >&2; exit 2; }; PY="$2"; shift ;;
    --tap-iface) [ $# -ge 2 ] || { echo "--tap-iface needs an interface" >&2; exit 2; }; TAP="$2"; shift ;;
    --meter-cmd) [ $# -ge 2 ] || { echo "--meter-cmd needs a command" >&2; exit 2; }; METER="$2"; shift ;;
    --out) [ $# -ge 2 ] || { echo "--out needs a folder" >&2; exit 2; }; OUT="$2"; shift ;;
    --allow-dirty) ALLOW_DIRTY=1 ;;
    -h|--help) sed -n '2,34p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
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
[ -n "$OUT" ] || OUT="$ROOT/evidence/phase8_lucid/runs/lab-$UTC-$HOST"
WORK="$HOME/cvf-lab-$UTC"   # outside the run folder: git commits a clone inside it as an empty link
# shellcheck source=scripts/lucid_common.sh
. "$ROOT/scripts/lucid_common.sh"

lab_preflight() {
  lucid_preflight "$GPUS" "H100|RTX PRO 6000" 0 0 "$ALLOW_DIRTY" "$1" || return $?
  if nvidia-smi topo -m 2>/dev/null | grep -Eq '\bNV[0-9]+\b'; then echo "REFUSE (exit 9): NVLink present"; return 9; fi
  if [ -d /sys/class/infiniband ] && [ -n "$(ls -A /sys/class/infiniband 2>/dev/null)" ]; then
    echo "REFUSE (exit 9): InfiniBand devices present: $(ls /sys/class/infiniband | tr '\n' ' ')"; return 9
  fi
  [ -n "$TAP" ] && ip link show "$TAP" >/dev/null 2>&1 || { echo "REFUSE (exit 10): TAP interface '${TAP:-unset}' not found"; return 10; }
  command -v tcpdump >/dev/null 2>&1 || { echo "REFUSE (exit 10): tcpdump not found"; return 10; }
  [ -n "$METER" ] && timeout 10 bash -c "$METER" 2>/dev/null | head -1 | grep -q . || { echo "REFUSE (exit 10): the meter command printed nothing in 10 s"; return 10; }
  echo "TAP $TAP up; meter command answers; no NVLink, no InfiniBand"
}

plan() {
  cat <<EOF
Lucid Lab kit, run lab-$UTC-$HOST
  repository  $ROOT    python $PY    run folder $OUT    TAP $TAP    meter: $METER
  0 preflight    nvidia-smi -q, topo -m (no NV# links), /sys/class/infiniband empty, ip link show $TAP, the meter
  1 cpu          tpow_v1.py check; benchmarks/lucid_studio/tests
  2 telemetry    nvidia-smi 1 Hz; bash -c "\$METER" > meter.log; tcpdump -i $TAP -s 128 -w tap.pcap (steps 3-4)
  3 tpow         clone ${TPOW_PIN:0:7}; ./setup.sh --track \$TRACK; ./benchmark.sh --track \$TRACK --gpu-index i (\$TRACK: h100-sxm, h100-nvl or local-gpu)
  4 idle         sleep 120 with every recorder on
  5 joint        NOT_IMPLEMENTED
EOF
}

if [ "$DRY" = 1 ]; then
  echo "DRY RUN: nothing below runs on a GPU and nothing is written."; plan; echo
  lab_preflight ""; rc=$?
  echo "dry run finished: preflight exit $rc; no GPU work was done and no file was written"; exit 0
fi

lucid_start_run "$OUT" || exit 2
plan > "$OUT/plan.txt"
mkdir -p "$OUT/00-preflight"
lab_preflight "$OUT/00-preflight" > "$OUT/00-preflight/preflight.txt" 2>&1
PF=$?; lucid_record preflight "$PF"; cat "$OUT/00-preflight/preflight.txt"
[ "$PF" = 0 ] || { lucid_finish "$OUT"; exit "$PF"; }
SKU="$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"

lucid_cpu_steps "$PY" "$OUT/01-cpu"
lucid_telemetry_start "$OUT/02-telemetry"
bash -c "$METER" > "$OUT/02-telemetry/meter.log" 2> "$OUT/02-telemetry/meter.err" & METER_PID=$!
tcpdump -i "$TAP" -s 128 -w "$OUT/02-telemetry/tap.pcap" > "$OUT/02-telemetry/tcpdump.log" 2>&1 & TAP_PID=$!
lucid_record recorders-start 0

mkdir -p "$OUT/03-tpow"
case "$SKU" in *H100*NVL*) TRACK=h100-nvl ;; *H100*) TRACK=h100-sxm ;; *) TRACK=local-gpu ;; esac
echo "track $TRACK for '$SKU'" > "$OUT/03-tpow/track.txt"
lucid_step tpow-clone "$OUT/03-tpow" -- bash -c "git clone -q '$TPOW_URL' '$WORK/tpow' && git -C '$WORK/tpow' checkout -q $TPOW_PIN && git -C '$WORK/tpow' rev-parse HEAD"
if [ "$(lucid_last)" = 0 ]; then
  lucid_step tpow-setup "$OUT/03-tpow" -- bash -c "cd '$WORK/tpow' && ./setup.sh --track $TRACK"
  for i in $(seq 0 $((GPUS - 1))); do
    lucid_step "tpow-bench-gpu$i" "$OUT/03-tpow" -- bash -c "cd '$WORK/tpow' && ./benchmark.sh --track $TRACK --gpu-index $i --note cvf-lucid-lab"
    lucid_step "tpow-results-gpu$i" "$OUT/03-tpow/gpu$i" -- cp "$WORK/tpow/results/$TRACK"/* "$OUT/03-tpow/gpu$i/"
  done
fi

mkdir -p "$OUT/04-idle"
lucid_step idle-120s "$OUT/04-idle" -- sleep 120

kill "$METER_PID" "$TAP_PID" 2>/dev/null; wait "$METER_PID" "$TAP_PID" 2>/dev/null
lucid_record recorders-stop 0
lucid_telemetry_stop
mkdir -p "$OUT/05-joint"
lucid_not_run joint "$OUT/05-joint" "NOT_IMPLEMENTED: no GPU code runs TPoW units and the pebbling fill in one epoch"
lucid_finish "$OUT"
echo "run folder: $OUT (no verdict is printed; read steps.jsonl and the logs)"
