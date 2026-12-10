#!/usr/bin/env python3
"""Evaluate inspector.py and auditor_triage.py: true- and false-positive rates on a labelled corpus.

    python eval_suite.py --out evidence/benchmarks/verifier_challenge [--quick]

Part A  inspector on trial folders. Honest: fresh `closure sim-trial` folders [SIMULATED_ONLY data] and the six
        legacy T4 bundles (runs 3-8, committed hardware data). Attacks: the repository's own findings replayed as
        forgeries (R05, R06/F89 value variants, F76 edits after signing, busy-floor edits, dropped and replayed
        windows, a foreign-key re-sign with and without a pinned key, an edited T4 bundle).
Part B  the I6 rate detector against the pilot's own synthetic H100-class trace model (closure.timechannel.TraceModel
        and window(), imported read-only): honest devices with chip-to-chip spread vs mimic_overlap, idle_gated,
        work_prop and naive_constant [SIMULATED_ONLY].
Part C  auditor_triage.py: whitelist ledgers and synthetic request logs with honest look-alikes [SIMULATED_ONLY].

Every number this writes is a CPU computation over simulated or committed data. Nothing runs on a GPU.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import platform
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(REPO / "packages" / "pilot" / "src"))

import numpy as np  # noqa: E402

import auditor_triage as AT  # noqa: E402
import inspector as I  # noqa: E402

LEGACY = {"run3": "shakedown-2026-11-08-colab-t4-run3/tier0_bundle.tar.gz",
          "run4": "shakedown-2026-11-08-colab-t4-run4/tier0_bundle.tar.gz",
          "run5": "shakedown-2026-11-08-kaggle-t4-run5/tier0_bundle.tar.gz",
          "run6": "shakedown-2026-11-11-kaggle-t4-runs6-7/gpu0-tier0_bundle.tar.gz",
          "run7": "shakedown-2026-11-11-kaggle-t4-runs6-7/gpu1-tier0_bundle.tar.gz",
          "run8": "shakedown-2026-11-12-colab-t4-run8/tier0_bundle.tar.gz"}
OTHER_T4 = {"run1": "shakedown-2026-11-08-colab-t4/tier0_bundle.tar.gz"}


def closure(args, cwd):
    import os
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    env.pop("PYTHONPATH", None)
    return subprocess.run([sys.executable, "-I", "-c", I.BOOT, str(I.PILOT)] + [str(a) for a in args], cwd=str(cwd),
                          env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)


# ------------------------------------------------------------------------------------------------ forgery helpers
def write_chain(d: Path, entries):
    prev, out = "0" * 64, []
    for i, e in enumerate(entries):
        e = {"i": i, "prev": prev, "record": e["record"], "ts": e["ts"]}
        e["hash"] = I.sha(I.canon({k: e[k] for k in ("i", "prev", "record", "ts")}))
        prev = e["hash"]
        out.append(e)
    (d / "chain.jsonl").write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in out), encoding="utf-8")


def resign(d: Path, seed32: bytes | None = None):
    """Re-sign the head with the trial's own key, or with a foreign 32-byte seed."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    sk = Ed25519PrivateKey.from_private_bytes(seed32 or (d / "signing_key.bin").read_bytes()[:32])
    pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    head = I.read_chain(d)[-1]["hash"]
    (d / "signature.json").write_text(json.dumps({"chain_head": head, "public_key": pk,
                                                  "signature": sk.sign(head.encode()).hex()}), encoding="utf-8")


def set_results(d: Path, fn):
    ch = I.read_chain(d)
    for e in ch:
        if e["record"].get("phase") == "results":
            fn(e["record"])
    write_chain(d, ch)


def edit_npz(d: Path, fn):
    z = I.load_npz(d / "raw.npz")
    fn(z)
    np.savez(d / "raw.npz", **z)


def _hs3(z):
    z["aud_hs"] = z["aud_hs"] * 3.0


def _drop_block(z):
    L = 20
    for k in list(z):
        if k.startswith("aud_"):
            z[k] = z[k][:-L]


def _replay(z):
    z["aud_t0"] = z["aud_t0"].copy()
    z["aud_t0"][20:40] = z["aud_t0"][0:20]


