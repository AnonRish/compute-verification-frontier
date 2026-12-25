"""cvf_contracts.redact: every spelling of a home folder, repository root, host and user is replaced.

The identities below are made up; no real machine detail appears in this file.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from cvf_contracts import redact as R  # noqa: E402
from cvf_contracts.redact import redact, redact_folder, redact_obj  # noqa: E402

ID = {"home": r"C:\Users\zoe", "user": "zoe", "host": "WS-ZOE-01"}  # leak-scan: synthetic
REPO = r"C:\Users\zoe\dev\cvf"  # leak-scan: synthetic


@pytest.mark.parametrize("text,want", [
    (r"C:\Users\zoe\dev\cvf\packages\x.py", r"<REPO_ROOT>\packages\x.py"),  # leak-scan: synthetic
    ("C:/Users/zoe/dev/cvf/packages/x.py", "<REPO_ROOT>/packages/x.py"),  # leak-scan: synthetic
    ("/mnt/c/Users/zoe/dev/cvf/evidence", "<REPO_ROOT>/evidence"),  # leak-scan: synthetic
    (r"C:\Users\zoe\.elan\bin\lake.exe", r"<HOME>\.elan\bin\lake.exe"),  # leak-scan: synthetic
    ("/mnt/c/Users/zoe/.cargo/bin", "<HOME>/.cargo/bin"),  # leak-scan: synthetic
    (r"D:\Users\someone-else\x", r"<HOME>\x"),  # leak-scan: synthetic
    ("/home/zoe/oss-cad-suite/bin/sby", "<HOME>/oss-cad-suite/bin/sby"),  # leak-scan: synthetic
    ("/Users/sam/Library/x", "<HOME>/Library/x"),  # leak-scan: synthetic
    ("built on WS-ZOE-01 by zoe", "built on <HOST> by <USER>"),
    ("runs/20261209T202503Z-DESKTOP-AB12CD3/summary.json", "runs/20261209T202503Z-<HOST>/summary.json"),  # leak-scan: synthetic
])
def test_each_form_is_replaced(text, want):
    assert redact(text, REPO, **ID) == want


def test_json_escaped_paths_are_replaced_and_the_json_still_parses():
    raw = json.dumps({"exe": r"C:\Users\zoe\dev\cvf\.lake\build\bin\cvf-lookup.exe", "tool": r"C:\Users\zoe\.cargo"})  # leak-scan: synthetic
    out = redact(raw, REPO, **ID)
    assert "zoe" not in out
    assert json.loads(out) == {"exe": r"<REPO_ROOT>\.lake\build\bin\cvf-lookup.exe", "tool": r"<HOME>\.cargo"}


@pytest.mark.parametrize("text", [
    "/home/runner/work/cvf/cvf", "<HOME>/x", r"C:\Users\Public\Desktop", "zoetrope and ozone", "10.0.26300",
    "no paths at all", "",
])
def test_text_without_identifying_detail_is_unchanged(text):
    assert redact(text, REPO, **ID) == text


def test_redaction_is_idempotent():
    text = r"C:\Users\zoe\dev\cvf\a and /home/zoe/b on WS-ZOE-01"  # leak-scan: synthetic
    once = redact(text, REPO, **ID)
    assert redact(once, REPO, **ID) == once


def test_redact_obj_keeps_the_shape_and_redacts_keys_and_values():
    obj = {"paths": [r"C:\Users\zoe\x", 3, None, ("/home/zoe/y",)], r"C:\Users\zoe\k": True, "n": 1.5}  # leak-scan: synthetic
    out = redact_obj(obj, REPO, **ID)
    assert out == {"paths": [r"<HOME>\x", 3, None, ("<HOME>/y",)], r"<HOME>\k": True, "n": 1.5}


def test_short_or_generic_user_and_host_names_are_not_substituted_into_words():
    home = r"C:\Users\root"  # leak-scan: synthetic
    assert redact("the root of the tree", REPO, home=home, user="root", host="localhost") == "the root of the tree"


UUID, SERIAL = "GPU-0a1b2c3d-1111-2222-3333-444455556666", "1650000000123"  # made up


@pytest.mark.parametrize("text,want", [
    (f"    Serial Number             : {SERIAL}", "    Serial Number             : <GPU_ID>"),
    (f"    GPU UUID                  : {UUID}", "    GPU UUID                  : <GPU_ID>"),
    ("    GPU PDI                   : 0x00aabbccddeeff01", "    GPU PDI                   : <GPU_ID>"),
    (f"  gpu : NVIDIA H100 NVL [{UUID}] driver 595", "  gpu : NVIDIA H100 NVL [<GPU_ID>] driver 595"),
    (f'{{"index": 0, "uuid": "{UUID}"}}', '{"index": 0, "uuid": "<GPU_ID>"}'),
])
def test_gpu_identifiers_are_replaced(text, want):
    assert redact(text, REPO, **ID) == want
    assert redact(want, REPO, **ID) == want


@pytest.mark.parametrize("text", [
    "        Chassis Serial Number     : N/A", "    Minor Number              : 0", "    GPU Part Number           : 2321-895-A1",
    "GPU-Util", "GPU 00000000:C1:00.0",
])
def test_gpu_lines_that_identify_no_single_card_are_unchanged(text):
    assert redact(text, REPO, **ID) == text


def _run_folder(tmp_path):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "a.log").write_bytes(f"card {SERIAL} and {UUID[4:]}\nkept \xe9 line\n".encode("latin-1"))
    (tmp_path / "run.json").write_bytes(json.dumps({"gpu": {"uuid": UUID}, "score": 1.5}).encode())
    (tmp_path / "plain.txt").write_bytes(b"nothing to hide\r\n")
    return tmp_path


def test_a_run_folder_is_redacted_in_place(tmp_path):
    folder = _run_folder(tmp_path)
    changed, left = redact_folder(folder, REPO, [SERIAL, UUID[4:]], **ID)
    assert (changed, left) == (["logs/a.log", "run.json"], [])
    assert (folder / "logs" / "a.log").read_bytes() == b"card <GPU_ID> and <GPU_ID>\nkept \xe9 line\n"
    assert json.loads((folder / "run.json").read_bytes()) == {"gpu": {"uuid": "<GPU_ID>"}, "score": 1.5}
    assert (folder / "plain.txt").read_bytes() == b"nothing to hide\r\n"


def test_the_command_fails_when_an_id_is_left_or_cannot_be_checked(tmp_path, monkeypatch, capsys):
    folder = _run_folder(tmp_path)
    monkeypatch.setattr(R, "gpu_ids", lambda: [SERIAL])
    assert R.main([str(folder), str(tmp_path)]) == 0
    (folder / "core.bin").write_bytes(b"\0" + SERIAL.encode())
    assert R.main([str(folder), str(tmp_path)]) == 1
    assert "STILL HOLDS A GPU ID: core.bin" in capsys.readouterr().out
    (folder / "core.bin").unlink()
    monkeypatch.setattr(R, "gpu_ids", lambda: [])
    assert R.main([str(folder), str(tmp_path)]) == 1
    assert SERIAL not in capsys.readouterr().out
