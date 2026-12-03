"""Shared wire contracts of the compute-verification-frontier workspace (stdlib only).

Data lives next to this package: ``schemas/`` (JSON Schemas and binary layouts), ``golden/`` (golden vectors),
``spec/`` (vendored specification texts). ``checks/`` holds the RFC-0008 negative-control harness.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"
GOLDEN = ROOT / "golden"

__all__ = ["GOLDEN", "ROOT", "SCHEMAS"]
