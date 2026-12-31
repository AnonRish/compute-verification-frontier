#!/usr/bin/env bash
# Phase 18: the byte verifier of the bf16 cos and sin tables (`cvf-bf16 verify-fn cos|sin`), inside WSL2 Ubuntu. The
# steps of ../phase4_expsig/wsl_expsig.sh for exp and sigmoid, without Mathlib: real/ is built and audited by CI's job
# `real` (lean-proofs.yml). Everything from one `git archive` tarball of the commit under test:
#   1. clean Linux build of the core package (bridge/wsl_lean_build.sh: private elan in /var/tmp/cvf-elan)
#   2. axiom audits (core, cvf-bf16's main), read by axiom_audit.py check and by CI's axiom_check.py
#   3. the tables: the dumped files against the pins in the Lean source, their entries against the hashes that the
#      independent reference gave in run 1 (runs/run1-7065e1e/trig_reference.json)
#   4. for cos and sin: harness setup, controls C1-C8 P1 P2, tamper, timing
#   5. for cos and sin: bit flips and mutation families (t1_bf16_mutate.py)
#   6. for cos and sin: the no-weights trace and its positive control (opentrace, ptrace)
#   7. forbidden-token scan of the sources and the build log
#
#   bash wsl_trigfn.sh TAR WORK OUT
# TAR: git -c core.autocrlf=false -c core.eol=lf archive --format=tar REV packages/zk-research
#      packages/contracts evidence/track4_bf16 evidence/phase4_trig .github/scripts/axiom_check.py   (or all of REV)
# OUT receives logs/ and the JSON results. Each step's exit code is printed; the script goes on after
# a failing step and exits non-zero at the end if any step failed.
set -uo pipefail
exec 2>&1
tar_in=$1; work=$2; out=$3
export ELAN_HOME=/var/tmp/cvf-elan
export PATH="$ELAN_HOME/bin:/usr/bin:/bin"
export LC_ALL=C CUDA_VISIBLE_DEVICES=""
fails=0
step() { echo; echo "== $1  ($(date -u +%H:%M:%S))"; }
rc_of() { echo "-- $1 exit: $2"; [ "$2" -eq 0 ] || fails=$((fails + 1)); }

step "environment"
uname -srm
grep -E '^(PRETTY_NAME|VERSION_ID)=' /etc/os-release
echo "nproc: $(nproc)"; free -b | head -n 2; grep -m1 "model name" /proc/cpuinfo
gcc --version | head -n1; python3 --version
echo "tar sha256: $(sha256sum "$tar_in" | cut -c1-64)"

rm -rf "$work"; mkdir -p "$work/s0" "$work/tools" "$work/tables" "$out/logs"
tar -xf "$tar_in" -C "$work/s0"
src=$work/s0
z=$src/packages/zk-research
ev=$src/evidence
h=$z/harness

step "1. core build (bridge/wsl_lean_build.sh, from the tarball)"
bash "$z/bridge/wsl_lean_build.sh" "$tar_in" "$work/b" > "$out/logs/build-core.log" 2>&1
rc_of "core build" $?
tail -n 3 "$out/logs/build-core.log"
zb=$work/b/packages/zk-research
exe=$zb/.lake/build/bin/cvf-bf16
echo "cvf-bf16 sha256: $(sha256sum "$exe" | cut -c1-64)"

step "2. axiom audits"
( cd "$zb" && lake env lean scripts/AxiomAudit.lean ) > "$out/logs/axiom-audit-core.log" 2>&1; rc_of "audit core (lean)" $?
( cd "$zb" && lake env lean scripts/AxiomAuditMainBf16.lean ) > "$out/logs/axiom-audit-mainbf16.log" 2>&1; rc_of "audit main (lean)" $?
for k in core:scripts/AxiomAudit.lean mainbf16:scripts/AxiomAuditMainBf16.lean; do
  n=${k%%:*}; f=${k#*:}
  python3 "$ev/track4_bf16/axiom_audit.py" check "$z/$f" "$out/logs/axiom-audit-$n.log" "$out/axiom_audit_$n.json" | tail -n 2
  rc_of "audit $n (axiom_audit.py check)" "${PIPESTATUS[0]}"
  python3 "$src/.github/scripts/axiom_check.py" "$out/logs/axiom-audit-$n.log" "$z/$f" > "$out/logs/axiom-check-$n.log" 2>&1
  rc_of "audit $n (axiom_check.py)" $?
  tail -n 1 "$out/logs/axiom-check-$n.log"
done

step "3. tables"
for fn in cos sin; do
  "$exe" dump-table-fn "$fn" "$work/tables/$fn.safetensors"; rc_of "dump $fn" $?
  file=$(sha256sum "$work/tables/$fn.safetensors" | cut -c1-64)
  entries=$(tail -c 131072 "$work/tables/$fn.safetensors" | sha256sum | cut -c1-64)
  pin=$(grep -A0 "def ${fn}PinnedHex" "$z/lean/ZkResearch/Bf16FnVerifier.lean" | grep -oE '[0-9a-f]{64}')
  want=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]]['table_sha256'])" \
    "$ev/phase4_trig/runs/run1-7065e1e/trig_reference.json" "$fn")
  echo "$fn: file $file  entries $entries"
  [ "$file" = "$pin" ]; rc_of "$fn file = the pin in the Lean source" $?
  [ "$entries" = "$want" ]; rc_of "$fn entries = the independent reference" $?
