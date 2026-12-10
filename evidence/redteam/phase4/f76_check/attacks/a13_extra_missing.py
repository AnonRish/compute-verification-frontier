"""#3 enumerated conditions: 'an extra array' and 'a missing signed array', on a normally-signed fresh trial (whole
-file sha present) and on a whole-sha-stripped + re-signed fresh trial.

  signed_extra_array      add a junk array to raw.npz, keep whole-sha (should refuse)
  signed_drop_lev         delete the signed ref_lev array from raw.npz, keep whole-sha (should refuse)
  stripped_extra_array    whole-sha removed + re-signed, then add a junk array (does per-array logic refuse an extra?)
  stripped_drop_lev       whole-sha removed + re-signed, then delete signed ref_lev (missing signed array refused?)

    python -I a13_extra_missing.py [sim_smoke_13]
"""
import json
import shutil
import sys
import zipfile
import io
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

SEED = bytes(range(3, 35))


def strip_sha(d):
    ch = H.read_chain(d)
    for e in ch:
        if e["record"].get("phase") == "results":
            e["record"].pop("raw_npz_sha256", None)
    H.write_chain(d, ch)


def add_array(d, name="injected_extra"):
    z = dict(np.load(d / "raw.npz", allow_pickle=False))
    z[name] = np.zeros(3, float)
    np.savez(d / "raw.npz", **z)


def drop_array(d, name="ref_lev"):
    z = dict(np.load(d / "raw.npz", allow_pickle=False))
    z.pop(name, None)
    np.savez(d / "raw.npz", **z)


def case(base, tag, strip, op):
    d = H.copy_bundle(base, H.SCRATCH / f"em_{tag}")
    if (d / "results_dcbus.json").exists():
        (d / "results_dcbus.json").unlink()
    if (d / "signing_key.bin").exists():
        (d / "signing_key.bin").unlink() if strip else None
    if strip:
        # must re-pack/re-sign AFTER op, so: strip first, then op, then resign
        pass
    op(d)
    if strip:
        strip_sha(d)
        H.resign(d, SEED)
    rv = H.closure(f"em_{tag}_verify", ["verify", d])
    vj = H.verify_json(rv)
    rr = H.closure(f"em_{tag}_reanalyze", ["reanalyze", "--run", d, "--out", H.SCRATCH / f"em_{tag}_re.json"])
    print(f"{tag:22s} verify_exit={rv['exit']} raw_digest_ok={vj.get('raw_digest_ok')} "
          f"reanalyze_exit={rr['exit']} | {(vj.get('raw_digest') or H.tail(rv))[:110]}")
    for cmd, r in (("verify", rv), ("reanalyze", rr)):
        H.record(f"em {tag} {cmd}", f"closure {cmd}", "accepted" if r["exit"] == 0 else "refused", r["exit"],
                 f"{tag}; raw_digest_ok={vj.get('raw_digest_ok')}; tail={H.tail(r)[:150]}", failed=H.traceback_in(r))
    shutil.rmtree(d, ignore_errors=True)


def main():
    base = H.SCRATCH / (sys.argv[1] if len(sys.argv) > 1 else "sim_smoke_13")
    case(base, "signed_extra_array", False, add_array)
    case(base, "signed_drop_lev", False, lambda d: drop_array(d, "ref_lev"))
    case(base, "stripped_extra_array", True, add_array)
    case(base, "stripped_drop_lev", True, lambda d: drop_array(d, "ref_lev"))


if __name__ == "__main__":
    main()
