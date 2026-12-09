#!/usr/bin/env bash
# Step 4.4 blue fix: the full packages/pilot pytest suite inside WSL Ubuntu (POSIX-only tests included), on a
# `git archive` snapshot unpacked under /var/tmp (never on /mnt/c).
# Usage: bash wsl_pytest.sh <snapshot.tar> <commit>
set -u
TAR="$1"; COMMIT="$2"
SNAP="/var/tmp/cvf-bluefix-$COMMIT"
PY="$HOME/cvf-wsl-venv/bin/python"
rm -rf "$SNAP"; mkdir -p "$SNAP"
tar -xf "$TAR" -C "$SNAP"
echo "snapshot_commit: $COMMIT (git archive, unpacked under $SNAP)"
echo "snapshot_sha256: $(sha256sum "$TAR" | cut -d' ' -f1)"
echo "host: $(uname -srm); $(. /etc/os-release; echo "$PRETTY_NAME")"
echo "cpu: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | sed 's/^ //')"
echo "python: $($PY --version 2>&1); $($PY -c 'import numpy, torch; print("numpy", numpy.__version__, "torch", torch.__version__)' 2>&1)"
echo "start_utc: $(date -u +%FT%TZ)"
cd "$SNAP/packages/pilot" || exit 2
"$PY" -m pytest -p no:cacheprovider -q -rfEs tests
rc=$?
echo "end_utc: $(date -u +%FT%TZ)"
echo "exit_code: $rc"
exit $rc