done

for fn in cos sin; do
  step "4. harness, $fn: setup, controls, tamper, timing"
  hw=$work/h-$fn
  for c in setup controls tamper timing; do
    if [ "$c" = setup ]; then arg=(); else arg=("$out/$c-$fn.json"); fi
    CVF_BF16_EXE=$exe python3 "$h/bf16_silu_lookup.py" --fn "$fn" "$c" "$hw" "${arg[@]}" > "$out/logs/$c-$fn.log" 2>&1
    rc_of "$fn $c" $?
  done
done

for fn in cos sin; do
  step "5. mutation battery, $fn"
  mw=$work/t1-$fn
  m=$ev/track4_bf16/t1_bf16_mutate.py
  python3 "$m" --fn "$fn" case --exe "$exe" --work "$mw" --n 64 --seed 0x5EED1A > "$out/logs/t1-$fn-case64.log" 2>&1
  rc_of "$fn case64" $?
  python3 "$m" --fn "$fn" case --exe "$exe" --work "$mw" --n 512 --seed 0x5EED1A > "$out/logs/t1-$fn-case512.log" 2>&1
  rc_of "$fn case512" $?
  python3 "$m" --fn "$fn" flips --exe "$exe" --case "$mw/case64" --out "$mw/flips64" --jobs 8 --tag case64-exhaustive \
    > "$out/logs/t1-$fn-flips64.log" 2>&1; rc_of "$fn flips n=64 (exhaustive)" $?
  python3 "$m" --fn "$fn" flips --exe "$exe" --case "$mw/case512" --out "$mw/flips512" --jobs 8 --sample 4096 --seed 0xB16F \
    --tag case512-sample4096 > "$out/logs/t1-$fn-flips512.log" 2>&1; rc_of "$fn flips n=512 (4096 sampled)" $?
  python3 "$m" --fn "$fn" families --exe "$exe" --case "$mw/case512" --out "$mw/families" --jobs 8 \
    > "$out/logs/t1-$fn-families.log" 2>&1; rc_of "$fn families" $?
  mkdir -p "$out/t1-$fn"
  for d in flips64 flips512 families; do
    for f in "$mw/$d"/*summary*.json; do [ -f "$f" ] && cp "$f" "$out/t1-$fn/$d-$(basename "$f")"; done
  done
  tail -n 4 "$out/logs/t1-$fn-families.log"
done

step "6. no-weights trace (opentrace)"
cp "$z/bridge/opentrace.c" "$z/bridge/wsl_bridge.py" "$ev/track4_bf16/wsl_trace_bf16.py" "$work/tools/"
gcc -O2 -Wall -Wextra -o "$work/tools/opentrace" "$work/tools/opentrace.c"; rc_of "gcc opentrace" $?
echo "opentrace.c sha256: $(sha256sum "$work/tools/opentrace.c" | cut -c1-64)"
for fn in cos sin; do
  tw=$work/trace-$fn
  CVF_BF16_EXE=$exe python3 "$h/bf16_silu_lookup.py" --fn "$fn" case "$work/h-$fn" "$tw/case" > "$out/logs/case-$fn.log" 2>&1
  rc_of "$fn case (no model in it)" $?
  echo "weight-like files under the case: $(find "$tw/case" -type f \( -iname '*.safetensors' -o -iname '*.gguf' -o -iname '*.pt' -o -iname '*.npz' \) | wc -l)"
  CVF_BF16_FN=$fn python3 "$work/tools/wsl_trace_bf16.py" trace "$tw" "$work/tools/opentrace" "$exe" "$tw/case"
  rc_of "$fn trace" $?
  CVF_BF16_FN=$fn python3 "$work/tools/wsl_trace_bf16.py" tracectl "$tw" "$work/tools/opentrace" "$exe"
  rc_of "$fn tracectl (positive control)" $?
  mkdir -p "$out/trace-$fn"; cp "$tw/logs/trace.json" "$tw/logs/tracectl.json" "$out/trace-$fn/"
done

step "7. forbidden tokens"
python3 "$ev/track4_bf16/scan_forbidden_bf16.py" "$z" "$out/scan_forbidden.txt" "$out/logs/build-core.log" \
  > "$out/logs/scan.log" 2>&1; rc_of "scan" $?
python3 "$ev/track4_bf16/scan_forbidden_bf16.py" --positive-control "$z" "$out/scan_forbidden_posctl.txt" \
  > "$out/logs/scan-posctl.log" 2>&1; rc_of "scan positive control" $?
tail -n 2 "$out/scan_forbidden.txt"

echo; echo "== done: $fails failing step(s)"
[ "$fails" -eq 0 ]
