# Clean-clone check on Windows (Git Bash), sequential.
# Usage: bash clean_clone_win.sh <commit> <outdir> <repo>   (<repo>: the repository to clone, a path or URL)
set -u
export PATH="$HOME/.elan/bin:$HOME/.cargo/bin:$PATH"
C="$1"; OUT="$2"; SRC="$3"
CL="$OUT/clone"
rm -rf "$OUT"; mkdir -p "$OUT"
git clone -q -c core.autocrlf=false "$SRC" "$CL" && git -C "$CL" checkout -q "$C" || exit 2
cd "$CL" || exit 2
step() { local name="$1"; shift; local t0=$SECONDS; echo "### $name: $*" ; "$@" > "$OUT/$name.log" 2>&1; local rc=$?; echo "### $name exit=$rc wall_s=$((SECONDS-t0))" | tee -a "$OUT/$name.log"; tail -3 "$OUT/$name.log" | head -2; echo "$name $rc $((SECONDS-t0))" >> "$OUT/steps.txt"; }
{ echo "commit $(git rev-parse HEAD)"; echo "status_lines $(git status --porcelain | wc -l)"; python --version; cargo --version; (cd packages/zk-research && lake --version); date -u +%Y-%m-%dT%H:%M:%SZ; } > "$OUT/header.txt" 2>&1
step freeze python - <<'PY'
import hashlib, json, pathlib, sys
freeze = json.loads(pathlib.Path("evidence/track4_hw/FREEZE_v4.json").read_text(encoding="utf-8"))
bad = 0
for path, want in freeze["files"].items():
    got = hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
    print(("OK    " if got == want else "DIFF  ") + path); bad += got != want
print(f"{len(freeze['files']) - bad}/{len(freeze['files'])} frozen files match"); sys.exit(1 if bad else 0)
PY
step contracts python -m pytest -q -p no:cacheprovider packages/contracts/tests
step pilot python -m pytest -q -p no:cacheprovider packages/pilot/tests
step verifier_challenge python -m pytest -q -p no:cacheprovider benchmarks/verifier_challenge/tests
step inference_proofs python -m pytest -q -p no:cacheprovider benchmarks/inference_proofs/systems/cvf-gpt2/tests
curl -fsSL -o "$OUT/cheater.py" "https://raw.githubusercontent.com/sg-ai-safety-hub/verification-arena/9dfbc91469c4c4e388fab4827f72da4813d04164/schemes/memory_link_exhaustion/attacks/zero_weight_cheater/cheater.py"
CVF_ARENA_CHEATER="$OUT/cheater.py" step arena python -m pytest -q -p no:cacheprovider -rs benchmarks/verification_arena/tests
step run_all python -B evidence/redteam/regressions/run_all.py
step lean_core bash -c 'cd packages/zk-research && lake build'
step lean_audit bash -c 'cd packages/zk-research && { lake env lean scripts/AxiomAudit.lean; lake env lean scripts/AxiomAuditMainBf16.lean; } > "$0" 2>&1; python ../../.github/scripts/axiom_check.py "$0" scripts/AxiomAudit.lean scripts/AxiomAuditMainBf16.lean' "$OUT/axiom_audit_core.txt"
step oracle bash -c 'echo "{}" | python .claude/hooks/verify_oracle.py'
echo "status_lines_after $(git status --porcelain | wc -l)" >> "$OUT/header.txt"
git status --porcelain > "$OUT/status_after.txt"
echo DONE
