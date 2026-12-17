#!/usr/bin/env bash
# Phase 4, Priority A (bf16 exp and sigmoid), inside WSL2 Ubuntu. Everything from one `git archive`
# tarball of the commit under test:
#   1. clean Linux build of the core package (bridge/wsl_lean_build.sh: private elan in /var/tmp/cvf-elan)
#   2. clean build of real/ (its own modules from source; Mathlib's prebuilt .olean files, hard-linked
#      from MATHLIB_PKGS, a real/.lake/packages that `lake exe cache get` filled for the same manifest)
#   3. axiom audits (core, cvf-bf16's main, real), read by axiom_audit.py check and by CI's axiom_check.py
#   4. the tables: `cvf-bf16 dump-table-fn` hashes and the Python reference against them
#   5. for exp and sigmoid: harness setup, controls C1-C8 P1 P2, tamper, timing
#   6. for exp and sigmoid: bit flips and mutation families (t1_bf16_mutate.py)
#   7. for exp and sigmoid: the no-weights trace and its positive control (opentrace, ptrace)
#   8. forbidden-token scan of the sources and the build logs
#
#   bash wsl_expsig.sh TAR WORK MATHLIB_PKGS OUT
# TAR: git -c core.autocrlf=false -c core.eol=lf archive --format=tar REV packages/zk-research
#      packages/contracts evidence/track4_bf16 evidence/phase4_expsig .github/scripts/axiom_check.py
# OUT receives logs/ and the JSON results. Each step's exit code is printed; the script goes on after
# a failing step and exits non-zero at the end if any step failed.
set -uo pipefail
exec 2>&1
tar_in=$1; work=$2; pkgs=$3; out=$4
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
ls -l /dev/nvidia* 2>&1 || true; ls -ld /dev/dxg 2>&1 || true
command -v nvidia-smi || echo "nvidia-smi: not on PATH (PATH=$PATH)"
echo "CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES-<unset>}"
gcc --version | head -n1; python3 --version
echo "tar sha256: $(sha256sum "$tar_in" | cut -c1-64)"

rm -rf "$work"; mkdir -p "$work/s0" "$work/tools" "$out/logs"
tar -xf "$tar_in" -C "$work/s0"
src=$work/s0
z=$src/packages/zk-research
ev=$src/evidence

step "1. core build (bridge/wsl_lean_build.sh, from the tarball)"
bash "$z/bridge/wsl_lean_build.sh" "$tar_in" "$work/b" > "$out/logs/build-core.log" 2>&1
rc_of "core build" $?
tail -n 3 "$out/logs/build-core.log"
zb=$work/b/packages/zk-research
exe=$zb/.lake/build/bin/cvf-bf16
echo "cvf-bf16 sha256: $(sha256sum "$exe" | cut -c1-64)"

step "2. real/ build (own modules from source)"
mkdir -p "$zb/real/.lake"
cp -al "$pkgs" "$zb/real/.lake/packages"
( cd "$zb/real" && s=$(date +%s); lake build 2>&1; echo "lake build exit: $?  wall_s: $(( $(date +%s) - s ))" ) \
  > "$out/logs/build-real.log" 2>&1
grep -q "^lake build exit: 0 " "$out/logs/build-real.log"; rc_of "real build" $?
tail -n 2 "$out/logs/build-real.log"