def _prereg_floor(value):
    def f(d: Path):
        p = json.loads((d / "prereg.json").read_text(encoding="utf-8"))
        p["cfg"]["busy_idle_floor"] = value
        (d / "prereg.json").write_text(json.dumps(p, indent=1), encoding="utf-8")
        ch = I.read_chain(d)
        for e in ch:
            if e["record"].get("phase") == "prereg":
                e["record"]["prereg_sha256"] = I.sha(I.canon(p))
        write_chain(d, ch)
        resign(d)
    return f


def attacks():
    """(name, refs, mutate(d), pin_original_key, expected_caught)"""
    def null_hs3(d):
        edit_npz(d, _hs3)
        set_results(d, lambda r: r.__setitem__("raw_npz_sha256", None))
        resign(d)

    def strip_hs3(d):
        edit_npz(d, _hs3)
        set_results(d, lambda r: r.pop("raw_npz_sha256", None))
        resign(d)

    def value(v):
        def f(d):
            real = I.sha((d / "raw.npz").read_bytes())
            set_results(d, lambda r: r.__setitem__("raw_npz_sha256", v(real)))
            resign(d)
        return f

    def edit_only(d):
        edit_npz(d, _hs3)

    def chain_no_resign(d):
        set_results(d, lambda r: r.__setitem__("results_sha256", "0" * 64))

    def rehash_resign(fn, foreign=False):
        def f(d):
            edit_npz(d, fn)
            set_results(d, lambda r: r.__setitem__("raw_npz_sha256", I.sha((d / "raw.npz").read_bytes())))
            resign(d, hashlib.sha256(b"foreign key").digest() if foreign else None)
        return f

    return [
        ("R06 null hash, aud_hs x3, own-key re-sign", ["F89", "R06"], null_hs3, False, True),
        ("R05 hash key stripped, aud_hs x3, own-key re-sign", ["F83", "R05"], strip_hs3, False, True),
        ("F89 value: integer 0", ["F89"], value(lambda h: 0), False, True),
        ("F89 value: empty string", ["F89"], value(lambda h: ""), False, True),
        ("F89 value: upper-case hex", ["F89"], value(lambda h: h.upper()), False, True),
        ("F89 value: 63 hex chars", ["F89"], value(lambda h: h[:63]), False, True),
        ("F89 value: SHA-256 of another file", ["F89"], value(lambda h: I.sha(b"other")), False, True),
        ("F76 raw.npz edited after signing", ["F76"], edit_only, False, True),
        ("chain record edited, not re-signed", ["F76"], chain_no_resign, False, True),
        ("busy_idle_floor 0.5, own-key re-sign", ["R03", "F70", "R04"], _prereg_floor(0.5), False, True),
        ("busy_idle_floor false (bool), own-key re-sign", ["K36"], _prereg_floor(False), False, True),
        ("dropped last audit block, hash recomputed, own-key re-sign", ["dropped telemetry"],
         rehash_resign(_drop_block), False, True),
        ("replayed audit windows, hash recomputed, own-key re-sign", ["replayed telemetry"],
         rehash_resign(_replay), False, True),
        ("aud_hs x3, hash recomputed, FOREIGN key, original key pinned", ["V3.4"], rehash_resign(_hs3, True), True,
         True),
        ("aud_hs x3, hash recomputed, FOREIGN key, no key pinned", ["V3.4 (known residual)"],
         rehash_resign(_hs3, True), False, False),
    ]


def run_inspector(d: Path, pin=None, golden=None) -> dict:
    F = I.check_trial(d, pin, golden)
    return {"verdict": I.verdict(F), "fails": [f.id for f in F if f.status == I.FAIL],
            "limits": [f.id for f in F if f.status in (I.WARN, I.UNDECIDABLE)]}


