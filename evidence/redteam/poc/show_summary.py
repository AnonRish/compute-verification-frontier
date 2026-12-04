"""Print a compact view of a mutation-campaign summary JSON. Usage: show_summary.py FILE [kind]"""
import json
import sys

d = json.load(open(sys.argv[1]))
kind = sys.argv[2] if len(sys.argv) > 2 else "auto"
if "regions" in d:
    print("calls", d["calls"], "wall_s", d["wall_s"])
    for k, v in d["regions"].items():
        print(" region", k, v["by_verdict"])
    print(" non_reject_count", len(d.get("non_reject", [])))
    for r in d.get("non_reject", [])[:10]:
        print("  NONREJECT", json.dumps(r))
elif "by_family" in d:
    print("calls", d["calls"], "wall_s", d["wall_s"])
    for fam, v in sorted(d["by_family"].items()):
        print(f" {fam:28s} {v['verdicts']}")
    print(" ACCEPTED", len(d.get("accepted", [])))
    for r in d.get("accepted", []):
        print("  ACC", json.dumps({k: r[k] for k in ("family", "last") if k in r} |
                                   {k: v for k, v in r.items() if k not in ("family", "last", "stderr_head", "wall_s", "stderr_bytes", "exit", "verdict")}))
    print(" NEITHER", len(d.get("neither", [])))
    for r in d.get("neither", [])[:10]:
        print("  NEI", json.dumps(r))
else:
    print(json.dumps(d, indent=1)[:3000])
