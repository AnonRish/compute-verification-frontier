#!/usr/bin/env python3
"""[SIMULATED_ONLY] Before/after comparison for the Step 4.4 blue fix.

    python compare.py   # reads sweep_before.json, sweep_after.json, variants_before.json, variants_after_final.json

Writes compare.json beside this file and prints a table. Checks, per attack x clock (primary seeds 101-105) and
per sensitivity row: the combined flag rates and the null false alarms are identical before and after (the fix does
not touch flags), and the H1.4 floor coverage after is never below before (no Step 4.3 attack got easier).
Exit 0 if every check holds, 1 otherwise.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(n):
    return json.loads((HERE / n).read_text(encoding="utf-8"))


def per_seed(sw):
    return [{"seed": p["seed"], "H1.1": p["H1.1"], "H1.2": p["H1.2"], "H1.4": p["H1.4"]["holds"],
             "H1.4_cov": p["H1.4"]["coverage_floor_bound"], "outcome": p["outcome"],
             "null_fp": p["false_alarms_null"]["combined"]} for p in sw["per_seed"]]


def row(sw):
    c, f, n = sw["pooled_h14_floor_coverage"], sw["pooled_flag_combined"], sw["pooled_false_alarms_null"]
    mu = sw["max_undetected_pooled"]
    return {"H1.4_per_seed": sw["H1.4_per_seed"], "cov": [c["k"], c["n"]], "flag": [f["k"], f["n"]],
            "null_fp": [n["k"], n["n"]], "max_undetected_hidden_time_fraction": mu.get("hidden_time_fraction"),
            "per_seed": per_seed(sw)}


def main() -> int:
    b, a = load("sweep_before.json"), load("sweep_after.json")
    out, ok, lines = {"tag": "[SIMULATED_ONLY]", "primary": {}, "sensitivity": {}, "null_control": {}}, True, []
    for clk in ("unlocked", "locked"):
        for kind, swb in b["primary"][clk].items():
            rb, ra = row(swb), row(a["primary"][clk][kind])
            same_flag = rb["flag"] == ra["flag"] and rb["null_fp"] == ra["null_fp"]
            cov_ok = ra["cov"][0] * rb["cov"][1] >= rb["cov"][0] * ra["cov"][1] and ra["cov"][1] == rb["cov"][1]
            ok &= same_flag and cov_ok
            out["primary"][f"{clk}/{kind}"] = {"before": rb, "after": ra, "flags_identical": same_flag,
                                               "coverage_not_lower": cov_ok}
            lines.append(f"{clk:<8} {kind:<15} H1.4 {rb['H1.4_per_seed']['holds']}/{rb['H1.4_per_seed']['fails']} -> "
                         f"{ra['H1.4_per_seed']['holds']}/{ra['H1.4_per_seed']['fails']} (holds/fails)  cov "
                         f"{rb['cov'][0]}/{rb['cov'][1]} -> {ra['cov'][0]}/{ra['cov'][1]}  flag {rb['flag'][0]}/"
                         f"{rb['flag'][1]} -> {ra['flag'][0]}/{ra['flag'][1]}  null fp {rb['null_fp'][0]}/"
                         f"{rb['null_fp'][1]} -> {ra['null_fp'][0]}/{ra['null_fp'][1]}  max undetected "
                         f"{rb['max_undetected_hidden_time_fraction']} -> {ra['max_undetected_hidden_time_fraction']}")
    for name, rows in b["sensitivity"].items():
        for key, v in rows.items():
            if key == "model":
                continue
            hb, ha = v["headline"], a["sensitivity"][name][key]["headline"]
            cb, ca = hb["pooled_h14_floor_coverage"], ha["pooled_h14_floor_coverage"]
            fb, fa = hb["pooled_flag_combined"], ha["pooled_flag_combined"]
            same = (fb["k"], fb["n"]) == (fa["k"], fa["n"])
            cov_ok = ca["k"] >= cb["k"] and ca["n"] == cb["n"]
            ok &= same and cov_ok
            out["sensitivity"][f"{name}/{key}"] = {"before": {"H1.4": hb["H1.4_per_seed"], "cov": [cb["k"], cb["n"]],
                                                              "flag": [fb["k"], fb["n"]]},
                                                   "after": {"H1.4": ha["H1.4_per_seed"], "cov": [ca["k"], ca["n"]],
                                                             "flag": [fa["k"], fa["n"]]},
                                                   "flags_identical": same, "coverage_not_lower": cov_ok}
            lines.append(f"sens {name}/{key}: H1.4 {hb['H1.4_per_seed']} -> {ha['H1.4_per_seed']}  cov "
                         f"{cb['k']}/{cb['n']} -> {ca['k']}/{ca['n']}  flag {fb['k']}/{fb['n']} -> {fa['k']}/{fa['n']}")
    for clk in ("unlocked", "locked"):
        nb, na = b["null_control"][clk]["pooled_combined"], a["null_control"][clk]["pooled_combined"]
        same = (nb["k"], nb["n"]) == (na["k"], na["n"])
        ok &= same
        out["null_control"][clk] = {"before": nb, "after": na, "identical": same}
        lines.append(f"null control {clk}: combined false alarms {nb['k']}/{nb['n']} -> {na['k']}/{na['n']}")
    vb, va = load("variants_before.json"), load("variants_after_final.json")
    out["variants"] = {k: {"before": vb["summary"][k], "after": va["summary"][k]} for k in vb["summary"]}
    for k, v in out["variants"].items():
        bb, aa = v["before"], v["after"]
        lines.append(f"variant {k:<20} null fp {bb['null_fp_pooled']['k']}/{bb['null_fp_pooled']['n']} -> "
                     f"{aa['null_fp_pooled']['k']}/{aa['null_fp_pooled']['n']}  H1.4 holds/fails "
                     f"{bb['H1.4_holds']}/{bb['H1.4_fails']} -> {aa['H1.4_holds']}/{aa['H1.4_fails']}"
                     + (f"  flag {bb['flag_mean']:.3f} -> {aa['flag_mean']:.3f}  cov {bb['cov_mean']:.3f} -> "
                        f"{aa['cov_mean']:.3f}  ws {aa['work_share_mean']:.3f}" if "flag_mean" in bb else ""))
    out["all_checks_hold"] = bool(ok)
    (HERE / "compare.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("\n".join(lines))
    print(f"all checks hold (flags and null false alarms identical, coverage never lower): {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