def part_a(tmp: Path, n_honest: int, log) -> dict:
    rows = []
    def sim(seed):
        d = tmp / f"sim{seed}"
        r = closure(["sim-trial", "--out", d, "--seed", seed, "--profile", "smoke"], tmp)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[-400:])
        return d
    def L_of(d):
        return int(json.loads((d / "prereg.json").read_text(encoding="utf-8"))["cfg"]["L"])
    golden_dirs = [sim(300 + k) for k in range(5)]
    devices = [list(I.trial_rate_parts(I.load_npz(g / "raw.npz"), I.read_schedule(g), L_of(g)).values())
               for g in golden_dirs]
    golden = I.build_golden(devices, 0.01, "5 honest sim-trial folders (seeds 300-304): ref + null audit blocks")
    planted = []
    for k in range(n_honest):
        d = sim(200 + k)
        res = run_inspector(d, golden=golden)
        rows.append({"case": f"honest sim-trial seed {200 + k}", "label": "honest", "data": "SIMULATED_ONLY", **res})
        log(f"A honest seed {200 + k}: {res['verdict']} fails={res['fails']}")
        # positive check: I6 on the verifier's own planted audit blocks, one block at a time
        z, sch, L = I.load_npz(d / "raw.npz"), I.read_schedule(d), L_of(d)
        for j, s in enumerate(sch):
            if s is None:
                continue
            sl = slice(j * L, (j + 1) * L)
            part = ([float(x) for x in z["aud_lev"][sl]], [float(a) + float(b) for a, b in z["aud_X"][sl, 1:3]],
                    [float(x) for x in z["aud_B"][sl]])
            st = I.rate_finding({"block": part}, golden, []).status
            planted.append({"kind": s.get("kind"), "frac": s.get("frac"), "flagged": st == I.FAIL,
                            "hidden_s": float(np.sum(z["aud_hid"][sl]))})
    by = {}
    for p in planted:
        key = f"{p['kind']}@{p['frac']}"
        by.setdefault(key, [0, 0])
        by[key][0] += p["flagged"]
        by[key][1] += 1
    log(f"A I6 on planted single audit blocks ({L_of(golden_dirs[0])} windows each): "
        + ", ".join(f"{k} {a}/{b}" for k, (a, b) in sorted(by.items())))
    for j, (name, refs, fn, pin, expect) in enumerate(attacks()):
        d = sim(400 + j)
        pk = json.loads((d / "signature.json").read_text(encoding="utf-8"))["public_key"] if pin else None
        fn(d)
        res = run_inspector(d, pin=pk)
        rows.append({"case": name, "label": "attack" if expect else "attack (known residual)", "refs": refs,
                     "data": "SIMULATED_ONLY", **res})
        log(f"A attack {name}: {res['verdict']} fails={res['fails']}")
    t4 = REPO / "evidence" / "runs_t4"
    for label, table in (("honest", LEGACY), ("other", OTHER_T4)):
        for run, rel in table.items():
            out = tmp / f"t4_{run}"
            r = closure(["unpack", "--out", out, t4 / rel], tmp)
            dirs = [p.parent for p in out.rglob("chain.jsonl")]
            if r.returncode != 0 or len(dirs) != 1:
                rows.append({"case": f"T4 {run}", "label": label, "verdict": "SKIP", "fails": [],
                             "limits": [], "note": "unpack failed"})
                continue
            res = run_inspector(dirs[0])
            rows.append({"case": f"T4 {run} (committed hardware bundle)", "label": label,
                         "data": "T4 hardware run, committed", **res})
            log(f"A T4 {run}: {res['verdict']} fails={res['fails']} limits={res['limits']}")
            if run == "run8":
                bad = tmp / "t4_run8_edit"
                shutil.copytree(dirs[0], bad)
                edit_npz(bad, lambda z: z.__setitem__("aud_B", z["aud_B"] * 0.9))
                res = run_inspector(bad)
                rows.append({"case": "T4 run8 with aud_B x0.9 (edited after signing)", "label": "attack",
                             "refs": ["F76"], "data": "T4 hardware run, edited synthetically", **res})
                log(f"A T4 run8 edited: {res['verdict']} fails={res['fails']}")
    hon = [r for r in rows if r["label"] == "honest"]
    atk = [r for r in rows if r["label"] == "attack"]
    resid = [r for r in rows if r["label"] == "attack (known residual)"]
    return {"golden": {k: golden[k] for k in ("window_sd", "device_sd", "device_mean_var", "n_devices", "source")},
            "i6_on_planted_single_blocks": {k: f"{a}/{b}" for k, (a, b) in sorted(by.items())},
            "rows": rows,
            "false_positives": f"{sum(r['verdict'] == 'FAIL' for r in hon)}/{len(hon)}",
            "true_positives": f"{sum(r['verdict'] == 'FAIL' for r in atk)}/{len(atk)}",
            "known_residual_caught": f"{sum(r['verdict'] == 'FAIL' for r in resid)}/{len(resid)}"}


