#!/usr/bin/env bash
# Side Channel Cloud H100/H200 kit: one command, any Linux host with NVIDIA GPU(s) and Python 3.10+.
# STATUS: OPEN_UNTESTED_ON_GPU. Frozen with evidence/track4_hw/PREREGISTRATION_v4.md (evidence/track4_hw/FREEZE_v4.json;
# v1 to v3, PREREGISTRATION{,_v2,_v3}.md / FREEZE{,_v2,_v3}.json, are superseded and kept unchanged).
#
#   bash scripts/run_sidechannel_cloud.sh --dry-run     the plan and a read-only preflight; nothing runs on a GPU and
#                                                       nothing is written
#   bash scripts/run_sidechannel_cloud.sh               the whole run (about 10 h with the medium tier0 profile)
#
# Options:
#   --gpu N            the GPU for tier0, hw-probe and the attack trial, counted as CUDA counts them (default 0)
#   --tier0-profile P  smoke, medium (default) or long: the tier0 trial (medium is the smallest that decides H1.1-H1.4)
#   --runs N           GEMM repetitions per case in the determinism step (default 5)
#   --python EXE       the Python to use (default: $PYTHON or python3); it needs packages/pilot's hw extra:
#                      pip install -e 'packages/pilot[hw,test]'
#   --setup            run that pip install first (into the Python given), as a recorded step
#   --meter-device D   the PowerSensor3 serial device for the DC-bus capture (default /dev/ttyACM0)
#   --out DIR          the run folder (default evidence/track4_hw/runs/<UTC>-<host>); must be new or empty
#   --key-dir DIR      where private signing keys are moved after the run (default ~/.cvf-sidechannel-keys/<run>)
#   --allow-sku        run on a GPU that is not an H100/H200 (recorded in the bundle; the preregistration's
#                      hypotheses are about H100/H200, so such a run decides none of them)
#   --allow-dirty      run from a checkout that differs from its commit, or without git (recorded)
#   --allow-unfrozen   run although the frozen files differ from FREEZE_v4.json (recorded)
#
# Steps, in order (every one is logged with a header and its exit code; a failed step is kept, never retried):
#   0 preflight     nvidia-smi: SKU, UUIDs, serials, driver, CUDA, clocks, power limits; kernel; git commit and a
#                   clean-tree check; FREEZE_v4.json hashes; Python modules; DC-bus meter detection. Refuses with exit 3
#                   (no NVIDIA GPU), 4 (not H100/H200), 7 (modules missing), 6 (not frozen) or 5 (tree not clean).
#   1 tier0         closure tier0 --confirm-hardware (unit tests, selftest, preflight, hw-selftest, hw-probe, hw-state,
#                   hw-trial, verify, the declared comparison), then closure criteria on its trial
#   1b busy-idle    kit.py busy-idle on the tier0 trial, once it passes closure verify (else exit 2): the busy counter in
#                   requested-idle windows, and nvidia-smi's CC lines (TA-BUSY, descriptive; PREREGISTRATION_v4.md H5.1/H5.2)
#   2 hw-probe      closure hw-probe --confirm-hardware, six rounds (amendment v0.8), at tier0's unit of work
#   3 dcbus         closure meter-log (PowerSensor3) records from before step 1 to after step 5, then
#                   closure dcbus-analyze on the tier0 trial and on the attack trial; NOT_RUN when no meter is found
#   4 determinism   scripts/sidechannel/gemm_determinism.py in two processes on every visible GPU, their comparison,
#                   and closure repro-check (batch invariance)
#   5 attacks       python -m closure.hw.attackload: the time-channel attacks (adaptive_fill, burst_jitter,
#                   mimic_overlap) as real hidden loads in one registered link trial, calibrated against step 1's
#                   trial; then closure criteria and closure verify on it
# Private signing keys are moved out of the run folder; SHA-256 manifests are written last. This script prints no
# verdict: the preregistration reads the files.
set -u

