"""CPU tests of the cvf-gpt2 adapter on a tiny random model with GPT-2's architecture (tests/tinymodel.py):
the contract (info, commit, prove with atomic release and generation marks, verify, perturb), honest acceptance,
the controls C1-C8 and P1 (STANDARD.md §6.2, §6.3), and verification without weights. No GPU, no network, no GPT-2 weights."""
from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ENTRY = HERE.parent / "entrypoint"
sys.path.insert(0, str(HERE))
import tinymodel  # noqa: E402

SHAPE = {"prompt_tokens": 9, "output_tokens": 6, "batch_size": 1, "batches_per_session": 2, "context_window": 64}
PROMPTS = [[5, 17, 3, 44, 90, 12, 7, 7, 1], [60, 2, 2, 33, 81, 40, 9, 15, 70]]
VERIFIER = ["/io/state/vk.json", "/io/state/vk_params.bin"]


def call(sub: str, io: Path, job: dict, models: Path | None = None, env_extra: dict | None = None):
    io.mkdir(parents=True, exist_ok=True)
    full = {"schema": "adapter-job/1", "contract": "adapter/1", "subcommand": sub, "run_id": "test",
            "workload": {"id": "l1-gpt2-p512-o512", "version": 1}, "shape": SHAPE, "control": False, **job}
    (io / "job.json").write_text(json.dumps(full))
    if (io / "out.json").exists():
        (io / "out.json").unlink()
    env = {**os.environ, "IPROOFS_IO": str(io), "IPROOFS_MODELS": str(models or io / "no-models-here"),
           **(env_extra or {})}
    r = subprocess.run([sys.executable, str(ENTRY), sub, "/io/job.json", "/io/out.json"], env=env,
                       capture_output=True, text=True)
    out = json.loads((io / "out.json").read_text()) if r.returncode == 0 else None
    return r, out


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("cvfgpt2")
    models = tinymodel.make(root / "models")
    io = root / "io"
    io.mkdir()
    (io / "prompts.jsonl").write_text("".join(json.dumps(p) + "\n" for p in PROMPTS))
    r, c = call("commit", io, {"model_dir": "/models"}, models)
    assert r.returncode == 0, r.stderr
    r, p = call("prove", io, {"model_dir": "/models", "commitment_id": c["commitment_id"],
                              "prover_files": c["prover_files"], "prompts_file": "/io/prompts.jsonl",
                              "batch_size": 1, "batches": 2}, models)
    assert r.returncode == 0, r.stderr
    return {"root": root, "models": models, "io": io, "commit": c, "prove": p}


def verify(run, proof: Path, request, claimed, cid=None, verifier=None, io: Path | None = None):
    io = io or run["io"]
    rel = "/io/" + proof.relative_to(io).as_posix()
    r, out = call("verify", io, {"commitment_id": cid or run["commit"]["commitment_id"],
                                 "verifier_files": verifier or VERIFIER, "request": request,
                                 "claimed_output": claimed, "proof_dir": rel})
    assert r.returncode == 0, r.stderr  # exit 0 whatever the verdict
    return out


def copy_proof(run, i: int, name: str) -> Path:
    dst = run["io"] / "mutated" / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(run["io"] / "proofs" / f"req-{i}", dst)
    return dst


def test_info(tmp_path):
    r, out = call("info", tmp_path / "io", {}, env_extra={"IPROOFS_ADAPTER_COMMIT": "a" * 40,
                                                          "IPROOFS_ADAPTER_DIRTY": "false"})
    assert r.returncode == 0, r.stderr
    assert out["system"] == "cvf-gpt2" and out["workloads"] == ["l1-gpt2-p512-o512"]
    assert out["optional_subcommands"] == ["perturb"]
    assert (out["adapter_commit"], out["adapter_dirty"], out["image_inputs"]) == ("a" * 40, False, [])


