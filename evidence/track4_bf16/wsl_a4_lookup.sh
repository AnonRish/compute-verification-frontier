#!/usr/bin/env bash
# AUDIT_REPORT row A4 ("verify-without-weights after the R01 fix: NOT_RUN"): the no-weights trace
# of `cvf-lookup verify` on the Linux build of 1e45a37 that wsl_bf16.sh made (it carries the R01
# fix), with bridge/wsl_bridge.py's own `trace` and `tracectl` steps (copied from the same tarball).
#   bash wsl_a4_lookup.sh BF16_WORK CASE_DIR OUT_DIR
# BF16_WORK  the WORK directory of wsl_bf16.sh (its src/ build, tools/opentrace, tools/wsl_bridge.py)
# CASE_DIR   made on Windows by `harness/hswish_lookup.py case` (no model in it)
set -euo pipefail
exec 2>&1
src=$1
case_dir=$2
out=$3
work=/var/tmp/cvf-lookup-a4
rm -rf "$work"
mkdir -p "$work/tools" "$work/logs"
cp "$src/tools/opentrace" "$src/tools/opentrace.c" "$src/tools/wsl_bridge.py" "$work/tools/"
exe="$src/src/packages/zk-research/.lake/build/bin/cvf-lookup"
echo "cvf-lookup sha256: $(sha256sum "$exe" | cut -c1-64)"
echo "opentrace sha256: $(sha256sum "$work/tools/opentrace" | cut -c1-64)"
echo "wsl_bridge.py sha256: $(sha256sum "$work/tools/wsl_bridge.py" | cut -c1-64)"
cp -r "$case_dir" "$work/case"
find "$work/case" -type f -exec sha256sum {} + | sed "s#$work/##"
echo "weight-like files under WORK before the trace:"
find "$work" -type f \( -iname '*.safetensors' -o -iname '*.gguf' -o -iname '*.pt' -o -iname '*.pth' -o -iname '*.ckpt' -o -iname '*.onnx' -o -iname '*.npz' -o -iname '*.npy' -o -iname '*.h5' \) | wc -l
set +e
python3 "$work/tools/wsl_bridge.py" trace "$work" "$exe" "$work/case"
rc1=$?
python3 "$work/tools/wsl_bridge.py" tracectl "$work" "$exe"
rc2=$?
set -e
mkdir -p "$out"
cp "$work/logs/trace.json" "$work/logs/tracectl.json" "$out/"
echo "trace exit: $rc1  tracectl exit: $rc2"
[ "$rc1" -eq 0 ] && [ "$rc2" -eq 0 ]
