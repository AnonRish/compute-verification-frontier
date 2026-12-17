"""The C++ core of the CUDA kernels (kernels/cvf_arena_core.h) against the Python reference, byte for byte.

    python -m pytest -q benchmarks/verification_arena/tests/test_arena_kernels_native.py

cvf_arena_core.h is the one source of every byte the CUDA kernels write. These tests compile it on the host ($CXX,
or c++, g++, clang++ or MSVC's cl on PATH) as core_selftest, and as the CPU path of the PyTorch extension (which
also needs Python's headers), and require the
same parents, labels, Merkle roots, challenges, chained challenges, instance roots and noise as protocol.py and
exhaustive.py. Without a host compiler they skip, saying so; CI (ubuntu-latest) has g++. The CUDA kernels
themselves are [UNCOMPILED_NO_NVCC]; the `gpu`-marked test compares them with the CPU path on a CUDA device and is
deselected unless CVF_RUN_GPU=1.
"""
from __future__ import annotations

import json
import os
import shutil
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
