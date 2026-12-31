"""An approved list of operations as GPU machine code (closure.approval, row VP-2.12). The digests need nvcc and are skipped without it: in WSL,
CVF_NVCC=<sim folder>/venv/.../nvidia/cu13/bin/nvcc python3 -m pytest tests/test_approved_ops.py"""
import os
import shutil

import pytest

from closure import approval as A

NVCC = os.environ.get("CVF_NVCC") or shutil.which("nvcc")
needs_nvcc = pytest.mark.skipif(not NVCC, reason="no nvcc [UNCOMPILED_NO_NVCC]")
LIST = ["rms_norm", "matmul", "add_bias", "silu", "matmul", "softmax"]


def digest(ops, workdir=None):
    return A.approved_machine_code(ops, NVCC, workdir)["sha256"]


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
def test_the_same_list_gives_the_same_digest_in_two_folders(tmp_path):
    a, b = tmp_path / "a", tmp_path / "a much longer folder name"
    a.mkdir(), b.mkdir()
    one = A.approved_machine_code(LIST, NVCC, a)
    two = A.approved_machine_code(LIST, NVCC, b)
    assert one == two and one["arch"] == "sm_90" and one["bytes"] > 1000
    print(one)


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
