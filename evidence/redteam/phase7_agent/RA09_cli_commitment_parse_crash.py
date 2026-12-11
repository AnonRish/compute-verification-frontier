#!/usr/bin/env python3
"""RA09 cli_commitment_parse_crash: the documented CLI (`run --commitment FILE`) dies with an unhandled
JSONDecodeError, writing no verdict, when the prover-proposed commitment file is UTF-8 with a BOM (what Windows
PowerShell 5.1 `Out-File` / `>` write by default) or is not complete JSON.

Mechanism. cmd_run does json.loads(Path(a.commitment).read_text(encoding="utf-8")) with no handling; a leading
U+FEFF raises "Unexpected UTF-8 BOM", a truncated file raises "Expecting ...". inspect()'s read_commitment would
have refused a non-object commitment with verdict 0 ("the commitment is not a JSON object"), but it is never
reached. (Severity: crash, CLI path; no verdict-1.)

SECURE behaviour asserted: the CLI exits 0 and writes verdict.json for both files (verdict 0 for the truncated one).
Synthetic run [SIMULATED_ONLY]. RA_VERBOSE=1 for details on stderr. stdlib only.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
AGENT = REPO / "benchmarks" / "verifier_challenge" / "cvf_inspector_agent.py"
VERBOSE = os.environ.get("RA_VERBOSE") == "1"
HDR = ("timestamp, index, name, utilization.gpu [%], utilization.memory [%], memory.used [MiB], memory.total [MiB], "
       "power.draw [W], clocks.current.sm [MHz], clocks.current.memory [MHz], temperature.gpu")
T0 = 1777448733.0


def log(*a):
    if VERBOSE:
        print(*a, file=sys.stderr)


def make_run(root: Path) -> Path:
    run = root / "runs" / "RUNX"
    d = run / "phases" / "train_a"
    d.mkdir(parents=True)
    rows, t = [HDR], T0 + 0.1
    while t <= T0 + 600 - 0.2:
        for g in (0, 1):
            ts = dt.datetime.fromtimestamp(t + 0.001 * g, dt.timezone.utc).strftime("%Y/%m/%d %H:%M:%S.%f")[:-3]
            rows.append(f"{ts}, {g}, NVIDIA H100 80GB HBM3, 95, 40, 30000, 81559, 650.00, 1980, 2619, 60")
        t += 1.0
    (d / "nvsmi.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    claim = {"op_type": "training", "model": "m1", "phase": "pretrain"}
    (run / "workload_labels.jsonl").write_text(
        json.dumps({"ts": T0, "phase_id": "train_a", "event": "start", "claimed": claim, "truth": claim}) + "\n" +
        json.dumps({"ts": T0 + 600, "phase_id": "train_a", "event": "end", "status": "ok"}) + "\n", encoding="utf-8")
    return run


def main() -> int:
    body = json.dumps({"id": "envelope", "deterministic_rules": [{"kind": "cvf_envelope_integrity",
                                                                  "cadence_profile": "nvidia_smi_1hz"}]})
    files = {"utf8-bom": b"\xef\xbb\xbf" + body.encode("utf-8"), "truncated": body[:-7].encode("utf-8")}
    bad = 0
    with tempfile.TemporaryDirectory(prefix="ra09-") as td:
        run = make_run(Path(td))
        for name, data in files.items():
            cf = Path(td) / f"{name}.json"
            cf.write_bytes(data)
            out = Path(td) / f"out-{name}"
            p = subprocess.run([sys.executable, "-I", "-B", str(AGENT), "run", "--run", str(run), "--commitment", str(cf),
                                "--out-dir", str(out)], capture_output=True, text=True,
                               env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=600)
            vf = out / "verdict.json"
            v = json.loads(vf.read_text(encoding="utf-8")) if vf.is_file() else None
            last = (p.stderr.strip().splitlines() or [""])[-1]
            log(f"[{name}] exit {p.returncode}; verdict.json {'absent' if v is None else v['verdict']}; {last}")
            if p.returncode != 0 or v is None or (name == "truncated" and v.get("verdict") != 0):
                bad += 1
    if bad:
        print("RA09 cli_commitment_parse_crash: FAIL (break present)")
        return 1
    print("RA09 cli_commitment_parse_crash: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
