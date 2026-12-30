"""The C++ core of the CUDA kernels (kernels/cvf_arena_core.h) against the Python reference, byte for byte.

    python -m pytest -q benchmarks/verification_arena/tests/test_arena_kernels_native.py

cvf_arena_core.h is the one source of every byte the CUDA kernels write. These tests compile it on the host ($CXX,
or c++, g++, clang++ or MSVC's cl on PATH) as core_selftest, and as the CPU path of the PyTorch extension (which
also needs Python's headers), and require the
same parents, labels, Merkle roots, challenges, chained challenges, instance roots and noise as protocol.py and
exhaustive.py, and the same slow labels and walks as bulk.py. Without a host compiler they skip, saying so; CI (ubuntu-latest) has g++. The `gpu`-marked
tests compare the CUDA kernels with the CPU path on a CUDA device (they pass on a T4) and are deselected unless
CVF_RUN_GPU=1.
"""
from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
KERNELS = HERE / "kernels"
sys.path.insert(0, str(HERE))
from cvf_arena_blue import exhaustive as X  # noqa: E402
from cvf_arena_blue import protocol as P  # noqa: E402

SEED = bytes(range(32))
NONCE, ROOT = P.H(b"test nonce"), P.H(b"test root")


def _compiler():
    for c in [os.environ.get("CXX"), "c++", "g++", "clang++", "cl"]:
        if c and shutil.which(c):
            return c
    return None


