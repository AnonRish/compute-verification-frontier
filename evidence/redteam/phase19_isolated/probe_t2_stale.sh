#!/usr/bin/env bash
# Stale-binary probe: put a gross fault in the CUDA walk kernel of a git-tracked copy, commit it, run run_sim.py unchanged.
set -u
SRC=$(cd "$(dirname "$0")/../../../benchmarks/verification_arena" && pwd)
SIM=$HOME/cvf-phase19/data_cache/sim
W=$HOME/rt19/stale
rm -rf "$W"; mkdir -p "$W/benchmarks"; cp -r "$SRC" "$W/benchmarks/"
cd "$W"
git init -q . && git -c user.name=rt -c user.email=rt@localhost add -A && git -c user.name=rt -c user.email=rt@localhost commit -qm base
K=benchmarks/verification_arena/kernels/cvf_arena_cuda.cu
sed -i 's/for (int o = 16; o > 0; o >>= 1) {/for (int o = 8; o > 0; o >>= 1) {/' "$K"
git diff --stat; git diff | grep -E '^[-+] ' | head -4
git -c user.name=rt -c user.email=rt@localhost commit -qam "fault: walk butterfly skips distance 16"
echo "HEAD=$(git rev-parse HEAD) status=[$(git status --porcelain | wc -l) dirty paths]"
stat -c '%y %n' "$SIM/emulator_check" "$SIM/ops_check"
timeout 900 python3 benchmarks/verification_arena/sim/run_sim.py --dir "$SIM" --out "$HOME/rt19/stale_run.json" > "$HOME/rt19/stale_run.log" 2>&1
echo "run_sim exit=$?"
cat "$HOME/rt19/stale_run.log"
python3 - <<'EOF'
import json, os
d = json.load(open(os.path.expanduser("~/rt19/stale_run.json")))
print("commit:", d.get("commit"), "tree:", d.get("tree"), "all_as_expected:", d.get("all_as_expected"))
EOF
stat -c '%y %n' "$SIM/emulator_check" "$SIM/ops_check"
