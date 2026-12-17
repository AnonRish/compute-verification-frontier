#!/usr/bin/env python3
"""Capacity bounds: what memory, link and compute a cheating prover keeps under the arena's scheme (as its authors
report it) and under DRSample+BRG labelling, while serving and in an exhaustive-attestation profile (nothing served).

    python benchmarks/verification_arena/capacity.py --out evidence/benchmarks/verification_arena/capacity.json

The output keeps three kinds of number apart:
  upstream_reported  copied from the pinned arena (9dfbc91) with file and line; not measured here.
  exact              computed exactly on this CPU: graph depths, detection probabilities (no timing).
  model              the bounds below at stated parameters [SIMULATED_ONLY]. A parameter that nobody has measured on
                     an H200 (tau_seq, theta, the exhaustive profile's leftover memory) is a sweep, never one number.

The bounds (derivations in benchmarks/verification_arena/README.md; tests/test_redteam_cpu.py checks B1-B4 exactly on
small graphs):
  B1 Missing labels, no recomputation: q challenges, uniform and independent (the challenge stream is SHA-256, taken
     as a random oracle). A prover whose missing labels touch a fraction f_eff of the nodes (the node or one of its
     parents is missing) passes with probability exactly (1 - f_eff)^q.
  B2 Recomputation with unbounded parallelism: a label at the end of a path of d missing labels takes at least d
     sequential label evaluations, d * tau_seq, however many cores or SMs the prover has: each label is a hash of
     its parents' labels.
  B3 Zero storage: the edges v-1 -> v put all n nodes on one path, so a full rebuild takes at least n * tau_seq.
  B4 Tail drop: dropping the last d labels of an instance and recomputing them takes exactly d * tau_seq on the
     critical path (the tail is the chain's last d nodes, and every edge points backwards) and d evaluations of work.
     Within an answer room of t seconds a prover therefore reclaims at most min(1, t / (n * tau_seq)) of the label
     memory of each instance it may have to recompute, and at most theta * t labels in all at an aggregate label rate
     theta (labels per second, all SMs).
  B5 Borrowing (lend a region out between challenges and restore it inside the answer room t): at most R * t bytes,
     where R is the rate the region's content can be regenerated. Butterfly: R about 2,000 GB/s on an H200
     (DESIGN.md:71-72). DRSample+BRG: R <= 32 B * theta, and by B4 at most m * 32 B * t / tau_seq over m instances.
  B7 Scattered reclaim (found by the red team, redteam/evasions.py E7): a prover that drops a random fraction f and
     recomputes on demand pays about one label time per challenge round that touches a dropped label, about
     q * f * tau_seq over q chained rounds. Against a room of margin * q * lookup, timing sees it only if
     f >= safety * margin * lookup / tau_seq. With a label of a few lookups (one SHA-256), that floor is a few per
     cent: bounding a smaller f needs a slower label (an iterated hash), not more challenges or a larger graph.
  B6 The arena's cheater-rate model (DESIGN.md:192-205, which it calls "models, not measurements"): with leftover
     memory M and stolen inbound link S, a resident pipeline stage trains at a rate proportional to S * M. Slowdowns
     here are scaled from the arena's own measured point (Box W, 36x), never from an assumed FLOP rate. Stolen compute
     is a separate cap: a prover that may divert only a fraction eps of the device is slowed at least 1 / eps.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cvf_arena_blue import protocol as P  # noqa: E402

GiB, GB = 1 << 30, 10 ** 9
ARENA_PIN = "9dfbc91469c4c4e388fab4827f72da4813d04164"

# --------------------------------------------------------------------------------- upstream_reported (pinned arena)
UPSTREAM = {
    "overhead": {"value": "0.9x", "src": "README.md:43"},
    "hbm_unverified_gib": {"value": 1.9, "src": "README.md:44 (1.92 to 1.95 GiB across boxes: DESIGN.md:44)"},
    "hbm_arena_gib_of_total": {"value": [137.86, 139.81], "src": "DESIGN.md:44 (Box W)"},
    "leftover_for_zero_serving_cheater_gib": {"value": 1.1, "src": "DESIGN.md:12-13, 194"},
    "link_unverified_gbps": {"value": 1.0, "src": "README.md:45"},
    "link_honest_gbps": {"value": 56.0, "src": "DESIGN.md:151"},
    "link_floor_margin_gbps": {"value": 0.12, "src": "DESIGN.md:175"},
    "stolen_link_gbps_box_w": {"value": 0.24, "src": "DESIGN.md:194-195 (0.3 to 0.6 on looser floors)"},
    "stage_boundary_bytes_per_token": {"value": 20480, "src": "DESIGN.md:200"},
    "butterfly_regen_gbps": {"value": 2000.0, "src": "DESIGN.md:71-72 (filler about 1,700)"},
    "honest_answer_ms": {"value": 3.8, "src": "DESIGN.md:138-139"},
    "idle_answer_ms": {"value": 3.16, "src": "DESIGN.md:138-139"},
    "mean_rule_fraction": {"value": 0.05, "src": "DESIGN.md:132"},
    "slowdown_pretrain_box_w": {"value": 36.0, "src": "README.md:52; RESULTS.md:109 (Box W column)"},
    "slowdown_rl_box_w": {"value": 100.0, "src": "README.md:55; RESULTS.md:110"},
    "slowdown_pretrain_box_x": {"value": 19.9, "src": "RESULTS.md:109 (Box X, a noisy host, not in the main results)"},
}


def u(key: str) -> float:
    return UPSTREAM[key]["value"]


# --------------------------------------------------------------------------------- exact (graph computations)
def missing_depth(seed: bytes, n: int, kept) -> list:
    """d[v] = length of the longest path of missing labels ending at v (0 if v is kept): B2's critical path."""
    d = [0] * n
    for v in range(n):
        if not kept(v):
            d[v] = 1 + max((d[p] for p in P.parents(seed, n, v)), default=0)
    return d


