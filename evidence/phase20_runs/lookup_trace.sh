#!/usr/bin/env bash
# Gap A4 of evidence/AUDIT_REPORT.md: `cvf-lookup verify` run twice under opentrace with no model on disk, and the traced
# binary's SHA-256 inside each trace. Inside WSL Ubuntu, from one `git archive` of the commit under test; nothing is downloaded
# (the Lean toolchain is the one in /var/tmp/cvf-elan):
#   git archive --format=tar -o cvf.tar HEAD packages/zk-research packages/contracts
#   bash lookup_trace.sh cvf.tar OUT_DIR
# Two clean builds in two folders have to give the same binary; run 1 traces the first and run 2 the second.
set -euo pipefail
exec 2>&1
tar_in=$1; out=$2
work=/var/tmp/cvf20/a4
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
[ -x /var/tmp/cvf-elan/bin/elan ] || { echo "no Lean toolchain in /var/tmp/cvf-elan"; exit 2; }
rm -rf "$work"; mkdir -p "$work" "$out"
echo "commit in the archive: $(git get-tar-commit-id < "$tar_in")"
date -u +%Y-%m-%dT%H:%M:%SZ
bad=0
for i in 1 2; do
  bash <(tar -xOf "$tar_in" packages/zk-research/bridge/wsl_lean_build.sh) "$tar_in" "$work/build$i" > "$out/build$i.log" 2>&1
  zk=$work/build$i/packages/zk-research
  exe=$zk/.lake/build/bin/cvf-lookup
  run=$work/run$i
  mkdir -p "$run/tools"
  gcc -O2 -Wall -Wextra -o "$run/tools/opentrace" "$zk/bridge/opentrace.c"
  CVF_LOOKUP_EXE=$exe python3 "$zk/harness/hswish_lookup.py" setup "$work/prover$i" > "$out/setup$i.json"
  CVF_LOOKUP_EXE=$exe python3 "$zk/harness/hswish_lookup.py" case "$work/prover$i" "$run/case" > "$out/case$i.json"
  rm -rf "$work/prover$i"                      # the model goes before the verifier starts
  python3 "$zk/bridge/wsl_bridge.py" trace "$run" "$exe" "$run/case" > /dev/null || bad=1
  python3 "$zk/bridge/wsl_bridge.py" tracectl "$run" "$exe" > /dev/null || bad=1
  cp "$run/logs/trace.json" "$out/trace$i.json"; cp "$run/logs/tracectl.json" "$out/tracectl$i.json"
  sha256sum "$exe" | cut -c1-64 > "$work/sha$i"
  echo "run $i: cvf-lookup $(cat "$work/sha$i")"
done
python3 - "$out" "$work" <<'P' || bad=1
import json, sys
from pathlib import Path
out, work = map(Path, sys.argv[1:])
sha = [(work / f"sha{i}").read_text().strip() for i in (1, 2)]
ok = sha[0] == sha[1]
print("two clean builds give the same binary:", ok)
for i in (1, 2):
    t, c = (json.loads((out / f"{n}{i}.json").read_text()) for n in ("trace", "tracectl"))
    good = (t["pass"] and c["pass"] and t["exe_sha256"] == sha[i - 1] and len(t["case_files_opened"]) == 4
            and not t["env_record"]["dev_nvidia"])
    ok &= good
    print(f"run {i}: trace {t['pass']}, control {c['pass']}, exe_sha256 in the trace is the built file's: {t['exe_sha256'] == sha[i - 1]}, "
          f"case files opened {t['case_files_opened']}, weight-like {t['weight_like_paths']}, GPU {t['gpu_device_or_driver_paths']}")
sys.exit(not ok)
P
echo "$([ $bad = 0 ] && echo PASS || echo FAIL)"
exit $bad
