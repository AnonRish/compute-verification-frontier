#!/usr/bin/env bash
# Builds packages/zk-research (Lean) on Linux inside WSL2, from a `git archive` tarball of the
# commit under test, with a private elan in /var/tmp/cvf-elan (nothing in the user's home).
#   bash wsl_lean_build.sh ZK_TAR OUT_DIR
# ZK_TAR: git archive --format=tar -o zk.tar HEAD packages/zk-research   (made on the Windows side)
# Prints the toolchain, the whole lake build output (so a `declaration uses 'sorry'` warning would
# show) and the SHA-256 of the built cvf-lookup.
set -euo pipefail
tar_in=$1
out=$2
export ELAN_HOME=/var/tmp/cvf-elan
export PATH="$ELAN_HOME/bin:/usr/bin:/bin"
if [ ! -x "$ELAN_HOME/bin/elan" ]; then
  mkdir -p "$ELAN_HOME"
  curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh -o "$ELAN_HOME/elan-init.sh"
  echo "elan-init.sh sha256: $(sha256sum "$ELAN_HOME/elan-init.sh" | cut -c1-64)"
  sh "$ELAN_HOME/elan-init.sh" -y --default-toolchain none --no-modify-path
fi
rm -rf "$out"
mkdir -p "$out"
tar -xf "$tar_in" -C "$out"
cd "$out/packages/zk-research"
echo "toolchain file: $(cat lean-toolchain)"
elan --version
lake --version
start=$(date +%s)
set +e
lake build 2>&1
rc=$?
set -e
echo "lake build exit: $rc  wall_s: $(( $(date +%s) - start ))"
[ "$rc" -eq 0 ] || exit "$rc"
lean --version
sha256sum .lake/build/bin/cvf-lookup | cut -c1-64
file .lake/build/bin/cvf-lookup 2>/dev/null || true
ldd .lake/build/bin/cvf-lookup 2>/dev/null || true
