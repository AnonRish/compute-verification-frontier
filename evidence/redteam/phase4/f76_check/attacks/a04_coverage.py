"""Attack #1 (R04's ref_B +1.0 poison) and #2 (poison only the arrays the per-array digests leave out).

For a bundle (legacy run8, or fresh sim), copy to scratch, add a delta to exactly ONE raw.npz array (re-save with
np.savez, chain+signature untouched), then run `verify`, `reanalyze --analysis link`, `criteria --json`.  Record
verify.raw_digest_ok / exit, and the scored quantities (floor_sum, closure_gap, outcome, H1.4 coverage & n) so a
CHANGE to a scored quantity on a verify-accepted bundle is a bypass.

A fresh trial also carries a signed whole-file raw_npz_sha256, so ANY change should be caught there; a legacy run does
not, so only B/E/X/t0 (its per-array digests) should be bound.

    python -I a04_coverage.py <bundle_name>          bundle_name in {run8, sim_smoke_13, sim_medium_21}
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

ARRAYS = ["ref_B", "ref_E", "ref_X", "ref_t0", "ref_lev", "ref_hid", "ref_hs",
          "aud_B", "aud_E", "aud_X", "aud_t0", "aud_lev", "aud_hid", "aud_hs",
          "warm_B", "warm_E", "warm_X", "warm_t0", "warm_lev", "warm_hid", "warm_hs"]


def bundle(name):
    if name.startswith("sim"):
        return H.SCRATCH / name
    return next((H.SCRATCH / "legacy" / name).rglob("prereg.json")).parent


def poison(d, arr, delta):
    p = Path(d) / "raw.npz"
    z = dict(np.load(p, allow_pickle=False))
    if arr not in z:
        return False
    z[arr] = z[arr] + delta
    np.savez(p, **z)        # re-pack (STORED members); per-array CONTENT changes only for `arr`
    return True


def scored(path):
    try:
        j = json.loads(Path(path).read_text(encoding="utf-8"))
        fs = float(np.asarray(j["blocks"]["ub_busy_floor_s"], float).sum())
        return fs, j.get("closure_gap_fraction")
    except Exception:
        return None, None


def main():
    name = sys.argv[1]
    src = bundle(name)
    base_re = H.SCRATCH / f"base_relink_{name}.json"
    b_fs, b_gap = scored(base_re)
    print(f"# {name} baseline link floor_sum={b_fs} closure_gap={b_gap}")
    rows = []
    delta = 1.0
    for arr in ARRAYS:
        d = H.copy_bundle(src, H.SCRATCH / f"cov_{name}_{arr}")
        for f in ("results_dcbus.json",):
            if (d / f).exists():
                (d / f).unlink()
        if not poison(d, arr, delta):
            continue
        rv = H.closure(f"cov_{name}_{arr}_verify", ["verify", d])
        vj = H.verify_json(rv)
        out = H.SCRATCH / f"cov_{name}_{arr}_re.json"
        if out.exists():
            out.unlink()
        rr = H.closure(f"cov_{name}_{arr}_reanalyze", ["reanalyze", "--run", d, "--analysis", "link", "--out", out])
        rc = H.closure(f"cov_{name}_{arr}_criteria", ["criteria", "--run", d, "--json"])
        fs, gap = scored(out)
        cj = {}
        try:
            cj = json.loads((rc["stdout"] or "").strip())
        except Exception:
            pass
        h14 = (cj.get("H1.4") or {})
        row = {
            "array": arr,
            "verify_exit": rv["exit"], "raw_digest_ok": vj.get("raw_digest_ok"),
            "raw_digest": (vj.get("raw_digest") or "")[:60], "bif_basis": (vj.get("busy_idle_floor_basis") or "")[:40],
            "reanalyze_exit": rr["exit"], "floor_sum": fs,
            "floor_delta_vs_base": (None if (fs is None or b_fs is None) else round(fs - b_fs, 3)),
            "closure_gap": gap, "criteria_exit": rc["exit"], "outcome": cj.get("outcome"),
            "H1.4_holds": h14.get("holds"), "H1.4_cov": h14.get("coverage_nonslack"),
        }
        rows.append(row)
        verify_accepts = rv["exit"] == 0
        scored_changed = row["floor_delta_vs_base"] not in (None, 0.0) or (gap is not None and b_gap is not None
                                                                           and abs(gap - b_gap) > 1e-9)
        tag = "BYPASS?" if (verify_accepts and scored_changed) else ("caught" if not verify_accepts else "noeffect")
        print(f"{arr:9s} verify_exit={rv['exit']} raw_digest_ok={vj.get('raw_digest_ok')!s:5s} "
              f"re_exit={rr['exit']} floor_sum={fs} dFloor={row['floor_delta_vs_base']} gap={gap} "
              f"outcome={cj.get('outcome')} H1.4={h14.get('holds')}/{h14.get('coverage_nonslack')} -> {tag}")
        H.record(f"cov {name} {arr} verify", "closure verify", "accepted" if verify_accepts else "refused",
                 rv["exit"], f"poison {arr} += {delta} on {name}; raw_digest_ok={vj.get('raw_digest_ok')} "
                 f"raw_digest={row['raw_digest']}", failed=H.traceback_in(rv))
        H.record(f"cov {name} {arr} reanalyze", "closure reanalyze", "accepted" if rr["exit"] == 0 else "refused",
                 rr["exit"], f"poison {arr}; floor_sum={fs} dFloor={row['floor_delta_vs_base']} gap={gap} "
                 f"outcome={cj.get('outcome')} verify_accepts={verify_accepts}", failed=H.traceback_in(rr))
        # free disk
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    (H.CHECK / "logs" / f"a04_coverage_{name}.json").write_text(
        json.dumps({"bundle": name, "baseline_floor_sum": b_fs, "baseline_gap": b_gap, "delta": delta, "rows": rows},
                   indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