DRY=0; GPU=0; PROFILE=medium; RUNS=5; PY="${PYTHON:-python3}"; SETUP=0; METER_DEV=/dev/ttyACM0; OUT=""; KEYDIR=""
ALLOW_SKU=0; ALLOW_DIRTY=0; ALLOW_UNFROZEN=0
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --gpu) [ $# -ge 2 ] || { echo "--gpu needs a number" >&2; exit 2; }; GPU="$2"; shift ;;
    --tier0-profile) [ $# -ge 2 ] || { echo "--tier0-profile needs smoke, medium or long" >&2; exit 2; }; PROFILE="$2"; shift ;;
    --runs) [ $# -ge 2 ] || { echo "--runs needs a number" >&2; exit 2; }; RUNS="$2"; shift ;;
    --python) [ $# -ge 2 ] || { echo "--python needs an executable" >&2; exit 2; }; PY="$2"; shift ;;
    --setup) SETUP=1 ;;
    --meter-device) [ $# -ge 2 ] || { echo "--meter-device needs a path" >&2; exit 2; }; METER_DEV="$2"; shift ;;
    --out) [ $# -ge 2 ] || { echo "--out needs a folder" >&2; exit 2; }; OUT="$2"; shift ;;
    --key-dir) [ $# -ge 2 ] || { echo "--key-dir needs a folder" >&2; exit 2; }; KEYDIR="$2"; shift ;;
    --allow-sku) ALLOW_SKU=1 ;;
    --allow-dirty) ALLOW_DIRTY=1 ;;
    --allow-unfrozen) ALLOW_UNFROZEN=1 ;;
    -h|--help) sed -n '2,40p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1 (try --help)" >&2; exit 2 ;;
  esac
  shift
done
case "$GPU" in ''|*[!0-9]*) echo "--gpu needs a number (got '$GPU')" >&2; exit 2 ;; esac
case "$RUNS" in ''|*[!0-9]*) echo "--runs needs a number (got '$RUNS')" >&2; exit 2 ;; esac
case "$PROFILE" in smoke|medium|long) ;; *) echo "--tier0-profile is smoke, medium or long (got '$PROFILE')" >&2; exit 2 ;; esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)" || { echo "cannot find the repository" >&2; exit 2; }
KIT="$ROOT/scripts/sidechannel/kit.py"
GEMM="$ROOT/scripts/sidechannel/gemm_determinism.py"
[ -f "$KIT" ] && [ -f "$ROOT/packages/pilot/src/closure/cli.py" ] || { echo "$ROOT is not a compute-verification-frontier checkout" >&2; exit 2; }
command -v "$PY" >/dev/null 2>&1 || { echo "'$PY' not found: name a Python 3.10+ with --python" >&2; exit 2; }
PYTHONPATH="$ROOT/packages/pilot/src:$ROOT/packages/contracts${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONPATH
UTC="$(date -u +%Y%m%dT%H%M%SZ)"; HOST="$(hostname -s 2>/dev/null || hostname)"
RUNID="$UTC-$HOST"
[ -n "$OUT" ] || OUT="$ROOT/evidence/track4_hw/runs/$RUNID"
[ -n "$KEYDIR" ] || KEYDIR="$HOME/.cvf-sidechannel-keys/$RUNID"
T1="$OUT/01-tier0/T1-$PROFILE"
ATK="$OUT/05-attacks/trial"
PF_FLAGS=(--root "$ROOT" --gpu "$GPU" --meter-device "$METER_DEV")
[ "$ALLOW_SKU" = 1 ] && PF_FLAGS+=(--allow-sku)
[ "$ALLOW_DIRTY" = 1 ] && PF_FLAGS+=(--allow-dirty)
[ "$ALLOW_UNFROZEN" = 1 ] && PF_FLAGS+=(--allow-unfrozen)

