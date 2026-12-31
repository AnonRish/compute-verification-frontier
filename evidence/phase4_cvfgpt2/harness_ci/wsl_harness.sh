#!/usr/bin/env bash
# Phase 4.2: the benchmark's own checks of cvf-gpt2, inside WSL2 Ubuntu, from one `git archive` of the commit under
# test (TAR) and a checkout or export of the benchmark at b7b2a05 (BENCH, read only; runs 1 to 4 used 25769c4):
#   1. uv 0.12.5 in a venv of its own; the benchmark's Python 3.12 environment (`uv sync`, its lockfile); numpy 2.5.2
#      from WHEEL, the file inputs.lock names (its sha256 is printed and must be 3cdec01f...)
#   2. the tree (make_tree.py): the export, systems/cvf-gpt2, the test twin systems/cvf-gpt2-ci, workloads/cvf-tiny-ci,
#      made a git checkout of one commit (the harness reads HEAD and `git status`; validate lists files with git)
#   3. iproofs validate: systems/cvf-gpt2 as committed (no image is built: the `image` rule fails, expected), the same
#      with a placeholder image in this scratch tree only (to see what else validate finds), the twin, its workload;
#      then the level with cvf-gpt2 added to it, in this scratch tree only (`iproofs level check`)
#   4. pytest systems/cvf-gpt2/tests (tests/test_dockerfile_rules.py runs: iproofs is importable here)
#   5. iproofs run --in-process of the twin (--keep-io); the perturbed commitment of C3 and P1 (perturb_twin.py);
#      iproofs controls on that run (C1 to C3 and P1, the ones a row needs), then C4 to C8 on a copy of it; each
#      control's outcome printed
#   6. verify without weights, traced (trace_verify.py: opentrace and strace)
#
#   bash wsl_harness.sh TAR COMMIT BENCH WHEEL WORK OUT
# Every step's exit code is printed; the script goes on after a failing step and exits non-zero at the end if any
# step failed (the expected `image` failure of step 3a is reported apart and not counted).
set -uo pipefail
exec 2>&1
tar_in=$1; commit=$2; bench=$3; wheel=$4; work=$5; out=$6
export PATH=/usr/bin:/bin LC_ALL=C.UTF-8 CUDA_VISIBLE_DEVICES=""
export UV_CACHE_DIR=/var/tmp/cvf-uv-cache UV_PYTHON_INSTALL_DIR=/var/tmp/cvf-uv-python UV_NO_PROGRESS=1
fails=0
step() { echo; echo "== $1  ($(date -u +%H:%M:%S))"; }
rc_of() { echo "-- $1 exit: $2"; [ "$2" -eq 0 ] || fails=$((fails + 1)); }

step "environment"
uname -srm
grep -E '^(PRETTY_NAME|VERSION_ID)=' /etc/os-release
echo "nproc: $(nproc)"; free -b | head -n 2
ls -l /dev/nvidia* 2>&1 || true; ls -ld /dev/dxg 2>&1 || true
echo "tar sha256: $(sha256sum "$tar_in" | cut -c1-64)  commit: $commit"
echo "wheel sha256: $(sha256sum "$wheel" | cut -c1-64)"
rm -rf "$work"; mkdir -p "$work/src" "$work/tools" "$out/logs"
tar -xf "$tar_in" -C "$work/src"
kit=$work/src/evidence/phase4_cvfgpt2/harness_ci

step "1. uv and the benchmark's environment"
python3 -m venv "$work/uvboot" && "$work/uvboot/bin/pip" install -q "uv==0.12.5"; rc_of "uv install" $?
uv=$work/uvboot/bin/uv; "$uv" --version
python3 "$kit/make_tree.py" "$bench" "$work/src" "$work/tree" "$commit" > "$out/logs/make-tree.log" 2>&1
rc_of "make tree" $?
cd "$work/tree" || exit 1
"$uv" sync > "$out/logs/uv-sync.log" 2>&1; rc_of "uv sync" $?
"$uv" pip install --python .venv/bin/python --no-deps --offline "$wheel" > "$out/logs/numpy.log" 2>&1
rc_of "numpy wheel" $?
.venv/bin/python -c 'import sys, numpy; print(sys.version.split()[0], "numpy", numpy.__version__)'
iproofs() { "$uv" run --no-sync iproofs "$@"; }

