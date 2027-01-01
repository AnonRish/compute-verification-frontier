#!/usr/bin/env bash
# The three patches of this folder, tested in WSL: each patch's own test without it and with it, and what the README says of the patched tree.
# Nothing in the checkout changes: it works on copies of `git archive` in $CVF_WORK (default /var/tmp/cvf20/fixes).
#   bash run_fixes.sh TAR COMMIT DATASET PYTHON     TAR: git archive of COMMIT. DATASET: the clone of verifier-challenge-traces.
#                                                   PYTHON: one with numpy, scipy, cryptography, pytest, and what packages/silicon's tests need
# Exit 0: every line that starts with "want" got what it wants.
set -uo pipefail
tar=$1 commit=$2 data=$3 py=$4 work=${CVF_WORK:-/var/tmp/cvf20/fixes} bad=0
export PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 PATH="$HOME/oss-cad-suite/bin:$(dirname "$py"):/usr/local/bin:/usr/bin:/bin"
echo "# commit $commit, from git archive; $(date -u +%Y-%m-%dT%H:%M:%SZ); $(uname -srm); $("$py" --version); $(sby --version)"
here=evidence/redteam/phase20_isolated/fixes
fresh() { rm -rf "$work/$1"; mkdir -p "$work/$1"; tar -xf "$tar" -C "$work/$1"; cd "$work/$1"; }
want() {                                            # want CODE WHAT COMMAND...: run it, keep its last line and any FAILED line
  local code=$1 what=$2 rc=0; shift 2
  "$@" > "$work/out.txt" 2>&1 || rc=$?
  grep -E "^FAILED|^ERROR" "$work/out.txt" | cut -c1-200
  echo "want exit $code, got $rc: $what | $(grep -v '^ *$' "$work/out.txt" | tail -1 | cut -c1-160)"
  [ "$rc" = "$code" ] || { bad=$((bad + 1)); tail -15 "$work/out.txt"; }
}
pt() { "$py" -m pytest -q -p no:cacheprovider "$@"; }
patch_it() { echo "== $1.patch, sha256 $(sha256sum "$here/$1.patch" | cut -d' ' -f1)"; }
same_verdicts() {
  "$py" - "$1" evidence/benchmarks/verifier_challenge/inspector_agent_loho.run9_063e966.json <<'PY'
import json, sys
def cases(x, at=""):
    if isinstance(x, dict):
        if "verdict" in x and "triggered_rule_id" in x:
            yield at, (x["verdict"], x["triggered_rule_id"])
        for k, v in x.items():
            yield from cases(v, f"{at}/{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from cases(v, f"{at}/{i}")
new, old = (sorted(v for _, v in cases(json.load(open(f)))) for f in sys.argv[1:])
print(f"{len(new)} verdicts and rules, {len(old)} in run 9, {'the same' if new == old else 'DIFFERENT'}")
sys.exit(new != old or not new)
PY
}

fresh a12; patch_it a12_private_copy
want 1 "its test, without the patch" pt $here/test_a12_swap_after_check.py
git apply $here/a12_private_copy.patch || exit 1
want 0 "its test, with the patch" pt $here/test_a12_swap_after_check.py
want 0 "seven files of tests of these commands" env PYTHONPATH=packages/pilot/src:packages/contracts "$py" -m pytest -q -p no:cacheprovider \
  packages/pilot/tests/test_{cli,bundle_integrity,physics,cadence,metrics,runs_on_record,slack_left}.py

fresh a27; patch_it a27_capture_key_required
want 1 "its test, without the patch" pt $here/test_a27_capture_key.py
git apply $here/a27_capture_key_required.patch || exit 1
want 0 "its test, with the patch" pt $here/test_a27_capture_key.py
want 1 "test_track4_redteam.py: six tests change their meaning" pt benchmarks/verifier_challenge/tests/test_track4_redteam.py
want 0 "the public recordings, signed for the test" "$py" -I benchmarks/verifier_challenge/cvf_inspector_agent.py loho --dataset "$data" --out "$work/loho.json"
want 0 "the ten cases against run 9" same_verdicts "$work/loho.json"

fresh rb14; patch_it rb14_state_encoding
want 1 "its test, without the patch" pt $here/test_rb14_flipped_bits.py
git apply $here/rb14_state_encoding.patch || exit 1
want 0 "its test, with the patch" pt $here/test_rb14_flipped_bits.py
for t in "awic_weight_auth prove" "awic_weight_auth cover" "awic_top prove"; do
  read -r job task <<< "$t"
  want 0 "sby $job $task" bash -c "cd packages/silicon/formal && sby -f $job.sby $task"
done
for f in evidence/redteam/phase19_isolated/RB1[234]_*.py evidence/redteam/phase20_isolated/RB07_*.py; do want 0 "$(basename "$f")" python3 "$f"; done
want 0 "packages/silicon/tests/m1_awic" bash -c "cd packages/silicon && PYTHONPATH=src '$py' -m pytest -q -p no:cacheprovider tests/m1_awic"
echo "$bad not as wanted"; [ "$bad" = 0 ]