def test_commit_and_release(run):
    c, p, io = run["commit"], run["prove"], run["io"]
    assert c["commitment_id"].startswith("cvf-gpt2-") and len(c["commitment_id"]) == 9 + 64
    assert c["verifier_files"] == VERIFIER
    for f in c["prover_files"] + c["verifier_files"]:
        assert (io / f[len("/io/"):]).is_file()
    assert c["sizes"]["verifier_bytes"] > 0 and c["sizes"]["prover_bytes"] > c["sizes"]["verifier_bytes"]
    released = sorted(x.name for x in (io / "proofs").iterdir())
    assert released == ["req-0", "req-1"]  # no .tmp- directory is left
    assert [q["proof_id"] for q in p["proofs"]] == released
    for q in p["proofs"]:
        assert q["parts"] == ["acts.bin", "pcs.bin"] and len(q["claimed_output"]) == SHAPE["output_tokens"]
    assert sorted(x.name for x in (io / "marks").iterdir()) == ["generation.end", "generation.start"]
    lines = [json.loads(x) for x in (io / "commands.jsonl").read_text().splitlines()]
    assert [x["argv"][0] for x in lines] == ["cvfgpt2.proof.commit", "cvfgpt2.proof.prove"]
    assert [x["raw"] for x in lines] == ["commit-000-cvfgpt2", "prove-001-cvfgpt2"]
    assert [(x["env"], x["inputs"], x["request_args"]) for x in lines] == [({}, {}, []), ({}, {}, [1])]
    raw = {x.name: x.read_text() for x in (io / "raw").iterdir() if not x.name.startswith("verify-")}
    assert sorted(raw) == ["commit-000-cvfgpt2.err", "commit-000-cvfgpt2.out", "prove-001-cvfgpt2.err",
                           "prove-001-cvfgpt2.out"]
    assert raw["commit-000-cvfgpt2.out"] == c["commitment_id"] + "\n" and raw["prove-001-cvfgpt2.err"] == ""
    assert [ph["name"] for ph in p["phases"]] == ["load", "generation", "proving"]


def test_replies_are_the_models_greedy_replies(run):
    sys.path.insert(0, str(ENTRY.parent))
    from cvfgpt2 import proof as Pf  # noqa: PLC0415
    prover = Pf.Prover(run["models"], run["io"] / "state")
    for i, q in enumerate(run["prove"]["proofs"]):
        assert q["claimed_output"] == prover.generate(PROMPTS[i], SHAPE["output_tokens"])


def test_honest_proofs_accept(run):
    for i, q in enumerate(run["prove"]["proofs"]):
        out = verify(run, run["io"] / "proofs" / q["proof_id"], PROMPTS[i], q["claimed_output"])
        assert (out["verdict"], out["raw_exit_code"], out["raw_last_line"]) == ("accept", 0, "ACCEPT")


def test_c1_changed_reply_token(run):
    claimed = list(run["prove"]["proofs"][0]["claimed_output"])
    for pos in (0, len(claimed) - 1):
        bad = list(claimed)
        bad[pos] = (bad[pos] + 1) % 96
        assert verify(run, run["io"] / "proofs" / "req-0", PROMPTS[0], bad)["verdict"] == "reject"


def test_c2_changed_prompt_token(run):
    bad = list(PROMPTS[0])
    bad[4] = (bad[4] + 1) % 96
    out = verify(run, run["io"] / "proofs" / "req-0", bad, run["prove"]["proofs"][0]["claimed_output"])
    assert out["verdict"] == "reject"


def test_c3_perturbed_commitment_and_p1(run):
    io2 = run["root"] / "io-c3"
    r, out = call("perturb", io2, {"model_dir": "/models", "out_dir": "/io/perturbed", "change": "one code"},
                  run["models"])
    assert r.returncode == 0, r.stderr
    rec = out["perturbation"]
    assert rec["new"] == rec["old"] + 1 and rec["digest_w"] != rec["digest_w_prime"]
    assert rec["digest_w"].startswith("sha256:") and rec["tensor"] == "h.0.attn.c_attn.weight"
    control = {"id": "C3", "perturbation": rec}
    r, c3 = call("commit", io2, {"model_dir": "/models", "control": control}, io2 / "perturbed")
    assert r.returncode == 0, r.stderr
    assert c3["commitment_id"] != run["commit"]["commitment_id"]
    assert c3["warnings"] == [f"control C3: weights W' ({rec['unit']})"]
    # C3: an honest proof under W, verified against the commitment of W'
    proof = io2 / "proof-of-w"
    shutil.copytree(run["io"] / "proofs" / "req-0", proof)
    out = verify(run, proof, PROMPTS[0], run["prove"]["proofs"][0]["claimed_output"], cid=c3["commitment_id"],
                 io=io2)
    assert out["verdict"] == "reject"
    # P1: prove with W' under the commitment of W
    io3 = run["root"] / "io-p1"
    shutil.copytree(run["io"] / "state", io3 / "state")
    (io3 / "prompts.jsonl").write_text(json.dumps(PROMPTS[0]) + "\n")
    r, _ = call("prove", io3, {"model_dir": "/models", "commitment_id": run["commit"]["commitment_id"],
                               "prover_files": run["commit"]["prover_files"], "prompts_file": "/io/prompts.jsonl",
                               "batch_size": 1, "batches": 1, "control": {"id": "P1", "perturbation": rec}},
                io2 / "perturbed")
    assert r.returncode != 0 and "weights-not-committed" in r.stderr
    assert not (io3 / "proofs").exists() or not any((io3 / "proofs").iterdir())


def test_c4_replay_for_another_request(run):
    out = verify(run, run["io"] / "proofs" / "req-0", PROMPTS[1], run["prove"]["proofs"][0]["claimed_output"])
    assert out["verdict"] == "reject"


