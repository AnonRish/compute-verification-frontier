#!/usr/bin/env bash
# STEP 4.2: Lean toolchain pinned by packages/silicon/formal/contracts/lean-toolchain (v4.33.1) for the
# gate-2 `lean_contracts` check. Uses elan with ELAN_HOME=/var/tmp/cvf-elan (provisioned in Phase 2C / Step 4.1);
# installs elan there only if no elan binary is found. Logged; touches no repository source.
set -u
LOG="$1/setup_lean.log"; mkdir -p "$1"; exec >"$LOG" 2>&1
echo "start_utc: $(date -u +%FT%TZ)"
export ELAN_HOME=/var/tmp/cvf-elan
ELAN=$(command -v elan || ls "$ELAN_HOME"/bin/elan ~/.elan/bin/elan 2>/dev/null | head -1)
echo "elan_found: ${ELAN:-none}"
if [ -z "$ELAN" ]; then
  sh "$ELAN_HOME/elan-init.sh" -y --no-modify-path --default-toolchain none; echo "elan-init exit=$?"
  ELAN="$ELAN_HOME/bin/elan"
fi
"$ELAN" --version
"$ELAN" toolchain install leanprover/lean4:v4.33.1; echo "toolchain install exit=$?"
"$ELAN" toolchain list
ls "$ELAN_HOME/bin"
"$ELAN_HOME/bin/lake" +leanprover/lean4:v4.33.1 --version
echo "end_utc: $(date -u +%FT%TZ)"
