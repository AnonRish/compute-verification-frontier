"""Which single broken assumption hides what: docs/ASSUMPTION_MAP.md, made from docs/assumption_map.json.

The data file lists kinds of hidden activity, the checks that a test shows catching them, and what each check rests on. Every
entry names a file, a line and words on that line; `problems` opens each one. The last column is `assurance.singles`, the function that
packages/zk-research/lean/ZkResearch/Compose.lean proves right. The proof is about the table: whether the table is complete is a judgement.

    python -m closure.assumption_map        # from packages/pilot, with PYTHONPATH=src: writes the page
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .assurance import singles

ROOT = Path(__file__).resolve().parents[4]
DATA, PAGE = ROOT / "docs/assumption_map.json", ROOT / "docs/ASSUMPTION_MAP.md"


def load(path=DATA) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def cites(d: dict):
    """(where in the data, the cell) for every cell."""
    for part in ("hidden", "assumptions"):
        for k, v in d[part].items():
            yield f"{part}.{k}", v
    for c in d["checks"]:
        yield c["name"], c["code"]
        for part in ("catches", "rests"):
            for k, v in c[part].items():
                yield f"{c['name']}.{part}.{k}", v
    for i, v in enumerate(d["left_out"]):
        yield f"left_out.{i}", v


def problems(d: dict, root=ROOT) -> list:
    """Everything that keeps the data from being used: a cell whose line doesn't say what it quotes, a check without a test, a kind of
    activity without a check, a name that isn't defined or isn't used."""
    out, files = [], {}
    for where, cell in cites(d):
        path, _, line = cell.get("at", "").rpartition(":")
        if path not in files:
            files[path] = (Path(root) / path).read_text(encoding="utf-8").splitlines() if path and (Path(root) / path).is_file() else []
        n = int(line) if line.isdigit() else 0
        if not cell.get("says") or not 1 <= n <= len(files[path]) or cell["says"] not in files[path][n - 1]:
            out.append(f"{where}: {cell.get('at')} does not say {cell.get('says')!r}")
    for c in d["checks"]:
        if not re.match(r"(def|class) \w", c["code"]["says"]):
            out.append(f"{c['name']}: the code cited is not a function or a class")
        out += [f"{c['name']}: {k} is backed by no test" for k, v in c["catches"].items() if not v["says"].startswith("def test_")]
        if not c["catches"] or not c["rests"]:
            out.append(f"{c['name']}: catches nothing or rests on nothing")
    for part, used in (("hidden", "catches"), ("assumptions", "rests")):
        names = {k for c in d["checks"] for k in c[used]}
        out += [f"{part}: {k} is defined or used, not both" for k in sorted(names ^ set(d[part]))]
    return out


def single_points(d: dict) -> dict:
    """{kind of hidden activity: every assumption whose failure alone hides it}"""
    system = [(tuple(c["catches"]), tuple(c["rests"])) for c in d["checks"]]
    return {v: singles(system, d["assumptions"], v) for v in d["hidden"]}


def to_markdown(d: dict) -> str:
    bad = problems(d)
    if bad:
        raise ValueError("the data file does not hold: " + "; ".join(bad))

    def link(text: str, cell: dict) -> str:
        path, _, line = cell["at"].rpartition(":")
        return f"[{text}](../{path}#L{line})"

    alone = single_points(d)
    rows = ["# Which single assumption hides what", "",
            "Made by `packages/pilot/src/closure/assumption_map.py` from [`assumption_map.json`](assumption_map.json); don't edit it by hand. A check is listed only "
            "where a test shows it catching that activity. Most of these tests use toy models or simulated data, so the table is about what the "
            "checks rest on, not how well they work on real hardware.", "",
            "The last column lists every assumption whose failure *alone* can hide the activity from all the checks beside it: the ones that all of them share. "
            "[A Lean proof](../packages/zk-research/lean/ZkResearch/Compose.lean) shows that this rule is right for the table as written, if each check is sound while its own assumptions hold. It shows neither that, nor "
            "that the table is complete: an assumption that nobody wrote down is missing here too. The rule takes the assumptions as separate facts: where another check "
            "would notice that one of them is broken, breaking it alone isn't enough, and the table lists it all the same.", "",
            "| Hidden activity | Checks that catch it | Each of these alone hides it |", "|---|---|---|"]
    for v, cell in d["hidden"].items():
        found = [f"{link(c['name'], c['code'])} ({link('test', c['catches'][v])})" for c in d["checks"] if v in c["catches"]]
        weak = [link(d["assumptions"][a]["text"], d["assumptions"][a]) for a in alone[v]]
        rows.append(f"| {link(cell['text'], cell)} | {'<br>'.join(found)} | {'<br>'.join(weak) or 'none: at least two have to fail'} |")
    count = {a: sum(a in x for x in alone.values()) for a in d["assumptions"]}
    rows += ["", "**Most depends on:** " + "; ".join(f"{d['assumptions'][a]['text'][0].lower()}{d['assumptions'][a]['text'][1:]} ({n} kinds)"
                                                    for a, n in sorted(count.items(), key=lambda x: -x[1]) if n > 1) + "."]
    rows += ["", "## Left out", "", "Kinds of hidden activity that this repository writes about, without a check that a test shows catching them:", ""]
    rows += [f"- {link(x['text'], x)}." for x in d["left_out"]]
    rows += ["", "Also left out: every check or assumption for which no line in the repository could be cited, and the chance that a random sample misses.", ""]
    return "\n".join(rows)


if __name__ == "__main__":
    PAGE.write_text(to_markdown(load()), encoding="utf-8", newline="\n")
    print(f"wrote {PAGE.relative_to(ROOT).as_posix()}")
