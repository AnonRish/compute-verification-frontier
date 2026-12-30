#!/usr/bin/env bash
# One command on ONE rented NVIDIA GPU machine: a fresh Ubuntu with NVIDIA's driver (580 or newer), internet and sudo.
# Installs what the two kits below need, runs them one after the other and packs their run folders to copy home.
# NOT RUN on a rented machine yet [GPU_REQUIRED_UNRUN].
#
#   git clone https://github.com/AnonRish/compute-verification-frontier && cd compute-verification-frontier
#   nohup bash scripts/run_rented_gpu.sh > ~/run.log 2>&1 < /dev/null &       # goes on when the connection drops
#   tail -f ~/run.log
#
#   memory   benchmarks/verification_arena/redteam/run_h200_redteam.sh: label times, the deadline rule, the bulk check
#   tpow     scripts/run_lucid_studio.sh --gpus 1 --allow-cc-off --joint: Lucid's TPoW-v1 harness with their solver
#            untouched, then that solver and the bulk check on this GPU at the same time
#
# Options:
#   --rehearsal   any NVIDIA GPU, such as a free Colab T4: finds faults in this script, and nothing in it is a result
#   --hours N     switch the machine off N hours from now whatever happens, and 20 minutes after the last kit, so that
#                 it can't use up a credit (default 2; 0 for never; a rehearsal never does). Its disk stays
#   --again       repeat a kit that has already finished on this machine
#
# Start it again if the machine was stopped in the middle: what is installed stays, a finished kit is not repeated, and
# the folder of the one that was cut off is closed and kept. Exit 3: this machine does not fit, with the reason. Exit 0:
# the kits ran; the log names every step that failed. The memory kit's redteam step fails wherever no answer deadline can
# work (README.md there, Phase 12), so expect that one.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REHEARSAL=0; HOURS=2; AGAIN=0
while [ $# -gt 0 ]; do
  case "$1" in
    --rehearsal) REHEARSAL=1 ;;
    --hours) [ $# -ge 2 ] || { echo "--hours needs a number" >&2; exit 2; }; HOURS="$2"; shift ;;
    --again) AGAIN=1 ;;
    -h|--help) awk 'NR > 1 { if (!/^#/) exit; sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
    *) echo "unknown option: $1 (try --help)" >&2; exit 2 ;;
  esac
  shift
done
case "$HOURS" in ''|*[!0-9]*) echo "--hours needs a whole number (got '$HOURS')" >&2; exit 2 ;; esac

STATE="$HOME/cvf-rented"; ENV="$STATE/env"; UV="$STATE/boot/bin/uv"
say() { echo "== $(date -u +%H:%M:%S) $*"; }
refuse() { echo "REFUSE: $*"; exit 3; }
retry() { local i; for i in 1 2 3; do "$@" && return 0; [ "$i" = 3 ] || sleep 20; done; return 1; }

# ---- does this machine fit? Asked before anything is installed.
command -v nvidia-smi >/dev/null 2>&1 || refuse "nvidia-smi not found: choose an image with NVIDIA's driver"
GPU="$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"
DRIVER="$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)"
case "$GPU" in
  *H100*) SKU=h100 ;; *H200*) SKU=h200 ;; *B200*) SKU=b200 ;; *B300*) SKU=b300 ;;
  *) [ "$REHEARSAL" = 1 ] || refuse "GPU is '$GPU', not an H100, H200, B200 or B300 (--rehearsal allows any)" ;;