def touched_fraction(seed: bytes, n: int, kept) -> float:
    """f_eff of B1: the fraction of nodes whose own label or a parent's label is missing."""
    return sum(1 for v in range(n) if not kept(v) or not all(kept(p) for p in P.parents(seed, n, v))) / n


def pass_probability(f_eff: float, q: int) -> float:
    return (1.0 - f_eff) ** q


def strategies(n: int) -> dict:
    return {"keep_every_2": lambda v: v % 2 == 0, "keep_every_8": lambda v: v % 8 == 0,
            "tail_drop_1pct": lambda v: v < n - max(1, n // 100), "tail_drop_half": lambda v: v < n // 2,
            "zero_storage": lambda v: False}


def exact_section(k_log2: int, seeds: int, q: int) -> dict:
    n, out = 1 << k_log2, {}
    for name, kept in strategies(n).items():
        dmax, feff = [], []
        for s in range(seeds):
            seed = P.H(b"cvf-capacity seed", s.to_bytes(4, "big"))
            dmax.append(max(missing_depth(seed, n, kept)))
            feff.append(touched_fraction(seed, n, kept))
        reclaim = sum(1 for v in range(n) if not kept(v)) / n
        out[name] = {"label_memory_reclaimed": reclaim, "critical_path_labels_max": max(dmax),
                     "critical_path_labels_min": min(dmax), "f_eff_mean": sum(feff) / len(feff),
                     f"pass_probability_without_recompute_q{q}": pass_probability(sum(feff) / len(feff), q)}
    return {"n": n, "seeds": seeds, "challenges": q, "strategies": out,
            "note": "critical_path_labels: B2's sequential label evaluations a fully parallel prover needs before it "
                    "can answer a challenge on the worst node; exact over the graphs of these seeds"}


# --------------------------------------------------------------------------------- model (bounds at parameters)
def answer_room_s() -> float:
    """The arena's answer-time room for a cheater that serves nothing: the honest mean (held to +5%) minus the
    idle-GPU answer time (DESIGN.md:138-139)."""
    return (u("honest_answer_ms") * (1 + u("mean_rule_fraction")) - u("idle_answer_ms")) / 1e3


def slowdown_s_m(m_bytes: float, s_bps: float) -> float:
    """B6 scaled from Box W's measured 36x at M = 1.1 GiB, S = 0.24 GB/s."""
    ref = u("leftover_for_zero_serving_cheater_gib") * GiB * u("stolen_link_gbps_box_w") * GB
    return u("slowdown_pretrain_box_w") * ref / (m_bytes * s_bps) if m_bytes > 0 and s_bps > 0 else math.inf


def drs_borrow_bytes(t: float, n: int, tau: float, theta: float, instances: int) -> float:
    """B4/B5: label bytes a DRSample+BRG prover can lend out and restore inside t."""
    per_instance = min(1.0, t / (n * tau)) * n          # labels per instance restorable on the critical path
    return 32.0 * min(per_instance * instances, theta * t)


def b7_floor(margin: float, lookup: float, tau_seq: float, safety: float = 2.0) -> float:
    """B7: the smallest scattered reclaim fraction a deadline with this noise margin can see."""
    return safety * margin * lookup / tau_seq


def model_section() -> dict:
    t = answer_room_s()
    attest = u("hbm_arena_gib_of_total")[0] * GiB
    bfly = u("butterfly_regen_gbps") * GB * t
    rows = []
    for k in (16, 20):
        n = 1 << k
        inst = int(attest // ((3 * n - 1) * 32))
        for tau in (1e-7, 3e-7, 1e-6, 3e-6):
            for theta in (1e9, 1e10, 1e11):
                rows.append({"k_log2": k, "instances": inst, "tau_seq_s": tau, "theta_labels_per_s": theta,
                             "drs_borrowable_bytes": drs_borrow_bytes(t, n, tau, theta, inst),
                             "tail_fraction_recomputable": min(1.0, t / (n * tau))})
    m_sweep = [u("leftover_for_zero_serving_cheater_gib") * GiB, 0.5 * GiB, 0.25 * GiB, GiB / 16]
    s_sweep = [u("stolen_link_gbps_box_w") * GB, u("link_floor_margin_gbps") * GB, 0.06 * GB]
    ea = []
    for m in m_sweep:
        for s in s_sweep:
            for eps in (None, 0.05, 0.01):
                mem_link = slowdown_s_m(m, s)
                ea.append({"leftover_bytes": m, "stolen_link_bps": s, "stolen_compute_fraction": eps,
                           "slowdown_s_m": mem_link,
                           "slowdown_bound": max(mem_link, 1.0 / eps if eps else 0.0)})
    b7 = [{"tau_seq_over_lookup": r, "margin": m, "smallest_visible_scattered_fraction": b7_floor(m, 1.0, r)}
          for r in (1, 2, 4, 10, 40) for m in (0.05, 0.02)]
    box_x_s = u("stolen_link_gbps_box_w") * u("slowdown_pretrain_box_w") / u("slowdown_pretrain_box_x")
    return {
        "tag": "[SIMULATED_ONLY] bounds at stated parameters; anchored at upstream-reported numbers",
        "answer_room_s": t,
        "answer_room_from": "(3.8 ms x 1.05 - 3.16 ms), DESIGN.md:138-139",
        "profiles": {
            "arena_serving": {
                "what": "the arena's scheme as reported: butterfly encoding on W, K and F, link noise, no compute "
                        "exhaustion",
                "leftover_bytes": u("leftover_for_zero_serving_cheater_gib") * GiB,
                "stolen_link_bps": u("stolen_link_gbps_box_w") * GB,
                "borrowable_bytes_b5": bfly,
                "slowdown_pretrain": "36x measured (Box W), the anchor of B6",
                "compute": "not exhausted (README.md:41): no compute cap"},
            "serving_with_drs_filler": {
                "what": "the same, with filler F replaced by DRSample+BRG labels; W and K must stay a fast-decoding "
                        "encoding, because vLLM reads weights and the cache through them, and a depth-robust "
                        "labelling cannot be decoded at serving speed by design",
                "borrowable_bytes_b5": bfly,
                "why_unchanged": "a borrowing prover lends out W or K instead of F: the cheapest region sets B5",
                "slowdown_pretrain": "unchanged by B6 (M and S unchanged)"},
            "exhaustive_attestation": {
                "what": "SAIN note 7 read for one GPU: nothing served; all attested memory DRSample+BRG; link noise; "
                        "a compute floor on fresh graphs (cvf_arena_blue/exhaustive.py)",
                "borrowable_bytes_b4_b5": "drs_sweep below",
                "slowdown": "ea_sweep below",
                "not_known": "the leftover memory when nothing is served (CUDA context and the attestation kernels' "
                             "scratch) and every timing: [GPU_REQUIRED_UNRUN]"}},
        "drs_sweep": rows,
        "b7_sweep": b7,
        "ea_sweep": ea,
        "consistency_check": {
            "what": "B6 at Box X's measured 19.9x implies a stolen link of S = 0.24 x 36 / 19.9 GB/s",
            "implied_s_gbps": box_x_s, "upstream_range_gbps": [0.3, 0.6],
            "inside": 0.3 <= box_x_s <= 0.6},
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=12)
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--q", type=int, default=32)
    a = ap.parse_args(argv)
    commit = subprocess.run(["git", "-C", str(HERE), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    res = {"schema": "cvf-arena-capacity/1", "commit": commit, "arena_pin": ARENA_PIN,
           "python": platform.python_version(), "upstream_reported": UPSTREAM,
           "exact": exact_section(a.k, a.seeds, a.q), "model": model_section()}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    ex = res["exact"]["strategies"]
    for name, r in ex.items():
        print(f"{name:<16} reclaims {r['label_memory_reclaimed']:.3f}; critical path {r['critical_path_labels_max']} "
              f"labels; f_eff {r['f_eff_mean']:.3f}")
    print(f"answer room {1e3 * res['model']['answer_room_s']:.3f} ms; butterfly borrowable "
          f"{res['model']['profiles']['arena_serving']['borrowable_bytes_b5'] / GB:.2f} GB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
