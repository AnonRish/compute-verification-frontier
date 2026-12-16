"""Tests marked `gpu` need a CUDA device and are deselected (not skipped) unless CVF_RUN_GPU=1.

    CVF_RUN_GPU=1 python -m pytest -q benchmarks/verification_arena/tests -m gpu
"""
from __future__ import annotations

import os

import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "gpu: needs a CUDA device; deselected unless CVF_RUN_GPU=1")


def pytest_collection_modifyitems(config, items):
    if os.environ.get("CVF_RUN_GPU") == "1":
        return
    keep, drop = [], []
    for item in items:
        (drop if item.get_closest_marker("gpu") else keep).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep
