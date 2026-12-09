#!/usr/bin/env bash
# STEP 4.2 WSL tool setup (logged). Installs only tooling; touches no repository source.
#   - rustup + Rust 1.100.0 (same version as the Windows host cargo) with clippy and rustfmt
#   - the silicon package's pinned Python deps into ~/cvf-wsl-venv (pyslang==12.1.0, z3-solver==5.3.2.0)
#     and its dev extra (mypy, ruff, networkx)
# Usage: bash wsl_setup.sh <logdir>
set -u
LOG="$1/setup.log"; mkdir -p "$1"
exec >"$LOG" 2>&1
echo "start_utc: $(date -u +%FT%TZ)"
echo "== rustup"
if [ ! -x "$HOME/.cargo/bin/rustup" ]; then
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs -o /tmp/rustup-init.sh
  sha256sum /tmp/rustup-init.sh
  sh /tmp/rustup-init.sh -y --profile minimal --default-toolchain 1.100.0 --no-modify-path
  echo "rustup-init exit=$?"
fi
"$HOME/.cargo/bin/rustup" component add clippy rustfmt --toolchain 1.100.0; echo "components exit=$?"
"$HOME/.cargo/bin/cargo" --version; "$HOME/.cargo/bin/rustc" --version
echo "== pip"
~/cvf-wsl-venv/bin/python -m pip install --disable-pip-version-check "pyslang==12.1.0" "z3-solver==5.3.2.0" "mypy>=1.10" "ruff>=0.5" "networkx>=3"
echo "pip exit=$?"
~/cvf-wsl-venv/bin/python -m pip freeze
echo "end_utc: $(date -u +%FT%TZ)"
