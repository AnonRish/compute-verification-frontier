#!/usr/bin/env bash
# STEP 4.4: stage Linux compiled binaries (+ usage text) for the black-box export.
# Usage: bash export_blackbox_wsl.sh <stage_dir>
set -u
S="$1"; rm -rf "$S"; mkdir -p "$S"
cp /var/tmp/cvf-bridge/bin-x/cp_verify "$S/cp_verify"
for b in firmware/flexheg/target/release/flexheg-sim tools/zk_vcad/target/release/zk-vcad tools/gatesim/target/release/gatesim; do
  cp "/var/tmp/cvf-p4/src/packages/silicon/$b" "$S/"
done
mkdir -p "$S/cp_verify_examples"
cp -r /var/tmp/cvf-bridge/FlashProve/examples/accepted-proof /var/tmp/cvf-bridge/FlashProve/examples/rejected-proofs "$S/cp_verify_examples/"
for n in cp_verify flexheg-sim zk-vcad gatesim; do
  { echo "\$ $n --help"; timeout 20 "$S/$n" --help 2>&1; echo "(exit $?)"; echo "\$ $n"; timeout 20 "$S/$n" </dev/null 2>&1 | head -40; echo "(exit ${PIPESTATUS[0]})"; } >"$S/$n.usage.txt"
done
sha256sum "$S"/* 2>/dev/null
