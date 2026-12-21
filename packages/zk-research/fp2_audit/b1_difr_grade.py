"""Priority B (1): DiFR's graded score, an early swapped token, short replies and filler ([SIMULATED_ONLY]).

FlashProve 0.20.0, spec/ENDS.md lines 44-49 and guide/scores.md line 16: units of 2^-10 nats; a gap is cut at the
clip (2.75 nats); G is the first of (m + 128) x {0, 1/256, 1/128, 1/64, 1/32, 1/16} nats that holds, K the first of
0 and 1 + m div 1024; a reply is *consistent* if G is at most 16/256 nat x (m + 128), and under 64 tokens at most
24/256 nat a token. guide/scores.md line 70: one swapped early token "fits one reply's bar from 48 tokens"; line 74:
"Weights made to spell by bytes or to pad a reply buy more free tokens"; check.py stops bytes and blanks, "but not
filler words".

Part 1, the rule's arithmetic (exact integers): the shortest reply in which one swapped token, the rest greedy and
honest, is consistent (gap at the clip, and gaps under it); and how many filler tokens make n swapped tokens consistent.
Part 2, proposed tighter checks, on a stated toy of honest gaps (not FlashProve's servers, whose rates are in
run/RATES.md): the baseline rule, (T1) no gap over 1 nat in the first 64 tokens, (T2) no gap over 2 nats anywhere,
(T3) the bar counted on content tokens only (filler known to the check). False alarms on honest replies against
detection of one early swap and of a padded multi-swap. The toy's numbers show the trade-off's shape only.

    python -I b1_difr_grade.py [--out JSON] [--seed S] [--replies N]
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as C  # noqa: E402

NAT = 1024                   # units per nat
CLIP = 2816                  # 2.75 nats
GRADES = (0, 4, 8, 16, 32, 64)  # units per (m + 128): 0, 1/256, 1/128, 1/64, 1/32, 1/16 nat


def grade(gaps: list[int]) -> tuple[int | None, int | None]:
    """(G as units per (m+128), or None = the bound that says nothing; K, or None)."""
    m = len(gaps)
    total = sum(min(g, CLIP) for g in gaps)
    over = sum(g > CLIP for g in gaps)
    G = next((g for g in GRADES if total <= (m + 128) * g), None)
    K = next((k for k in (0, 1 + m // 1024) if over <= k), None)
    return G, K


def consistent(gaps: list[int], content: int | None = None) -> bool:
    """guide/scores.md line 16; content: count the bar on this many tokens (T3), else on all m."""
    m = len(gaps)
    G, K = grade(gaps)
    if G is None or K is None:
        return False
    mm = m if content is None else content
    value = (m + 128) * G            # the graded bound, in units
    if mm < 64:
        return value <= 96 * mm      # 24/256 nat a token = 96 units
    return value <= 64 * (mm + 128)  # 16/256 nat x (m + 128)


def shortest_consistent_swap(gap: int, at: int = 0) -> int:
    for m in range(1, 4096):
        g = [0] * m
        if at < m:
            g[at] = gap
            if consistent(g):
                return m
    return -1


def filler_needed(n_swaps: int, gap: int, content: int) -> int:
    """Tokens of filler (gap 0) to append to a reply of `content` tokens with n swaps until it is consistent."""
    for extra in range(0, 1 << 16):
        g = [gap] * n_swaps + [0] * (content - n_swaps + extra)
        if consistent(g):
            return extra
    return -1


def honest_gaps(rng: random.Random, m: int) -> list[int]:
    """Toy honest server (stated, not measured): 85% of tokens exact (gap 0), else exponential, mean 0.25 nat."""
    return [0 if rng.random() < 0.85 else int(rng.expovariate(4.0) * NAT) for _ in range(m)]


def t1(g: list[int]) -> bool:
    return consistent(g) and all(x <= NAT for x in g[:64])


def t2(g: list[int]) -> bool:
    return consistent(g) and all(x <= 2 * NAT for x in g)


def run(seed: int, replies: int) -> tuple[dict, C.Checks]:
    ck, rng = C.Checks(), random.Random(seed)
    first_clip = shortest_consistent_swap(CLIP)
    first_over = shortest_consistent_swap(4 * NAT)
    first_under = {f"{u / NAT:.2f}_nats": shortest_consistent_swap(u) for u in (NAT // 2, NAT, 2 * NAT, CLIP - 1)}
    pad = {n: filler_needed(n, CLIP - 1, 64) for n in (1, 4, 16, 64)}
    doc: dict = {"schema": "fp2-audit-difr-grade/1",
                 "part1": {"one_swap_at_clip_shortest_consistent_m": first_clip,
                           "one_swap_over_clip_4nats_shortest_consistent_m": first_over,
                           "one_swap_under_clip_shortest_consistent_m": first_under,
                           "filler_tokens_to_make_n_swaps_consistent_in_64_content_tokens": pad}}
    ck.add("one swapped token at the clip: consistent from m = 48, as guide/scores.md line 70 counts", 48, first_clip)
    ck.add("a gap over the clip is cut: same threshold (K = 1 allowed below 1,024 tokens)", 48, first_over)
    ck.add("smaller gaps pass sooner (monotone in the gap)", True,
           sorted(first_under.values()) == list(first_under.values()))
    ck.add("filler: 16 swaps under the clip pass once enough zero-gap tokens are appended", True, pad[16] > 0)
    ck.add("filler needed grows linearly: 64 swaps need about 4x the filler of 16", True, 3 * pad[16] < pad[64] < 5 * pad[16] + 200)

    # part 2: the toy trade-off
    lens = (48, 64, 128, 256, 512)
    rows = []
    for m in lens:
        fa = {"baseline": 0, "T1": 0, "T2": 0}
        det = {"baseline": 0, "T1": 0, "T2": 0}
        pad_det = {"needed_filler": 0, "baseline": 0, "T3": 0}
        for _ in range(replies):
            h = honest_gaps(rng, m)
            fa["baseline"] += not consistent(h)
            fa["T1"] += not t1(h)
            fa["T2"] += not t2(h)
            s = list(h)
            s[rng.randrange(min(8, m))] = rng.randrange(NAT // 2, CLIP)  # one early swap, 0.5 to 2.75 nats
            det["baseline"] += not consistent(s)
            det["T1"] += not t1(s)
            det["T2"] += not t2(s)
            # padded cheat: 8 swaps under the clip in m content tokens, plus the filler that baseline needs
            k = 8
            c = list(h)
            for i in rng.sample(range(m), k):
                c[i] = CLIP - 1
            extra = 0
            while not consistent(c + [0] * extra):
                extra += 16
            if extra == 0:
                continue  # these swaps fit the content's own bar: no filler, nothing for T3 to catch
            padded = c + [0] * extra
            pad_det["needed_filler"] += 1
            pad_det["baseline"] += not consistent(padded)
            pad_det["T3"] += not consistent(padded, content=m)
        rows.append({"m": m, "replies": replies,
                     "false_alarm": {k: round(v / replies, 4) for k, v in fa.items()},
                     "detect_one_early_swap": {k: round(v / replies, 4) for k, v in det.items()},
                     "padded_8_swaps": {"replies_that_needed_filler": pad_det["needed_filler"],
                                        "flagged_by_baseline": pad_det["baseline"], "flagged_by_T3": pad_det["T3"]}})
    doc["part2_toy"] = {"honest_model": "85% of tokens gap 0; else exponential with mean 0.25 nat (stated, not measured)",
                        "rows": rows,
                        "reading": "T1/T2 catch an early swap over their threshold at a false-alarm cost set by the "
                                   "honest tail; T3 removes the filler loophole only if the check can tell filler "
                                   "from content, which check.py cannot today (guide/scores.md line 74). Under the "
                                   "clip, a swap below T1's/T2's threshold stays invisible to every rule: only exact "
                                   "replies exclude it, as FlashProve says."}
    need = [r["padded_8_swaps"]["replies_that_needed_filler"] for r in rows]
    ck.add("baseline: every 8-swap reply padded with filler is consistent (by construction)", [0] * len(lens),
           [r["padded_8_swaps"]["flagged_by_baseline"] for r in rows])
    ck.add("T3 (bar on content tokens): every reply that passed only by filler is flagged", need,
           [r["padded_8_swaps"]["flagged_by_T3"] for r in rows])
    ck.add("some replies at m = 48 and 64 needed filler (the loophole is exercised)", True, need[0] > 0 and need[1] > 0)
    return doc, ck


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--seed", type=int, default=20261221)
    ap.add_argument("--replies", type=int, default=2000)
    a = ap.parse_args(argv)
    t0 = time.time()
    doc, ck = run(a.seed, a.replies)
    doc["seed"], doc["meta"] = a.seed, C.meta(Path(__file__), measured=False)
    return C.finish(doc, ck, a.out, t0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
