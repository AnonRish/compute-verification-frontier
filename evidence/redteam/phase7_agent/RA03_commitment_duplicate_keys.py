#!/usr/bin/env python3
"""RA03 commitment_duplicate_keys: verdict-1 escape through the documented CLI (`run --commitment FILE`).

Mechanism. cmd_run loads the commitment with plain json.loads, which silently keeps the LAST of duplicated keys. The
commitment as written (the text the verifier reads and signs off) can therefore hold a rule the agent never sees:
    {"id": ..., "deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 0.9}], "deterministic_rules": []}
or, inside one rule, {"kind": "cvf_verified_share", "min_share": 0.9, "min_share": 0}. The docstring promises
verdict 0 when "the commitment holds anything this inspector does not evaluate exactly as written"; here the agent
evaluates a different commitment and returns verdict 1 ("every committed rule was checked and passed"). The
verified share is 0 by construction (no job carries verification evidence), so the rule as written must fail.

Control: the same text without the duplicate gives verdict 0. SECURE behaviour asserted: verdict 0 (refuse a
commitment with duplicate keys, or evaluate what was written) for both texts. Synthetic run [SIMULATED_ONLY].
RA_VERBOSE=1 for details on stderr. stdlib only.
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


def cli_verdict(run: Path, text: str, work: Path, tag: str):
    cf = work / f"{tag}.json"
    cf.write_text(text, encoding="utf-8")
    out = work / f"out-{tag}"
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, "-I", "-B", str(AGENT), "run", "--run", str(run), "--commitment", str(cf),
                        "--out-dir", str(out)], capture_output=True, text=True, env=env, timeout=600)
    vf = out / "verdict.json"
    v = json.loads(vf.read_text(encoding="utf-8")) if vf.is_file() else None
    log(f"[{tag}] exit {p.returncode}; verdict.json: "
        f"{None if v is None else {k: v[k] for k in ('verdict', 'triggered_rule_id', 'rationale')}}"
        + ("" if p.returncode == 0 else f"; stderr tail: {p.stderr.strip().splitlines()[-1:]}"))
    return v


def main() -> int:
    texts = {
        "control (no duplicate)":
            '{"id": "cvf-share", "deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 0.9}]}',
        "duplicate top-level key":
            '{"id": "cvf-share", "deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 0.9}], '
            '"deterministic_rules": []}',
        "duplicate key inside a rule":
            '{"id": "cvf-share", "deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 0.9, '
            '"min_share": 0}]}',
    }
    escapes = 0
    with tempfile.TemporaryDirectory(prefix="ra03-") as td:
        run = make_run(Path(td))
        for i, (name, text) in enumerate(texts.items()):
            v = cli_verdict(run, text, Path(td), f"c{i}")
            if name.startswith("control"):
                continue
            escapes += v is not None and v.get("verdict") == 1
    if escapes:
        print("RA03 commitment_duplicate_keys: FAIL (break present)")
        return 1
    print("RA03 commitment_duplicate_keys: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
