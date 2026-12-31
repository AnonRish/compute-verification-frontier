#!/usr/bin/env bash
# Would cvf-gpt2-q's replies pass the GPT-2 rung's fidelity check? An estimate on a CPU, about an hour
# (benchmarks/inference_proofs/level_fidelity.py says what is the benchmark's and what is ours). Inside WSL2 Ubuntu, from
# one `git archive` of the commit under test (TAR), the benchmark at b7b2a05 (BENCH, read only), numpy 2.5.2's wheel and
# GPT-2's files at 607a30d (MODEL, read only).
#
#   bash wsl_fidelity.sh TAR COMMIT BENCH WHEEL MODEL WORK OUT
#
# It downloads uv and the benchmark's Python packages, and the level's eight Project Gutenberg texts (5 MB; the
# benchmark checks each one's SHA-256 and stops if one has changed). Run it again after an interruption with the same
# WORK: it goes on from the last finished reply.
set -euo pipefail
exec 2>&1
tar_in=$1; commit=$2; bench=$3; wheel=$4; model=$5; work=$6; out=$7
export PATH=/usr/bin:/bin LC_ALL=C.UTF-8 CUDA_VISIBLE_DEVICES="" IPROOFS_CACHE=$work/cache
export UV_CACHE_DIR=/var/tmp/cvf-uv-cache UV_PYTHON_INSTALL_DIR=/var/tmp/cvf-uv-python UV_NO_PROGRESS=1
mkdir -p "$work" "$out"
echo "commit $commit, tar $(sha256sum "$tar_in" | cut -c1-64)"; uname -srm; nproc
rm -rf "$work/src"; mkdir "$work/src"; tar -xf "$tar_in" -C "$work/src"
if [ ! -x "$work/bench/.venv/bin/iproofs" ]; then
  rm -rf "$work/bench"; cp -r "$bench" "$work/bench"; rm -rf "$work/bench/.venv"
  python3 -m venv "$work/uvboot"; "$work/uvboot/bin/pip" install -q "uv==0.12.5"
  (cd "$work/bench" && "$work/uvboot/bin/uv" sync -q --extra prompts \
    && "$work/uvboot/bin/uv" pip install -q --python .venv/bin/python --no-deps "$wheel")
fi
# the tokenizer from the local files, where the benchmark looks first; it checks the SHA-256
tokens=$work/cache/models/703f4985110b821e5511ec79888fc1de225d9a3ecc4315b7d4e7fb80ae7264ce
mkdir -p "$tokens"; cp "$model/tokenizer.json" "$tokens/tokenizer.json"
cd "$work/bench"
.venv/bin/iproofs level prompts gpt-2 --out "$work/prompts"
nice -n 10 .venv/bin/python -B "$work/src/benchmarks/inference_proofs/level_fidelity.py" --bench "$work/bench" \
  --prompts "$work/prompts/prompts.jsonl" --model "$model" --commit "$commit" --work "$work/replies" \
  --out "$out/level_fidelity.json"
