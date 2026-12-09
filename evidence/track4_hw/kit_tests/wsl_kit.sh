#!/bin/bash
# Step 4.3: the kit's CPU-side checks in WSL2 Ubuntu (no NVIDIA GPU exists there). One mode per call:
#   bash wsl_kit.sh syntax     bash -n on the kit script
#   bash wsl_kit.sh dryrun     the kit's --dry-run
#   bash wsl_kit.sh real       the kit for real: must refuse with "no NVIDIA GPU" (exit 3) and keep the refusal
#   bash wsl_kit.sh gemmcpu    gemm_determinism.py on CPU twice + kit.py compare-determinism (plumbing only)
#   bash wsl_kit.sh pytest     the new pilot tests with ~/cvf-wsl-venv
# Every mode prints a header (mode, UTC, host, kernel, python) first and its exit code last.
set -u
ROOT=/mnt/c/Users/rishu/dev/compute-verification-frontier/.claude/worktrees/agent-af42d4dfee6eb13b0
PY="$HOME/cvf-wsl-venv/bin/python"
MODE="${1:-}"
cd "$ROOT" || exit 2
echo "# mode $MODE"
echo "# utc_start $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "# host $(hostname) kernel $(uname -r) $(. /etc/os-release && echo "$PRETTY_NAME")"
echo "# python $("$PY" -V 2>&1) bash $BASH_VERSION"
echo "# nvidia-smi $(command -v nvidia-smi || echo absent); /dev/nvidia* $(ls /dev/nvidia* 2>/dev/null | wc -l)"
echo "# git (Windows worktree; Linux git cannot follow its gitdir): $(git -C "$ROOT" rev-parse HEAD 2>&1 | head -1)"
T0=$(date +%s.%N)
case "$MODE" in
  syntax) bash -n scripts/run_sidechannel_cloud.sh; RC=$?; [ "$RC" = 0 ] && echo "bash -n: no syntax error" ;;
  dryrun) bash scripts/run_sidechannel_cloud.sh --dry-run --python "$PY"; RC=$? ;;
  real) bash scripts/run_sidechannel_cloud.sh --python "$PY"; RC=$? ;;
  gemmcpu)
    D="$(mktemp -d)"
    "$PY" scripts/sidechannel/gemm_determinism.py --device cpu --out "$D" --runs 3 --tag procA; R1=$?
    "$PY" scripts/sidechannel/gemm_determinism.py --device cpu --out "$D" --runs 3 --tag procB; R2=$?
    "$PY" scripts/sidechannel/kit.py compare-determinism "$D/compare.json" "$D/determinism-procA.json" "$D/determinism-procB.json"; R3=$?
    "$PY" scripts/sidechannel/gemm_determinism.py --device cuda --out "$D" --runs 1 --tag nocuda; R4=$?
    echo "exits: procA $R1 procB $R2 compare $R3 cuda-without-gpu $R4 (3 expected: refuses)"
    mkdir -p evidence/track4_hw/kit_tests/gemmcpu
    cp "$D"/*.json evidence/track4_hw/kit_tests/gemmcpu/
    rm -rf "$D"
    [ "$R1" = 0 ] && [ "$R2" = 0 ] && [ "$R3" = 0 ] && [ "$R4" = 3 ]; RC=$? ;;
  pytest)
    cd packages/pilot && "$PY" -m pytest -q -p no:cacheprovider tests/test_timechannel.py; RC=$? ;;
  *) echo "unknown mode '$MODE'"; RC=2 ;;
esac
T1=$(date +%s.%N)
echo "# utc_end $(date -u +%Y-%m-%dT%H:%M:%SZ) wall_s $(awk -v a="$T0" -v b="$T1" 'BEGIN { printf "%.3f", b - a }') exit $RC"
exit $RC
