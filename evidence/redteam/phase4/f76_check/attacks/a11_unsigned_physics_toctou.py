"""#6 (unsigned-folder downgrade / out-of-scope accuracy), physics-only-warns, and #4 (cross-process TOCTOU).

unsigned:
  clean_sim_unsigned     fresh sim, signature.json deleted, raw untouched     -> spec says read-with-warning
  clean_run8_unsigned    legacy run8, signature.json deleted, raw untouched   -> does the legacy floor gate still fire?
physics:
  physics_poison_run8    physics on a raw-poisoned run8 copy                  -> spec says physics only warns
toctou:
  verify clean run8 (accept); then swap in a poisoned raw.npz; then reanalyze -> does reanalyze re-check?

    python -I a11_unsigned_physics_toctou.py
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402
from a03_baseline import meter_csv  # noqa: E402

RUN8 = next((H.SCRATCH / "legacy" / "run8").rglob("prereg.json")).parent
SIM = H.SCRATCH / "sim_medium_21"


def paths(tag, d, csv):
    rr = H.closure(f"{tag}_reanalyze", ["reanalyze", "--run", d, "--out", H.SCRATCH / f"{tag}_re.json"])
    rc = H.closure(f"{tag}_criteria", ["criteria", "--run", d, "--json"])
    rdr = H.closure(f"{tag}_drift", ["drift", "--run", d])
    rd = H.closure(f"{tag}_dcbus", ["dcbus-analyze", "--run", d, "--csv", csv])
    res = {"reanalyze": rr["exit"], "criteria": rc["exit"], "drift": rdr["exit"], "dcbus": rd["exit"]}
    warn = {}
    for cmd, r in (("reanalyze", rr), ("criteria", rc), ("drift", rdr), ("dcbus-analyze", rd)):
        se = (r["stderr"] or "")
        warn[cmd] = ("warn" in se.lower() or "unsigned" in se.lower() or "not signed" in se.lower())
        H.record(f"{tag} {cmd}", f"closure {cmd}", "accepted" if r["exit"] == 0 else "refused", r["exit"],
                 f"{tag}; warned={warn[cmd]}; tail={H.tail(r)[:170]}", failed=H.traceback_in(r))
    print(f"{tag:22s} {json.dumps(res)}  warned={json.dumps(warn)}")
    return res


def main():
    # ---- unsigned clean fresh sim
    d = H.copy_bundle(SIM, H.SCRATCH / "uns_clean_sim")
    for f in ("results_dcbus.json",):
        if (d / f).exists():
            (d / f).unlink()
    (d / "signature.json").unlink()
    csv = meter_csv(d, H.SCRATCH / "uns_clean_sim.csv")
    paths("uns_clean_sim", d, csv)
    shutil.rmtree(d, ignore_errors=True)

    # ---- unsigned clean legacy run8 (raw untouched)
    d = H.copy_bundle(RUN8, H.SCRATCH / "uns_clean_run8")
    if (d / "results_dcbus.json").exists():
        (d / "results_dcbus.json").unlink()
    (d / "signature.json").unlink()
    csv8 = meter_csv(d, H.SCRATCH / "uns_clean_run8.csv")
    paths("uns_clean_run8", d, csv8)
    shutil.rmtree(d, ignore_errors=True)

    # ---- physics only warns: raw-poisoned run8
    d = H.copy_bundle(RUN8, H.SCRATCH / "phys_poison_run8")
    z = dict(np.load(d / "raw.npz", allow_pickle=False))
    z["ref_B"] = z["ref_B"] + 1.0
    np.savez(d / "raw.npz", **z)
    rp = H.closure("phys_poison_run8_physics", ["physics", "--run", d, "--json"])
    print(f"physics(raw-poisoned run8) exit={rp['exit']} warn_in_stderr="
          f"{'warn' in (rp['stderr'] or '').lower()} tail={H.tail(rp)[:150]}")
    H.record("physics poison run8", "closure physics", "accepted" if rp["exit"] == 0 else "refused", rp["exit"],
             f"ref_B+1.0 on run8; physics expected to only warn; tail={H.tail(rp)[:170]}", failed=H.traceback_in(rp))
    shutil.rmtree(d, ignore_errors=True)

    # ---- #4 cross-process TOCTOU
    d = H.copy_bundle(RUN8, H.SCRATCH / "toctou_run8")
    if (d / "results_dcbus.json").exists():
        (d / "results_dcbus.json").unlink()
    rv = H.closure("toctou_verify_before", ["verify", d])
    good_before = rv["exit"] == 0
    z = dict(np.load(d / "raw.npz", allow_pickle=False))
    z["ref_B"] = z["ref_B"] + 1.0
    np.savez(d / "raw.npz", **z)            # swap raw AFTER a passing verify
    rr = H.closure("toctou_reanalyze_after", ["reanalyze", "--run", d, "--out", H.SCRATCH / "toctou_re.json"])
    print(f"toctou: verify_before_exit={rv['exit']} (accepted={good_before}); "
          f"reanalyze_after_swap_exit={rr['exit']} (re-checked={rr['exit'] != 0})")
    H.record("toctou verify-before", "closure verify", "accepted" if good_before else "refused", rv["exit"],
             "clean run8 verified", failed=False)
    H.record("toctou reanalyze-after-swap", "closure reanalyze", "accepted" if rr["exit"] == 0 else "refused",
             rr["exit"], f"raw.npz swapped (ref_B+1) after a passing verify; reanalyze re-checks={rr['exit'] != 0}; "
             f"tail={H.tail(rr)[:160]}", failed=H.traceback_in(rr))
    shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
