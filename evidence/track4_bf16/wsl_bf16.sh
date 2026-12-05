#!/usr/bin/env bash
# Phase 4 Step 4.1, inside WSL2 Ubuntu: Linux build of cvf-bf16 from a `git archive` tarball of the
# commit under test (bridge/wsl_lean_build.sh: private elan in /var/tmp/cvf-elan), the opentrace
# no-weights trace of `cvf-bf16 verify` and the tracer's positive control.
#   bash wsl_bf16.sh ZK_TAR WORK CASE_DIR SCRIPTS_DIR OUT_DIR
# ZK_TAR      git -c core.autocrlf=false -c core.eol=lf archive --format=tar REV packages/zk-research
# CASE_DIR    the verifier's input made on Windows by `bf16_silu_lookup.py case` (no model in it)
# SCRIPTS_DIR evidence/track4_bf16 (for wsl_trace_bf16.py); OUT_DIR receives logs/*.json
set -euo pipefail
# One output stream: run wsl-bf16-1 showed that wsl.exe relays the Linux stdout and stderr to the
# same Windows log file at separate offsets, so gcc's warnings overwrote the environment section.
exec 2>&1
tar_in=$1
work=$2
case_dir=$3
scripts=$4
out=$5

echo "== environment"
uname -a
grep -E '^(PRETTY_NAME|VERSION_ID)=' /etc/os-release
echo "nproc: $(nproc)"
free -b | head -n 2
grep -m1 "model name" /proc/cpuinfo
ls -l /dev/nvidia* 2>&1 || true
ls -ld /dev/dxg 2>&1 || true
ls -d /usr/lib/wsl/lib 2>&1 || true
command -v nvidia-smi || echo "nvidia-smi: not on PATH (PATH=$PATH)"
echo "CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES-<unset>}"
gcc --version | head -n1
python3 --version
echo "tar sha256: $(sha256sum "$tar_in" | cut -c1-64)"

echo "== private elan (as provisioned by bridge/wsl_lean_build.sh in Phase 2)"
ls -l /var/tmp/cvf-elan/bin 2>&1 | head -n 12 || true
ls /var/tmp/cvf-elan/toolchains 2>&1 || true

rm -rf "$work"
mkdir -p "$work/s0" "$work/tools" "$work/logs"
tar -xf "$tar_in" -C "$work/s0" packages/zk-research/bridge/wsl_lean_build.sh packages/zk-research/bridge/opentrace.c packages/zk-research/bridge/wsl_bridge.py
echo "== lean build (bridge/wsl_lean_build.sh from the tarball)"
bash "$work/s0/packages/zk-research/bridge/wsl_lean_build.sh" "$tar_in" "$work/src"
z="$work/src/packages/zk-research"
exe="$z/.lake/build/bin/cvf-bf16"
echo "cvf-bf16 sha256: $(sha256sum "$exe" | cut -c1-64)"
echo "cvf-lookup sha256: $(sha256sum "$z/.lake/build/bin/cvf-lookup" | cut -c1-64)"
file "$exe" 2>/dev/null || true
ldd "$exe" 2>/dev/null || true

echo "== opentrace (bridge/opentrace.c)"
cp "$work/s0/packages/zk-research/bridge/opentrace.c" "$work/s0/packages/zk-research/bridge/wsl_bridge.py" "$work/tools/"
cp "$scripts/wsl_trace_bf16.py" "$work/tools/"
gcc -O2 -Wall -Wextra -o "$work/tools/opentrace" "$work/tools/opentrace.c"
echo "opentrace.c sha256: $(sha256sum "$work/tools/opentrace.c" | cut -c1-64)"
echo "opentrace sha256: $(sha256sum "$work/tools/opentrace" | cut -c1-64)"
echo "wsl_trace_bf16.py sha256: $(sha256sum "$work/tools/wsl_trace_bf16.py" | cut -c1-64)"

echo "== the case (copied from Windows; no model in it)"
cp -r "$case_dir" "$work/case"
find "$work/case" -type f -exec sha256sum {} + | sed "s#$work/##"
echo "weight-like files anywhere under WORK before the trace:"
find "$work" -type f \( -iname '*.safetensors' -o -iname '*.gguf' -o -iname '*.pt' -o -iname '*.pth' -o -iname '*.ckpt' -o -iname '*.onnx' -o -iname '*.npz' -o -iname '*.npy' -o -iname '*.h5' \) | sed "s#$work/##" | wc -l

echo "== trace"
set +e
python3 "$work/tools/wsl_trace_bf16.py" trace "$work" "$work/tools/opentrace" "$exe" "$work/case"
rc_trace=$?
echo "== tracectl (positive control, after the trace: it writes the model under WORK/tracectl)"
python3 "$work/tools/wsl_trace_bf16.py" tracectl "$work" "$work/tools/opentrace" "$exe"
rc_ctl=$?
set -e
mkdir -p "$out"
cp "$work/logs/trace.json" "$work/logs/tracectl.json" "$out/"
echo "trace exit: $rc_trace  tracectl exit: $rc_ctl"
[ "$rc_trace" -eq 0 ] && [ "$rc_ctl" -eq 0 ]