step "3. iproofs validate"
iproofs validate systems/cvf-gpt2 > "$out/logs/validate-cvf-gpt2.log" 2>&1; rc=$?
echo "-- 3a validate systems/cvf-gpt2 as committed exit: $rc (expected non-zero: no image is built)"
tail -n 3 "$out/logs/validate-cvf-gpt2.log"
cp systems/cvf-gpt2/system.yaml "$work/system.yaml.committed"
printf 'image: {repository: "unbuilt.invalid/cvf-gpt2", digest: "sha256:%064d"}\n' 0 >> systems/cvf-gpt2/system.yaml
iproofs validate > "$out/logs/validate-tree-placeholder-image.log" 2>&1
rc_of "3b validate the whole tree, cvf-gpt2 with a placeholder image (scratch tree only)" $?
tail -n 3 "$out/logs/validate-tree-placeholder-image.log"
cp systems/cvf-gpt2/claim.yaml "$work/claim.yaml.committed"
sed -i 's/^availability: "research"$/availability: "not-an-availability"/' systems/cvf-gpt2/claim.yaml
iproofs validate > "$out/logs/validate-positive-control.log" 2>&1; rc=$?
echo "-- 3e positive control (claim.yaml availability corrupted) exit: $rc (must be non-zero)"
[ "$rc" -ne 0 ] || fails=$((fails + 1))
grep -m 3 "claim.yaml" "$out/logs/validate-positive-control.log"
cp "$work/claim.yaml.committed" systems/cvf-gpt2/claim.yaml
cp "$work/system.yaml.committed" systems/cvf-gpt2/system.yaml
iproofs validate systems/cvf-gpt2-ci > "$out/logs/validate-cvf-gpt2-ci.log" 2>&1; rc_of "3c validate the twin" $?
tail -n 3 "$out/logs/validate-cvf-gpt2-ci.log"
iproofs validate workloads/cvf-tiny-ci.yaml > "$out/logs/validate-cvf-tiny-ci.log" 2>&1
rc_of "3d validate the twin's workload" $?
tail -n 3 "$out/logs/validate-cvf-tiny-ci.log"
cp levels/L1.yaml "$work/L1.yaml.committed"; cp workloads/l1-gpt2-p512-o512.yaml "$work/workload.committed"
sed -i 's/deepprove: "l1-gpt2-p512-o512"/cvf-gpt2: "l1-gpt2-p512-o512", &/' levels/L1.yaml
printf '  cvf-gpt2:\n    model_change: "one int8 code of one h.0.attn.c_attn weight"\n' >> levels/L1.yaml
sed -i 's/^systems: \["deepprove"/systems: ["cvf-gpt2", "deepprove"/' workloads/l1-gpt2-p512-o512.yaml
iproofs level check > "$out/logs/level-check.log" 2>&1; rc_of "3f level check with cvf-gpt2 on the GPT-2 rung" $?
grep -c "cvf-gpt2" levels/L1.yaml workloads/l1-gpt2-p512-o512.yaml
cp "$work/L1.yaml.committed" levels/L1.yaml; cp "$work/workload.committed" workloads/l1-gpt2-p512-o512.yaml

step "4. pytest systems/cvf-gpt2/tests"
"$uv" run --no-sync pytest -q -p no:cacheprovider systems/cvf-gpt2/tests > "$out/logs/pytest.log" 2>&1
rc_of "pytest" $?
tail -n 3 "$out/logs/pytest.log"

step "5. iproofs run --in-process; the perturbed commitment (C3, P1); iproofs controls"
iproofs run --system cvf-gpt2-ci --workload cvf-tiny-ci --profile ci-cpu --repetitions 1 \
  --results "$work/results" --in-process --keep-io > "$out/logs/run.log" 2>&1
rc_of "iproofs run --in-process" $?
tail -n 5 "$out/logs/run.log"
.venv/bin/python "$kit/perturb_twin.py" "$work/results" > "$out/logs/prepare-perturbed.log" 2>&1
rc_of "prepare the perturbed commitment" $?
tail -n 2 "$out/logs/prepare-perturbed.log"
run_dir=$(find "$work/results" -name run.json -printf '%h\n' 2>/dev/null | head -n 1)
echo "run dir: ${run_dir#$work/}"
if [ -n "$run_dir" ]; then
  iproofs controls "$run_dir" > "$out/logs/controls.log" 2>&1; rc_of "iproofs controls" $?
  tail -n 3 "$out/logs/controls.log"
  # each control's outcome against its expected set (RFC-0008); a control that did not pass is a failing step
  .venv/bin/python -I "$kit/controls_summary.py" "$run_dir/controls.json"; rc_of "every applicable control passed" $?
  cp -r "$run_dir" "$work/optional" && rm "$work/optional/controls.json"
  { iproofs controls "$work/optional" --draw-seed && iproofs controls "$work/optional" --only C4,C5,C6,C7,C8; } \
    > "$out/logs/controls-optional.log" 2>&1; rc_of "iproofs controls, C4 to C8" $?
  .venv/bin/python -I "$kit/controls_summary.py" "$work"/optional/controls-part-*.json
  rc_of "every applicable optional control passed" $?
  cp "$work"/optional/controls-part-*.json "$out/controls-optional.json"
  # small files only (GNU find rounds -size up to whole units: -1M would match empty files alone)
  mkdir -p "$out/run" "$out/perturbed"
  (cd "$run_dir" && find . -maxdepth 2 -type f \( -name '*.json' -o -name '*.jsonl' -o -name '*.txt' \) \
    -size -1024k -exec cp --parents {} "$out/run/" \;)
  find "$work/results" -path '*/_controls/*' -name perturbed.json -exec cp {} "$out/perturbed/" \;
else
  rc_of "iproofs controls (no run dir)" 1
fi

step "6. verify without weights, traced"
cp "$work/src/packages/zk-research/bridge/opentrace.c" "$work/tools/"
gcc -O2 -Wall -Wextra -o "$work/tools/opentrace" "$work/tools/opentrace.c"; rc_of "gcc opentrace" $?
echo "opentrace.c sha256: $(sha256sum "$work/tools/opentrace.c" | cut -c1-64)"
.venv/bin/python "$kit/trace_verify.py" "$work/tree/systems/cvf-gpt2" "$work/trace" "$work/tools/opentrace" \
  "$out/trace_verify.json"; rc_of "trace verify" $?

echo; echo "== $fails failing step(s)"
[ "$fails" -eq 0 ]
