"""Moratorium versus regulation: what each must verify, and how likely its cheapest violation is to be caught.

Source (cited, not committed; packages/silicon/docs/SOURCES.md): D. Krueger, *The SAIN Plan*, Dec 2026, p. 2: "an
international agreement to regulate AI would be harder to verify than a moratorium: You would still need to verify
that there are no secret projects violating the agreement, but you would also need to verify that none of the
overt projects were being used to violate the agreement."

The model, stated so that it can be checked:
  - A violator uses one route per audit round. Under a moratorium there is one route, a secret project, caught in
    a round with probability p_secret. A regulation that permits overt projects keeps that route and adds a second,
    a violation inside a permitted project, caught in a round with probability p_overt.
  - The violator takes the route least likely to be caught.
  - Rounds are independent: a route caught with probability p per round is caught within n rounds with probability
    1 - (1 - p)^n.
  - A third regime, "regulation_inference_only", permits overt projects only on inference-only chips that run
    white-listed models (SAIN Steps 2-3, pp. 6-7). Training inside such a project is not caught by monitoring but
    prevented by the chip, so the route is closed rather than given a probability, under two assumptions that the
    result names (ASSUMES_INFERENCE_ONLY): the chips' inference-only gate holds, and nobody retrofits them, which
    would be overt defection, outside this model of catching a cheat.
It follows that, with the same secret-project search, a monitored regulation never catches the cheapest violation
more often than the moratorium, and catches it less often exactly when p_overt < p_secret; that it must verify
strictly more (REQUIRES); and that the inference-only regulation catches it exactly as often as the moratorium,
while verifying a property of chips and a manifest in place of watching workloads. Nothing here estimates
p_secret. The tests take one measured bound on p_overt from this repository's evidence: training hidden beside
serving, which the Kimpson monitor flagged in 0 of 170 windows.

Standard library only.
"""
from __future__ import annotations

import math

REQUIRES = {
    "moratorium": ("no secret project",),
    "regulation": ("no secret project", "no permitted project used to violate"),
    "regulation_inference_only": ("no secret project",
                                  "permitted chips are inference-only and run only white-listed models"),
}

# What "regulation_inference_only" takes for granted, with the evidence this repository has for each.
ASSUMES_INFERENCE_ONLY = (
    "the inference-only gate holds on the permitted chips (SBY_PROVED for the AWIC RTL in packages/silicon; "
    "no silicon exists)",
    "no permitted chip is retrofitted for training (overt defection: made costly by overt mechanisms, not caught "
    "by monitoring)",
)


def _prob(p: float, name: str) -> float:
    if not (isinstance(p, (int, float)) and not isinstance(p, bool) and 0.0 <= p <= 1.0):
        raise ValueError(f"{name} must be a probability, not {p!r}")
    return float(p)


def caught_within(p: float, rounds: int) -> float:
    """Probability that a route caught with probability p per round is caught within `rounds` rounds."""
    if not (isinstance(rounds, int) and not isinstance(rounds, bool) and rounds >= 0):
        raise ValueError(f"rounds must be an integer >= 0, not {rounds!r}")
    return 1.0 - (1.0 - _prob(p, "p")) ** rounds


def routes(regime: str, p_secret: float, p_overt: float | None = None) -> dict:
    """Per-round catch probability of each route the regime leaves open."""
    if regime == "moratorium":
        if p_overt is not None:
            raise ValueError("a moratorium permits no overt project: p_overt does not apply")
        return {"secret project": _prob(p_secret, "p_secret")}
    if regime == "regulation":
        if p_overt is None:
            raise ValueError("a regulation permits overt projects: p_overt is needed")
        return {"secret project": _prob(p_secret, "p_secret"),
                "inside a permitted project": _prob(p_overt, "p_overt")}
    if regime == "regulation_inference_only":
        if p_overt is not None:
            raise ValueError("inference-only chips close the permitted-project route; no monitoring probability "
                             "p_overt applies to it")
        return {"secret project": _prob(p_secret, "p_secret")}
    raise ValueError(f"regime must be one of {sorted(REQUIRES)}, not {regime!r}")


def cheapest_violation(regime: str, p_secret: float, p_overt: float | None = None, rounds: int = 1) -> dict:
    """The route a violator takes (the least likely to be caught) and its probability of being caught."""
    r = routes(regime, p_secret, p_overt)
    route = min(sorted(r), key=lambda k: r[k])
    return {"regime": regime, "route": route, "p_round": r[route], "rounds": rounds,
            "p_caught": caught_within(r[route], rounds), "must_verify": list(REQUIRES[regime]),
            "assumes": list(ASSUMES_INFERENCE_ONLY) if regime == "regulation_inference_only" else []}


def rounds_needed(p: float, confidence: float) -> float:
    """Fewest independent rounds that catch a route of per-round probability p with at least `confidence`
    (math.inf when p is 0: no number of rounds does)."""
    p, c = _prob(p, "p"), _prob(confidence, "confidence")
    if c == 0.0:
        return 0
    if p == 0.0 or (c == 1.0 and p < 1.0):
        return math.inf
    if p == 1.0:
        return 1
    n = math.ceil(math.log(1.0 - c) / math.log(1.0 - p))
    # The logarithms can land a hair above an exact integer (170.00000000000017 for the Kimpson bound): take one
    # round fewer when that round already reaches the confidence up to float rounding.
    if n > 1 and caught_within(p, n - 1) >= c * (1.0 - 1e-12):
        n -= 1
    return n


def upper_bound_zero_of(n: int, confidence: float = 0.95) -> float:
    """Exact (Clopper-Pearson) upper confidence bound on a per-trial probability after 0 successes in n
    independent trials: 1 - (1 - confidence)^(1/n)."""
    if not (isinstance(n, int) and not isinstance(n, bool) and n >= 1):
        raise ValueError(f"n must be an integer >= 1, not {n!r}")
    return 1.0 - (1.0 - _prob(confidence, "confidence")) ** (1.0 / n)
