#!/usr/bin/env bash
# STEP 4.2 runner, executed inside WSL Ubuntu on a `git archive` snapshot (never on /mnt/c).
# Usage: bash wsl_run.sh <section> <snapshot_dir> <out_dir> <commit>
#   section: unpack | fetch | gate1 | gate2 | ebpf | cargo | pilot
# Every section writes <out_dir>/<section>.log with a header (command, commit, UTC, wall, exit code).
set -u
SEC="$1"; SNAP="$2"; OUT="$3"; COMMIT="$4"
mkdir -p "$OUT"
export PATH="$HOME/oss-cad-suite/bin:$HOME/.cargo/bin:$PATH"
CAD="$HOME/oss-cad-suite/bin"
export HWGOV_YOSYS="$CAD/yosys" HWGOV_SBY="$CAD/sby" HWGOV_SMTBMC="$CAD/yosys-smtbmc" HWGOV_WITNESS="$CAD/yosys-witness"
export ELAN_HOME=/var/tmp/cvf-elan HWGOV_LAKE=/var/tmp/cvf-elan/bin/lake  # elan proxy -> formal/contracts/lean-toolchain (v4.33.1)
PY="$HOME/cvf-wsl-venv/bin/python"
SIL="$SNAP/packages/silicon"

logged() {  # logged <name> <cwd> <cmd...>
  local name="$1" cwd="$2"; shift 2
  local log="$OUT/$name.log" t0 rc n=2
  while [ -e "$log" ]; do log="$OUT/$name.run$n.log"; n=$((n+1)); done  # never overwrite an earlier run
  t0=$(date +%s.%N)
  {
    echo "command: $*"
    echo "cwd: $cwd"
    echo "snapshot_commit: $COMMIT (git archive, LF line endings, unpacked under $SNAP)"
    echo "host: $(uname -srm); $(. /etc/os-release; echo "$PRETTY_NAME")"
    echo "tools: $(yosys -V 2>&1 | head -1) | $(sby --version 2>&1 | head -1) | $(z3 --version 2>&1) | $(clang --version | head -1) | $(cargo --version) | $($PY --version)"
    echo "env: HWGOV_YOSYS=$HWGOV_YOSYS HWGOV_SBY=$HWGOV_SBY"
    echo "start_utc: $(date -u +%FT%TZ)"
    echo "--- output ---"
  } >"$log"
  ( cd "$cwd" && "$@" ) >>"$log" 2>&1
  rc=$?
  {
    echo "--- end ---"
    echo "end_utc: $(date -u +%FT%TZ)"
    echo "wall_s: $(echo "$(date +%s.%N) - $t0" | bc 2>/dev/null || python3 -c "import time;print(round(time.time()-$t0,1))")"
    echo "exit_code: $rc"
  } >>"$log"
  echo "$name exit=$rc"
  return $rc
}

case "$SEC" in
  unpack)
    rm -rf "$SNAP"; mkdir -p "$SNAP"
    tar -xf "$5" -C "$SNAP"
    sha256sum "$5" | tee "$OUT/snapshot.sha256"
    grep -rlI $'\r' "$SIL/rtl" "$SIL/formal" 2>/dev/null | head -3 | sed 's/^/CRLF: /'
    ;;
  fetch)
    for c in firmware/flexheg tools/gatesim tools/zk_vcad; do
      logged "cargo_fetch_$(basename $c)" "$SIL/$c" cargo fetch
    done
    ;;
  gate1) logged gate1 "$SIL" "$PY" tools/verify.py --gate 1
         cp -r "$SIL/reports" "$OUT/gate1_reports" ;;
  gate2) logged gate2 "$SIL" "$PY" tools/verify.py --gate 2; rc=$?
         n=1; d="$OUT/gate2_reports"; while [ -e "$d" ]; do n=$((n+1)); d="$OUT/gate2_reports.run$n"; done
         cp -r "$SIL/reports" "$d"; exit $rc ;;
  ebpf)
    logged ebpf_clang "$SIL/netgw" clang -O2 -g -target bpf -Wall -Werror -c pod_limiter.bpf.c -o "$OUT/pod_limiter.bpf.o"
    [ -f "$OUT/pod_limiter.bpf.o" ] && { sha256sum "$OUT/pod_limiter.bpf.o"; llvm-objdump -h "$OUT/pod_limiter.bpf.o"; } >"$OUT/ebpf_object.txt" 2>&1
    echo "bpftool: $(command -v bpftool || echo ABSENT) (kernel load/verify NOT RUN without bpftool/root)" >>"$OUT/ebpf_object.txt"
    ;;
  cargo) logged cargo_test_flexheg "$SIL/firmware/flexheg" cargo test --release ;;
  pilot)
    P="$SNAP/packages/pilot"
    "$PY" - "$P/tests/conftest.py" >"$OUT/pilot_posix_nodeids.txt" <<'EOF'
import ast, sys
tree = ast.parse(open(sys.argv[1], encoding="utf-8").read())
for node in ast.walk(tree):
    if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "POSIX_ONLY" for t in node.targets):
        for k in node.value.keys:
            print("tests/" + ast.literal_eval(k))
EOF
    echo "posix_only_count: $(wc -l <"$OUT/pilot_posix_nodeids.txt")"
    mapfile -t IDS <"$OUT/pilot_posix_nodeids.txt"
    logged pilot_posix "$P" "$PY" -m pytest -p no:cacheprovider -v -rA --junitxml="$OUT/pilot_posix_junit.xml" "${IDS[@]}"
    ;;
  *) echo "unknown section $SEC"; exit 64 ;;
esac
