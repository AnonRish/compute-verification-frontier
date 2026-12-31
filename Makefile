# One entry point per check. Each recipe runs the same commands as the GitHub Actions workflows
# (.github/workflows/*.yml). A missing tool stops the target with an error: nothing is skipped and reported as passed.
# Linux: a Linux host, WSL2, or the image built from ./Dockerfile. Every log goes under $(OUT).
#
#   make verify          freeze, CPU tests, Lean builds and axiom audits, the Rust pebbling crate, silicon gates 1
#                        and 2, the eBPF compile, the red-team regressions (0 FAIL and 0 SKIP required), the oracle
#   make freeze          the 11 files pinned by evidence/track4_hw/FREEZE_v4.json
#   make cpu             the CPU test suites of cpu-checks.yml (the arena tests fetch the pinned upstream cheater)
#   make lean            both Lean packages and their axiom audits (lean-proofs.yml): lean-core, then lean-real
#                        (real/ needs Mathlib: `lake exe cache get` downloads its build cache)
#   make rust            the pebbling crate: fmt, clippy -D warnings, release tests, Rust 1.100.0
#   make silicon         packages/silicon tools/verify.py --gate 1, then --gate 2 (silicon-formal.yml)
#   make ebpf            compile the netgw program with clang -Werror; make ebpf-load also loads it (needs root)
#   make regressions     evidence/redteam/regressions/run_all.py; fails unless 0 FAIL and 0 SKIP
#   make oracle          the repository gate, .claude/hooks/verify_oracle.py
#   make figures         redraw docs/assets/*.svg from the evidence files
#   make h200-preflight  on the H100/H200 box: the kit's plan and read-only preflight (refuses with exit 3 without
#                        an NVIDIA GPU, 4 if the GPU is not an H100/H200)
#   make h200-run        on the box: the whole preregistered Side Channel Cloud run (about 10 h). Pass options with
#                        H200_ARGS, e.g. make h200-run H200_ARGS="--tier0-profile medium"
#   make h200-arena      on an H200: the VerificationArena session (benchmarks/verification_arena/run_h200_arena.sh)
#   make docker-build    build the image; make docker-verify runs make verify inside it

SHELL := bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help

PYTHON ?= python3
OUT ?= .verify
OUT_ABS = $(abspath $(OUT))
RUST_TOOLCHAIN ?= 1.100.0
IMAGE ?= cvf-verify
H200_ARGS ?=
PYTEST = $(PYTHON) -m pytest -q -p no:cacheprovider
ARENA_PIN := 9dfbc91469c4c4e388fab4827f72da4813d04164
ARENA_CHEATER_URL := https://raw.githubusercontent.com/sg-ai-safety-hub/verification-arena/$(ARENA_PIN)/schemes/memory_link_exhaustion/attacks/zero_weight_cheater/cheater.py

.PHONY: help verify freeze cpu lean lean-core lean-real rust silicon ebpf ebpf-load regressions oracle figures \
        h200-preflight h200-run h200-arena docker-build docker-verify

help:
	@sed -n '1,/^$$/s/^# \{0,1\}//p' Makefile

verify: freeze cpu lean rust silicon ebpf regressions oracle
	@echo "make verify: every target passed"

$(OUT):
	mkdir -p $(OUT)

freeze:
	$(PYTHON) -c 'import hashlib, json, pathlib, sys; f = json.loads(pathlib.Path("evidence/track4_hw/FREEZE_v4.json").read_text(encoding="utf-8"))["files"]; bad = [p for p, h in f.items() if hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest() != h]; print(f"{len(f) - len(bad)}/{len(f)} frozen files match", *bad, sep="\n"); sys.exit(1 if bad else 0)'

cpu: | $(OUT)
	$(PYTEST) packages/contracts/tests
	$(PYTEST) packages/pilot/tests
	$(PYTEST) benchmarks/verifier_challenge/tests
	$(PYTEST) benchmarks/inference_proofs/tests benchmarks/inference_proofs/systems/cvf-gpt2/tests
	$(PYTEST) benchmarks/public_h200/tests
	$(PYTEST) benchmarks/lucid_studio/tests
	curl -fsSL -o $(OUT_ABS)/cheater.py $(ARENA_CHEATER_URL)
	CVF_ARENA_CHEATER=$(OUT_ABS)/cheater.py $(PYTEST) -rs benchmarks/verification_arena/tests

