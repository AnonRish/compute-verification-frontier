"""Chip and lithography census, and the incremental "tit-for-tat" hardware escrow of the SAIN Plan.

Source (cited, not committed): D. Krueger, *The SAIN Plan*, Dec 2026. p. 5: a dozen sources of evidence "for
determining how many chips were manufactured, who owns them, and where they are", tax declarations among them, and
"an effective census of the lithography machines". p. 7: "governments could get a quick estimate by demanding and
auditing the records of a handful of large suppliers, such as the sales history of TSMC, ASML, or SMIC", and "small
disagreements in the estimates wouldn't be a deal breaker". p. 8: "they can then insist that other parties produce
(roughly) that much hardware ... To the extent they believe others are withholding some hardware, they can withhold
theirs conditionally. ... The amount of hardware being withheld could then be reduced incrementally, 'tit-for-tat.'"
Note 8: parties "could claim they've located less hardware than they actually have, or ... refuse to produce it".

What is encoded: each source gives an interval for a party's holdings; the census estimate is their intersection
(the true count lies in every honest source's interval), and an empty intersection is a discrepancy to resolve, not
a number. A declaration is consistent when it lies in the estimate, within a stated tolerance ("small
disagreements"). The escrow ledger checks, round by round, that what a party withholds (estimate minus what it has
produced into governance) never exceeds what the other party withheld the round before, plus the agreed schedule,
and never grows. No number here is a real inventory; the tests use invented counts. Standard library only.

Declared-versus-estimated reconciliation with uncertainty for one estimate is already in the vendored
packages/pilot/external/compute-ledger (`reconcile`), which this layer cannot import. What this module adds is only
what SAIN pp. 7-8 needs beyond it: combining several sources into one estimate, and the escrow ledger.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Interval:
    lo: int
    hi: int

    def __post_init__(self):
        if not (isinstance(self.lo, int) and isinstance(self.hi, int)) or self.lo < 0 or self.hi < self.lo:
            raise ValueError(f"not an interval of counts: [{self.lo}, {self.hi}]")

    def __contains__(self, x: int) -> bool:
        return self.lo <= x <= self.hi


def estimate(sources: dict) -> dict:
    """sources: {name: Interval}. The intersection, or the pairs of sources that cannot both hold."""
    if not sources:
        return {"estimate": None, "discrepancies": ["no source"]}
    lo, hi = max(s.lo for s in sources.values()), min(s.hi for s in sources.values())
    if lo <= hi:
        return {"estimate": Interval(lo, hi), "discrepancies": []}
    names = sorted(sources)
    clash = [f"{a} [{sources[a].lo}, {sources[a].hi}] and {b} [{sources[b].lo}, {sources[b].hi}] do not overlap"
             for i, a in enumerate(names) for b in names[i + 1:]
             if sources[a].hi < sources[b].lo or sources[b].hi < sources[a].lo]
    return {"estimate": None, "discrepancies": clash}


def declaration_consistent(declared: int, est: Interval, tolerance: float = 0.0) -> bool:
    """Within the estimate, or within `tolerance` (a fraction of the estimate's upper end) below or above it."""
    slack = int(tolerance * est.hi)
    return est.lo - slack <= declared <= est.hi + slack


@dataclass(frozen=True)
class Round:
    produced: dict          # party -> chips produced into governance so far (cumulative)


def withheld(est: dict, produced: dict) -> dict:
    """party -> Interval of chips still withheld: the estimate minus what it has produced (never below 0)."""
    return {p: Interval(max(0, e.lo - produced[p]), max(0, e.hi - produced[p])) for p, e in est.items()}


def check_escrow(est: dict, rounds: list, schedule: list) -> list:
    """est: {party: Interval}; rounds: [Round]; schedule[r]: chips any party may still withhold at round r
    regardless of the other (the agreed, falling allowance). Rules, per round r >= 1 and party p:
      W1  produced never falls (chips handed over are not taken back);
      W2  p's withheld (upper end) is at most max(schedule[r], the other's withheld lower end at round r - 1):
          a party withholds conditionally only up to what it can show the other withholds;
      W3  p's withheld (upper end) never grows from one round to the next;
      W4  the schedule never grows, and ends at 0.
    Returns the violations; [] means the ledger follows the rules (not that any count is true)."""
    p = []
    if len(schedule) != len(rounds):
        return ["one schedule entry per round"]
    if any(b > a for a, b in zip(schedule, schedule[1:])) or (schedule and schedule[-1] != 0):
        p.append("W4: the schedule must not grow and must end at 0")
    parties = sorted(est)
    if len(parties) != 2:
        return p + ["the escrow is between two parties"]
    prev = None
    for r, rd in enumerate(rounds):
        if set(rd.produced) != set(parties):
            p.append(f"round {r}: produced must name both parties"); continue
        w = withheld(est, rd.produced)
        if prev is not None:
            prev_rd, prev_w = prev
            for a in parties:
                b = parties[1 - parties.index(a)]
                if rd.produced[a] < prev_rd.produced[a]:
                    p.append(f"round {r}: W1 {a} took back {prev_rd.produced[a] - rd.produced[a]} chips")
                if w[a].hi > max(schedule[r], prev_w[b].lo):
                    p.append(f"round {r}: W2 {a} withholds up to {w[a].hi}, more than the schedule {schedule[r]} "
                             f"and than {b} was shown to withhold ({prev_w[b].lo})")
                if w[a].hi > prev_w[a].hi:
                    p.append(f"round {r}: W3 {a}'s withheld grows from {prev_w[a].hi} to {w[a].hi}")
        prev = (rd, w)
    return p
