"""Quantify the strip-whole-file-sha bypass: a FRESH trial whose results-record raw_npz_sha256 is removed still
verifies (raw_digest_ok=true), and then the arrays NOT in the per-array digest set (hid, hs, warm_*) are unsigned and
freely mutable while verify keeps certifying the bundle.  Measure the scored-decision impact (H1.4 coverage, H1.3
detection, closure gap, outcome) of poisoning those arrays, vs. a baseline that strips the sha but poisons nothing.

Control: the SAME poison WITHOUT stripping the sha (whole-file binding intact) must be refused.

    python -I a09_wholesha_gap.py [sim_medium_21]
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

SEED = bytes(range(1, 33))


def strip_sha(d):
    ch = H.read_chain(d)
    for e in ch:
        if e["record"].get("phase") == "results":
            e["record"].pop("raw_npz_sha256", None)
    H.write_chain(d, ch)


def criteria_json(d):
    r = H.closure(f"wsg_{Path(d).name}_criteria", ["criteria", "--run", d, "--json"])
    try:
        return r["exit"], json.loads((r["stdout"] or "").strip())
    except Exception:
        return r["exit"], {}


def reanalyze(d, tag):
    out = H.SCRATCH / f"wsg_{tag}_re.json"
    if out.exists():
        out.unlink()
    r = H.closure(f"wsg_{tag}_reanalyze", ["reanalyze", "--run", d, "--analysis", "link", "--out", out])
    j = {}
    if r["exit"] == 0 and out.exists():
        j = json.loads(out.read_text(encoding="utf-8"))
    return r["exit"], j


def digest(ex, cj, rj):
    h14 = (cj.get("H1.4") or {})
    h13 = (cj.get("H1.3") or {})
    prim = ((h13.get("primary") or {}).get("pooled_nonslack") or {}) if h13 else {}
    return {"criteria_exit": ex, "outcome": cj.get("outcome"), "why": (cj.get("why") or "")[:70],
            "H1.4_holds": h14.get("holds"), "H1.4_cov": h14.get("coverage_nonslack"),
            "H1.4_basis": h14.get("basis"),
            "H1.3_prim_pooled": f"{prim.get('k')}/{prim.get('n')}" if prim else None,
            "closure_gap": cj.get("closure_gap_fraction"), "slack_gap": cj.get("slack_inflated_gap_fraction"),
            "reanalyze_floor_sum": (float(np.asarray(rj["blocks"]["ub_busy_floor_s"], float).sum())
                                    if rj.get("blocks", {}).get("ub_busy_floor_s") is not None else None)}


def build(base, tag, strip, mutate):
    d = H.copy_bundle(base, H.SCRATCH / f"wsg_{tag}")
    for f in ("results_dcbus.json", "signing_key.bin"):
        if (d / f).exists():
            (d / f).unlink()
    z = dict(np.load(d / "raw.npz", allow_pickle=False))
    mutate(z)
    np.savez(d / "raw.npz", **z)
    if strip:
        strip_sha(d)
    H.resign(d, SEED)
    rv = H.closure(f"wsg_{tag}_verify", ["verify", d])
    vj = H.verify_json(rv)
    cex, cj = criteria_json(d)
    rex, rj = reanalyze(d, tag)
    row = {"tag": tag, "verify_exit": rv["exit"], "raw_digest_ok": vj.get("raw_digest_ok"),
           "bif_ok": vj.get("busy_idle_floor_ok"), **digest(cex, cj, rj), "reanalyze_exit": rex}
    H.record(f"wsg {tag} verify", "closure verify", "accepted" if rv["exit"] == 0 else "refused", rv["exit"],
             f"{tag}; raw_digest_ok={vj.get('raw_digest_ok')}; whole_sha_present={not strip}; "
             f"verify_raw_digest={(vj.get('raw_digest') or '')[:90]}", failed=H.traceback_in(rv))
    H.record(f"wsg {tag} criteria", "closure criteria", "accepted" if cex == 0 else "refused", cex,
             f"{tag}; outcome={cj.get('outcome')} H1.4_cov={row['H1.4_cov']} gap={row['closure_gap']}",
             failed=False)
    shutil.rmtree(d, ignore_errors=True)
    return row


def main():
    base = H.SCRATCH / (sys.argv[1] if len(sys.argv) > 1 else "sim_medium_21")
    rows = []
    rows.append(build(base, "strip_none", True, lambda z: None))
    rows.append(build(base, "strip_hid_zero", True, lambda z: z.__setitem__("ref_hid", z["ref_hid"] * 0.0) or
                      z.__setitem__("aud_hid", z["aud_hid"] * 0.0)))
    rows.append(build(base, "strip_hid_big", True, lambda z: z.__setitem__("aud_hid", z["aud_hid"] + 50.0)))
    rows.append(build(base, "strip_hs_zero", True, lambda z: z.__setitem__("aud_hs", z["aud_hs"] * 0.0) or
                      z.__setitem__("ref_hs", z["ref_hs"] * 0.0)))
    rows.append(build(base, "strip_warm_hid", True, lambda z: z.__setitem__("warm_hid", z["warm_hid"] + 9.0)))
    # control: same hid-zero poison but KEEP the whole-file sha (binding intact) -> must be refused
    rows.append(build(base, "keep_hid_zero", False, lambda z: z.__setitem__("ref_hid", z["ref_hid"] * 0.0) or
                      z.__setitem__("aud_hid", z["aud_hid"] * 0.0)))
    for r in rows:
        print(json.dumps(r))
    (H.CHECK / "logs" / "a09_wholesha_gap.json").write_text(json.dumps({"base": base.name, "rows": rows}, indent=2),
                                                            encoding="utf-8")


if __name__ == "__main__":
    main()
