#!/usr/bin/env python3
"""Play E1-E8 (evasions.py) and the honest prover against cvf_arena_blue: the CPU reference defaults, then the blue
counter-configuration derived for the same device.

    python benchmarks/verification_arena/redteam/run_redteam.py --out evidence/benchmarks/verification_arena/redteam_cpu.json
    python .../run_redteam.py --tau 2.1e-6 --lookup 6e-7 --rtt 2.4e-6 --theta 1.2e9 --step 3e-6 --host-round 3e-7 \\
        --out ...                                                                              # measured timings

The verifier, its checks and its clock rule are real; the clock is simulated and each prover advances it by its
Device model. The default Device is a test input [SIMULATED_ONLY]: no H200 has measured tau_seq, lookup or rtt_host
for this repository. run_h200_redteam.sh measures them and calls this script with them.

Exit 0 only if the counter-configuration exists for the device (counter_config raises where no timing rule can
separate an evasion: offload on a host as fast as the device, B7 on a label too cheap next to a lookup) and, under it,
the honest prover passes every session and every evasion fails every session. The report also carries
counter_config over a grid of device timings (no sessions), so the sizes it asks for can be read off.

Without --step and --host-round the model leaves out the hash between two chained reads and a prover that answers from
the host (E8), as every run before Phase 12 did; "leaves_out" in the report says which. A configuration with more than
2^--max-play-k labels an instance is reported but not played: the provers here build every label in plain Python, about
5 us each, and a fast device can ask for 2^27 and more. Not played counts as not shown: exit 1.
"""
from __future__ import annotations

import argparse
import json
import platform
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
from cvf_arena_blue import protocol as P  # noqa: E402
import evasions as E  # noqa: E402

DEFAULT_DEVICE = E.Device(tau_seq=1e-5, lookup=5e-7, rtt_host=2e-6, theta=1e6)   # test input, not a measurement
VERIFIER_HASH_S = 5e-6        # about the verifier's own Python label time on the CPU reference (pruning_cost.json)


def default_config(k: int) -> dict:
    """protocol.Verifier's defaults (independent challenges, 0.05 s allowance, 64 hash times), at k_log2 = k."""
    return {"k_log2": k, "n_challenges": 32, "chained": False, "allowance_s": 0.05, "deadline_hashes": 64,
            "hash_s": VERIFIER_HASH_S}


def make_verifier(cfg: dict, clock: E.SimClock, rng: random.Random) -> P.Verifier:
    if "room_s" in cfg:
        v = E.verifier_for(cfg, clock)
    else:
        v = P.Verifier(clock=clock, **{k: cfg[k] for k in ("k_log2", "n_challenges", "chained", "allowance_s",
                                                         "deadline_hashes", "hash_s")})
    v.graph_seed, v._nonce = rng.randbytes(32), rng.randbytes(32)        # seeded for a reproducible report only
    return v