def _compile_cmd(cxx: str, src: Path, exe: Path) -> list:
    if Path(cxx).stem.lower() == "cl":                           # MSVC, from a Build Tools environment
        return [cxx, "/nologo", "/std:c++17", "/O2", "/W4", "/WX", "/EHsc", "/D_CRT_SECURE_NO_WARNINGS",
                f"/I{KERNELS}", str(src), f"/Fe:{exe}", f"/Fo:{exe.parent}{os.sep}"]
    return [cxx, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{KERNELS}", str(src), "-o", str(exe)]


@pytest.fixture(scope="module")
def selftest(tmp_path_factory):
    cxx = _compiler()
    if cxx is None:
        pytest.skip("no host C++ compiler on PATH (CI's ubuntu-latest has g++)")
    exe = tmp_path_factory.mktemp("core") / ("core_selftest.exe" if sys.platform == "win32" else "core_selftest")
    r = subprocess.run(_compile_cmd(cxx, KERNELS / "core_selftest.cpp", exe), capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr

    def run(*args) -> list:
        out = subprocess.run([str(exe), *map(str, args)], capture_output=True, text=True, check=True).stdout
        return out.splitlines()
    return run


@pytest.mark.parametrize("k", [2, 3, 6, 10])
def test_parents_match_protocol_for_every_node(selftest, k):
    n = 1 << k
    rows = selftest("parents", SEED.hex(), k)
    assert len(rows) == n
    for v, row in enumerate(rows):
        got = tuple(int(x) for x in row.split()[1:])
        assert got == P.parents(SEED, n, v), v


def test_parents_at_large_k_and_at_bit_length_boundaries(selftest):
    k, n = 20, 1 << 20
    rows = selftest("parents", SEED.hex(), k)
    for v in [2, 3, 4, 5, 7, 8] + [x for j in range(3, 20) for x in ((1 << j) - 1, 1 << j, (1 << j) + 1)] + [n - 1]:
        assert tuple(int(x) for x in rows[v].split()[1:]) == P.parents(SEED, n, v), v


@pytest.mark.parametrize("k", [2, 5, 9])
def test_labels_and_merkle_root_match_protocol(selftest, k):
    out = selftest("labels", SEED.hex(), k)
    labels = P.all_labels(SEED, 1 << k)
    assert out[0] == P.Merkle(labels).root.hex()
    assert out[1:] == [x.hex() for x in labels]


def test_instance_roots_match_exhaustive(selftest):
    m, k = 5, 6
    assert selftest("fill", SEED.hex(), m, k) == [r.hex() for r in X.instance_roots(SEED, m, k)]


def test_challenges_and_chained_challenges_match_protocol(selftest):
    k, q = 12, 40
    assert [int(x) for x in selftest("challenges", NONCE.hex(), ROOT.hex(), k, q)] == P.challenges(NONCE, ROOT, 1 << k, q)
    lab = P.H(b"a label")
    for i in (1, 2, 31, 1000):
        assert int(selftest("chain", NONCE.hex(), ROOT.hex(), k, i, lab.hex())[0]) == P.chain_next(NONCE, ROOT, 1 << k, i, lab)


@pytest.mark.parametrize("k,q", [(2, 9), (7, 300), (11, 1500)])
def test_the_answer_loop_visits_the_nodes_of_an_honest_chained_session(selftest, k, q):
    """cvf::answer_chain, which measure_device.py times on the device, against protocol.HonestProver's own answers."""
    class Fixed(P.HonestProver):
        def __init__(self):                                          # the root is an input here, not the tree's
            self.seed, self.n, self.n_challenges = SEED, 1 << k, q
            self.labels, self.hashes = P.all_labels(SEED, 1 << k), 0
            self.tree = type("T", (), {"root": ROOT, "path": staticmethod(lambda i: [])})()
    want = Fixed().answer({"challenges": P.challenges(NONCE, ROOT, 1 << k, 1), "chained": True, "nonce": NONCE.hex()})
    assert [int(x) for x in selftest("answer", SEED.hex(), NONCE.hex(), ROOT.hex(), k, q)] == [a["node"] for a in want]


def test_host_answer_agrees_with_the_core_and_reports_a_rate(tmp_path):
    cxx = _compiler()
    if cxx is None or Path(cxx).stem.lower() == "cl":
        pytest.skip("host_answer.cpp is built with GCC or Clang")
    exe = tmp_path / "host_answer"
    r = subprocess.run([cxx, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread", f"-I{KERNELS}",
                        str(KERNELS / "host_answer.cpp"), "-o", str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    r = subprocess.run([str(exe), "16", "20000", "3"], capture_output=True, text=True)      # exit 1: a hash differs
    assert r.returncode == 0, r.stdout + r.stderr
    d = json.loads(r.stdout)
    assert 0 < d["host_round_s_min"] <= d["host_round_s"] <= d["host_round_s_max"] and d["bulk_bytes_per_s"] > 0
    assert subprocess.run([str(exe), "5"], capture_output=True).returncode == 2


def test_noise_blocks_match_exhaustive(selftest):
    assert selftest("noise", SEED.hex(), 7, 9) == [X.noise_block(SEED, 7, b).hex() for b in range(9)]


def test_bench_reports_a_rate(selftest):
    r = json.loads(selftest("bench", 12, 2)[0])
    assert r["seconds_per_label_table"] > 0 and r["seconds_per_label_with_parents"] >= r["seconds_per_label_table"] * 0.5


def test_malformed_arguments_are_refused(selftest):
    with pytest.raises(subprocess.CalledProcessError):
        selftest("labels", "00" * 31, 4)                          # a 31-byte seed
    with pytest.raises(subprocess.CalledProcessError):
        selftest("parents", SEED.hex(), 41)                       # n above 2^40


# ------------------------------------------------------------------------------------------------ torch extension
@pytest.fixture(scope="module")
def ext(tmp_path_factory):
    torch = pytest.importorskip("torch")
    pytest.importorskip("setuptools")
    if os.environ.get("CVF_ARENA_EXT_DIR"):                      # a prebuilt (e.g. CUDA) build on the H200 box
        sys.path.insert(0, os.environ["CVF_ARENA_EXT_DIR"])
    else:
        if _compiler() is None:
            pytest.skip("no host C++ compiler on PATH (CI's ubuntu-latest has g++)")
        import sysconfig
        if not (Path(sysconfig.get_paths()["include"]) / "Python.h").is_file():
            pytest.skip("this Python has no development headers (Python.h): the extension cannot be built")
        d = tmp_path_factory.mktemp("ext")
        for f in ("cvf_arena_ext.cpp", "cvf_arena_core.h", "cvf_arena_cuda.h", "setup.py"):
            shutil.copy(KERNELS / f, d / f)
        env = {k: v for k, v in os.environ.items() if k != "CVF_WITH_CUDA"}
        r = subprocess.run([sys.executable, "setup.py", "build_ext", "--inplace"], cwd=d, capture_output=True,
                           text=True, env=env)
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
        sys.path.insert(0, str(d))
    import cvf_arena_ext
    return torch, cvf_arena_ext


def test_extension_cpu_path_matches_protocol(ext):
    torch, E = ext
    seeds = E.instance_seeds(torch.tensor(list(SEED), dtype=torch.uint8), 3)
    assert [bytes(s.tolist()) for s in seeds] == [X.instance_seed(SEED, i) for i in range(3)]
    k = 7
    lab = E.label_instances(seeds, k)
    assert lab.shape == (1 << k, 3, 32)
    for t in range(3):
        want = P.all_labels(X.instance_seed(SEED, t), 1 << k)
        assert [bytes(lab[v, t].tolist()) for v in range(1 << k)] == want
    tree = E.merkle_trees(lab)
    assert [bytes(tree[-1, t].tolist()) for t in range(3)] == X.instance_roots(SEED, 3, k)
    flat = lab.reshape(-1, 32)
    idx = torch.tensor([0, 5, (1 << k) * 3 - 1], dtype=torch.int64)
    assert torch.equal(E.gather(lab, idx), flat[idx])
    lab2, tree2 = E.fill_hbm(torch.tensor(list(SEED), dtype=torch.uint8), 3, k)
    assert torch.equal(lab2, lab) and torch.equal(tree2, tree)
    w = E.noise_windows(torch.tensor(list(SEED), dtype=torch.uint8), 4, 2, 96)
    assert bytes(w[1].tolist()) == X.noise_window(SEED, 5, 96)
    assert E.with_cuda() in (False, True)


def test_extension_refuses_bad_shapes_and_the_cpu_build_refuses_cuda_work(ext):
    torch, E = ext
    with pytest.raises(RuntimeError):
        E.label_instances(torch.zeros((2, 31), dtype=torch.uint8), 4)
    with pytest.raises(RuntimeError):
        E.label_instances(torch.zeros((2, 32), dtype=torch.uint8), 41)
    with pytest.raises(RuntimeError):
        E.gather(torch.zeros((4, 32), dtype=torch.uint8), torch.tensor([4]))
    with pytest.raises(RuntimeError):
        E.chase(torch.tensor([1, 5, 0]), 3, 0, False)            # next[1] = 5 leaves the buffer
    if not E.with_cuda():
        with pytest.raises(RuntimeError, match="UNCOMPILED_NO_NVCC"):
            E.link_saturate(torch.zeros((4, 32), dtype=torch.uint8), torch.zeros((4, 32), dtype=torch.uint8), 0.1, 2)


def test_extension_chase_follows_the_cycle(ext):
    torch, E = ext
    nxt = torch.tensor([3, 0, 1, 2], dtype=torch.int64)          # 0 -> 3 -> 2 -> 1 -> 0
    assert E.chase(nxt, 1, 0, False)["end"] == 3
    assert E.chase(nxt, 4, 0, False)["end"] == 0
    assert E.chase(nxt, 6, 1, False)["end"] == 3


def test_extension_answers_a_chained_session_and_reads_in_bulk(ext):
    torch, E = ext
    no, ro = (torch.tensor(list(x), dtype=torch.uint8) for x in (NONCE, ROOT))
    lab = E.label_instances(E.instance_seeds(torch.tensor(list(SEED), dtype=torch.uint8), 5), 7)
    nodes = E.answer_chain(lab, no, ro, 400, 3, 11)["nodes"].tolist()
    assert len(nodes) == 401 and nodes[0] == 11
    assert all(nodes[i] == P.chain_next(NONCE, ROOT, 128, i, bytes(lab[nodes[i - 1], 3].tolist())) for i in range(1, 401))
    buf = torch.arange(10007, dtype=torch.int64)
    a = E.bulk_read(buf, 64)["lanes"]
    buf[9999] += 1
    assert (a != E.bulk_read(buf, 64)["lanes"]).nonzero().flatten().tolist() == [9999 % 64]     # its own lane only
    for bad in (lambda: E.answer_chain(lab[:100], no, ro, 5), lambda: E.answer_chain(lab, no, ro, 0),
                lambda: E.answer_chain(lab, no, ro, 5, 5), lambda: E.bulk_read(buf, 0)):
        with pytest.raises(RuntimeError):
            bad()


def test_measure_device_runs_every_cpu_stage_and_keeps_what_it_has_when_one_fails(ext, tmp_path, monkeypatch, capsys):
    torch, E = ext
    sys.path.insert(0, str(HERE / "redteam"))
    import measure_device as M
    args = ["--ext-dir", str(Path(E.__file__).parent), "--cpu", "--k", "8", "--reps", "2", "--rounds", "500",
            "--max-gib", "0.02"]
    out = tmp_path / "device.json"
    assert M.main([*args, "--out", str(out)]) == 0
    d = json.loads(out.read_text())
    assert all(d[k] > 0 for k in ("tau_seq_s", "theta_labels_per_s", "lookup_s", "round_s", "bulk_bytes_per_s"))
    assert d["step_s"] == pytest.approx(d["round_s"] - d["lookup_s"]) and "errors" not in d and "not a device" in d["tag"]
    monkeypatch.setattr(M.statistics, "median", lambda v: 1 / 0)       # the reads stage breaks; the ones before it stay
    assert M.main([*args, "--out", str(out)]) == 6
    d = json.loads(out.read_text())
    assert d["tau_seq_s"] > 0 and "ZeroDivisionError" in d["errors"]["reads"] and "lookup_s" not in d
    monkeypatch.undo()
    monkeypatch.setattr(E, "bulk_read", lambda *a, **k: {"lanes": torch.rand(3)})      # a kernel that is wrong
    assert M.main([*args, "--out", str(tmp_path / "x.json")]) == 5
    assert "MISMATCH" in capsys.readouterr().out and not (tmp_path / "x.json").exists()


@pytest.mark.gpu
def test_cuda_answer_and_bulk_kernels_match_the_cpu_path(ext):
    torch, E = ext
    no, ro = (torch.tensor(list(x), dtype=torch.uint8) for x in (NONCE, ROOT))
    lab = E.label_instances(E.instance_seeds(torch.tensor(list(SEED), dtype=torch.uint8), 5), 9)
    for hashed in (True, False):
        want = E.answer_chain(lab, no, ro, 3000, 4, 77, hashed)["nodes"]
        assert torch.equal(E.answer_chain(lab.cuda(), no, ro, 3000, 4, 77, hashed)["nodes"], want)
        assert torch.equal(E.answer_chain(lab.pin_memory(), no, ro, 3000, 4, 77, hashed, True)["nodes"], want)
    buf = torch.randint(-(1 << 62), 1 << 62, (1 << 20,), dtype=torch.int64)
    assert torch.equal(E.bulk_read(buf.cuda(), 4096)["lanes"], E.bulk_read(buf, 4096)["lanes"])


@pytest.mark.gpu
def test_cuda_kernels_match_the_cpu_path(ext):
    torch, E = ext
    assert torch.cuda.is_available() and E.with_cuda()
    seeds = E.instance_seeds(torch.tensor(list(SEED), dtype=torch.uint8), 257)
    lab_cpu = E.label_instances(seeds, 10)
    lab_gpu = E.label_instances(seeds.cuda(), 10)
    assert torch.equal(lab_gpu.cpu(), lab_cpu)
    assert torch.equal(E.merkle_trees(lab_gpu).cpu(), E.merkle_trees(lab_cpu))
    idx = torch.tensor([0, 1, 1000, lab_cpu.reshape(-1, 32).shape[0] - 1], dtype=torch.int64)
    assert torch.equal(E.gather(lab_gpu, idx.cuda()).cpu(), E.gather(lab_cpu, idx))


# ------------------------------------------------------------------------------------------------ the bulk check
def _key(torch, b: bytes):
    return torch.tensor(list(b), dtype=torch.uint8)


def test_bulk_check_cpu_path_matches_the_python_reference(ext):
    torch, X = ext
    from cvf_arena_blue import bulk as B
    for cost in (1, 3):
        buf = torch.empty(4 * 24, dtype=torch.int64)
        X.slow_fill(buf, _key(torch, SEED), cost, 500)
        want = struct.unpack("<96Q", b"".join(B.slow_label(SEED, 500 + i, cost) for i in range(24)))
        assert [v & B.MASK for v in buf.tolist()] == list(want)
    for gb, cost, walks, steps, granules in ((256, 1, 3, 5, 17), (4096, 3, 2, 3, 9), (1024, 2, 5, 7, 64)):
        sp = B.Spec(granules * gb, steps, walks, gb, cost)
        arena = torch.empty(sp.granules * sp.words, dtype=torch.int64)
        X.slow_fill(arena, _key(torch, SEED), cost, 0)
        want = [B.run_walk(NONCE, j, sp, lambda g: B.granule_words(SEED, g, sp)) for j in range(walks)]

        def got(buf=arena, n=walks, **kw):
            r = X.bulk_walk(buf, sp.granules, sp.words, _key(torch, NONCE), n, steps, **kw)
            return [v & B.MASK for v in r["states"].tolist()]
        split = sp.granules // 3
        assert got() == want
        assert got(arena[: split * sp.words].contiguous(), rest=arena[split * sp.words:].contiguous()) == want
        assert got(torch.empty(0, dtype=torch.int64), seed=_key(torch, SEED), cost=cost) == want
        assert got(n=2, first=walks - 2) == want[-2:]


def test_bulk_check_refuses_bad_arguments(ext):
    torch, X = ext
    a, k = torch.zeros(8 * 32, dtype=torch.int64), _key(torch, NONCE)
    for call in (lambda: X.bulk_walk(a, 8, 48, k, 1, 1),                                  # words not a multiple of 32
                 lambda: X.bulk_walk(a, 4, 32, k, 1, 1),                                  # buf larger than the arena
                 lambda: X.bulk_walk(a, 9, 32, k, 1, 1),                                  # neither rest nor seed
                 lambda: X.bulk_walk(a, 9, 32, k, 1, 1, rest=a, seed=k),                  # both
                 lambda: X.bulk_walk(a, 9, 32, k, 1, 1, rest=a),                          # rest of the wrong size
                 lambda: X.slow_fill(torch.zeros(6, dtype=torch.int64), k, 1, 0),         # not four words a label
                 lambda: X.slow_fill(a, k, 0, 0)):                                        # cost 0
        with pytest.raises(RuntimeError):
            call()


def test_bulk_measure_runs_on_the_cpu_path(ext, tmp_path):
    _, X = ext
    (tmp_path / "host.json").write_text(json.dumps({"bulk_bytes_per_s": 1e10, "bulk_cores": 2, "hash_s": 5e-7}))
    (tmp_path / "device.json").write_text(json.dumps({"link": {"gbps": 12.0}}))
    out = tmp_path / "bulk.json"
    r = subprocess.run([sys.executable, str(HERE / "redteam" / "bulk_measure.py"), "--cpu", "--ext-dir",
                        str(Path(X.__file__).parent), "--out", str(out), "--host-json", str(tmp_path / "host.json"),
                        "--device-json", str(tmp_path / "device.json")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    res = json.loads(out.read_text())
    assert "errors" not in res and res["cost"] == 4
    assert all(res["cheaters"][f]["seconds"] > 0 for f in ("in_host_0.02", "in_host_0.10"))
    assert 0.0 <= res["bound"]["allowance_0_ms"]["missing_at_most"] <= 1.0


SOLVER = """
import sys
sys.path.insert(0, sys.argv[1])
import tpow_v1 as T
sys.stdin.readline(), sys.stdout.buffer.write(b"READY tpow-v1\\n"), sys.stdout.buffer.flush()
for line in sys.stdin:
    _, seed, first, n = line.split()
    units = range(int(first), int(first) + int(n))
    d = T.Model(T.TPOW_TINY, bytes.fromhex(seed)).digests(list(units))
    out = b"".join(d[u] for u in units)
    sys.stdout.buffer.write(out if sys.argv[2] == "honest" else bytes(len(out)))
    sys.stdout.buffer.flush()
"""


@pytest.mark.parametrize("kind", ["honest", "zeros"])
def test_joint_measure_runs_on_the_cpu_path_and_audits_the_solver(ext, tmp_path, kind):
    """lucid_studio/joint_measure.py with a stand-in for Lucid's solver that speaks its protocol."""
    pytest.importorskip("fcntl")
    _, X = ext
    studio = HERE.parent / "lucid_studio"
    (tmp_path / "solver.py").write_text(SOLVER)
    rates = {"link_bps": 6.3e10, "host_bps": 1.5e11, "regen_bps": 6e10, "cache_bytes": 0.0}
    (tmp_path / "bulk.json").write_text(json.dumps({"bound": {"rates": rates}}))
    r = subprocess.run([sys.executable, str(studio / "joint_measure.py"), "--cpu", "--seconds", "0.3", "--period", "0.1",
                        "--ext-dir", str(Path(X.__file__).parent), "--out", str(tmp_path / "joint.json"),
                        "--bulk-json", str(tmp_path / "bulk.json"),
                        "--solver", sys.executable, str(tmp_path / "solver.py"), str(studio), kind], capture_output=True, text=True)
    res = json.loads((tmp_path / "joint.json").read_text())
    if kind == "zeros":
        assert r.returncode == 5 and "TPoW units" in res["error"]
        return
    assert r.returncode == 0, r.stdout + r.stderr
    assert set(res["tpow"]) == {"alone", "resident", "challenged", "alone_again"}
    assert all(p["audited"] == 16 and p["tops"] > 0 for p in res["tpow"].values())
    assert all(x["answers"] >= 3 and x["walks_checked"] == 2 for x in res["answer"].values())
    assert set(res["missing_at_most"]) == set(res["answer"]) == {"without_solver", "beside_solver"}


@pytest.mark.gpu
def test_bulk_check_cuda_matches_the_cpu_path(ext):
    torch, X = ext
    from cvf_arena_blue import bulk as B
    if not torch.cuda.is_available() or not X.with_cuda():
        pytest.fail("CVF_RUN_GPU=1 but no CUDA device or no CUDA build is visible")
    sp = B.Spec(1024 * 4096, steps=9, walks=96, granule_bytes=4096, cost=3)
    host = torch.empty(sp.granules * sp.words, dtype=torch.int64)
    X.slow_fill(host, _key(torch, SEED), sp.cost, 0)
    dev = torch.empty_like(host, device="cuda")
    X.slow_fill(dev, _key(torch, SEED), sp.cost, 0)
    assert torch.equal(dev.cpu(), host)
    want = X.bulk_walk(host, sp.granules, sp.words, _key(torch, NONCE), sp.walks, sp.steps)["states"]
    assert torch.equal(X.bulk_walk(dev, sp.granules, sp.words, _key(torch, NONCE), sp.walks, sp.steps)["states"], want)
    split = sp.granules - 100
    rest = host[split * sp.words:].pin_memory()
    got = X.bulk_walk(dev[: split * sp.words], sp.granules, sp.words, _key(torch, NONCE), sp.walks, sp.steps, rest=rest)
    assert torch.equal(got["states"], want)

