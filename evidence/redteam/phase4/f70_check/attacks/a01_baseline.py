"""Baselines (no tampering): for each legacy bundle (runs 3-8) and each control sim trial, print the canonical prereg
SHA-256, whether cfg has busy_idle_floor, the analysis/calibration/campaign, and run `closure verify` and
`closure reanalyze` (registered analysis) on an untouched scratch copy.

    python -I a01_baseline.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402


def trials():
    out = {}
    for name in ("run3", "run4", "run5", "run6", "run7", "run8"):
        out[name] = next((H.SCRATCH / "legacy" / name).rglob("prereg.json")).parent
    for p in sorted(H.SCRATCH.glob("sim_*")):
        out[p.name] = p
    return out


def main():
    rows = {}
    for name, d in trials().items():
        pre = json.loads((d / "prereg.json").read_text(encoding="utf-8"))
        cfg = pre.get("cfg", {})
        h = H.sha(H.canon(pre))
        r = H.closure(f"baseline_verify_{name}", ["verify", d])
        try:
            v = json.loads(r["stdout"].strip().splitlines()[-1])
        except Exception:
            v = {"unparsed": H.last_line(r["stdout"])}
        out = H.SCRATCH / f"baseline_reanalyze_{name}.json"
        r2 = H.closure(f"baseline_reanalyze_{name}", ["reanalyze", "--run", d, "--out", out])
        rows[name] = {"prereg_canonical_sha256": h, "has_busy_idle_floor": "busy_idle_floor" in cfg,
                      "busy_idle_floor": cfg.get("busy_idle_floor", "<absent>"), "analysis": cfg.get("analysis"),
                      "calibration": cfg.get("calibration"), "campaign": cfg.get("campaign", "<absent>"),
                      "status": cfg.get("status"), "verify_exit": r["exit"], "verify": v,
                      "reanalyze_exit": r2["exit"], "reanalyze_tail": H.last_line(r2["stdout"]) or
                      H.last_line(r2["stderr"])}
        H.record(f"baseline verify {name}", "closure verify", "OK" if r["exit"] == 0 else f"exit {r['exit']}",
                 r["exit"], f"untouched scratch copy; verify={json.dumps(v, separators=(',', ':'))}", sha256=h,
                 failed=H.traceback_in(r))
        H.record(f"baseline reanalyze {name}", "closure reanalyze", "OK" if r2["exit"] == 0 else
                 f"exit {r2['exit']}", r2["exit"], f"untouched scratch copy, registered analysis; tail="
                 f"{rows[name]['reanalyze_tail'][:200]}", sha256=h, failed=H.traceback_in(r2))
    print(json.dumps(rows, indent=1))
    (H.LOGS / "baseline_table.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
