#!/bin/bash
# A7 follow-up (F70/F76 fix): the kit's CPU-side checks under PREREGISTRATION_v3 / FREEZE_v3.json in WSL2 Ubuntu (no NVIDIA GPU).
#   bash wsl_kit_v3.sh syntax | dryrun | real | busyidle | unfrozen | unfrozen_exit
# unfrozen_exit (new in v3, AUDIT_REPORT K38): the preflight PROCESS exit code itself, not a dry-run listing.
# Every mode prints a header first and its exit code last.
set -u
ROOT=/mnt/c/Users/rishu/dev/compute-verification-frontier
PY="$HOME/cvf-wsl-venv/bin/python"
MODE="${1:-}"
cd "$ROOT" || exit 2
echo "# mode $MODE"
echo "# utc_start $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "# host $(hostname) kernel $(uname -r) $(. /etc/os-release && echo "$PRETTY_NAME")"
echo "# python $("$PY" -V 2>&1)"
echo "# nvidia-smi $(command -v nvidia-smi || echo absent); /dev/nvidia* $(ls /dev/nvidia* 2>/dev/null | wc -l)"
echo "# git $(git -C "$ROOT" rev-parse HEAD 2>&1 | head -1)"
case "$MODE" in
  syntax) bash -n scripts/run_sidechannel_cloud.sh; RC=$? ;;
  dryrun) bash scripts/run_sidechannel_cloud.sh --dry-run --python "$PY"; RC=$? ;;
  real) D="$(mktemp -d)"; bash scripts/run_sidechannel_cloud.sh --python "$PY" --out "$D/run"; RC=$?
        echo "--- preflight.json freeze section:"; "$PY" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["freeze"]))' "$D/run/00-preflight/preflight.json"; rm -rf "$D" ;;
  busyidle) D="$(mktemp -d)"; PYTHONPATH=packages/pilot/src:packages/contracts "$PY" -m closure.cli sim-trial --out "$D/t" --profile smoke >/dev/null 2>&1
        printf 'Confidential Compute\n    CC State : OFF\n' > "$D/smi.txt"
        "$PY" scripts/sidechannel/kit.py busy-idle "$D/t" --smi "$D/smi.txt" --json-out "$D/b.json"; RC=$?
        "$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["nvidia_smi_cc_lines"])' "$D/b.json"; rm -rf "$D" ;;
  unfrozen) D="$(mktemp -d)"; git archive HEAD | tar -x -C "$D"; echo "# tamper" >> "$D/packages/pilot/src/closure/link.py"
        "$PY" "$D/scripts/sidechannel/kit.py" preflight --root "$D" --dry-run --allow-dirty | grep -E "freeze|REFUSE"; RC=$?; rm -rf "$D" ;;
  unfrozen_exit) D="$(mktemp -d)"; git archive HEAD | tar -x -C "$D"; echo "# tamper" >> "$D/packages/pilot/src/closure/link.py"
        "$PY" "$D/scripts/sidechannel/kit.py" preflight --root "$D" --allow-dirty > "$D/pf.txt" 2>&1; RC=$?
        grep -E "freeze|REFUSE|unfrozen" "$D/pf.txt"; echo "# preflight process exit $RC"; rm -rf "$D" ;;
  *) echo "unknown mode '$MODE'"; RC=2 ;;
esac
echo "# utc_end $(date -u +%Y-%m-%dT%H:%M:%SZ) exit $RC"
exit $RC