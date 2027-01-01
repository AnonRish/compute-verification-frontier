"""An approved list of operations as GPU machine code (closure.approval, row VP-2.12). The digests need nvcc and are skipped without it: in WSL,
CVF_NVCC=<sim folder>/venv/.../nvidia/cu13/bin/nvcc python3 -m pytest tests/test_approved_ops.py"""
import hashlib
import os
import shutil
import struct
import subprocess

import pytest

from closure import approval as A

NVCC = os.environ.get("CVF_NVCC") or shutil.which("nvcc")
needs_nvcc = pytest.mark.skipif(not NVCC, reason="no nvcc [UNCOMPILED_NO_NVCC]")
LIST = ["rms_norm", "matmul", "add_bias", "silu", "matmul", "softmax"]
ARCHES = ("sm_90", "sm_100", "sm_103", "sm_107")          # H100 and H200, B200, B300, Rubin


def known(arch):
    """Skips a chip that this nvcc doesn't know yet."""
    if arch not in subprocess.run([NVCC, "--help"], capture_output=True, text=True).stdout.replace("'", " ").split():
        pytest.skip(f"this nvcc has no {arch}")
    return arch


def digest(ops, workdir=None, arch="sm_90"):
    return A.approved_machine_code(ops, NVCC, workdir, arch)["code_sha256"]


def test_a_name_outside_the_set_is_refused_with_or_without_a_compiler():
    for bad in (["matmul", "backward"], ["matmul; }"], [], [None]):
        with pytest.raises(ValueError, match="REFUSE"):
            A.approved_machine_code(bad, NVCC)


def test_without_nvcc_it_refuses_and_says_so(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    for nvcc in (None, str(tmp_path / "nvcc")):
        with pytest.raises(RuntimeError, match="no nvcc"):
            A.approved_machine_code(LIST, nvcc)


def test_only_an_elf_file_with_code_is_read():
    for junk in (b"", b"#!/bin/sh\n", b"\x7fELF\x01\x01" + bytes(80)):
        with pytest.raises(ValueError):
            A.machine_code(junk)


@needs_nvcc
@pytest.mark.parametrize("arch", ARCHES)
def test_the_same_list_gives_the_same_digest_in_two_folders(tmp_path, arch):
    a, b = tmp_path / "a", tmp_path / "a much longer folder name"
    a.mkdir(), b.mkdir()
    one = A.approved_machine_code(LIST, NVCC, a, known(arch))
    two = A.approved_machine_code(LIST, NVCC, b, arch)
    assert one == two and one["arch"] == arch and one["bytes"] > 1000
    print(one)


@needs_nvcc
@pytest.mark.parametrize("arch", ARCHES)
def test_every_form_of_the_code_counts_as_code(tmp_path, arch):
    """For Blackwell and Rubin the file holds the code twice. One changed byte in either has to show, and a kernel that starts elsewhere, which leaves the code as it is,
    shows in the digest of the whole file."""
    src, out = tmp_path / "a.cu", tmp_path / "a.cubin"
    src.write_text(A.cuda_source(LIST))
    subprocess.run([NVCC, "-cubin", f"-arch={known(arch)}", "-O3", str(src), "-o", str(out)], check=True, capture_output=True)
    cubin = out.read_bytes()
    forms = [(n, code) for n, code in A.machine_code(cubin) if n.endswith("text.approved") and "rel" not in n]
    assert [n for n, _ in forms] == ([".text.approved"] if arch == "sm_90" else [".nv.capmerc.text.approved", ".text.approved"])
    for name, code in forms:
        at = cubin.index(code) + len(code) // 2
        changed = cubin[:at] + bytes([cubin[at] ^ 1]) + cubin[at + 1:]
        assert A.machine_code(changed) != A.machine_code(cubin), name
    size = next(len(code) for n, code in forms if n == ".text.approved")
    at = cubin.index(struct.pack("<QQ", 0, size))           # the kernel's symbol: where it starts in .text, and how long it is
    moved = cubin[:at] + struct.pack("<Q", 128) + cubin[at + 8:]
    assert A.machine_code(moved) == A.machine_code(cubin) and hashlib.sha256(moved).digest() != hashlib.sha256(cubin).digest()


@needs_nvcc
def test_a_changed_added_removed_or_swapped_operation_gives_another_digest():
    base = digest(LIST)
    changed = [LIST[:i] + [op] + LIST[i + 1:] for i in (1, 3) for op in A.GPU_OPS if op != LIST[i]]
    added = [LIST[:2] + [op] + LIST[2:] for op in A.GPU_OPS]
    swapped = [LIST[:i] + [LIST[i + 1], LIST[i]] + LIST[i + 2:] for i in range(len(LIST) - 1)]
    seen = {tuple(x): digest(x) for x in changed + added + swapped + [LIST[:-1]]}
    assert base not in seen.values(), [k for k, v in seen.items() if v == base]


@needs_nvcc
def test_one_changed_constant_gives_another_digest(monkeypatch):
    base = digest(["gelu"])
    monkeypatch.setitem(A.GPU_OPS, "gelu", A.GPU_OPS["gelu"].replace("0.70710678f", "0.70710670f"))
    assert digest(["gelu"]) != base
