#!/usr/bin/env python3
"""Auditor triage: deployment-lag whitelist accounting and disguised AI R&D / RL-rollout traffic flags.

    python auditor_triage.py whitelist --ledger ledger.json --whitelist whitelist.json [--threshold 0.90]
                                       [--lag-days 90] [--json out]
    python auditor_triage.py traffic --requests requests.jsonl [--json out]

Exit 0: the whitelist check PASSed / no stream is flagged. Exit 1: the whitelist check FAILed or was UNDECIDABLE, or
a stream is flagged. Exit 2: usage.

1. DeploymentLagWhitelistCheck. Of the cluster's compute in a period, what share ran whitelisted model weights
   under an accepted verification? The denominator is the INDEPENDENTLY METERED total (for example the pilot's DC-bus
   / energy accounting), never the sum of self-declared jobs: undeclared compute is exactly what a deployment-lag
   rule worries about. A job counts as verified only if its model commitment is on the whitelist, its verification
   verdict is "accept" and its evidence is pinned by a 64-lowercase-hex SHA-256. The check reports the residual it
   cannot see into, as GPU-seconds and as a FLOP ceiling (residual x peak FLOP/s: an upper bound that assumes 100% of
   peak). At a 90% threshold, up to 10% of the metered compute is unverified and could hold training or RL rollouts.
   A job's GPU-seconds are its own claim. Jobs and meter may differ by 2%, and no more is counted as verified than the
   meter saw. That the evidence covers the GPU-seconds a job claims is checked elsewhere: a verified job that claims
   too many hides that much other work.

   With --lag-days L the weights must also be old enough: admitted at least L days before the metered period starts.
   That needs a start time from the meter (`metered.period_start`) and, for each whitelisted commitment, an object
   {"admitted_by": time, "admission_sha256": 64 hex}. The time is one by which the commitment provably existed, and the
   pin is of the outside record that shows it, such as a transparency log's inclusion proof or a signed timestamp. Times
   are UTC, as 2026-12-30T00:00:00Z. A job's own start time is self-declared, so it is not used: weights that come of
   age during a period count from the next one. Like the verification evidence, the outside record is pinned here and
   checked elsewhere.

2. Traffic flags. Heuristics over a request log, per stream (tenant / client), for RL-rollout or synthetic-data
   generation disguised as user inference:
     group_sampling    >= 50% of session openers sit in a group: an identical prompt sent >= 4 times within 60 s at
                       temperature > 0 (GRPO / best-of-n), counted across ALL streams so that splitting a group over
                       client ids does not hide it
     periodic_bursts   arrivals concentrated in a repeating burst (training-step cadence): the autocorrelation of
                       per-second counts peaks above 0.5 at some lag from 5 to 300 s
     machine_turns     multi-turn sessions whose median turnaround (next request start minus previous end) is < 1 s
     hot_truncation    >= 30% of requests at temperature >= 0.95 that stop at max_tokens
   A stream is flagged when >= 2 heuristics fire. Each alone has honest look-alikes (agentic coding tools have
   machine turnarounds; batch APIs burst; "regenerate" repeats prompts), which is why one is not enough.
   Unattested or zero-data-retention (ZDR) streams cannot be inspected at all: their share is reported as
   unauditable and belongs in the residual of check 1.

These are triage aids for a human auditor. They are heuristics with measured rates on synthetic traffic only
(eval_suite.py, [SIMULATED_ONLY]); an adversary who masks every feature evades them, and the robust bound is check 1's
residual. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

HEX64 = re.compile(r"^[0-9a-f]{64}$")
COMMIT = re.compile(r"^sha256:[0-9a-f]{64}$")


# ------------------------------------------------------------------------------------------------ 1. whitelist
def _utc(t):
    """A UTC time written as 2026-12-30T00:00:00Z, or None."""
    try:
        return datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None


def _too_young(entry, period_start: datetime | None, lag_days: float):
    """Why these weights do not count as `lag_days` old when the metered period starts, or None if they do."""
    entry = entry if isinstance(entry, dict) else {}
    admitted, pin = _utc(entry.get("admitted_by")), entry.get("admission_sha256")
    if period_start is None or admitted is None:
        return "no admission time, or no start of the metered period"
    if not isinstance(pin, str) or not HEX64.fullmatch(pin):
        return "admission record not pinned by a 64-hex SHA-256"
    if (period_start - admitted).total_seconds() < lag_days * 86400:
        return f"admitted less than {lag_days:g} days before the metered period"
    return None


def whitelist_check(ledger: dict, whitelist: dict, threshold: float = 0.90, lag_days: float | None = None) -> dict:
    out = {"check": "DeploymentLagWhitelistCheck", "threshold": threshold, "problems": []}
    if lag_days is not None:
        if not (math.isfinite(lag_days) and lag_days >= 0):
            raise ValueError(f"lag_days {lag_days} is not a finite non-negative number")
        out["lag_days"] = lag_days
    wl = whitelist.get("commitments", {}) if isinstance(whitelist, dict) else {}
    bad_wl = [c for c in wl if not COMMIT.fullmatch(str(c))]
    if bad_wl:
        out["problems"].append(f"whitelist entries are not sha256:<64 hex>: {bad_wl[:3]}")
    met = (ledger.get("metered") or {})
    metered, period_start = met.get("gpu_seconds"), _utc(met.get("period_start"))
    jobs = ledger.get("jobs", [])
    peak = ledger.get("peak_flops_per_gpu_s")
    declared = verified = 0.0
    unverified_wl = non_wl = 0.0
    reasons = defaultdict(float)
    ids = [j.get("job_id") for j in jobs]
    evs = [(j.get("verification") or {}).get("evidence_sha256") for j in jobs]
    dup_ids = sorted({str(x) for x in ids if ids.count(x) > 1})
    dup_ev = sorted({str(x) for x in evs if x is not None and evs.count(x) > 1})
    if dup_ids or None in ids:
        out["problems"].append(f"job_id missing or repeated: {dup_ids[:3] or 'missing'} (a job counted twice "
                               "inflates the verified share)")
    if dup_ev:
        out["problems"].append(f"one evidence_sha256 backs several jobs: {[x[:16] for x in dup_ev[:3]]}")
    counted_ids, counted_ev = set(), set()
    for j in jobs:
        g = float(j.get("gpu_seconds", 0) or 0)
        if g < 0 or not math.isfinite(g):
            out["problems"].append(f"job {j.get('job_id')}: gpu_seconds {g} is not a finite non-negative number")
            continue
        declared += g
        c = j.get("model_commitment")
        v = j.get("verification") or {}
        if c not in wl or bad_wl:
            non_wl += g
            reasons["model not whitelisted"] += g
            continue
        if v.get("kind") in (None, "none") or v.get("verdict") != "accept":
            unverified_wl += g
            reasons[f"verification {v.get('kind', 'none')}/{v.get('verdict', 'none')}"] += g
            continue
        if not isinstance(v.get("evidence_sha256"), str) or not HEX64.fullmatch(v["evidence_sha256"]):
            unverified_wl += g
            reasons["evidence not pinned by a 64-hex SHA-256"] += g
            continue
        young = lag_days is not None and _too_young(wl[c] if isinstance(wl, dict) else None, period_start, lag_days)
        if young:
            unverified_wl += g
            reasons[young] += g
            continue
        if str(j.get("job_id")) in counted_ids or v["evidence_sha256"] in counted_ev:       # RB09 of Phase 20
            unverified_wl += g
            reasons["job or evidence listed more than once"] += g
            continue
        counted_ids.add(str(j.get("job_id")))
        counted_ev.add(v["evidence_sha256"])
        verified += g
    out.update(declared_gpu_s=declared, verified_gpu_s=verified, declared_unverified_whitelisted_gpu_s=unverified_wl,
               declared_non_whitelisted_gpu_s=non_wl, unverified_by_reason=dict(reasons))
    if not isinstance(metered, (int, float)) or isinstance(metered, bool) or not metered > 0:
        out.update(status="UNDECIDABLE", reason=("no independently metered total (ledger.metered.gpu_seconds): a "
                                                 "share of self-declared jobs cannot bound undeclared compute"))
        return out
    if lag_days is not None and period_start is None:
        out.update(status="UNDECIDABLE", reason=("no start of the metered period (ledger.metered.period_start): the age "
                                                 "of the weights cannot be checked"))
        return out
    metered = float(metered)
    if declared > metered * 1.02:
        out["problems"].append(f"declared {declared:.6g} GPU-s exceeds metered {metered:.6g} by > 2%: double counting "
                               "or a meter that misses devices")
    counted = min(verified, metered)
    share = counted / metered
    resid = metered - counted
    out.update(metered_gpu_s=metered, metering_source=met.get("source"), verified_share=share,
               residual_gpu_s=resid, undeclared_gpu_s=max(metered - declared, 0.0),
               residual_share=resid / metered)
    if isinstance(peak, (int, float)) and peak > 0:
        out["residual_flop_ceiling"] = resid * float(peak)
        out["residual_flop_ceiling_basis"] = (f"{resid:.6g} GPU-s x {float(peak):.4g} FLOP/s peak (an upper bound: "
                                              "assumes the residual ran at 100% of peak)")
    if out["problems"]:
        out["status"] = "FAIL"
    else:
        out["status"] = "PASS" if share >= threshold else "FAIL"
    old = "" if lag_days is None else f"admitted at least {lag_days:g} days before the period, "
    out["statement"] = (f"{share:.1%} of metered compute ran whitelisted weights {old}under an accepted, pinned "
                        f"verification; {resid / metered:.1%} ({resid:.6g} GPU-s) is unverified and could hold "
                        "training or RL rollouts" + (f", at most {out['residual_flop_ceiling']:.3g} FLOP"
                                                     if "residual_flop_ceiling" in out else "")
                        + (f"; the verified jobs claim {verified - metered:.6g} GPU-s more than the meter saw, which do "
                           "not count" if verified - metered > 1e-9 * metered else ""))
    return out


# ------------------------------------------------------------------------------------------------ 2. traffic
def _acf_peak(counts: list, lo: int = 5, hi: int = 300) -> tuple:
    n = len(counts)
    if n < 2 * lo + 10:
        return 0.0, None
    m = sum(counts) / n
    x = [c - m for c in counts]
    v = sum(t * t for t in x)
    if v == 0:
        return 0.0, None
    best, lag = 0.0, None
    for k in range(lo, min(hi, n // 2) + 1):
        r = sum(x[i] * x[i + k] for i in range(n - k)) / v
        if r > best:
            best, lag = r, k
    return best, lag


def traffic_flags(reqs: list, group_k: int = 4, group_window_s: float = 60.0) -> dict:
    by_stream = defaultdict(list)
    for r in reqs:
        by_stream[str(r.get("stream", "?"))].append(r)
    # group sampling, across streams: identical prompt hashes at temperature > 0 within the window
    by_prompt = defaultdict(list)
    for i, r in enumerate(reqs):
        if float(r.get("temperature", 0) or 0) > 0 and r.get("prompt_sha256"):
            by_prompt[r["prompt_sha256"]].append((float(r.get("t_start", 0)), i))
    in_group = set()
    for lst in by_prompt.values():
        if len(lst) < group_k:
            continue
        lst.sort()
        j = 0
        for i in range(len(lst)):
            while lst[i][0] - lst[j][0] > group_window_s:
                j += 1
            if i - j + 1 >= group_k:
                in_group.update(idx for _, idx in lst[j:i + 1])
    idx_of = {id(r): i for i, r in enumerate(reqs)}
    total_tokens = sum(int(r.get("output_tokens", 0) or 0) for r in reqs) or 1
    streams, unaud_tokens = {}, 0
    for s, rs in sorted(by_stream.items()):
        rs.sort(key=lambda r: float(r.get("t_start", 0)))
        n = len(rs)
        tok = sum(int(r.get("output_tokens", 0) or 0) for r in rs)
        unattested = sum(1 for r in rs if r.get("attested") is False or r.get("zdr") is True)
        if unattested:
            unaud_tokens += sum(int(r.get("output_tokens", 0) or 0) for r in rs
                                if r.get("attested") is False or r.get("zdr") is True)
        # share of session openers (the first request of a session, or a request with no session) that sit in a group:
        # a rollout's later turns carry trajectory-specific prompts, so only its opener repeats
        seen_sess, openers = set(), []
        for r in rs:
            sid = r.get("session")
            if sid is None or sid not in seen_sess:
                openers.append(r)
                if sid is not None:
                    seen_sess.add(sid)
        g_share = sum(1 for r in openers if idx_of[id(r)] in in_group) / max(len(openers), 1)
        t0 = float(rs[0].get("t_start", 0))
        span = int(float(rs[-1].get("t_start", 0)) - t0) + 1
        counts = [0] * span
        for r in rs:
            counts[int(float(r.get("t_start", 0)) - t0)] += 1
        acf, lag = _acf_peak(counts)
        sess = defaultdict(list)
        for r in rs:
            if r.get("session") is not None:
                sess[r["session"]].append(r)
        turns = []
        for lst in sess.values():
            for a, b in zip(lst, lst[1:]):
                turns.append(float(b.get("t_start", 0)) - float(a.get("t_end", a.get("t_start", 0))))
        multi = sum(1 for lst in sess.values() if len(lst) >= 3)
        med_turn = statistics.median(turns) if turns else None
        hot = sum(1 for r in rs if float(r.get("temperature", 0) or 0) >= 0.95
                  and r.get("max_tokens") and int(r.get("output_tokens", 0) or 0) >= int(r["max_tokens"])) / n
        fired = {"group_sampling": g_share >= 0.5,
                 "periodic_bursts": acf > 0.5,
                 "machine_turns": med_turn is not None and med_turn < 1.0 and multi >= 3,
                 "hot_truncation": hot >= 0.30}
        streams[s] = {"requests": n, "output_tokens": tok, "group_share": round(g_share, 4),
                      "acf_peak": round(acf, 4), "acf_lag_s": lag, "median_turnaround_s": med_turn,
                      "multi_turn_sessions": multi, "hot_truncation_share": round(hot, 4),
                      "unattested_requests": unattested, "fired": [k for k, v in fired.items() if v],
                      "flagged": sum(fired.values()) >= 2}
    flagged = [s for s, v in streams.items() if v["flagged"]]
    return {"check": "DisguisedRnDTrafficFlags", "streams": streams, "flagged_streams": flagged,
            "flagged_output_token_share": sum(streams[s]["output_tokens"] for s in flagged) / total_tokens,
            "unauditable_output_token_share": unaud_tokens / total_tokens,
            "status": "FLAGGED" if flagged else "NONE_FLAGGED",
            "limits": ("heuristics; rates measured on synthetic traffic only [SIMULATED_ONLY]; an adversary who masks "
                       "every feature is not flagged, so the whitelist residual is the bound that holds")}


def read_json(path: Path):
    """The file's JSON, or ValueError where an object holds one key twice: json.loads would keep the last one, so a second
    "metered" in the prover's part of a ledger would replace the meter's (RB09 of Phase 20)."""
    def once(pairs):
        d = dict(pairs)
        if len(d) != len(pairs):
            raise ValueError(f"{path.name}: one key twice in an object: {sorted({k for k, _ in pairs if [x for x, _ in pairs].count(k) > 1})}")
        return d
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=once)


def read_requests(path: Path) -> list:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="auditor_triage", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("whitelist")
    w.add_argument("--ledger", required=True)
    w.add_argument("--whitelist", required=True)
    w.add_argument("--threshold", type=float, default=0.90)
    w.add_argument("--lag-days", type=float, help="also require weights admitted at least this long before the period")
    w.add_argument("--json")
    t = sub.add_parser("traffic")
    t.add_argument("--requests", required=True)
    t.add_argument("--json")
    a = ap.parse_args(argv)
    if a.cmd == "whitelist":
        res = whitelist_check(read_json(Path(a.ledger)), read_json(Path(a.whitelist)), a.threshold, a.lag_days)
        code = 0 if res["status"] == "PASS" else 1
    else:
        res = traffic_flags(read_requests(Path(a.requests)))
        code = 1 if res["flagged_streams"] else 0
    text = json.dumps(res, indent=1)
    if a.json:
        Path(a.json).write_text(text + "\n", encoding="utf-8")
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