esac
KIT_ARGS=(); if [ "$REHEARSAL" = 1 ]; then SKU=rehearsal; HOURS=0; KIT_ARGS=(--rehearsal); fi
[ "${DRIVER%%.*}" -ge 580 ] 2>/dev/null || refuse "driver '$DRIVER': CUDA 13 needs 580 or newer, so choose an image with CUDA 13"
if [ "$(id -u)" = 0 ]; then as_root() { "$@"; }
elif sudo -n true 2>/dev/null; then as_root() { sudo -n "$@"; }
else refuse "installing needs root, or sudo without a password"; fi
mkdir -p "$STATE"
exec 9> "$STATE/lock"; flock -n 9 || refuse "it is already running here: tail -f the log of the first one"
[ -f "$STATE/ready" ] || [ "$(df --output=avail -BG "$HOME" | tail -1 | tr -dc 0-9)" -ge 30 ] || refuse "less than 30 GB free in $HOME"
say "$GPU, driver $DRIVER, $(nproc) cores, $(awk '/MemTotal/ { printf "%.0f", $2 / 1e6 }' /proc/meminfo) GB of memory, commit $(git -C "$ROOT" rev-parse --short HEAD)"
switch_off_in() {                                             # minutes; the disk stays, and so do the results on it
  if [ "$HOURS" = 0 ]; then return 0; fi
  if as_root shutdown -h "+$1" >/dev/null 2>&1; then say "this machine switches itself off in $1 minutes (sudo shutdown -c stops that)"
  else say "could not set the switch-off timer: watch the time yourself"; fi
}
switch_off_in "$((60 * HOURS))"

# ---- install, once per machine
unset "${!UV_@}" PYTHONPATH                                   # a notebook's own settings would send the packages elsewhere
if [ ! -f "$STATE/packages" ]; then
  say "system packages"
  if command -v cloud-init >/dev/null 2>&1; then timeout 600 cloud-init status --wait >/dev/null 2>&1 || true; fi     # first boot
  # shellcheck disable=SC2016
  retry as_root env DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a sh -c '
    apt-get -qq -o DPkg::Lock::Timeout=300 update &&
    apt-get -qq -y -o DPkg::Lock::Timeout=300 install --no-install-recommends "$@" > /dev/null' sh \
    g++ git curl ca-certificates jq bubblewrap util-linux python3-venv || refuse "apt-get could not install the packages"
  touch "$STATE/packages"
fi
if [ ! -f "$STATE/ready" ]; then
  say "Python 3.14, PyTorch 2.15.0 and the CUDA 13.2.2 compiler, in $STATE"
  get_uv() { { python3 -m venv "$STATE/boot" >/dev/null 2>&1 && "$STATE/boot/bin/pip" install -q uv; } || python3 -m pip install -q --upgrade --target "$STATE/boot" uv; }
  [ -x "$UV" ] || retry get_uv || refuse "could not install uv"
  retry "$UV" venv -q --clear --managed-python --python 3.14 "$ENV" || refuse "could not install Python 3.14"
  retry "$UV" pip install -q --python "$ENV/bin/python" torch==2.15.0 "cuda-toolkit[nvcc]==13.2.2" numpy pytest setuptools cryptography \
    || refuse "could not install the Python packages"
  touch "$STATE/ready"
fi
if [ ! -x "$HOME/.cargo/bin/rustup" ]; then                    # Lucid's setup.sh would fetch it too, but only once
  # shellcheck disable=SC2016
  retry sh -c 's="$(curl --proto "=https" --tlsv1.2 -sSf https://sh.rustup.rs)" && printf "%s" "$s" | sh -s -- -q -y --profile minimal --default-toolchain none' \
    >/dev/null || say "could not install Rust: the tpow kit will fail at its setup step"
fi
# shellcheck disable=SC1091
. "$ENV/bin/activate"
CUDA_HOME="$(python -c 'import site; print(site.getsitepackages()[0])')/nvidia/cu13"; export CUDA_HOME
for l in cudart cublas cublasLt; do ln -sfn "lib$l.so.13" "$CUDA_HOME/lib/lib$l.so"; done; ln -sfn lib "$CUDA_HOME/lib64"
export PATH="$CUDA_HOME/bin:$PATH"
if ! bwrap --unshare-all --ro-bind / / true 2>/dev/null && [ -d /etc/apparmor.d ]; then
  say "allowing bubblewrap its sandbox, which Ubuntu 24.04 blocks (the profile of Lucid's docs/RUNNER-HARDENING.md, section 6)"
  printf '%s\n' 'abi <abi/4.0>,' 'include <tunables/global>' 'profile bwrap /usr/bin/bwrap flags=(unconfined) {' '  userns,' \
    '  include if exists <local/bwrap>' '}' | as_root tee /etc/apparmor.d/bwrap > /dev/null
  as_root apparmor_parser -r /etc/apparmor.d/bwrap || true
