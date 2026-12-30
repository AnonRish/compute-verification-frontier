# shellcheck shell=bash
# Shared steps of scripts/run_lucid_studio.sh and scripts/run_lucid_lab.sh (sourced, not run).
# Every step writes logs/<n>-<name>.log with a header and appends one JSON line to steps.jsonl. A failed step is
# kept and never retried; a step that cannot run is recorded as NOT_RUN with its reason.

LUCID_N=0; LUCID_LAST=0; LUCID_TELEM_PID=""
# Run folders not committed yet: results, not changes to the code.
LUCID_RUNS='evidence/(phase8_lucid/runs|benchmarks/verification_arena/([hb][123]00|rehearsal)_redteam_)'

lucid_start_run() {  # lucid_start_run OUT
  if [ -e "$1" ] && [ -n "$(ls -A "$1" 2>/dev/null)" ]; then
    echo "refusing: $1 is not empty; choose a new --out so that no earlier run is mixed into this one" >&2; return 2
  fi
  mkdir -p "$1/logs" || return 2
  LUCID_OUT="$1"; LUCID_STEPS="$1/steps.jsonl"
  {
    echo "utc=$(date -u +%Y-%m-%dT%H:%M:%SZ) host=$(hostname)"
    echo "repo_commit=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unavailable)"
    echo "repo_dirty_lines=$(git -C "$ROOT" status --porcelain 2>/dev/null | grep -vE "$LUCID_RUNS" | wc -l)"
    uname -a
  } > "$1/run.txt"
}

lucid_record() {  # lucid_record NAME EXIT [STATUS]
  printf '{"n": %d, "step": "%s", "exit": %s, "status": "%s", "utc": "%s"}\n' "$LUCID_N" "$1" "$2" \
    "${3:-$([ "$2" = 0 ] && echo OK || echo FAIL)}" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$LUCID_STEPS"
}

lucid_step() {  # lucid_step NAME DIR -- command...
  local name="$1" dir="$2"; shift 2; [ "${1:-}" = "--" ] && shift
  LUCID_N=$((LUCID_N + 1)); mkdir -p "$dir"
  local log; log="$LUCID_OUT/logs/$(printf '%02d' "$LUCID_N")-$name.log"
  { echo "# step $LUCID_N $name  utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"; echo "# cmd: $*"; } > "$log"
  "$@" >> "$log" 2>&1; LUCID_LAST=$?
  echo "# exit $LUCID_LAST  utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$log"
  lucid_record "$name" "$LUCID_LAST"
  echo "step $LUCID_N $name: exit $LUCID_LAST"
}

lucid_last() { echo "$LUCID_LAST"; }

lucid_not_run() {  # lucid_not_run NAME DIR REASON
  LUCID_N=$((LUCID_N + 1)); mkdir -p "$2"
  echo "NOT_RUN: $3" > "$2/$1.NOT_RUN.txt"
  lucid_record "$1" null NOT_RUN
  echo "step $LUCID_N $1: NOT_RUN ($3)"
}

lucid_preflight() {  # lucid_preflight GPUS SKU_REGEX REQUIRE_CC ALLOW_CC_OFF ALLOW_DIRTY OUTDIR_OR_EMPTY
  local want="$1" sku="$2" need_cc="$3" allow_cc="$4" allow_dirty="$5" dir="$6"
  command -v nvidia-smi >/dev/null 2>&1 || { echo "REFUSE (exit 3): nvidia-smi not found"; return 3; }
  local names; names="$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null)"
  [ -n "$names" ] || { echo "REFUSE (exit 3): nvidia-smi lists no GPU"; return 3; }
  echo "$names" | sed 's/^/gpu: /'
  local n; n="$(echo "$names" | wc -l)"
  [ "$n" -ge "$want" ] || { echo "REFUSE (exit 4): $n GPUs, $want needed"; return 4; }
  if echo "$names" | grep -Evq "$sku"; then echo "REFUSE (exit 4): a GPU is not $sku"; return 4; fi
  if [ -n "$dir" ]; then
    nvidia-smi -q > "$dir/nvidia-smi-q.txt" 2>&1
    nvidia-smi topo -m > "$dir/topo.txt" 2>&1
    nvidia-smi conf-compute -f > "$dir/conf-compute-f.txt" 2>&1
    nvidia-smi conf-compute -grs > "$dir/conf-compute-grs.txt" 2>&1
  fi
  local cc; cc="$(nvidia-smi conf-compute -f 2>&1)"; echo "conf-compute -f: $cc"
  # The ON pattern is an assumption to confirm on the first box: the raw output is kept in conf-compute-f.txt.
  if [ "$need_cc" = 1 ] && ! echo "$cc" | grep -Eiq 'CC (status|mode)[^:]*:[[:space:]]*ON'; then
    if [ "$allow_cc" = 1 ]; then echo "confidential computing is not ON (allowed by --allow-cc-off; recorded)"
    else echo "REFUSE (exit 8): confidential computing is not ON"; return 8; fi
  fi
  local dirty; dirty="$(git -C "$ROOT" status --porcelain 2>/dev/null | grep -vE "$LUCID_RUNS" | wc -l)"
  if [ "$dirty" != 0 ]; then
    if [ "$allow_dirty" = 1 ]; then echo "checkout differs from its commit in $dirty paths (allowed; recorded)"
    else echo "REFUSE (exit 5): the checkout differs from its commit in $dirty paths"; return 5; fi
  fi
  echo "commit $(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unavailable)"
  return 0
}

lucid_cpu_steps() {  # lucid_cpu_steps PY DIR
  lucid_step tpow-vectors "$2" -- "$1" -I "$ROOT/benchmarks/lucid_studio/tpow_v1.py" check --out "$2/tpow_vectors.json"
  lucid_step studio-tests "$2" -- "$1" -m pytest -q -p no:cacheprovider "$ROOT/benchmarks/lucid_studio/tests"
}

lucid_telemetry_start() {  # lucid_telemetry_start DIR
  mkdir -p "$1"
  nvidia-smi --query-gpu=timestamp,index,uuid,power.draw,utilization.gpu,utilization.memory,memory.used,memory.total,clocks.sm,clocks.mem,temperature.gpu \
    --format=csv -lms 1000 > "$1/nvsmi.csv" 2> "$1/nvsmi.err" &
  LUCID_TELEM_PID=$!
  LUCID_N=$((LUCID_N + 1)); lucid_record telemetry-start 0
}

lucid_telemetry_stop() {
  [ -n "$LUCID_TELEM_PID" ] && kill "$LUCID_TELEM_PID" 2>/dev/null; wait "$LUCID_TELEM_PID" 2>/dev/null
  LUCID_N=$((LUCID_N + 1)); lucid_record telemetry-stop 0
}

lucid_finish() {  # lucid_finish OUT: redact, then checksum, because a file changed later would not match its checksum
  lucid_step redact "$1" -- "$PY" -I "$ROOT/packages/contracts/cvf_contracts/redact.py" "$1" "$ROOT"
  [ "$LUCID_LAST" = 0 ] || echo "NOT READY TO SHARE: a GPU serial number or ID may be left in $1 (read the redact log)"
  (cd "$1" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum > MANIFEST.sha256)
  echo "manifest: $1/MANIFEST.sha256"
}