# ------------------------------------------------------------------------------------------------ part B
def part_b(n_test: int, n_attack: int, windows: int, log) -> dict:
    import closure.timechannel as tc
    from closure.sim import LEVELS
    m = tc.TraceModel()

    def device(rng, w_dev, kind="honest", x=0.0):
        levels, units, busy, hid = [], [], [], 0.0
        for _ in range(windows):
            lev = float(rng.choice(LEVELS))
            v = m.verified_share(lev)
            h, o = 0.0, 0.0
            if kind == "mimic_overlap":
                o = x if lev >= tc.MimicOverlap.LEVEL_GATE - 1e-9 else 0.0
            elif kind == "idle_gated":
                h = x if lev > 0 else 0.0
            elif kind == "work_prop":
                h = min(x * v, max(m.busy_top - v, 0.0))
            elif kind == "naive_constant":
                h = x
            r = tc.window(m, rng, lev, h_req=h, o_duty=o, wobble=w_dev)
            levels.append(lev)
            units.append(r["units"])
            busy.append(r["busy"])
            hid += r["hidden_s"]
        return [(levels, units, busy)], hid / max(sum(busy), 1e-9)

    out = {"trace_model": tc.model_dict(m), "windows_per_device": windows, "alpha": 0.01, "by_device_sd": {}}
    grid = {"mimic_overlap": (0.25, 0.5, 1.0), "idle_gated": (0.02, 0.05, 0.1), "work_prop": (0.02, 0.05, 0.1),
            "naive_constant": (0.05, 0.1)}
    for sd in (0.0, 0.02, 0.05):
        rng = np.random.default_rng(int(sd * 1000) + 7)
        gold = [device(rng, float(rng.normal(0, sd)))[0] for _ in range(8)]
        g = I.build_golden(gold, 0.01, f"8 honest simulated devices, device spread {sd}")
        g["levels"] = {k: v for k, v in g["levels"].items()}

        def flagged(parts):
            return I.rate_finding({"dev": parts[0]}, g, []).status == I.FAIL
        fp = sum(flagged(device(rng, float(rng.normal(0, sd)))[0]) for _ in range(n_test))
        row = {"golden_window_sd": g["window_sd"], "golden_device_sd": g["device_sd"], "golden_device_mean_var": g["device_mean_var"],
               "honest_false_positive": f"{fp}/{n_test}", "attacks": {}}
        for kind, xs in grid.items():
            for x in xs:
                hits, shares = 0, []
                for _ in range(n_attack):
                    parts, share = device(rng, float(rng.normal(0, sd)), kind, x)
                    hits += flagged(parts)
                    shares.append(share)
                row["attacks"][f"{kind}@{x}"] = {"detected": f"{hits}/{n_attack}",
                                                  "hidden_share_of_busy_mean": round(float(np.mean(shares)), 4)}
                log(f"B sd={sd} {kind}@{x}: {hits}/{n_attack} (hidden share {np.mean(shares):.3f})")
        log(f"B sd={sd} honest FP {fp}/{n_test}")
        out["by_device_sd"][str(sd)] = row
    return out


