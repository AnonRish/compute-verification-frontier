#!/usr/bin/env bash
# Probe WSL2 toolchain for STEP 4.0. Prints KEY<TAB>value lines.
export PATH="$HOME/oss-cad-suite/bin:$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.elan/bin:$PATH"
echo "dir_oss_cad_suite	$(ls -d ~/oss-cad-suite 2>&1)"
echo "dir_venv	$(ls -d ~/cvf-wsl-venv 2>&1)"
for t in sby yosys z3 iverilog verilator clang llc bpftool gcc g++ make cargo rustc lean lake python3 nvidia-smi nvcc modal; do
  p=$(command -v "$t")
  if [ -n "$p" ]; then
    case "$t" in
      iverilog) v=$(iverilog -V 2>&1 | head -1) ;;
      bpftool) v=$(bpftool version 2>&1 | head -1) ;;
      *) v=$("$t" --version 2>&1 | head -1) ;;
    esac
    echo "FOUND	$t	$p	$v"
  else
    echo "MISSING	$t"
  fi
done
echo "venv_pytest	$(~/cvf-wsl-venv/bin/pytest --version 2>&1 | head -1)"
echo "venv_python	$(~/cvf-wsl-venv/bin/python --version 2>&1)"
echo "venv_numpy	$(~/cvf-wsl-venv/bin/python -c 'import numpy;print(numpy.__version__)' 2>&1 | tail -1)"
echo "venv_torch	$(~/cvf-wsl-venv/bin/python -c 'import torch;print(torch.__version__, torch.cuda.is_available())' 2>&1 | tail -1)"
echo "venv_jsonschema	$(~/cvf-wsl-venv/bin/python -c 'import importlib.metadata as m;print(m.version("jsonschema"))' 2>&1 | tail -1)"
echo "kernel	$(uname -r)"
. /etc/os-release; echo "release	$PRETTY_NAME"
echo "nproc	$(nproc)"
echo "mem	$(free -m | awk '/Mem:/{print $2" MiB total, "$7" MiB avail"}')"
echo "dev_nvidia	$(ls /dev/nvidia* 2>&1 | head -1)"
echo "dev_dxg	$(ls /dev/dxg 2>&1)"
