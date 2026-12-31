# The toolchains the four CI workflows install, in one image, for `make verify`. Like CI, `make verify` still uses
# the network: it fetches Mathlib's build cache (`lake exe cache get`) and the pinned arena cheater.
#
#   docker build -t cvf-verify .                 # or: make docker-build
#   docker run --rm cvf-verify make verify       # or: make docker-verify
#   docker run --rm -it cvf-verify bash          # a shell with every tool on PATH
#
# Pins match the workflows: Ubuntu 24.04 (ubuntu-latest), Python 3.12, Rust 1.100.0, oss-cad-suite 2026-12-04 by
# SHA-256, KiCad 9 from the KiCad project's PPA, OpenSCAD from Ubuntu, Lean through elan (each package's
# lean-toolchain file picks the version). No GPU and no CUDA: the h200-* targets run on the GPU box, not here.
FROM ubuntu:24.04

ARG DEBIAN_FRONTEND=noninteractive
ARG OSS_CAD_SUITE_URL=https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-12-04/oss-cad-suite-linux-x64-20261204.tgz
ARG OSS_CAD_SUITE_SHA256=264161fdcdbefe7b6d8decb1152d89803fc4d5219ca766b839954f8823564c69
ARG RUST_TOOLCHAIN=1.100.0

RUN apt-get update -q \
 && apt-get install -y -q --no-install-recommends \
      bash ca-certificates curl git make gcc g++ libc6-dev pkg-config xz-utils \
      python3 python3-venv python3-dev \
      clang llvm libbpf-dev \
      software-properties-common gpg-agent openscad \
 && add-apt-repository -y ppa:kicad/kicad-9.0-releases \
 && apt-get update -q \
 && apt-get install -y -q --no-install-recommends kicad \
 && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL --retry 3 -o /tmp/oss-cad-suite.tgz "$OSS_CAD_SUITE_URL" \
 && echo "$OSS_CAD_SUITE_SHA256  /tmp/oss-cad-suite.tgz" | sha256sum -c - \
 && tar -xzf /tmp/oss-cad-suite.tgz -C /opt \
 && rm /tmp/oss-cad-suite.tgz

ENV RUSTUP_HOME=/opt/rustup CARGO_HOME=/opt/cargo ELAN_HOME=/opt/elan
RUN curl -sSfL https://sh.rustup.rs | sh -s -- -y --no-modify-path --profile minimal \
      --default-toolchain "$RUST_TOOLCHAIN" --component rustfmt,clippy \
 && curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh \
      | sh -s -- -y --no-modify-path --default-toolchain none

# The venv comes first on PATH so that oss-cad-suite's bundled Python never shadows it.
RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:/opt/cargo/bin:/opt/elan/bin:$PATH:/opt/oss-cad-suite/bin

WORKDIR /work
COPY . /work

# cpu-checks.yml's packages, CPU torch for the arena tests, and packages/silicon with silicon-formal.yml's pins.
RUN pip install --no-cache-dir -q numpy cryptography pytest "jsonschema>=4.21" pyyaml py_ecc \
 && pip install --no-cache-dir -q torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -q -e packages/silicon \
      "pyslang==12.1.0" "z3-solver==5.3.2.0" "pytest>=8" "mypy>=1.10" "ruff>=0.5" "networkx>=3"

# The Lean toolchains the three lean-toolchain files name, and the crates the silicon gates build with --offline.
RUN for d in packages/zk-research packages/zk-research/real packages/silicon/formal/contracts; do \
      (cd "$d" && elan toolchain install "$(cat lean-toolchain)"); done \
 && for c in firmware/flexheg tools/gatesim tools/zk_vcad; do (cd "packages/silicon/$c" && cargo fetch); done

CMD ["make", "help"]