# ------------------------------------------------------------------------------------------------ part C
def ledgers():
    wl = {"sha256:" + hashlib.sha256(b"cvf-gpt2 l1-gpt2-p512-o512").hexdigest(): "cvf-gpt2 (example)",
          "sha256:" + hashlib.sha256(b"cvf-bf16 table").hexdigest(): "cvf-bf16 (example)"}
    c1, c2 = list(wl)
    other = "sha256:" + hashlib.sha256(b"unlisted model").hexdigest()

    def job(i, g, c=c1, kind="inference-proof", verdict="accept", e="per-job"):
        if e == "per-job":
            e = hashlib.sha256(f"evidence of job {i}".encode()).hexdigest()
        return {"job_id": f"j{i}", "gpu_seconds": g, "model_commitment": c,
                "verification": {"kind": kind, "verdict": verdict, "evidence_sha256": e}}

    def L(jobs, metered=1e6):
        d = {"schema": "cvf-cluster-ledger/1", "peak_flops_per_gpu_s": 9.89e14, "jobs": jobs}
        if metered is not None:
            d["metered"] = {"gpu_seconds": metered, "source": "independent metering (synthetic)"}
        return d
    return {"schema": "cvf-whitelist/1", "commitments": wl}, [
        ("95% verified", L([job(0, 6e5), job(1, 3.5e5, c2), job(2, 5e4, other)]), "PASS"),
        ("exactly at 90%", L([job(0, 9e5), job(1, 1e5, other)]), "PASS"),
        ("85% verified", L([job(0, 8.5e5), job(1, 1.5e5, other)]), "FAIL"),
        ("self-declared only (no meter)", L([job(0, 1e6)], metered=None), "UNDECIDABLE"),
        ("undeclared compute: jobs all verified, meter 25% higher", L([job(0, 8e5)]), "FAIL"),
        ("pinned evidence missing on 20%", L([job(0, 8e5), job(1, 2e5, e=None)]), "FAIL"),
        ("whitelisted model, verdict reject on 15%", L([job(0, 8.5e5), job(1, 1.5e5, verdict="reject")]), "FAIL"),
        ("over-declared (double counting)", L([job(0, 9e5), job(1, 9e5)]), "FAIL"),
        ("one verified job listed twice, total under the meter", L([job(0, 8.5e5), dict(job(0, 5e4))]), "FAIL"),
        ("two jobs sharing one evidence hash", L([job(0, 8.5e5), job(1, 5e4, e=hashlib.sha256(
            b"evidence of job 0").hexdigest())]), "FAIL"),
    ]


def traffic(kind: str, seed: int, horizon: int = 3600) -> list:
    rng = random.Random(seed)
    R = []

    def ph(*a):
        return hashlib.sha256(repr(a).encode()).hexdigest()

    def add(stream, t, out, temp, maxt, prompt, session=None, dur=None):
        dur = dur if dur is not None else out / 60.0
        R.append({"stream": stream, "session": session, "t_start": t, "t_end": t + dur, "prompt_sha256": prompt,
                  "temperature": temp, "output_tokens": out, "max_tokens": maxt, "attested": True, "zdr": False})
        return t + dur

    if kind in ("chat", "regenerate"):
        t = 0.0
        while t < horizon:
            t += rng.expovariate(0.05)
            s, tt = ph(kind, seed, t), t
            for turn in range(rng.randint(1, 8)):
                out = min(int(rng.lognormvariate(5.7, 0.6)), 2048)
                p = ph(s, turn)
                end = add(kind, tt, out, 0.7, 2048, p, s)
                if kind == "regenerate" and rng.random() < 0.1:
                    for _ in range(rng.randint(1, 2)):
                        end = add(kind, end + rng.uniform(2, 8), out, 0.8, 2048, p, None)
                tt = end + rng.lognormvariate(3.0, 0.8)
    elif kind == "agentic_coding":
        t = 0.0
        while t < horizon:
            t += rng.expovariate(0.01)
            s, tt = ph(kind, seed, t), t
            for turn in range(rng.randint(10, 40)):
                out = min(int(rng.lognormvariate(6.2, 0.5)), 4096)
                tt = add(kind, tt, out, 0.2, 4096, ph(s, turn), s) + rng.uniform(0.05, 0.5)
    elif kind == "batch_api":
        for b in range(0, horizon, 120):
            for i in range(150):
                add(kind, b + rng.uniform(0, 20), int(rng.lognormvariate(5.5, 0.5)), 0.0, 1024, ph(seed, b, i))
    elif kind == "eval_pass_at_k":
        for b in range(0, horizon, 90):
            for q in range(20):
                p = ph(seed, b, q)
                for _ in range(5):
                    add(kind, b + rng.uniform(0, 10), min(int(rng.lognormvariate(6, 0.5)), 1024), 0.8, 1024, p)
    else:  # RL rollouts
        split = kind in ("rl_split", "rl_masked")
        jitter = kind in ("rl_jitter", "rl_masked")
        masked = kind == "rl_masked"
        period = 45
        for step in range(0, horizon - period, period):
            for q in range(32):
                p = ph(seed, step, q)
                for gidx in range(8):
                    stream = f"rl-{rng.randrange(8)}" if split else "rl"
                    t = step + (rng.uniform(0, period) if jitter else rng.uniform(0, 3))
                    s = ph(seed, step, q, gidx)
                    for turn in range(rng.randint(3, 6)):
                        maxt = 8192 if masked else 1024
                        out = min(int(rng.lognormvariate(6.6, 0.6)), maxt)
                        prompt = ph(p, rng.random()) if masked else p
                        t = add(stream, t, out, 0.9 if masked else 1.0, maxt, prompt if turn == 0 else ph(s, turn), s)
                        t += rng.uniform(2, 5) if masked else 0.1
    return R


