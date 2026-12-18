# Makefile check in WSL Ubuntu, one target at a time, from a fresh clone.
# Usage: bash -l wsl_make.sh <commit> <repo> <outdir>   (<repo>: the repository to clone, a path or URL)
set -u
C="$1"; SRC="$2"; OUT="$3/p7_wsl_make_$C"
source ~/cvf-wsl-venv/bin/activate; source ~/.cargo/env; export PATH=$HOME/oss-cad-suite/bin:$PATH
MK=$HOME/.local/make/usr/bin/make
rm -rf "$OUT" ~/cvf-p7; mkdir -p "$OUT"
git -c safe.directory='*' clone -q "$SRC" ~/cvf-p7 || exit 2
cd ~/cvf-p7 && git checkout -q "$C" || exit 2
{
  echo "commit $(git rev-parse HEAD)"; echo "status_lines_before $(git status --porcelain | wc -l)"
  $MK --version | head -1; python --version; cargo --version; clang --version | head -1
  python -c "import torch; print('torch', torch.__version__)" 2>&1 | tail -1
  for t in lake bpftool openscad kicad-cli yosys sby; do printf '%s: %s\n' "$t" "$(command -v $t || echo absent)"; done
  echo "uname $(uname -sr)"; date -u +%Y-%m-%dT%H:%M:%SZ
} > "$OUT/header.txt" 2>&1
run() { local name="$1"; shift; local t0=$SECONDS; "$@" > "$OUT/$name.log" 2>&1; local rc=$?; echo "### exit=$rc wall_s=$((SECONDS-t0))" >> "$OUT/$name.log"; echo "$name $rc $((SECONDS-t0))" | tee -a "$OUT/targets.txt"; }
run help            $MK PYTHON=python help
run dry_verify      $MK -n PYTHON=python verify
run freeze          $MK PYTHON=python freeze
run cpu             $MK PYTHON=python cpu
run rust            $MK PYTHON=python rust
run ebpf            $MK PYTHON=python ebpf
run lean_core       $MK PYTHON=python lean-core
run regressions     $MK PYTHON=python regressions
run oracle          $MK PYTHON=python oracle
run figures         $MK PYTHON=python figures
run h200_preflight  $MK PYTHON=python h200-preflight
echo "status_lines_after $(git status --porcelain | wc -l)" >> "$OUT/header.txt"
git status --porcelain > "$OUT/status_after.txt"
echo DONE