step "3. axiom audits"
( cd "$zb" && lake env lean scripts/AxiomAudit.lean ) > "$out/logs/axiom-audit-core.log" 2>&1; rc_of "audit core (lean)" $?
( cd "$zb" && lake env lean scripts/AxiomAuditMainBf16.lean ) > "$out/logs/axiom-audit-mainbf16.log" 2>&1; rc_of "audit main (lean)" $?
( cd "$zb/real" && lake env lean scripts/AxiomAudit.lean ) > "$out/logs/axiom-audit-real.log" 2>&1; rc_of "audit real (lean)" $?
# Two independent readers of the same output: Step 4.1's axiom_audit.py (it writes the JSON record) and CI's
# .github/scripts/axiom_check.py. The audit scripts are read from the source tree s0 (the same tarball).
for k in core:scripts/AxiomAudit.lean mainbf16:scripts/AxiomAuditMainBf16.lean real:real/scripts/AxiomAudit.lean; do
  n=${k%%:*}; f=${k#*:}
  python3 "$ev/track4_bf16/axiom_audit.py" check "$z/$f" "$out/logs/axiom-audit-$n.log" "$out/axiom_audit_$n.json" \
    | tail -n 2
  rc_of "audit $n (axiom_audit.py check)" ${PIPESTATUS[0]}
  python3 "$src/.github/scripts/axiom_check.py" "$out/logs/axiom-audit-$n.log" "$z/$f" > "$out/logs/axiom-check-$n.log" 2>&1
  rc_of "audit $n (axiom_check.py)" $?
  tail -n 1 "$out/logs/axiom-check-$n.log"
done

step "4. tables"
mkdir -p "$work/tables"
"$exe" dump-table "$work/tables/silu.safetensors"; rc_of "dump silu" $?
"$exe" dump-table-fn exp "$work/tables/exp.safetensors"; rc_of "dump exp" $?
"$exe" dump-table-fn sigmoid "$work/tables/sigmoid.safetensors"; rc_of "dump sigmoid" $?
( cd "$work/tables" && sha256sum silu.safetensors exp.safetensors sigmoid.safetensors ) | tee "$out/logs/dump-tables.log"
python3 -I "$ev/phase4_expsig/expsig_reference.py" "$out/expsig_reference.json" \
  "$work/tables/exp.safetensors" "$work/tables/sigmoid.safetensors" > "$out/logs/expsig-reference.log" 2>&1
rc_of "python reference" $?
grep -E '"(port_sha256|lean_file_sha256|entries_differing_from_lean|codes_over_the_bound|max_error_over_bound|argmax_code)"' \
  "$out/expsig_reference.json"

h=$z/harness
for fn in exp sigmoid; do
  step "5. harness, $fn: setup, controls, tamper, timing"
  hw=$work/h-$fn
  for c in setup controls tamper timing; do
    if [ "$c" = setup ]; then arg=(); else arg=("$out/$c-$fn.json"); fi
    CVF_BF16_EXE=$exe python3 "$h/bf16_silu_lookup.py" --fn "$fn" "$c" "$hw" "${arg[@]}" \
      > "$out/logs/$c-$fn.log" 2>&1
    rc_of "$fn $c" $?
  done
  grep -E '"(summary|passed|outcome)"' "$out/controls-$fn.json" | head -n 4
done

for fn in exp sigmoid; do
  step "6. mutation battery, $fn"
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

step "7. no-weights trace (opentrace)"
cp "$z/bridge/opentrace.c" "$z/bridge/wsl_bridge.py" "$ev/track4_bf16/wsl_trace_bf16.py" "$work/tools/"
gcc -O2 -Wall -Wextra -o "$work/tools/opentrace" "$work/tools/opentrace.c"; rc_of "gcc opentrace" $?
echo "opentrace.c sha256: $(sha256sum "$work/tools/opentrace.c" | cut -c1-64)"
for fn in exp sigmoid; do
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

step "8. forbidden tokens"
python3 "$ev/track4_bf16/scan_forbidden_bf16.py" "$z" "$out/scan_forbidden.txt" \
  "$out/logs/build-core.log" "$out/logs/build-real.log" > "$out/logs/scan.log" 2>&1; rc_of "scan" $?
python3 "$ev/track4_bf16/scan_forbidden_bf16.py" --positive-control "$z" "$out/scan_forbidden_posctl.txt" \
  > "$out/logs/scan-posctl.log" 2>&1; rc_of "scan positive control" $?
tail -n 2 "$out/scan_forbidden.txt"

echo; echo "== done: $fails failing step(s)"
[ "$fails" -eq 0 ]
