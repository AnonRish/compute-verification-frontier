#!/usr/bin/env bash
# Phase 2C T1d: diff the honest-example stdout of the stock cp_verify against one variant build.
#   bash honest_stdout_diff.sh /var/tmp/cvf-phase2c/<variant>/cp_verify.<variant>
set -u
EX=/var/tmp/cvf-bridge/FlashProve/examples/accepted-proof
STOCK=/var/tmp/cvf-bridge/bin-x/cp_verify
VAR=$1
ID=$(cat "$EX/ID.txt")
"$STOCK" "$EX/config" "$EX/ivk" "$EX/example.req" "$EX/example.y" "$EX/example.proof" -id "$ID" -q > /tmp/p2c_stock.out 2>/dev/null
echo "stock exit=$?"
"$VAR" "$EX/config" "$EX/ivk" "$EX/example.req" "$EX/example.y" "$EX/example.proof" -id "$ID" -q > /tmp/p2c_var.out 2>/tmp/p2c_var.err
echo "variant exit=$?"
echo "--- diff stock vs variant (stdout) ---"
diff /tmp/p2c_stock.out /tmp/p2c_var.out
echo "--- variant stderr tail ---"
tail -5 /tmp/p2c_var.err