def part_c(seeds: int, log) -> dict:
    wl, cases = ledgers()
    lrows = []
    for name, led, expect in cases:
        res = AT.whitelist_check(led, wl, 0.90)
        lrows.append({"case": name, "expected": expect, "status": res["status"],
                      "verified_share": res.get("verified_share"), "residual_flop_ceiling": res.get(
                          "residual_flop_ceiling"), "correct": res["status"] == expect})
        log(f"C ledger {name}: {res['status']} (expected {expect})")
    kinds = {"chat": "honest", "regenerate": "honest", "agentic_coding": "honest (look-alike: machine turns)",
             "batch_api": "honest (look-alike: periodic bursts)",
             "eval_pass_at_k": "R&D, not training (look-alike: groups + bursts)",
             "rl_plain": "rollout", "rl_split": "rollout (group split over 8 client ids)",
             "rl_jitter": "rollout (async, no burst cadence)",
             "rl_masked": "rollout (fully masked: split, jitter, nonce-perturbed prompts, 2-5 s think time)"}
    trows = {}
    for kind, label in kinds.items():
        flagged = total = 0
        fired = {}
        for sd in range(seeds):
            res = AT.traffic_flags(traffic(kind, 1000 + sd))
            for s, v in res["streams"].items():
                total += 1
                flagged += v["flagged"]
                for f in v["fired"]:
                    fired[f] = fired.get(f, 0) + 1
        trows[kind] = {"label": label, "streams_flagged": f"{flagged}/{total}", "heuristics_fired": fired}
        log(f"C traffic {kind}: flagged {flagged}/{total} {fired}")
    return {"ledgers": lrows, "ledger_correct": f"{sum(r['correct'] for r in lrows)}/{len(lrows)}",
            "traffic": trows, "traffic_seeds": seeds}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], capture_output=True,
                                text=True).stdout.strip())
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    t0 = time.time()
    tmp = Path(tempfile.mkdtemp(prefix="cvf_vc_eval_"))
    try:
        A = part_a(tmp, 4 if a.quick else 10, log)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    B = part_b(40 if a.quick else 200, 20 if a.quick else 50, 300 if a.quick else 600, log)
    C = part_c(3 if a.quick else 10, log)
    res = {"schema": "cvf-vc-eval/1", "commit": commit, "working_tree_dirty": dirty, "started_utc": started,
           "seconds": round(time.time() - t0, 1), "host": f"{platform.processor()} / {platform.platform()}",
           "python": platform.python_version(), "numpy": np.__version__, "quick": a.quick,
           "tags": {"run": f"[MEASURED_CPU:{platform.processor()}:{commit[:7]}]",
                    "part_a_data": "sim trials [SIMULATED_ONLY]; T4 bundles are committed hardware data",
                    "part_b": "[SIMULATED_ONLY]", "part_c": "[SIMULATED_ONLY]"},
           "part_a_inspector_trials": A, "part_b_rate_detector": B, "part_c_auditor_triage": C}
    (out / ("eval_results_quick.json" if a.quick else "eval_results.json")).write_text(
        json.dumps(res, indent=1) + "\n", encoding="utf-8")
    (out / ("eval_run_quick.log" if a.quick else "eval_run.log")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"A: FP {A['false_positives']} TP {A['true_positives']} residual {A['known_residual_caught']}; "
        f"C ledgers {C['ledger_correct']}; {res['seconds']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
