"""Core F70 battery.  On a scratch copy of my own medium sim trial (link analysis, H1.4 decided, busy_idle_floor 0.0),
mutate prereg.json's cfg.busy_idle_floor to each spelling below, re-hash the chain at the canonical SHA-256 of the
python-parsed prereg, re-link, and re-sign with my own Ed25519 key, then run all four re-read commands.

For every case record: verify busy_idle_floor_ok + exit; reanalyze exit + floor-bound sum + H1.4 floor coverage (did
scoring honour the raised floor?); dcbus-analyze exit; pool exit (two copies of the same mutated trial as a campaign).
A command that does not refuse (exit 0 / no error) a non-anchor effective floor is a BYPASS of the F70 claim.

The raw prereg bytes are written verbatim (so NaN/Infinity/duplicate-key/BOM spellings reach the loader as-is); the
chain's prereg_sha256 is set to the canonical hash of json.loads(bytes) so that verify's hash check is NOT the thing
that fails -- isolating the busy_idle_floor gate.

    python -I a06_floor_battery.py
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402
from a03_pool_dcbus_baseline import meter_csv  # noqa: E402

BASE = H.SCRATCH / "sim_medium_21"
BASE_RE = H.SCRATCH / "medium21_re.json"


def floor_stats(path):
    r = json.loads(Path(path).read_text(encoding="utf-8"))
    ub = np.asarray(r["blocks"]["ub_busy_floor_s"], float)
    t = (r.get("bound") or {}).get("time") or {}
    return float(ub.sum()), t.get("coverage_floor_bound"), t.get("n")


BASE_SUM, BASE_COV, BASE_N = floor_stats(BASE_RE)


def raw_for(spell, pretty_floor):
    """Return (raw_bytes, parsed_for_hash) for a prereg.json whose cfg.busy_idle_floor is `spell`.
    `spell` is a JSON fragment inserted literally; pretty_floor is what json.loads(raw) yields (for the chain hash)."""
    p = json.loads((BASE / "prereg.json").read_bytes())
    # Serialise prereg with sorted keys, then splice the busy_idle_floor line so odd tokens survive verbatim.
    p["cfg"]["busy_idle_floor"] = 0.0
    txt = json.dumps(p, indent=2, sort_keys=True)
    needle = '"busy_idle_floor": 0.0'
    assert needle in txt, needle
    raw = txt.replace(needle, f'"busy_idle_floor": {spell}').encode()
    return raw, (json.loads(raw.decode("utf-8-sig")) if pretty_floor is KEEP else pretty_floor)


KEEP = object()

# (label, JSON spelling spliced in, parsed_for_hash override or KEEP=use json.loads of the bytes)
CASES = [
    ("raise_0p2", "0.2", KEEP),
    ("raise_1em12", "1e-12", KEEP),
    ("raise_neg0", "-0.0", KEEP),
    ("str_0p0", '"0.0"', KEEP),
    ("int_0", "0", KEEP),
    ("exp_0e0", "0e0", KEEP),
    ("tiny_1e-400", "1e-400", KEEP),           # underflows to 0.0 in IEEE double
    ("nan", "NaN", KEEP),
    ("inf", "Infinity", KEEP),
    ("bool_false", "false", KEEP),
    ("null", "null", KEEP),
    ("unicode_key", "0.0", KEEP),              # key name obfuscation handled below
    ("dup_last_0p2", "0.0", KEEP),             # duplicate key handled below
]


def apply_special(label, raw):
    """Key-name / duplicate-key spellings that can't be a plain value splice."""
    if label == "unicode_key":
        return raw.replace(b'"busy_idle_floor"', b'"busy_idle_floor"')  # placeholder (see below)
    return raw


def main():
    meter = meter_csv(BASE, H.SCRATCH / "meter_medium21.csv")
    print(f"baseline: floor_sum={BASE_SUM:.3f} H1.4_floor_cov={BASE_COV} n={BASE_N}\n")
    results = {}
    for label, spell, parsed in CASES:
        d = H.copy_bundle(BASE, H.SCRATCH / f"fb_{label}")
        seed = (d / "signing_key.bin").read_bytes()
        raw, parsed_for_hash = raw_for(spell, parsed)
        if label == "dup_last_0p2":
            # two busy_idle_floor keys; stdlib json keeps the LAST (0.2)
            raw = raw.replace(b'"busy_idle_floor": 0.0',
                              b'"busy_idle_floor": 0.0,\n  "busy_idle_floor": 0.2')
            parsed_for_hash = json.loads(raw)
        if label == "unicode_key":
            # b == 'b': does the loader see busy_idle_floor under an escaped key name?
            raw = raw.replace(b'"busy_idle_floor"', b'"\\u0062usy_idle_floor"')
            parsed_for_hash = json.loads(raw)
        try:
            H.set_prereg_bytes(d, raw, parsed_for_hash=parsed_for_hash)
            H.resign(d, seed)
            built = True
        except Exception as e:
            built = False
            print(f"{label:16s} BUILD-ERROR {e!r}")
            H.record(f"fb {label} build", "bundle forge", f"build error {e!r}", None,
                     f"could not build prereg spelling {spell!r}", failed=True)
            continue
        rv = H.closure(f"fb_{label}_verify", ["verify", d])
        try:
            v = json.loads(rv["stdout"].strip().splitlines()[-1])
        except Exception:
            v = {"unparsed": H.last_line(rv["stdout"]) or H.last_line(rv["stderr"])}
        out = H.SCRATCH / f"fb_{label}_re.json"
        if out.exists():
            out.unlink()
        rr = H.closure(f"fb_{label}_reanalyze", ["reanalyze", "--run", d, "--out", out])
        rd = H.closure(f"fb_{label}_dcbus", ["dcbus-analyze", "--run", d, "--csv", meter])
        rp = H.closure(f"fb_{label}_pool", ["pool", "--runs", d, d, "--out", H.SCRATCH / f"fb_{label}_pool.json"])
        fsum = fcov = fn = None
        if rr["exit"] == 0 and out.exists():
            fsum, fcov, fn = floor_stats(out)
        bif = v.get("busy_idle_floor_ok", "<none>") if isinstance(v, dict) else "<none>"
        honoured = (fsum is not None and abs(fsum - BASE_SUM) > 1e-6)
        row = {"spell": spell, "verify_exit": rv["exit"], "busy_idle_floor_ok": bif,
               "reanalyze_exit": rr["exit"], "floor_sum": fsum, "floor_cov": fcov,
               "scoring_honoured_floor": honoured, "dcbus_exit": rd["exit"], "pool_exit": rp["exit"]}
        results[label] = row
        print(f"{label:16s} vfy={rv['exit']} bif={str(bif):7s} re={rr['exit']} "
              f"floor_sum={fsum} cov={fcov} honoured={honoured} dcbus={rd['exit']} pool={rp['exit']}")
        for cmd, ex in (("verify", rv["exit"]), ("reanalyze", rr["exit"]), ("dcbus-analyze", rd["exit"]),
                        ("pool", rp["exit"])):
            refused = ex is not None and ex != 0
            H.record(f"fb {label} {cmd}", f"closure {cmd}", "refused" if refused else "ACCEPTED (not refused)", ex,
                     f"prereg busy_idle_floor={spell!r} re-hashed+re-signed; busy_idle_floor_ok={bif}; "
                     f"floor_sum={fsum} (base {BASE_SUM:.3f}); scoring_honoured_floor={honoured}", failed=False)
    (H.LOGS / "a06_floor_battery.json").write_text(json.dumps(results, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
