#!/usr/bin/env bash
# Gets and builds what the emulator checks need, on a Linux machine or WSL without a GPU. Everything goes into one folder
# (default: data_cache/sim, which git ignores). Run it again after a stop: finished parts are not repeated.
#   bash benchmarks/verification_arena/sim/setup_sim.sh [FOLDER]
# Needs these system packages (Ubuntu names): g++ cmake git flex bison xutils-dev zlib1g-dev libzstd-dev libgl-dev libglu1-mesa-dev python3-venv python3-dev
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../../.." && pwd)
DIR=${1:-$ROOT/data_cache/sim}; mkdir -p "$DIR"; DIR=$(cd "$DIR" && pwd)
ACCEL_SHA=7ba54ded60c4ba0083410c37d22d719166acd6dc      # accel-sim/accel-sim-framework, 2026-10-27
GPGPU_SHA=4195dd4f229cbf03f4f38c49139ae94d01d23f03      # accel-sim/gpgpu-sim_distribution, 2026-10-27
PYBIND_SHA=d03662f0984f652b60e7ddce53d3868002275197     # pybind11 v3.0.4
for t in g++ cmake git flex bison makedepend python3; do
    command -v "$t" >/dev/null || { echo "REFUSE: $t is missing (see the list of packages at the top of this file)"; exit 3; }
done
if [ ! -x "$DIR/venv/bin/python" ]; then python3 -m venv "$DIR/venv"; fi
"$DIR/venv/bin/pip" install -q "cuda-toolkit[nvcc,cuobjdump,nvdisasm,profiler]==13.2.2" pyyaml psutil
CU=$("$DIR/venv/bin/python" -c "import site,os; print(os.path.join(site.getsitepackages()[0],'nvidia','cu13'))")
for l in cudart; do [ -e "$CU/lib/lib$l.so" ] || ln -s "lib$l.so.13" "$CU/lib/lib$l.so"; done
[ -e "$CU/lib64" ] || ln -s lib "$CU/lib64"
fetch() {  # URL SHA FOLDER: exactly that commit
    [ -d "$3/.git" ] && [ "$(git -C "$3" rev-parse HEAD 2>/dev/null)" = "$2" ] && return
    rm -rf "$3"; git init -q "$3"; git -C "$3" fetch -q --depth 1 "$1" "$2"; git -C "$3" checkout -q FETCH_HEAD
}
fetch https://github.com/accel-sim/accel-sim-framework "$ACCEL_SHA" "$DIR/accel-sim"
fetch https://github.com/accel-sim/gpgpu-sim_distribution "$GPGPU_SHA" "$DIR/accel-sim/gpu-simulator/gpgpu-sim"
fetch https://github.com/pybind/pybind11 "$PYBIND_SHA" "$DIR/accel-sim/gpu-simulator/extern/pybind11"
G=$DIR/accel-sim/gpu-simulator/gpgpu-sim
git -C "$G" apply --check --reverse "$HERE/accel_sim.patch" 2>/dev/null || { git -C "$G" checkout -q -- . && git -C "$G" apply "$HERE/accel_sim.patch"; }  # an older patch goes first
export CUDA_INSTALL_PATH=$CU PATH="$CU/bin:$DIR/venv/bin:$PATH"; unset PS1
set +eu; source "$DIR/accel-sim/gpu-simulator/setup_environment.sh" > "$DIR/environment.log" 2>&1; set -eu
cmake -S "$DIR/accel-sim/gpu-simulator" -B "$DIR/accel-sim/gpu-simulator/build" > "$DIR/build.log" 2>&1
cmake --build "$DIR/accel-sim/gpu-simulator/build" -j"${JOBS:-4}" >> "$DIR/build.log" 2>&1
cmake --install "$DIR/accel-sim/gpu-simulator/build" >> "$DIR/build.log" 2>&1
LIB=$(dirname "$(find "$G/lib" -name libcudart.so -type f | head -1)")
ln -sfn libcudart.so "$LIB/libcudart.so.13"
g++ -shared -fPIC -O2 "$HERE/cuda13_shim.cpp" -o "$DIR/libcuda13_shim.so"
K=$ROOT/benchmarks/verification_arena/kernels
for p in emulator_check ops_check; do
    "$CU/bin/nvcc" -std=c++17 -O3 -arch=sm_75 -cudart=shared -I"$K" "$HERE/$p.cu" -o "$DIR/$p" -L"$CU/lib"
done
printf 'CU=%q\nLIB=%q\nG=%q\n' "$CU" "$LIB" "$G" > "$DIR/paths.sh"
echo "ready: $DIR"