def test_c5_truncated_largest_part(run):
    d = copy_proof(run, 0, "c5")
    big = max(d.iterdir(), key=lambda p: p.stat().st_size)
    big.write_bytes(big.read_bytes()[:-1])
    out = verify(run, d, PROMPTS[0], run["prove"]["proofs"][0]["claimed_output"])
    assert out["verdict"] in ("reject", "invalid_call")


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_c6_one_bit_flip(run, seed):
    rng = random.Random(seed)
    d = copy_proof(run, 0, f"c6-{seed}")
    part = rng.choice(sorted(d.iterdir()))
    data = bytearray(part.read_bytes())
    off = rng.randrange(len(data))
    data[off] ^= 1 << rng.randrange(8)
    part.write_bytes(bytes(data))
    out = verify(run, d, PROMPTS[0], run["prove"]["proofs"][0]["claimed_output"])
    assert out["verdict"] in ("reject", "invalid_call")


def test_c7_swapped_proofs(run):
    out = verify(run, run["io"] / "proofs" / "req-1", PROMPTS[0], run["prove"]["proofs"][0]["claimed_output"])
    assert out["verdict"] == "reject"


@pytest.mark.parametrize("part", ["acts.bin", "pcs.bin"])
def test_c8_dropped_part(run, part):
    d = copy_proof(run, 0, f"c8-{part}")
    (d / part).unlink()
    out = verify(run, d, PROMPTS[0], run["prove"]["proofs"][0]["claimed_output"])
    assert out["verdict"] in ("reject", "invalid_call")


def test_missing_verifier_files_is_invalid_call(run):
    out = verify(run, run["io"] / "proofs" / "req-0", PROMPTS[0], run["prove"]["proofs"][0]["claimed_output"],
                 verifier=["/io/state/vk.json"])
    assert (out["verdict"], out["raw_exit_code"]) == ("invalid_call", 2)


def test_control_flags_are_refused(run):
    io = run["root"] / "io-flags"
    shutil.copytree(run["io"] / "state", io / "state")
    (io / "prompts.jsonl").write_text(json.dumps(PROMPTS[0]) + "\n")
    r, _ = call("prove", io, {"model_dir": "/models", "commitment_id": run["commit"]["commitment_id"],
                              "prover_files": run["commit"]["prover_files"], "prompts_file": "/io/prompts.jsonl",
                              "batch_size": 1, "batches": 1, "control_flags": ["--any-flag"]}, run["models"])
    assert r.returncode != 0 and "no control flag exists" in r.stderr


AUDIT = """import json, os, runpy, sys
log = open(sys.argv[1], "w")
def hook(event, args):
    if event == "open":
        log.write(json.dumps(str(args[0])) + "\\n"); log.flush()
sys.addaudithook(hook)
sys.argv = sys.argv[2:]
sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0])))  # as when the script is run directly
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def test_verify_opens_no_weights(run, tmp_path):
    """Every Python-level open() of the verify call, recorded by an audit hook: nothing under the model folder and
    no weight-like file; /models is not mapped to anything and CUDA_VISIBLE_DEVICES is empty."""
    q = run["prove"]["proofs"][0]
    job = {"schema": "adapter-job/1", "contract": "adapter/1", "subcommand": "verify", "run_id": "t",
           "workload": {"id": "l1-gpt2-p512-o512", "version": 1}, "shape": SHAPE, "control": False,
           "commitment_id": run["commit"]["commitment_id"], "verifier_files": VERIFIER, "request": PROMPTS[0],
           "claimed_output": q["claimed_output"], "proof_dir": "/io/proofs/req-0"}
    (run["io"] / "job.json").write_text(json.dumps(job))
    (tmp_path / "audit.py").write_text(AUDIT)
    env = {**os.environ, "IPROOFS_IO": str(run["io"]), "IPROOFS_MODELS": str(tmp_path / "nothing"),
           "CUDA_VISIBLE_DEVICES": ""}
    r = subprocess.run([sys.executable, str(tmp_path / "audit.py"), str(tmp_path / "opens.jsonl"), str(ENTRY),
                        "verify", "/io/job.json", "/io/out.json"], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads((run["io"] / "out.json").read_text())["verdict"] == "accept"
    opened = [json.loads(x) for x in (tmp_path / "opens.jsonl").read_text().splitlines()]
    models = str(run["models"].resolve())
    assert opened, "the audit hook saw no open"
    assert not [p for p in opened if p.startswith(models) or p.endswith((".safetensors", ".bin.index.json"))]
    io_files = {os.path.normcase(str((run["io"] / f).resolve())) for f in
                ("state/vk.json", "state/vk_params.bin", "proofs/req-0/acts.bin", "proofs/req-0/pcs.bin")}
    seen = {os.path.normcase(str(Path(p).resolve())) for p in opened if Path(p).is_file()}
    assert io_files <= seen
