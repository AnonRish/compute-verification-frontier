"""Complete the command matrix for the strip-whole-file-sha gap: for a FRESH sim whose results record omits
raw_npz_sha256 and is re-signed (my key), run verify/reanalyze/criteria/drift/dcbus-analyze/pool and record whether
each accepts/scores.  Three bundles:
  strip_none     whole-sha removed, raw otherwise untouched, re-signed  (does verify accept at all?)
  strip_hidpois  whole-sha removed, ref_hid/aud_hid poisoned, re-signed (accept + score a raw-mutated bundle?)
  keep_asis      re-signed with my key, whole-sha KEPT, raw untouched   (out-of-scope #1 control: should accept)

    python -I a10_wholesha_paths.py [sim_medium_21]
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402
from a03_baseline import meter_csv  # noqa: E402

SEED = bytes(range(2, 34))


def strip_sha(d):
    ch = H.read_chain(d)
    for e in ch:
        if e["record"].get("phase") == "results":
            e["record"].pop("raw_npz_sha256", None)
    H.write_chain(d, ch)


def build(base, tag, strip, poison):
    d = H.copy_bundle(base, H.SCRATCH / f"wsp_{tag}")
    for f in ("results_dcbus.json", "signing_key.bin"):
        if (d / f).exists():
            (d / f).unlink()
    if poison:
        z = dict(np.load(d / "raw.npz", allow_pickle=False))
        z["ref_hid"] = z["ref_hid"] * 0.0
        z["aud_hid"] = z["aud_hid"] * 0.0
        np.savez(d / "raw.npz", **z)
    if strip:
        strip_sha(d)
    H.resign(d, SEED)
    return d


def paths(tag, d):
    csv = meter_csv(d, H.SCRATCH / f"wsp_{tag}.csv")
    rv = H.closure(f"wsp_{tag}_verify", ["verify", d])
    vj = H.verify_json(rv)
    rr = H.closure(f"wsp_{tag}_reanalyze", ["reanalyze", "--run", d, "--analysis", "link",
                                            "--out", H.SCRATCH / f"wsp_{tag}_re.json"])
    rc = H.closure(f"wsp_{tag}_criteria", ["criteria", "--run", d, "--json"])
    rdr = H.closure(f"wsp_{tag}_drift", ["drift", "--run", d])
    rd = H.closure(f"wsp_{tag}_dcbus", ["dcbus-analyze", "--run", d, "--csv", csv])
    rp = H.closure(f"wsp_{tag}_pool", ["pool", "--runs", d, "--out", H.SCRATCH / f"wsp_{tag}_pool.json"])
    res = {"tag": tag, "verify": rv["exit"], "raw_digest_ok": vj.get("raw_digest_ok"),
           "raw_digest_msg": (vj.get("raw_digest") or "")[:70],
           "reanalyze": rr["exit"], "criteria": rc["exit"], "drift": rdr["exit"],
           "dcbus": rd["exit"], "pool": rp["exit"]}
    print(json.dumps(res))
    if rp["exit"] != 0:
        print("   pool tail:", H.tail(rp)[:160])
    for cmd, r in (("verify", rv), ("reanalyze", rr), ("criteria", rc), ("drift", rdr), ("dcbus-analyze", rd),
                   ("pool", rp)):
        H.record(f"wsp {tag} {cmd}", f"closure {cmd}", "accepted" if r["exit"] == 0 else "refused", r["exit"],
                 f"{tag} (whole-file raw_npz_sha256 {'removed' if 'strip' in tag else 'kept'}); "
                 f"raw_digest_ok={vj.get('raw_digest_ok')}; tail={H.tail(r)[:160]}", failed=H.traceback_in(r))
    return res


def main():
    base = H.SCRATCH / (sys.argv[1] if len(sys.argv) > 1 else "sim_medium_21")
    rows = []
    for tag, strip, poison in (("strip_none", True, False), ("strip_hidpois", True, True), ("keep_asis", False, False)):
        d = build(base, tag, strip, poison)
        rows.append(paths(tag, d))
        shutil.rmtree(d, ignore_errors=True)
    (H.CHECK / "logs" / "a10_wholesha_paths.json").write_text(json.dumps({"base": base.name, "rows": rows}, indent=2),
                                                             encoding="utf-8")


if __name__ == "__main__":
    main()
