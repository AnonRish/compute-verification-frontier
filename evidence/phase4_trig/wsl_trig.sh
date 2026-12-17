#!/usr/bin/env bash
# Phase 4, Priority B (bf16 cos and sin), inside WSL2 Ubuntu. Everything from one `git archive`
# tarball of the commit under test:
#   1. clean Linux build of the core package (bridge/wsl_lean_build.sh: private elan in /var/tmp/cvf-elan)
#   2. clean build of real/ (its own modules from source; Mathlib's prebuilt .olean files, hard-linked
#      from MATHLIB_PKGS, a real/.lake/packages that `lake exe cache get` filled for the same manifest).
#      The 64 chunk modules (exp, sigmoid, cos, sin) are built one at a time first: about 1 GB each,
#      too many at once for the VM's memory under lake's default parallelism
#   3. axiom audits (core, cvf-bf16's main, real), read by axiom_audit.py check and by CI's axiom_check.py
#   4. the generated sources regenerate byte for byte: PiBounds.lean and pi_witnesses.json
#      (pi_witnesses.py), the chunk and AllCodes files (gen_chunks.py)
#   5. the tables: the Lean definitions (dump_trig.lean) against the Python port (trig_reference.py),
#      by SHA-256 of the 65,536 entries
#   6. forbidden-token scan of the sources and the build logs
#
#   bash wsl_trig.sh TAR WORK MATHLIB_PKGS OUT
# TAR: git -c core.autocrlf=false -c core.eol=lf archive --format=tar REV packages/zk-research
#      packages/contracts evidence/track4_bf16 evidence/phase4_trig .github/scripts/axiom_check.py
# OUT receives logs/ and the JSON results. Each step's exit code is printed; the script goes on after
# a failing step and exits non-zero at the end if any step failed.
set -uo pipefail
exec 2>&1
tar_in=$1; work=$2; pkgs=$3; out=$4
export ELAN_HOME=/var/tmp/cvf-elan
export PATH="$ELAN_HOME/bin:/usr/bin:/bin"
export LC_ALL=C
fails=0
step() { echo; echo "== $1  ($(date -u +%H:%M:%S))"; }
rc_of() { echo "-- $1 exit: $2"; [ "$2" -eq 0 ] || fails=$((fails + 1)); }

step "environment"
uname -srm
grep -E '^(PRETTY_NAME|VERSION_ID)=' /etc/os-release
echo "nproc: $(nproc)"; free -b | head -n 2; grep -m1 "model name" /proc/cpuinfo
python3 --version
echo "tar sha256: $(sha256sum "$tar_in" | cut -c1-64)"

rm -rf "$work"; mkdir -p "$work/s0" "$out/logs"
tar -xf "$tar_in" -C "$work/s0"
src=$work/s0
z=$src/packages/zk-research
ev=$src/evidence

step "1. core build (bridge/wsl_lean_build.sh, from the tarball)"
bash "$z/bridge/wsl_lean_build.sh" "$tar_in" "$work/b" > "$out/logs/build-core.log" 2>&1
rc_of "core build" $?
tail -n 3 "$out/logs/build-core.log"
zb=$work/b/packages/zk-research

step "2. real/ build (own modules from source; the chunk modules one at a time)"
mkdir -p "$zb/real/.lake"
cp -al "$pkgs" "$zb/real/.lake/packages"
( cd "$zb/real" && s=$(date +%s); nc=0
  for tag in Exp Sig Cos Sin; do
    for f in $(seq -w 0 15); do
      /usr/bin/time -f "maxrss_kb=%M ZkReal.Chunks$tag.C$f" lake build "ZkReal.Chunks$tag.C$f" 2>&1 || nc=$((nc + 1))
    done
  done
  echo "chunk builds failed: $nc"
  /usr/bin/time -f "maxrss_kb=%M" lake build 2>&1
  echo "lake build exit: $?  wall_s: $(( $(date +%s) - s ))" ) > "$out/logs/build-real.log" 2>&1
grep -q "^lake build exit: 0 " "$out/logs/build-real.log"; rc_of "real build" $?
tail -n 3 "$out/logs/build-real.log"
echo "built trig modules: $(grep -cE 'Built ZkReal\.(Chunks(Cos|Sin)\.C[0-9]+|AllCodes(Cos|Sin)|Trig|TrigTheorem|PiBounds)\b' "$out/logs/build-real.log")"

