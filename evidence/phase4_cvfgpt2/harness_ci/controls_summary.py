"""Print each control of an `iproofs controls` result, or of one part of it (`--only`), against its expected set;
exit 1 if an applicable control did not pass.

    python3 -I controls_summary.py RUN_DIR/controls.json
"""
import json
import sys

d = json.load(open(sys.argv[1], encoding="utf-8"))
for c in d["controls"]:
    print(f"{c['id']:<4} {c['outcome']:<15} expected {','.join(c['expected']):<28} passed {c['passed']}  "
          f"{c.get('note') or ''}")
print("summary", json.dumps(d.get("summary"), sort_keys=True))
sys.exit(0 if all(c["passed"] or c["outcome"] == "not_applicable" for c in d["controls"]) else 1)
