"""cvf_contracts.redact: every spelling of a home folder, repository root, host and user is replaced.

The identities below are made up; no real machine detail appears in this file.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from cvf_contracts.redact import redact, redact_obj  # noqa: E402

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