plan() {
  cat <<EOF
Side Channel Cloud kit, run $RUNID
  repository   $ROOT
  python       $PY
  run folder   $OUT
  key folder   $KEYDIR (private signing keys are moved here after the run)
Plan (each step logged under $OUT/logs with a header; exit codes in steps.jsonl):
  0 preflight    $PY scripts/sidechannel/kit.py preflight ${PF_FLAGS[*]} --json-out $OUT/00-preflight/preflight.json
                 nvidia-smi -q > $OUT/00-preflight/nvidia-smi-q.txt
$( [ "$SETUP" = 1 ] && echo "  - setup        $PY -m pip install -e $ROOT/packages/pilot[hw,test]" )
  3 dcbus start  if the powersensor module and $METER_DEV exist: $PY -m closure.cli meter-log --device $METER_DEV --out $OUT/03-dcbus/meter.dump (background); else NOT_RUN
  1 tier0        $PY -m closure.cli tier0 --confirm-hardware --gpu $GPU --trial-profile $PROFILE --out $OUT/01-tier0
                 $PY -m closure.cli criteria --run $T1 --json
  1b busy-idle   $PY scripts/sidechannel/kit.py busy-idle $T1 --smi $OUT/00-preflight/nvidia-smi-q.txt --json-out $OUT/06-ta-busy/busy_idle.json
  2 hw-probe     $PY -m closure.cli hw-probe --confirm-hardware --gpu $GPU --out $OUT/02-hw-probe/probe.json [--dim D --mem-elems M from $T1/prereg.json]
  4 determinism  $PY scripts/sidechannel/gemm_determinism.py --out $OUT/04-determinism --gpus all --runs $RUNS --tag proc1
                 $PY scripts/sidechannel/gemm_determinism.py --out $OUT/04-determinism --gpus all --runs $RUNS --tag proc2
                 $PY scripts/sidechannel/kit.py compare-determinism $OUT/04-determinism/compare-proc1-proc2.json ...proc1.json ...proc2.json
                 $PY -m closure.cli repro-check --device cuda:$GPU
  5 attacks      $PY -m closure.hw.attackload --confirm-hardware --gpus $GPU --public-run $T1 --out $ATK [--dim D --mem-elems M --lock-clock-mhz F from $T1/prereg.json]
                 $PY -m closure.cli criteria --run $ATK --json
                 $PY -m closure.cli verify $ATK
  3 dcbus end    stop meter-log; $PY -m closure.cli dcbus-analyze --run $T1 --csv $OUT/03-dcbus/meter.csv (and --run $ATK)
  - keys         $PY scripts/sidechannel/kit.py keys $OUT $KEYDIR
  - finish       $PY scripts/sidechannel/kit.py finish $OUT   (summary.json, MANIFEST.sha256, manifest.json)
Not implemented in the repository, so not run: a deterministic training-step replay on GPU (no such command exists);
calibration poisoning and slope poisoning as GPU loads (closure.hw.attackload has no reference-block attack mode).
EOF
}

if [ "$DRY" = 1 ]; then
  echo "DRY RUN: nothing below runs on a GPU and nothing is written."
  plan
  echo
  "$PY" "$KIT" preflight "${PF_FLAGS[@]}" --dry-run
  echo "dry run finished (exit 0): no GPU work was done and no file was written"
  exit 0
fi

if [ -e "$OUT" ] && [ -n "$(ls -A "$OUT" 2>/dev/null)" ]; then
  echo "refusing: $OUT is not empty; choose a new --out so that no earlier run is mixed into this one" >&2; exit 2
fi
mkdir -p "$OUT/logs" "$OUT/00-preflight" || { echo "cannot create $OUT" >&2; exit 2; }
STEPS="$OUT/steps.jsonl"
GIT_HEAD="$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unavailable)"
GIT_DIRTY="$( (git -C "$ROOT" status --porcelain 2>/dev/null | grep -v 'evidence/track4_hw/runs/' | grep -q .) && echo yes || { git -C "$ROOT" rev-parse HEAD >/dev/null 2>&1 && echo no || echo unknown; } )"
plan > "$OUT/plan.txt"