fi
bwrap --unshare-all --ro-bind / / true 2>/dev/null || say "bubblewrap does not work here: Lucid's own tracks will refuse to run"
as_root systemctl --no-block stop apt-daily.timer apt-daily-upgrade.timer unattended-upgrades.service >/dev/null 2>&1 || true
                                                              # or an update could swap the driver in the middle of a run
as_root nvidia-smi -pm 1 >/dev/null 2>&1 || true              # keep the driver loaded: steadier timings
python - <<'PY' || refuse "PyTorch can't use this GPU (the reason is above)"
import torch
x = torch.ones(2048, 2048, device="cuda")
assert (x @ x).unique().tolist() == [2048.0]
free, total = torch.cuda.mem_get_info()
print(f"PyTorch {torch.__version__} on {torch.cuda.get_device_name(0)}: {free / 1e9:.1f} of {total / 1e9:.1f} GB free")
PY

# ---- run
RESULTS="$HOME/cvf-results-$SKU.tar.gz"
new_runs() {                                                  # the run folders that git does not have yet
  local d
  for d in evidence/benchmarks/verification_arena/*_redteam_2*/ evidence/phase8_lucid/runs/*/; do
    if [ -d "$d" ] && [ -z "$(git ls-files -- "$d")" ]; then echo "$d"; fi
  done
}
pack() {
  local d list=()
  for d in $(new_runs); do
    if [ ! -f "$d/MANIFEST.sha256" ]; then                    # cut off before its last step: take the GPU's IDs out here
      echo "This run was cut off. The folder is closed as it was found, utc=$(date -u +%FT%TZ)." > "$d/INTERRUPTED.txt"
      python -I packages/contracts/cvf_contracts/redact.py "$d" "$ROOT" > "$d/redact.log" 2>&1 || true
      ( cd "$d" && find . -type f ! -name MANIFEST.sha256 -print0 | sort -z | xargs -0 sha256sum > MANIFEST.sha256 )
    fi
    list+=("$d")
  done
  [ "${#list[@]}" -gt 0 ] || return 0
  tar -czf "$RESULTS.part" "${list[@]}" && mv "$RESULTS.part" "$RESULTS"
  say "packed ${#list[@]} run folder(s) in $RESULTS"
}
kit() {                                                       # kit NAME COMMAND...
  local name="$1" rc=0; shift
  if [ -f "$STATE/$name.exit" ] && [ "$AGAIN" = 0 ]; then
    say "$name: finished here before, exit $(cat "$STATE/$name.exit") (--again repeats it)"; return 0
  fi
  say "$name: starts"; touch "$STATE/started"
  timeout -k 60 5400 "$@" < /dev/null || rc=$?
  echo "$rc" > "$STATE/$name.exit"
  say "$name: exit $rc"
  local d
  for d in $(new_runs); do
    if [ "$d/steps.jsonl" -nt "$STATE/started" ]; then
      sed -n 's/.*"step": "\([^"]*\)", "exit": \([1-9][0-9]*\).*/   step \1 failed, exit \2/p' "$d/steps.jsonl"
    fi
  done
  pack
}
cd "$ROOT"
pack
kit memory bash benchmarks/verification_arena/redteam/run_h200_redteam.sh "${KIT_ARGS[@]}"
kit tpow bash scripts/run_lucid_studio.sh --gpus 1 --allow-cc-off --joint "$(new_runs | grep _redteam_ | tail -1)bulk.json" \
  --out "evidence/phase8_lucid/runs/studio-$(date -u +%Y%m%dT%H%M%SZ)-$SKU" "${KIT_ARGS[@]}"
switch_off_in 20
say "done. Copy $RESULTS home now, and only then delete the machine and its disk. If it has switched itself off, start it again to copy."
