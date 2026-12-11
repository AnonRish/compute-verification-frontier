#!/usr/bin/env python3
"""EdgeTelemetryEnvelope (`cvf-edge-envelope/1`): a vendor-neutral JSON wrapper for device telemetry.

Any fleet manager (MDM, IoT, robotics, datacenter DCIM) can emit one of these with no code from this repository and
no vendor SDK: it is plain JSON plus files, every stream pinned by a whole-file SHA-256 (64 lowercase hex). The
inspector (`inspector.py`) refuses an envelope whose streams are unhashed, mis-hashed or have dropped samples.

    python edge_envelope.py schema                       # print the JSON Schema
    python edge_envelope.py validate env.json            # exit 0 valid, 1 invalid (problems as JSON)
    python edge_envelope.py wrap --device-id D --device-class gpu --producer "my-mdm 1.2" \\
        --start 2026-12-01T00:00:00Z --end 2026-12-01T01:00:00Z \\
        --stream busy=busy:fraction:1.0:busy.csv --stream units=units:count:1.0:units.csv \\
        --artifact chain.jsonl=run/chain.jsonl --out env.json
    python edge_envelope.py from-trial TRIAL_DIR --out env.json   # a closure trial folder as an envelope

Standard library only. Nothing here is specific to a vendor, a GPU, or this repository's pilot.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path, PurePosixPath

SCHEMA_ID = "cvf-edge-envelope/1"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
DEVICE_CLASSES = ("gpu", "edge-accelerator", "cpu", "robot", "iot", "other")
STREAM_KINDS = ("busy", "units", "level", "clock_mhz", "power_w", "dcbus_w", "tokens", "pcap_bytes", "other")
TOP_KEYS = {"schema", "device", "source", "window", "streams", "artifacts"}

JSON_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": SCHEMA_ID,
    "title": "EdgeTelemetryEnvelope",
    "type": "object",
    "required": ["schema", "device", "source", "window", "streams"],
    "additionalProperties": False,
    "patternProperties": {"^x-": {}},
    "properties": {
        "schema": {"const": SCHEMA_ID},
        "device": {"type": "object", "required": ["id", "class"], "additionalProperties": False,
                   "properties": {"id": {"type": "string", "minLength": 1, "maxLength": 128},
                                  "class": {"enum": list(DEVICE_CLASSES)},
                                  "site": {"type": "string", "maxLength": 128}}},
        "source": {"type": "object", "required": ["producer"], "additionalProperties": False,
                   "properties": {"producer": {"type": "string", "minLength": 1, "maxLength": 128},
                                  "producer_version": {"type": "string", "maxLength": 64}}},
        "window": {"type": "object", "required": ["start_utc", "end_utc"], "additionalProperties": False,
                   "properties": {"start_utc": {"type": "string"}, "end_utc": {"type": "string"}}},
        "streams": {"type": "array", "minItems": 1, "items": {
            "type": "object", "required": ["name", "kind", "unit", "period_s", "sha256"],
            "additionalProperties": False,
            "properties": {
                "name": {"type": "string", "pattern": NAME.pattern},
                "kind": {"enum": list(STREAM_KINDS)},
                "unit": {"type": "string", "maxLength": 32},
                "period_s": {"type": "number", "exclusiveMinimum": 0},
                "t0_s": {"type": "number"},
                "values": {"type": "array", "items": {"type": "number"}},
                "file": {"type": "string"},
                "sha256": {"type": "string", "pattern": HEX64.pattern, "minLength": 64, "maxLength": 64}},
            "oneOf": [{"required": ["values"]}, {"required": ["file"]}]}},
        "artifacts": {"type": "array", "items": {
            "type": "object", "required": ["name", "path", "sha256"], "additionalProperties": False,
            "properties": {"name": {"type": "string", "maxLength": 128}, "path": {"type": "string"},
                           "sha256": {"type": "string", "pattern": HEX64.pattern, "minLength": 64, "maxLength": 64}}}},
    },
    "description": ("Hash rules: an inline stream's sha256 is over the UTF-8 bytes of json.dumps(values, "
                    "separators=(',', ':')); a file stream's or artifact's is over the file's bytes. Paths are "
                    "relative to the envelope's folder, POSIX-style, with no '..' and no drive or root. A file "
                    "stream is CSV: one value per line, or 't_s,value' per line; a non-numeric first line is a "
                    "header. Keys beginning with 'x-' at the top level are vendor extensions and are ignored."),
}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def inline_digest(values) -> str:
    return sha256_bytes(json.dumps(values, separators=(",", ":")).encode("utf-8"))


def safe_rel(base: Path, rel: str) -> Path | None:
    """Resolve a relative POSIX path under base; None if it escapes, is absolute, or names a drive."""
    if not isinstance(rel, str) or not rel or "\\" in rel or ":" in rel:
        return None
    p = PurePosixPath(rel)
    if p.is_absolute() or any(part in ("..", "") for part in p.parts):
        return None
    full = (base / Path(*p.parts)).resolve()
    try:
        full.relative_to(base.resolve())
    except ValueError:
        return None
    return full


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def validate(env, base: Path) -> list[str]:
    """Structural and hash problems; [] means valid. Hashes of files are recomputed here."""
    probs: list[str] = []
    if not isinstance(env, dict):
        return ["envelope is not a JSON object"]
    for k in env:
        if k not in TOP_KEYS and not k.startswith("x-"):
            probs.append(f"unknown top-level key {k!r} (vendor extensions must start with 'x-')")
    if env.get("schema") != SCHEMA_ID:
        probs.append(f"schema must be {SCHEMA_ID!r}")
    dev = env.get("device")
    if not isinstance(dev, dict) or not isinstance(dev.get("id"), str) or not dev.get("id"):
        probs.append("device.id must be a non-empty string")
    elif dev.get("class") not in DEVICE_CLASSES:
        probs.append(f"device.class must be one of {DEVICE_CLASSES}")
    src = env.get("source")
    if not isinstance(src, dict) or not isinstance(src.get("producer"), str) or not src.get("producer"):
        probs.append("source.producer must be a non-empty string")
    win = env.get("window")
    if not isinstance(win, dict) or not all(isinstance(win.get(k), str) for k in ("start_utc", "end_utc")):
        probs.append("window.start_utc and window.end_utc are required strings")
    streams = env.get("streams")
    if not isinstance(streams, list) or not streams:
        probs.append("streams must be a non-empty list")
        streams = []
    seen = set()
    for i, s in enumerate(streams):
        tag = f"streams[{i}]"
        if not isinstance(s, dict):
            probs.append(f"{tag} is not an object")
            continue
        extra = set(s) - {"name", "kind", "unit", "period_s", "t0_s", "values", "file", "sha256"}
        if extra:
            probs.append(f"{tag} has unknown keys {sorted(extra)}")
        name = s.get("name")
        if not isinstance(name, str) or not NAME.fullmatch(name):
            probs.append(f"{tag}.name must match {NAME.pattern}")
        elif name in seen:
            probs.append(f"{tag}.name {name!r} is duplicated")
        seen.add(name)
        if s.get("kind") not in STREAM_KINDS:
            probs.append(f"{tag}.kind must be one of {STREAM_KINDS}")
        if not isinstance(s.get("unit"), str):
            probs.append(f"{tag}.unit must be a string")
        if not _num(s.get("period_s")) or s["period_s"] <= 0:
            probs.append(f"{tag}.period_s must be a finite number > 0")
        if "t0_s" in s and not _num(s["t0_s"]):
            probs.append(f"{tag}.t0_s must be a finite number")
        digest = s.get("sha256")
        if not isinstance(digest, str) or not HEX64.fullmatch(digest):
            probs.append(f"{tag}.sha256 must be 64 lowercase hex characters (unhashed telemetry is refused)")
            digest = None
        has_v, has_f = "values" in s, "file" in s
        if has_v == has_f:
            probs.append(f"{tag} needs exactly one of 'values' and 'file'")
            continue
        if has_v:
            v = s["values"]
            if not isinstance(v, list) or not all(_num(x) for x in v):
                probs.append(f"{tag}.values must be a list of finite numbers")
            elif digest and inline_digest(v) != digest:
                probs.append(f"{tag}.sha256 does not match its values")
        else:
            p = safe_rel(base, s["file"])
            if p is None:
                probs.append(f"{tag}.file {s['file']!r} is not a safe relative path")
            elif not p.is_file():
                probs.append(f"{tag}.file {s['file']!r} does not exist")
            elif digest and sha256_bytes(p.read_bytes()) != digest:
                probs.append(f"{tag}.sha256 does not match the bytes of {s['file']!r}")
    arts = env.get("artifacts", [])
    if not isinstance(arts, list):
        probs.append("artifacts must be a list")
        arts = []
    for i, a in enumerate(arts):
        tag = f"artifacts[{i}]"
        if not isinstance(a, dict) or set(a) - {"name", "path", "sha256"}:
            probs.append(f"{tag} must be an object with name, path, sha256 only")
            continue
        digest = a.get("sha256")
        if not isinstance(digest, str) or not HEX64.fullmatch(digest):
            probs.append(f"{tag}.sha256 must be 64 lowercase hex characters")
            continue
        p = safe_rel(base, a.get("path"))
        if p is None:
            probs.append(f"{tag}.path {a.get('path')!r} is not a safe relative path")
        elif not p.is_file():
            probs.append(f"{tag}.path {a.get('path')!r} does not exist")
        elif sha256_bytes(p.read_bytes()) != digest:
            probs.append(f"{tag}.sha256 does not match the bytes of {a.get('path')!r}")
    return probs


def parse_csv(text: str):
    """(t or None, values). One column: values; two columns: t_s,value. A non-numeric first line is a header."""
    ts, vs = [], []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for n, ln in enumerate(lines):
        cells = [c.strip() for c in ln.split(",")]
        try:
            nums = [float(c) for c in cells]
        except ValueError:
            if n == 0:
                continue
            raise ValueError(f"line {n + 1}: not numeric: {ln[:60]!r}")
        if not all(math.isfinite(x) for x in nums):
            raise ValueError(f"line {n + 1}: not a finite number: {ln[:60]!r}")
        if len(nums) == 1:
            vs.append(nums[0])
        elif len(nums) == 2:
            ts.append(nums[0])
            vs.append(nums[1])
        else:
            raise ValueError(f"line {n + 1}: expected 1 or 2 columns")
    if ts and len(ts) != len(vs):
        raise ValueError("mixed one- and two-column lines")
    return (ts or None), vs


def load_stream(s: dict, base: Path):
    """(t_s list, values list). The file is read ONCE and its hash is checked on the very bytes that are parsed, so
    a file swapped after validate() is refused here (no check-then-read gap). Regular streams get t0 + k * period."""
    if "values" in s:
        if inline_digest(s["values"]) != s.get("sha256"):
            raise ValueError(f"{s.get('name')}: sha256 does not match its values")
        t, v = None, [float(x) for x in s["values"]]
    else:
        p = safe_rel(base, s["file"])
        if p is None:
            raise ValueError(f"{s.get('name')}: unsafe path")
        raw = p.read_bytes()
        if sha256_bytes(raw) != s.get("sha256"):
            raise ValueError(f"{s.get('name')}: the bytes read do not match sha256 (changed after validation?)")
        t, v = parse_csv(raw.decode("utf-8"))
    if t is None:
        t0, dt = float(s.get("t0_s", 0.0)), float(s["period_s"])
        t = [t0 + k * dt for k in range(len(v))]
    return t, v


def _parse_kv(spec: str, n: int, what: str):
    name, _, rest = spec.partition("=")
    parts = rest.split(":", n - 1) if rest else []
    if not name or len(parts) != n:
        raise SystemExit(f"bad --{what} {spec!r}")
    return name, parts


def cmd_wrap(a) -> int:
    out = Path(a.out).resolve()
    base = out.parent
    env = {"schema": SCHEMA_ID, "device": {"id": a.device_id, "class": a.device_class},
           "source": {"producer": a.producer}, "window": {"start_utc": a.start, "end_utc": a.end},
           "streams": [], "artifacts": []}
    for spec in a.stream:
        name, (kind, unit, period, path) = _parse_kv(spec, 4, "stream")
        p = Path(path).resolve()
        rel = p.relative_to(base).as_posix()
        env["streams"].append({"name": name, "kind": kind, "unit": unit, "period_s": float(period),
                               "file": rel, "sha256": sha256_bytes(p.read_bytes())})
    for spec in a.artifact:
        name, (path,) = _parse_kv(spec, 1, "artifact")
        p = Path(path).resolve()
        env["artifacts"].append({"name": name, "path": p.relative_to(base).as_posix(),
                                 "sha256": sha256_bytes(p.read_bytes())})
    probs = validate(env, base)
    if probs:
        print(json.dumps({"valid": False, "problems": probs}, indent=1))
        return 1
    out.write_text(json.dumps(env, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


TRIAL_FILES = ("chain.jsonl", "signature.json", "prereg.json", "results.json", "raw.npz", "schedule_reveal.json")


def cmd_from_trial(a) -> int:
    """Describe a closure trial folder as an envelope: its files become hashed artifacts (the envelope sits in the
    trial folder). No telemetry is re-encoded; the inspector reads raw.npz itself."""
    d = Path(a.trial).resolve()
    out = Path(a.out).resolve() if a.out else d / "envelope.json"
    if out.parent != d:
        raise SystemExit("--out must be inside the trial folder (artifact paths are relative to it)")
    arts = [{"name": f, "path": f, "sha256": sha256_bytes((d / f).read_bytes())} for f in TRIAL_FILES
            if (d / f).is_file()]
    env = {"schema": SCHEMA_ID, "device": {"id": a.device_id or d.name, "class": "gpu"},
           "source": {"producer": "closure trial folder"},
           "window": {"start_utc": a.start or "unknown", "end_utc": a.end or "unknown"},
           "streams": [{"name": "files", "kind": "other", "unit": "count", "period_s": 1.0,
                        "values": [len(arts)], "sha256": inline_digest([len(arts)])}],
           "artifacts": arts}
    out.write_text(json.dumps(env, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="edge_envelope", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("schema", help="print the JSON Schema")
    v = sub.add_parser("validate", help="validate an envelope and recompute its hashes")
    v.add_argument("envelope")
    w = sub.add_parser("wrap", help="build an envelope from CSV streams and artifact files")
    w.add_argument("--device-id", required=True)
    w.add_argument("--device-class", required=True, choices=DEVICE_CLASSES)
    w.add_argument("--producer", required=True)
    w.add_argument("--start", required=True)
    w.add_argument("--end", required=True)
    w.add_argument("--stream", action="append", default=[], help="name=kind:unit:period_s:path.csv")
    w.add_argument("--artifact", action="append", default=[], help="name=path")
    w.add_argument("--out", required=True)
    t = sub.add_parser("from-trial", help="describe a closure trial folder as an envelope")
    t.add_argument("trial")
    t.add_argument("--out")
    t.add_argument("--device-id")
    t.add_argument("--start")
    t.add_argument("--end")
    a = ap.parse_args(argv)
    if a.cmd == "schema":
        print(json.dumps(JSON_SCHEMA, indent=1))
        return 0
    if a.cmd == "validate":
        p = Path(a.envelope).resolve()
        try:
            env = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(json.dumps({"valid": False, "problems": [f"cannot read envelope: {e}"]}))
            return 1
        probs = validate(env, p.parent)
        print(json.dumps({"valid": not probs, "problems": probs}, indent=1))
        return 0 if not probs else 1
    if a.cmd == "wrap":
        return cmd_wrap(a)
    return cmd_from_trial(a)


if __name__ == "__main__":
    sys.exit(main())
