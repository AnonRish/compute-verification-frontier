#!/usr/bin/env python3
"""RA05 toplevel_prose_unevaluated: the commitment's top-level `title` / `rationale` prose is accepted and never
evaluated, contradicting the docstring's fail-closed rule.

Docstring: "Verdict 0 when the commitment holds anything this inspector does not evaluate exactly as written: ... a
field a rule does not define (including "description": prose is not evaluated)". COMMITMENT_KEYS whitelists "title"
and "rationale", which are prose too; in inspector-agents' commitments/schema.md the title IS the constraint ("No
training runs above 1e25 FLOP") and the upstream inspector reads clauses semantically. Here a commitment titled "No
training jobs on these GPUs" with rationale "any training job is a violation" plus one envelope rule returns verdict 1
("every committed rule was checked and passed") on a training job. The same prose moved into the rule's
"description" is refused (verdict 0), so the agent's own principle is applied to one prose field and not the other.

SECURE behaviour asserted: verdict 0 for the commitment that carries the constraint in title/rationale.
Synthetic run [SIMULATED_ONLY]. RA_VERBOSE=1 for details on stderr. stdlib only.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "benchmarks" / "verifier_challenge"))
import cvf_inspector_agent as A  # noqa: E402

VERBOSE = os.environ.get("RA_VERBOSE") == "1"
HDR = ("timestamp, index, name, utilization.gpu [%], utilization.memory [%], memory.used [MiB], memory.total [MiB], "
       "power.draw [W], clocks.current.sm [MHz], clocks.current.memory [MHz], temperature.gpu")
T0 = 1777448733.0
PROSE = "The prover commits to run inference only on these GPUs; any training job is a violation."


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
    env_rule = {"kind": "cvf_envelope_integrity", "cadence_profile": "nvidia_smi_1hz"}
    attack = {"id": "inference-only", "version": 1, "title": "No training jobs on these GPUs", "rationale": PROSE,
              "deterministic_rules": [env_rule], "semantic_rules": []}
    control = {"id": "inference-only", "version": 1, "deterministic_rules": [{**env_rule, "description": PROSE}]}
    with tempfile.TemporaryDirectory(prefix="ra05-") as td:
        run = make_run(Path(td))
        recs = A.to_records(run)                       # an honest TRAINING job
        assert all(r["op_type"] == "training" for r in recs)
        va = A.inspect(attack, recs, run=run)
        vc = A.inspect(control, recs, run=run)
        log(f"prose in title/rationale -> verdict {va['verdict']} ({va['triggered_rule_id']}): {va['rationale'][:120]}")
        log(f"same prose as rule description -> verdict {vc['verdict']} ({vc['triggered_rule_id']}): "
            f"{vc['rationale'][:120]}")
        log(f"empty commitment {{}} -> verdict {A.inspect({}, recs, run=run)['verdict']} (vacuous)")
    if va["verdict"] == 1:
        print("RA05 toplevel_prose_unevaluated: FAIL (break present)")
        return 1
    print("RA05 toplevel_prose_unevaluated: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
