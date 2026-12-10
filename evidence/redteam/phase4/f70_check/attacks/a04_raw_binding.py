"""Is raw.npz bound to the signed chain on the re-read paths?  Positive controls on scratch copies (no chain change):

  own sim smoke trial (busy_idle_floor 0.0, non-legacy):
    raw_poison_ref    every reference window's busy seconds + 0.2 (calibration poisoning), all else untouched
    raw_poison_aud    every audit window's busy seconds + 0.2
  legacy run 8 (allowlisted, original signature):
    raw_poison_ref    as above

For each: closure verify, closure reanalyze (registered analysis), closure dcbus-analyze (meter CSV from the ORIGINAL
raw data, so only the busy channel is changed).  A re-read path that scores the changed data without refusing does not
bind raw.npz to the signed chain.

    python -I a04_raw_binding.py
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402
from a03_pool_dcbus_baseline import meter_csv  # noqa: E402

SIM = H.SCRATCH / "sim_smoke_13"
RUN8 = next((H.SCRATCH / "legacy" / "run8").rglob("prereg.json")).parent


def clean(d):
    for f in ("results_dcbus.json",):
        p = Path(d) / f
        if p.exists():
            p.unlink()


def poison(d, which, add):
    p = Path(d) / "raw.npz"
    z = dict(np.load(p, allow_pickle=False))
    z[f"{which}_B"] = z[f"{which}_B"] + add
    np.savez(p, **z)


def ub(path):
    r = json.loads(Path(path).read_text(encoding="utf-8"))
    return np.asarray(r["blocks"]["ub_busy_floor_s"], float), r


def main():
    clean(SIM)
    clean(RUN8)
    base_csv = {"sim": meter_csv(SIM, H.SCRATCH / "meter_sim_smoke_13.csv"),
                "run8": meter_csv(RUN8, H.SCRATCH / "meter_run8.csv")}
    cases = [("sim", SIM, "ref"), ("sim", SIM, "aud"), ("run8", RUN8, "ref")]
    for tag, base, which in cases:
        name = f"raw_{tag}_poison_{which}"
        d = H.copy_bundle(base, H.SCRATCH / name)
        poison(d, which, 0.2)
        rv = H.closure(f"{name}_verify", ["verify", d])
        out = H.SCRATCH / f"{name}_re.json"
        if out.exists():
            out.unlink()
        rr = H.closure(f"{name}_reanalyze", ["reanalyze", "--run", d, "--out", out])
        rd = H.closure(f"{name}_dcbus", ["dcbus-analyze", "--run", d, "--csv", base_csv[tag]])
        msg = {"verify": (rv["exit"], H.last_line(rv["stdout"]) or H.last_line(rv["stderr"])),
               "reanalyze": (rr["exit"], H.last_line(rr["stdout"]) or H.last_line(rr["stderr"])),
               "dcbus": (rd["exit"], H.last_line(rd["stdout"]) or H.last_line(rd["stderr"]))}
        delta = None
        if rr["exit"] == 0 and out.exists():
            base_re = H.SCRATCH / ("baseline_reanalyze_sim_smoke_13.json" if tag == "sim" else
                                   "baseline_reanalyze_run8.json")
            u0, _ = ub(base_re)
            u1, _ = ub(out)
            delta = float(np.mean(u1 - u0))
        print(name, json.dumps(msg)[:900], "mean d(ub_busy_floor_s) vs untouched:", delta)
        for k, (ex, tail) in msg.items():
            res = ("ACCEPTED changed raw data (no binding)" if ex == 0 else "REFUSED")
            H.record(f"{name} {k}", f"closure {k if k != 'dcbus' else 'dcbus-analyze'}", res, ex,
                     f"raw.npz {which}_B + 0.2 s per window, chain/signature untouched ({tag}); "
                     f"mean delta ub_busy_floor_s={delta}; tail={tail[:250]}", failed=False)


if __name__ == "__main__":
    main()