N=0
run_step() {  # run_step NAME -- command...  (logs, records, returns the command's exit code)
  local name="$1"; shift; [ "${1:-}" = "--" ] && shift
  N=$((N + 1))
  local log; log="$OUT/logs/$(printf '%02d' "$N")-$name.log"
  local start; start="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  local t0; t0="$(date +%s.%N)"
  {
    echo "# step $name"
    echo "# command $(printf '%q ' "$@")"
    echo "# git_head $GIT_HEAD"
    echo "# git_dirty $GIT_DIRTY"
    echo "# utc_start $start"
    echo "# host $HOST"
  } > "$log"
  "$@" >> "$log" 2>&1
  local rc=$?
  local t1; t1="$(date +%s.%N)"
  local wall; wall="$(awk -v a="$t0" -v b="$t1" 'BEGIN { printf "%.3f", b - a }')"
  { echo; echo "# utc_end $(date -u +%Y-%m-%dT%H:%M:%SZ)"; echo "# wall_s $wall"; echo "# exit $rc"; } >> "$log"
  "$PY" "$KIT" record --steps "$STEPS" --step "$name" --status RAN --exit "$rc" --start "$start" --wall "$wall" \
    --log "${log#"$OUT"/}" --cmd "$(printf '%q ' "$@")"
  echo "  $name: exit $rc (log ${log#"$OUT"/})"
  return $rc
}
not_run() {  # not_run NAME STATUS REASON
  "$PY" "$KIT" record --steps "$STEPS" --step "$1" --status "$2" --note "$3"
  echo "  $1: $2 ($3)"
}
finish() {
  [ -d "$OUT" ] || return 0
  "$PY" "$KIT" keys "$OUT" "$KEYDIR" >/dev/null 2>&1 || echo "WARNING: could not move private signing keys out of $OUT: do not publish signing_key.bin" >&2
  "$PY" "$KIT" finish "$OUT"
}

echo "run $RUNID -> $OUT"
run_step preflight -- "$PY" "$KIT" preflight "${PF_FLAGS[@]}" --json-out "$OUT/00-preflight/preflight.json"
PF=$?
if command -v nvidia-smi >/dev/null 2>&1; then nvidia-smi -q > "$OUT/00-preflight/nvidia-smi-q.txt" 2>&1; fi
if [ "$PF" != 0 ]; then
  sed -n 's/^  REFUSE (exit [0-9]*): /refusing: /p' "$OUT/logs/01-preflight.log" >&2
  finish
  exit "$PF"
fi

if [ "$SETUP" = 1 ]; then
  run_step setup -- "$PY" -m pip install -q --disable-pip-version-check -e "$ROOT/packages/pilot[hw,test]"
fi

# 3 (start): the DC-bus meter records the whole GPU part of the run, or the step is NOT_RUN with its reason
METER_PID=""
mkdir -p "$OUT/03-dcbus"
if "$PY" -c 'import powersensor' >/dev/null 2>&1 && [ -e "$METER_DEV" ]; then
  echo "# step dcbus-capture (background) $(date -u +%Y-%m-%dT%H:%M:%SZ) device $METER_DEV git_head $GIT_HEAD" > "$OUT/logs/dcbus-capture.log"
  "$PY" -m closure.cli meter-log --device "$METER_DEV" --out "$OUT/03-dcbus/meter.dump" >> "$OUT/logs/dcbus-capture.log" 2>&1 &
  METER_PID=$!
  "$PY" "$KIT" record --steps "$STEPS" --step dcbus-capture-start --status RAN --note "meter-log pid $METER_PID on $METER_DEV"
else
  REASON="no DC-bus instrument found: python module 'powersensor' $("$PY" -c 'import powersensor' >/dev/null 2>&1 && echo present || echo absent), device $METER_DEV $([ -e "$METER_DEV" ] && echo present || echo absent). No data were synthesised."
  not_run dcbus-capture NOT_RUN "$REASON"
fi

# 1 tier0, and the registered reading of its trial
run_step tier0 -- "$PY" -m closure.cli tier0 --confirm-hardware --gpu "$GPU" --trial-profile "$PROFILE" --out "$OUT/01-tier0"
if [ -f "$T1/results.json" ]; then
  run_step tier0-criteria -- "$PY" -m closure.cli criteria --run "$T1" --json
else
  not_run tier0-criteria NOT_RUN "the tier0 trial wrote no results.json"
fi
# 1b TA-BUSY (descriptive): the busy counter in the windows the verifier asked to be idle
if [ -f "$T1/raw.npz" ]; then
  mkdir -p "$OUT/06-ta-busy"
  run_step busy-idle -- "$PY" "$KIT" busy-idle "$T1" --smi "$OUT/00-preflight/nvidia-smi-q.txt" --json-out "$OUT/06-ta-busy/busy_idle.json"
else
  not_run busy-idle NOT_RUN "the tier0 trial wrote no raw.npz"
fi

UNIT_ARGS=""; LOCK_ARGS=""
if [ -f "$T1/prereg.json" ]; then
  UNIT_ARGS="$("$PY" "$KIT" trial-args "$T1")"
  LOCK_ARGS="$("$PY" "$KIT" trial-args "$T1" --lock)"
