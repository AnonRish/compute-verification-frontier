"""Check `#print axioms` output: every audited declaration answers, and none uses an axiom outside the allowed three.

    python .github/scripts/axiom_check.py OUTPUT.txt AUDIT.lean [AUDIT.lean ...]

OUTPUT.txt is what `lake env lean AUDIT.lean` printed. The names to expect are read from the `#print axioms`
lines of the audit files, so a declaration that is renamed, deleted or silently skipped fails the check.
"""
from __future__ import annotations

import re
import sys

ALLOWED = {"propext", "Classical.choice", "Quot.sound"}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    text = open(argv[0], encoding="utf-8").read()
    expected: list[str] = []
    for audit in argv[1:]:
        expected += re.findall(r"^#print axioms (\S+)", open(audit, encoding="utf-8").read(), re.M)
    uses = {n: {a.strip() for a in ax.split(",") if a.strip()}
            for n, ax in re.findall(r"^'(.+)' depends on axioms: \[([^\]]*)\]\s*$", text, re.M)}
    none = set(re.findall(r"^'(.+)' does not depend on any axioms\s*$", text, re.M))
    bad = {n: sorted(ax - ALLOWED) for n, ax in uses.items() if not ax <= ALLOWED}
    sorries = [n for n, ax in uses.items() if "sorryAx" in ax]
    answered = set(uses) | none
    missing = [n for n in expected if n not in answered]
    for n, ax in sorted(bad.items()):
        print(f"NOT ALLOWED: {n} depends on {ax}")
    for n in missing:
        print(f"NO ANSWER: {n}")
    errors = re.findall(r"^.*error:.*$", text, re.M)
    for e in errors[:20]:
        print(f"LEAN ERROR: {e}")
    print(f"{len(expected)} declarations listed, {len(answered)} answered; {len(bad)} use an axiom outside "
          f"{sorted(ALLOWED)} ({len(sorries)} use sorryAx); {len(missing)} without an answer; {len(errors)} errors")
    return 1 if (bad or missing or errors or not expected) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
