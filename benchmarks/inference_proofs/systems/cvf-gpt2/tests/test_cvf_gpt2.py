"""CPU tests of the cvf-gpt2 DRAFT entrypoint (no GPU, no network, standard library + pytest)."""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ENTRY = Path(__file__).resolve().parents[1] / "entrypoint"


def run(sub: str, io: Path, models: Path | None = None, job: dict | None = None):
    (io / "job.json").write_text(json.dumps({"subcommand": sub, "model_dir": "/models", **(job or {})}))
    env = {**os.environ, "IPROOFS_IO": str(io)}
    if models is not None:
        env["IPROOFS_MODELS"] = str(models)
    r = subprocess.run([sys.executable, str(ENTRY), sub, "/io/job.json", "/io/out.json"], env=env,
                       capture_output=True, text=True)
    out = json.loads((io / "out.json").read_text()) if r.returncode == 0 else None
    return r, out


def safetensors(path: Path, tensors: dict):
    """Write a tiny F32 safetensors file: {name: list of floats}."""
    hdr, blob = {}, b""
    for name, vals in tensors.items():
        data = struct.pack(f"<{len(vals)}f", *vals)
        hdr[name] = {"dtype": "F32", "shape": [len(vals)], "data_offsets": [len(blob), len(blob) + len(data)]}
        blob += data
    h = json.dumps(hdr).encode()
    path.write_bytes(struct.pack("<Q", len(h)) + h + blob)


@pytest.fixture()
def dirs(tmp_path):
    io, models = tmp_path / "io", tmp_path / "models"
    io.mkdir()
    models.mkdir()
    safetensors(models / "model.safetensors", {"wte": [0.5, -1.25, 3.0, 7.5], "ln_f.bias": [0.0, 1.0]})
    return io, models


def test_info_setup_verify_are_honest(dirs):
    io, _ = dirs
    _, info = run("info", io)
    assert info["system"] == "cvf-gpt2" and info["workloads"] == ["l1-gpt2-p512-o512"]
    assert any("not implemented" in w for w in info["warnings"])
    _, setup = run("setup", io)
    assert setup["ready"] is False
    _, ver = run("verify", io)
    assert ver["verdict"] == "no_verdict"


def test_prove_refuses_and_releases_nothing(dirs):
    io, models = dirs
    r, out = run("prove", io, models)
    assert r.returncode == 3 and out is None
    assert not (io / "proofs").exists() or not any((io / "proofs").iterdir())


def test_commit_binds_hides_and_reproduces(dirs):
    io, models = dirs
    _, c1 = run("commit", io, models)
    vk1 = json.loads((io / "state/vk.json").read_text())
    pk1 = json.loads((io / "state/pk.json").read_text())
    _, c2 = run("commit", io, models)
    assert c1["commitment_id"] != c2["commitment_id"], "fresh salts must give a fresh commitment (hiding)"
    sys.path.insert(0, str(ENTRY.parent))
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("cvf_gpt2_entry", str(ENTRY))
    spec = importlib.util.spec_from_loader("cvf_gpt2_entry", loader)
    m = importlib.util.module_from_spec(spec)
    loader.exec_module(m)
    again = m.commit_weights(models, pk1["salts"])
    assert again["root"] == vk1["root"], "same salts must reproduce the root"
    raw = bytearray((models / "model.safetensors").read_bytes())
    raw[-1] ^= 1
    (models / "model.safetensors").write_bytes(bytes(raw))
    assert m.commit_weights(models, pk1["salts"])["root"] != vk1["root"], "one flipped bit must change the root"
    assert struct.pack("<4f", 0.5, -1.25, 3.0, 7.5) not in (io / "state/vk.json").read_bytes()
    assert set(c1["verifier_files"]) == {"/io/state/vk.json"} and set(c1["prover_files"]) == {"/io/state/pk.json"}


def test_commit_refuses_an_overrunning_header(dirs):
    io, models = dirs
    (models / "model.safetensors").write_bytes(struct.pack("<Q", 10_000) + b"{}")
    r, _ = run("commit", io, models)
    assert r.returncode != 0 and "not valid" in (r.stderr + r.stdout)


def test_verify_opens_no_weight_file(dirs, tmp_path):
    io, models = dirs
    (io / "job.json").write_text(json.dumps({"subcommand": "verify"}))
    trace = tmp_path / "opens.json"
    probe = (
        "import sys, json, runpy\n"
        "opens = []\n"
        "sys.addaudithook(lambda ev, a: opens.append(str(a[0])) if ev == 'open' and a and a[0] is not None else None)\n"
        f"sys.argv = [{str(ENTRY)!r}, 'verify', '/io/job.json', '/io/out.json']\n"
        "try:\n"
        f"    runpy.run_path({str(ENTRY)!r}, run_name='__main__')\n"
        "except SystemExit:\n"
        "    pass\n"
        f"open({str(trace)!r}, 'w').write(json.dumps(opens))\n")
    env = {**os.environ, "IPROOFS_IO": str(io), "IPROOFS_MODELS": str(models)}
    subprocess.run([sys.executable, "-c", probe], env=env, check=True)
    opens = json.loads(trace.read_text())
    assert opens, "the trace must see the job file being opened"
    assert not [p for p in opens if str(models) in p or p.endswith(".safetensors")]