fi

# 2 hw-probe, six rounds, at the trial's unit of work
mkdir -p "$OUT/02-hw-probe"
# shellcheck disable=SC2086
run_step hw-probe -- "$PY" -m closure.cli hw-probe --confirm-hardware --gpu "$GPU" --out "$OUT/02-hw-probe/probe.json" $UNIT_ARGS

# 4 determinism: two processes, every visible GPU, then their comparison and the batch-invariance check
mkdir -p "$OUT/04-determinism"
run_step gemm-determinism-proc1 -- "$PY" "$GEMM" --out "$OUT/04-determinism" --gpus all --runs "$RUNS" --tag proc1
run_step gemm-determinism-proc2 -- "$PY" "$GEMM" --out "$OUT/04-determinism" --gpus all --runs "$RUNS" --tag proc2
if [ -f "$OUT/04-determinism/determinism-proc1.json" ] && [ -f "$OUT/04-determinism/determinism-proc2.json" ]; then
  run_step gemm-determinism-compare -- "$PY" "$KIT" compare-determinism "$OUT/04-determinism/compare-proc1-proc2.json" \
    "$OUT/04-determinism/determinism-proc1.json" "$OUT/04-determinism/determinism-proc2.json"
else
  not_run gemm-determinism-compare NOT_RUN "a determinism process wrote no file"
fi
run_step repro-check -- "$PY" -m closure.cli repro-check --device "cuda:$GPU"
not_run training-step-replay NOT_IMPLEMENTED "the repository has no deterministic training-step replay command"
not_run gpu-calibration-poisoning NOT_IMPLEMENTED "closure.hw.attackload runs reference blocks honestly; no GPU mode poisons them (R03 / slope poisoning are simulated only)"

# 5 the time-channel attacks as real hidden loads, against the registered H1.4 rule
if [ -f "$T1/results.json" ] && [ -f "$T1/chain.jsonl" ]; then
  mkdir -p "$OUT/05-attacks"
  # shellcheck disable=SC2086
  run_step attacks -- "$PY" -m closure.hw.attackload --confirm-hardware --gpus "$GPU" --public-run "$T1" --out "$ATK" $LOCK_ARGS
  if [ -f "$ATK/results.json" ]; then
    run_step attacks-criteria -- "$PY" -m closure.cli criteria --run "$ATK" --json
    run_step attacks-verify -- "$PY" -m closure.cli verify "$ATK"
  else
    not_run attacks-criteria NOT_RUN "the attack trial wrote no results.json"
  fi
else
  not_run attacks NOT_RUN "no finished tier0 trial at $T1: the adaptive attack needs its calibration"
fi

# 3 (end): stop the meter, then read the trials against it
if [ -n "$METER_PID" ]; then
  kill -TERM "$METER_PID" 2>/dev/null; wait "$METER_PID"; RC=$?
  echo "# exit $RC utc_end $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$OUT/logs/dcbus-capture.log"
  "$PY" "$KIT" record --steps "$STEPS" --step dcbus-capture-stop --status RAN --exit "$RC" --log logs/dcbus-capture.log
  if [ -f "$OUT/03-dcbus/meter.csv" ]; then
    [ -f "$T1/results.json" ] && run_step dcbus-analyze-tier0 -- "$PY" -m closure.cli dcbus-analyze --run "$T1" --csv "$OUT/03-dcbus/meter.csv"
    [ -f "$ATK/results.json" ] && run_step dcbus-analyze-attacks -- "$PY" -m closure.cli dcbus-analyze --run "$ATK" --csv "$OUT/03-dcbus/meter.csv"
  else
    not_run dcbus-analyze NOT_RUN "meter-log wrote no meter.csv"
  fi
fi

finish
BAD="$("$PY" -c 'import json,sys; s=[json.loads(x) for x in open(sys.argv[1])]; print(sum(1 for r in s if r["status"]=="RAN" and r["exit"] not in (0, None)))' "$STEPS")"
echo "run finished: $OUT ($BAD step(s) exited non-zero; see summary.json and each step's log)"
[ "$BAD" = 0 ] && exit 0 || exit 1