step "3. axiom audits"
( cd "$zb" && lake env lean scripts/AxiomAudit.lean ) > "$out/logs/axiom-audit-core.log" 2>&1; rc_of "audit core (lean)" $?
( cd "$zb" && lake env lean scripts/AxiomAuditMainBf16.lean ) > "$out/logs/axiom-audit-mainbf16.log" 2>&1; rc_of "audit main (lean)" $?
( cd "$zb/real" && lake env lean scripts/AxiomAudit.lean ) > "$out/logs/axiom-audit-real.log" 2>&1; rc_of "audit real (lean)" $?
for k in core:scripts/AxiomAudit.lean mainbf16:scripts/AxiomAuditMainBf16.lean real:real/scripts/AxiomAudit.lean; do
  n=${k%%:*}; f=${k#*:}
  python3 "$ev/track4_bf16/axiom_audit.py" check "$z/$f" "$out/logs/axiom-audit-$n.log" "$out/axiom_audit_$n.json" \
    | tail -n 2
  rc_of "audit $n (axiom_audit.py check)" ${PIPESTATUS[0]}
  python3 "$src/.github/scripts/axiom_check.py" "$out/logs/axiom-audit-$n.log" "$z/$f" > "$out/logs/axiom-check-$n.log" 2>&1
  rc_of "audit $n (axiom_check.py)" $?
  tail -n 1 "$out/logs/axiom-check-$n.log"
done
for t in cosTable_correct cosTable_tight cosTable_attained sinTable_correct sinTable_tight sinTable_attained \
         pi_gt_cvf pi_lt_cvf; do
  grep -E "^'ZkReal\.$t' " "$out/logs/axiom-audit-real.log" || { echo "no axiom report for ZkReal.$t"; fails=$((fails + 1)); }
done

step "4. generated sources regenerate byte for byte"
mkdir -p "$work/regen"
python3 -I "$ev/phase4_trig/pi_witnesses.py" "$work/regen/PiBounds.lean" "$work/regen/pi_witnesses.json" \
  > "$out/logs/pi-witnesses.log" 2>&1; rc_of "pi_witnesses.py" $?
cmp "$work/regen/PiBounds.lean" "$z/real/lean/ZkReal/PiBounds.lean"; rc_of "PiBounds.lean identical" $?
cmp "$work/regen/pi_witnesses.json" "$ev/phase4_trig/pi_witnesses.json"; rc_of "pi_witnesses.json identical" $?
mkdir -p "$work/regen/real"
cp -r "$z/real/scripts" "$z/real/lean" "$work/regen/real/"
python3 -I "$work/regen/real/scripts/gen_chunks.py" > "$out/logs/gen-chunks.log" 2>&1; rc_of "gen_chunks.py" $?
diff -r "$work/regen/real/lean" "$z/real/lean" > "$out/logs/gen-chunks-diff.log" 2>&1; rc_of "chunk files identical" $?

step "5. tables: Lean definitions against the Python port"
mkdir -p "$work/tables"
( cd "$zb" && lake env lean --run "$ev/phase4_trig/dump_trig.lean" "$work/tables/cos.bin" "$work/tables/sin.bin" ) \
  > "$out/logs/dump-trig.log" 2>&1; rc_of "dump_trig.lean" $?
( cd "$work/tables" && sha256sum cos.bin sin.bin ) | tee "$out/logs/dump-tables.log"
python3 -I "$ev/phase4_trig/trig_reference.py" "$out/trig_reference.json" > "$out/logs/trig-reference.log" 2>&1
rc_of "trig_reference.py" $?
for fn in cos sin; do
  want=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]]['table_sha256'])" \
    "$out/trig_reference.json" "$fn")
  got=$(sha256sum "$work/tables/$fn.bin" | cut -c1-64)
  echo "$fn: lean $got  python $want"
  [ "$got" = "$want" ]; rc_of "$fn table, Lean = Python" $?
done
grep -E '"(worst_code|rn|attained_rn|checker_failures_at_rn|unsettled_reductions)"' "$out/trig_reference.json"

step "6. forbidden tokens"
python3 "$ev/track4_bf16/scan_forbidden_bf16.py" "$z" "$out/scan_forbidden.txt" \
  "$out/logs/build-core.log" "$out/logs/build-real.log" > "$out/logs/scan.log" 2>&1; rc_of "scan" $?
python3 "$ev/track4_bf16/scan_forbidden_bf16.py" --positive-control "$z" "$out/scan_forbidden_posctl.txt" \
  > "$out/logs/scan-posctl.log" 2>&1; rc_of "scan positive control" $?
tail -n 2 "$out/scan_forbidden.txt"

echo; echo "== done: $fails failing step(s)"
[ "$fails" -eq 0 ]
