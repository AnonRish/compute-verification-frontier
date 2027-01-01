#!/usr/bin/env bash
# Phase 19, step 4. Runs inside WSL, in a clone of its own at Part A's commit: the emulator, the cycle count, the prediction.
#   bash run19.sh COMMIT OUT        COMMIT: Part A's full number. OUT: a folder of the Windows clone, for results and logs.
# Give the same command again after a stop.
set -euo pipefail
A=$1; mkdir -p "$2"; OUT=$(cd "$2" && pwd)
R=${CVF19_DIR:-$HOME/cvf-phase19}; URL=${CVF19_URL:-https://github.com/AnonRish/compute-verification-frontier}
E=evidence/benchmarks/verification_arena; S=benchmarks/verification_arena/sim
[ -d "$R/.git" ] || git clone -q "$URL" "$R"
cd "$R"; git fetch -q origin; git checkout -q --detach "$A"
[ "$(git rev-parse HEAD)" = "$A" ] || { echo "STOP: not at $A"; exit 1; }
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "STOP: $R has changes"; exit 1; }
mkdir -p "$E/logs"
rm -f "$E"/sim.run1.json "$E"/cycles.run1.json "$E"/h100_prediction.md "$E"/h100_prediction.json      # only this clone's own files
echo "== setup"; JOBS=${JOBS:-4} bash "$S/setup_sim.sh" 2>&1 | tee "$E/logs/sim_setup.run1.log"
source data_cache/sim/paths.sh
echo "== emulator"; python3 "$S/run_sim.py" --time --out "$E/sim.run1.json" 2>&1 | tee "$E/logs/sim.run1.log"
T="$E/rehearsal_redteam_20261225T072109Z/device.json"
echo "== cycles"; python3 "$S/cycles.py" --cuda "$CU" --out "$E/cycles.run1.json" --device "$T" --device "$E/rehearsal_redteam_20261225T165627Z/device.json" 2>&1 | tee -a "$E/logs/sim.run1.log"
echo "== prediction"; python3 "$S/predict.py" --cycles "$E/cycles.run1.json" --sim "$E/sim.run1.json" --t4 "$T" --out "$E/h100_prediction.md"
# The paths in the logs name this machine's user: leave them out.
sed -i "s#$HOME#~#g" "$E/logs/sim_setup.run1.log" "$E/logs/sim.run1.log"
cp "$E/sim.run1.json" "$E/cycles.run1.json" "$E/h100_prediction.md" "$E/h100_prediction.json" "$OUT/"
mkdir -p "$OUT/logs"; cp "$E/logs/sim_setup.run1.log" "$E/logs/sim.run1.log" "$OUT/logs/"
grep -l "$HOME\|/mnt/c/Users" "$OUT"/*.json "$OUT"/*.md "$OUT"/logs/* && { echo "STOP: a path with the user's name is left"; exit 1; } || true
echo "PHASE 19 RUN: DONE"