lean: lean-core lean-real

lean-core: | $(OUT)
	cd packages/zk-research && lake build
	cd packages/zk-research && { lake env lean scripts/AxiomAudit.lean; lake env lean scripts/AxiomAuditMainBf16.lean; } 2>&1 | tee $(OUT_ABS)/axiom_audit.txt
	cd packages/zk-research && $(PYTHON) ../../.github/scripts/axiom_check.py $(OUT_ABS)/axiom_audit.txt scripts/AxiomAudit.lean scripts/AxiomAuditMainBf16.lean

lean-real: | $(OUT)
	cd packages/zk-research/real && lake exe cache get && lake build
	cd packages/zk-research/real && lake env lean scripts/AxiomAudit.lean 2>&1 | tee $(OUT_ABS)/axiom_audit_real.txt
	cd packages/zk-research/real && $(PYTHON) ../../../.github/scripts/axiom_check.py $(OUT_ABS)/axiom_audit_real.txt scripts/AxiomAudit.lean

rust:
	cd packages/zk-research && RUSTUP_TOOLCHAIN=$(RUST_TOOLCHAIN) cargo --version
	cd packages/zk-research && RUSTUP_TOOLCHAIN=$(RUST_TOOLCHAIN) cargo fmt --all -- --check
	cd packages/zk-research && RUSTUP_TOOLCHAIN=$(RUST_TOOLCHAIN) cargo clippy --release --all-targets -- -D warnings
	cd packages/zk-research && RUSTUP_TOOLCHAIN=$(RUST_TOOLCHAIN) cargo test --release

silicon:
	cd packages/silicon && RUSTUP_TOOLCHAIN=$(RUST_TOOLCHAIN) $(PYTHON) tools/verify.py --gate 1
	cd packages/silicon && RUSTUP_TOOLCHAIN=$(RUST_TOOLCHAIN) $(PYTHON) tools/verify.py --gate 2

ebpf: | $(OUT)
	cd packages/silicon/netgw && clang -O2 -g -target bpf -Wall -Werror "-I/usr/include/$$(uname -m)-linux-gnu" -c pod_limiter.bpf.c -o $(OUT_ABS)/pod_limiter.bpf.o
	llvm-objdump -h $(OUT_ABS)/pod_limiter.bpf.o
	sha256sum $(OUT_ABS)/pod_limiter.bpf.o
	@echo "compiled only; make ebpf-load runs it through the kernel's BPF verifier (root and a bpf mount)"

ebpf-load: ebpf
	sudo mount -t bpf bpf /sys/fs/bpf 2>/dev/null || true
	sudo bpftool prog load $(OUT_ABS)/pod_limiter.bpf.o /sys/fs/bpf/cvf_pod_limiter
	sudo bpftool prog show pinned /sys/fs/bpf/cvf_pod_limiter
	sudo rm -f /sys/fs/bpf/cvf_pod_limiter

regressions: | $(OUT)
	$(PYTHON) -B evidence/redteam/regressions/run_all.py | tee $(OUT_ABS)/run_all.txt
	grep -qE "^[0-9]+ regressions: 0 FAIL, [0-9]+ PASS, 0 SKIP$$" $(OUT_ABS)/run_all.txt

oracle:
	echo "{}" | $(PYTHON) .claude/hooks/verify_oracle.py

figures:
	$(PYTHON) docs/assets/make_figures.py

h200-preflight:
	bash scripts/run_sidechannel_cloud.sh --python $(PYTHON) --dry-run

h200-run:
	bash scripts/run_sidechannel_cloud.sh --python $(PYTHON) $(H200_ARGS)

h200-arena:
	bash benchmarks/verification_arena/run_h200_arena.sh

docker-build:
	docker build -t $(IMAGE) .

docker-verify:
	docker run --rm $(IMAGE) make verify
