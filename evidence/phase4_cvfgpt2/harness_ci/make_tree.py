"""Build a benchmark tree for the harness checks of cvf-gpt2: a copy of the benchmark export, systems/cvf-gpt2 from
this repository, and a test-kind twin systems/cvf-gpt2-ci (the shim `entrypoint` here) with the workload cvf-tiny-ci:
a random GPT-2-shaped model of 2 layers (tests/tinymodel.py, seed 7) and the CI fixture corpus of the fake systems,
prompts of 8 tokens, replies of 4, one request a batch, three a session.

    python3 make_tree.py BENCH_EXPORT REPO OUT_TREE UPSTREAM_COMMIT
"""
import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

bench, repo, out, commit = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
here = Path(__file__).resolve().parent
src = repo / "benchmarks" / "inference_proofs" / "systems" / "cvf-gpt2"
if out.exists():
    shutil.rmtree(out)
shutil.copytree(bench, out, ignore=shutil.ignore_patterns(".venv", "__pycache__"))
shutil.copytree(src, out / "systems" / "cvf-gpt2", ignore=shutil.ignore_patterns("__pycache__"))
ci = out / "systems" / "cvf-gpt2-ci"
(ci / "model").mkdir(parents=True)
shutil.copy2(here / "entrypoint", ci / "entrypoint")
sys.path.insert(0, str(src / "tests"))
import tinymodel  # noqa: E402

tinymodel.make(ci / "model")
shutil.copy2(bench / "systems" / "fake" / "model" / "tokenizer.json", ci / "model" / "tokenizer.json")
files = []
for p in sorted((ci / "model").iterdir(), key=lambda p: p.name.encode()):
    files.append({"path": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size})
listing = "".join(f"{f['path']}\t{f['sha256']}\n" for f in files)
digest = "sha256:" + hashlib.sha256(listing.encode()).hexdigest()
raw = (ci / "model" / "model.safetensors").read_bytes()
hdr = json.loads(raw[8:8 + int.from_bytes(raw[:8], "little")])
n_par = sum(math.prod(t["shape"]) for k, t in hdr.items() if k != "__metadata__")  # every stored tensor
url = f"https://github.com/AnonRish/compute-verification-frontier/blob/{commit}"
(ci / "system.yaml").write_text(f'''schema: "system/1"
name: "cvf-gpt2-ci"
kind: "test"
contract: "adapter/1"
upstream:
  repo: "AnonRish/compute-verification-frontier"
  url: "https://github.com/AnonRish/compute-verification-frontier"
  commit: "{commit}"
workloads: ["cvf-tiny-ci"]
profile: "ci-cpu"
deterministic_proofs: true
incremental_proofs: true
proofs: {{granularity: "request", tokens_covered: "prompt_plus_output", verify_reads: "all"}}
forbidden_flags: ["--unsound-skip-"]
''', newline="\n")
(ci / "plan.yaml").write_text('''schema: "plan/1"
system: "cvf-gpt2-ci"
kind: "test"
time_limits_s:
  ci-cpu: {info: 60, setup: 60, commit: 600, prove: 1200, verify: 600, perturb: 600}
  verifier-cpu-hosted: {verify: 600}
''', newline="\n")
fake_wl = (bench / "workloads" / "fake-tiny-ci.yaml").read_text()
corpus_digest = [l for l in fake_wl.splitlines() if "corpus_digest" in l][0].split('"')[1]
lines = "\n".join(f'    - {{path: "{f["path"]}", sha256: "{f["sha256"]}", bytes: {f["bytes"]}}}' for f in files)
(out / "workloads" / "cvf-tiny-ci.yaml").write_text(f'''# CI workload for cvf-gpt2-ci (evidence/phase4_cvfgpt2/harness_ci): a random GPT-2-shaped model, 2 layers,
# vocabulary 96 (the fake systems' tokenizer), and the fake systems' CI fixture corpus.
schema: "workload/1"
id: "cvf-tiny-ci"
version: 1
division: "open"
model:
  source: {{hub: "repository", repo: "AnonRish/compute-verification-frontier", path: "systems/cvf-gpt2-ci/model"}}
  revision: "{commit}"
  files:
{lines}
  digest: "{digest}"
  licence: {{name: "Apache-2.0", url: "{url}/LICENSE", gated: false}}
  parameters: {{total: {n_par}, active_per_token: {n_par}, source: "{url}/benchmarks/inference_proofs/systems/cvf-gpt2/tests/tinymodel.py"}}
  tokenizer_file: "tokenizer.json"
  vocab_size: 96
precision:
  served: "fp32"
  proved: "int8"
  weight_bits: {{basis: "file_size", covers: "all", source: "{url}/benchmarks/inference_proofs/systems/cvf-gpt2/README.md", files: ["model.safetensors"]}}
prompts:
  generator: "corpus-window/1"
  corpus_digest: "{corpus_digest}"
  count: 3
  length_rule: {{prompt_tokens: 8}}
shape: {{prompt_tokens: 8, output_tokens: 4, batch_size: 1, batches_per_session: 3, context_window: 16}}
decoding: {{rule: "greedy"}}
phase: "both"
systems: ["cvf-gpt2-ci"]
''', newline="\n")
# The harness records the checkout it runs from (iproofs.provenance.git_state: HEAD and `git status`), and
# `iproofs validate` lists the files with `git ls-files`: the tree becomes a git checkout of one commit.
git = ["git", "-C", str(out), "-c", "user.name=cvf-harness-ci", "-c", "user.email=noreply@invalid",
       "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]
subprocess.run([*git, "init", "-q"], check=True)
subprocess.run([*git, "add", "-A"], check=True)
subprocess.run([*git, "commit", "-q", "-m", f"scratch tree: benchmark export + cvf-gpt2 at {commit}"], check=True)
head = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
print(json.dumps({"tree": str(out), "tree_head": head, "model_digest": digest, "parameters": n_par, "files": files}))