def evasions(n: int, drop: float = 0.01, host: bool = False) -> dict:
    """E1 drops `drop` of the labels: the fraction the counter-configuration is built to catch (Target.drop_min).
    host: include E8, which needs a Device with host_round."""
    e8 = {"E8_host_answers": lambda st, dev, clk, rng: E.HostAnswers(st, dev, clk)} if host else {}
    return {
        "honest": lambda st, dev, clk, rng: E.Timed(st, dev, clk),
        "E1_drop": lambda st, dev, clk, rng: E.DropFraction(st, drop, rng),
        "E2_tail_drop_half": lambda st, dev, clk, rng: E.tail_drop(st, dev, clk, n // 2),
        "E2_tail_drop_1pct": lambda st, dev, clk, rng: E.tail_drop(st, dev, clk, max(1, n // 100)),
        "E3_keep_every_2": lambda st, dev, clk, rng: E.keep_every(st, dev, clk, 2),
        "E3_keep_every_8": lambda st, dev, clk, rng: E.keep_every(st, dev, clk, 8),
        "E4_zero_storage": lambda st, dev, clk, rng: E.zero_storage(st, dev, clk),
        "E5_host_offload": lambda st, dev, clk, rng: E.HostOffload(st, dev, clk),
        "E6_replay": None,
        "E7_scattered_1pct": lambda st, dev, clk, rng: E.scattered(st, dev, clk, 0.01, rng),
        **e8,
    }


def sweep(target: E.Target, step: float = 0.0, host_round: float | None = None) -> list:
    """counter_config over device timings: no GPU has measured any of them for this repository. step and host_round are
    the same in every row."""
    rows = []
    for tau in (1e-6, 2e-6, 5e-6, 1e-5, 3e-5):
        for lookup in (3e-7, 6e-7, 1e-6):
            for theta in (1e8, 1e9, 1e10):
                dev = E.Device(tau, lookup, 4 * lookup, theta, step, host_round)
                try:
                    c = E.counter_config(dev, target)
                    rows.append({"device": dev.__dict__, "k_log2": c["k_log2"], "n_challenges": c["n_challenges"],
                                 "deadline_s": c["deadline_s"], "instance_bytes": (3 * (1 << c["k_log2"]) - 1) * 32})
                except ValueError as e:
                    rows.append({"device": dev.__dict__, "refused": str(e)})
    return rows


def play(cfg: dict, name: str, make, dev: E.Device, sessions: int, rng: random.Random) -> dict:
    acc, reasons, elapsed = 0, set(), []
    for _ in range(sessions):
        clock = E.SimClock()
        v = make_verifier(cfg, clock, rng)
        st = v.start()
        if make is None:                                   # E6: a prover bound to another session
            other = make_verifier(cfg, E.SimClock(), rng).start()
            p = E.Timed(other, dev, clock)
        else:
            p = make(st, dev, clock, rng)
        probs = v.receive_commitment(p.commit())
        if probs:
            reasons.add("commitment refused: " + probs[0][:60]); continue
        res = v.check(p.answer(v.reveal()))
        acc += res["accept"]; elapsed.append(res["elapsed_s"])
        for pr in res["problems"]:
            reasons.add(pr.split(":")[0][:60] if "deadline" not in pr else "missed the deadline")
    return {"evasion": name, "sessions": sessions, "accepted": acc, "rejected": sessions - acc,
            "reasons": sorted(reasons), "elapsed_s_max": max(elapsed) if elapsed else None}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--tau", type=float, default=DEFAULT_DEVICE.tau_seq)
    ap.add_argument("--lookup", type=float, default=DEFAULT_DEVICE.lookup)
    ap.add_argument("--rtt", type=float, default=DEFAULT_DEVICE.rtt_host)
    ap.add_argument("--k", type=int, default=12, help="k_log2 of the default configuration")
    ap.add_argument("--sessions", type=int, default=5)
    ap.add_argument("--seed", type=int, default=20261217)
    ap.add_argument("--theta", type=float, default=DEFAULT_DEVICE.theta, help="label evaluations per second, device")
    ap.add_argument("--step", type=float, default=0.0, help="seconds the device takes to hash a label into the next challenge")
    ap.add_argument("--host-round", type=float, default=None, help="seconds a host core takes for a round (host_answer.cpp)")
    ap.add_argument("--max-play-k", type=int, default=18, help="largest k_log2 whose sessions are played")
    ap.add_argument("--measured-on", default=None, help="name the device whose timings --tau/--lookup/--rtt are")
    ap.add_argument("--drop-min", type=float, default=E.Target.drop_min)
    ap.add_argument("--detect-bits", type=int, default=E.Target.detect_bits)
    ap.add_argument("--reclaim-max", type=float, default=E.Target.reclaim_max)
    a = ap.parse_args(argv)
    dev = E.Device(a.tau, a.lookup, a.rtt, a.theta, a.step, a.host_round)
    leaves_out = (["the hash between two chained reads (--step)"] if a.step == 0 else []) + \
                 (["a prover that answers from the host's own memory, E8 (--host-round)"] if a.host_round is None else [])
    if leaves_out:
        print("this run leaves out: " + "; ".join(leaves_out))
    target = E.Target(reclaim_max=a.reclaim_max, drop_min=a.drop_min, detect_bits=a.detect_bits)
    rng = random.Random(a.seed)
    configs, refused = {"default": default_config(a.k)}, None
    try:
        configs["counter"] = E.counter_config(dev, target)
    except ValueError as e:
        refused = str(e)
        print(f"no counter-configuration for this device: {refused}")
    rows, not_played = {}, {}
    for cname, cfg in configs.items():
        n = 1 << cfg["k_log2"]
        if cfg["k_log2"] > a.max_play_k:
            rows[cname] = []
            not_played[cname] = f"2^{cfg['k_log2']} labels an instance; --max-play-k is {a.max_play_k}"
            print(f"{cname:<8} not played: {not_played[cname]}")
            continue
        rows[cname] = [play(cfg, name, mk, dev, a.sessions, rng)
                       for name, mk in evasions(n, a.drop_min, a.host_round is not None).items()]
        for r in rows[cname]:
            print(f"{cname:<8} {r['evasion']:<20} accepted {r['accepted']}/{r['sessions']}  {'; '.join(r['reasons'])}")
    commit = subprocess.run(["git", "-C", str(HERE), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(HERE), "status", "--porcelain"], capture_output=True, text=True).stdout)
    tag = (f"[SIMULATED_ONLY] verifier and checks real; time simulated with a Device "
           f"{'measured on ' + a.measured_on if a.measured_on else 'that is a test input, not a measurement'}")
    out = {"schema": "cvf-arena-redteam/2", "commit": commit, "working_tree_dirty": dirty, "tag": tag,
           "leaves_out": leaves_out, "not_played": not_played,
           "device": dev.__dict__, "target": target.__dict__, "python": platform.python_version(), "seed": a.seed,
           "configs": {k: {x: y for x, y in v.items() if x != "derived_from"} for k, v in configs.items()},
           "counter_refused": refused, "results": rows,
           "counter_config_sweep": sweep(target, a.step, a.host_round)}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    # exit 1 unless, under the counter-configuration, the honest prover passes every session and every evasion
    # fails every session
    bad = ["no counter-configuration"] if refused else ["not played"] if "counter" in not_played else \
        [r["evasion"] for r in rows["counter"] if r["accepted"] != (r["sessions"] if r["evasion"] == "honest" else 0)]
    if bad:
        print("counter-configuration does not separate: " + ", ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
