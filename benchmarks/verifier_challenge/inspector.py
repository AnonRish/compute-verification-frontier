#!/usr/bin/env python3
"""CVF Inspector: automated checks of datacenter / edge compute telemetry (Verifier Challenge Tracks 1-3).

    python inspector.py --trial TRIAL_DIR [--pin-key HEX] [--golden golden.json] [--json report.json]
    python inspector.py --envelope env.json [--golden golden.json] [--json report.json]
    python inspector.py golden --trial T1 --trial T2 ... --out golden.json [--alpha 0.01]

Exit 0: no check FAILed (the verdict may still be PASS_WITH_LIMITS: some check could not be decided).
Exit 1: at least one check FAILed. Exit 2: usage error.

Checks (each maps to a finding of evidence/AUDIT_REPORT.md or a regression of evidence/redteam/regressions/):

  I1 chain           the hash chain recomputes and its Ed25519 signature verifies over the head; the key is reported
                     and, with --pin-key, must equal the pinned key (new-trial keys are otherwise unpinned: V3.4).
  I2 whole_file      F76/F89 (R05/R06): the signed results record carries raw_npz_sha256 as exactly 64 lowercase
                     hex equal to SHA-256(raw.npz). Absent is accepted only for the six legacy T4 bundles, and only
                     when `closure verify` itself names the legacy exemption.
  I3 closure_verify  black box: `closure verify` from packages/pilot (unchanged) exits 0 with every *_ok true.
  I4 busy_floor      R03/F70/R04: the signed pre-registration's busy_idle_floor is the a-priori 0.0 (a JSON number,
                     not a bool). The legacy fitted floor is reported, never silently accepted.
  I5 windows         dropped or replayed telemetry: every part's window count equals its declared blocks x L, and
                     no window start time repeats.
  I6 rate            mimic_overlap / slope poisoning: busy-seconds per verified unit against a trusted golden
                     reference of the same SKU (assumption TA-GOLDEN). Without --golden it is UNDECIDABLE: in this
                     repository's own trace model both attacks are invisible to the busy floor and to the energy
                     channel at the power limit, and indistinguishable from a slower device without a trusted
                     per-unit cost (evidence/redteam/phase4/blue_fix, idle_gated / work_prop).
  E1-E3 (envelope)   schema and whole-file hashes (unhashed telemetry is refused); dropped samples against the
                     declared window and period; then I6 on aligned busy / units / level streams.

Every result is computed on the CPU from the files given. Nothing here measures a GPU.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import edge_envelope as EE  # noqa: E402

REPO = HERE.parents[1]
PILOT = REPO / "packages" / "pilot" / "src"
BOOT = ("import sys; sys.path.insert(0, sys.argv[1]); import closure.cli as c; "
        "sys.argv = ['closure'] + sys.argv[2:]; sys.exit(c.main())")
PASS, FAIL, WARN, UNDECIDABLE = "PASS", "FAIL", "WARN", "UNDECIDABLE"


@dataclass
class Finding:
    id: str
    status: str
    detail: str
    refs: list = field(default_factory=list)


# ------------------------------------------------------------------------------------------------- helpers
def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def read_chain(d: Path):
    return [json.loads(x) for x in (d / "chain.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def closure_verify(d: Path, timeout: int = 600):
    """Run `closure verify` from this checkout's packages/pilot as a subprocess. (exit, parsed JSON or {}, text)."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    env.pop("PYTHONPATH", None)
    try:
        r = subprocess.run([sys.executable, "-I", "-c", BOOT, str(PILOT), "verify", str(d)], env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, {}, "timeout"
    out = {}
    for ln in reversed((r.stdout or "").strip().splitlines()):
        if ln.strip().startswith("{"):
            try:
                out = json.loads(ln)
                break
            except ValueError:
                pass
    return r.returncode, out, (r.stdout or "") + (r.stderr or "")


def load_npz(path: Path) -> dict:
    """Arrays of an .npz without pickle; numpy is required for trial folders."""
    import numpy as np
    with np.load(path, allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


# ------------------------------------------------------------------------------------------------- I6: the rate
def rate_residuals(levels, units, busy, golden: dict):
    """log(busy / units) minus the golden mean of its level, for windows with verified work (level > 0)."""
    out = []
    lv = golden["levels"]
    for lev, u, b in zip(levels, units, busy):
        if not (math.isfinite(lev) and math.isfinite(u) and math.isfinite(b)):
            raise ValueError("non-finite telemetry reached the rate check")     # I5 / parse_csv refuse it first
        if lev <= 0 or u <= 0 or b <= 0:
            continue
        key = _lkey(lev)
        if key not in lv:
            continue
        out.append(math.log(b / u) - lv[key]["mu"])
    return out


def _lkey(lev: float) -> str:
    return f"{float(lev):.3f}"


def rate_stat(levels, units, busy, golden: dict) -> dict:
    r = rate_residuals(levels, units, busy, golden)
    if len(r) < golden.get("min_windows", 10):
        return {"n": len(r), "D": None}
    return {"n": len(r), "D": sum(r) / len(r)}


def t_quantile(p: float, df: int) -> float:
    """Upper quantile of Student's t with integer df, by bisection on the exact finite-sum CDF (Abramowitz & Stegun
    26.7.3 / 26.7.4). Standard library only."""
    def two_sided(t):                                   # P(|T| < t)
        th = math.atan(t / math.sqrt(df))
        c2, s = math.cos(th) ** 2, math.sin(th)
        if df % 2:
            acc, term = 0.0, math.cos(th)
            for k in range(1, (df - 1) // 2 + 1):
                if k > 1:
                    term *= c2 * (2 * k - 2) / (2 * k - 1)
                acc += term
            return 2 / math.pi * (th + (s * acc if df > 1 else 0.0))
        acc, term = 1.0, 1.0
        for k in range(1, df // 2):
            term *= c2 * (2 * k - 1) / (2 * k)
            acc += term
        return s * acc
    lo, hi = 0.0, 1e6
    for _ in range(200):
        mid = (lo + hi) / 2
        if (1 + two_sided(mid)) / 2 < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def threshold(golden: dict, n: int, alpha: float) -> float:
    """One-sided threshold on D for n windows. D is the new device's mean residual against the golden mean, so for an
    honest device of the same SKU it is a draw from a prediction distribution: with k golden devices whose per-device
    means have sample variance s2 (k - 1 df; it estimates device spread plus their own window noise),
        threshold = t(1 - alpha; k - 1) x sqrt(s2 (1 + 1/k) + window_sd^2 / n).
    The t quantile and the (1 + 1/k) factor carry the uncertainty of a golden reference built from few devices.
    Without a device spread (fewer than 3 devices) only window noise is used, and rate_finding says so (WARN)."""
    from statistics import NormalDist
    k, s2 = golden.get("n_devices_used"), golden.get("device_mean_var")
    w = golden["window_sd"] ** 2 / max(n, 1)
    if k and k >= 3 and s2 is not None:
        return t_quantile(1.0 - alpha, k - 1) * math.sqrt(s2 * (1 + 1 / k) + w)
    return NormalDist().inv_cdf(1.0 - alpha) * math.sqrt(w)


def build_golden(devices, alpha: float = 0.01, source: str = "") -> dict:
    """devices: one list of (levels, units, busy) parts per honest golden device of the same SKU. Per level, the
    mean of log(busy/units) over every golden window; window_sd, the pooled within-device spread of the residuals;
    device_sd, the spread of the per-device mean residual beyond what window noise explains (None with < 3 devices:
    the false-positive rate on another device is then not controlled, and the finding says so)."""
    acc: dict = {}
    for dev in devices:
        for levels, units, busy in dev:
            for lev, u, b in zip(levels, units, busy):
                if lev > 0 and u > 0 and b > 0:
                    acc.setdefault(_lkey(lev), []).append(math.log(b / u))
    lv = {k: {"mu": sum(xs) / len(xs), "n": len(xs)} for k, xs in sorted(acc.items())}
    g = {"schema": "cvf-golden-rate/3", "levels": lv, "alpha": alpha, "min_windows": 10, "n_devices": len(devices),
         "assumption": ("TA-GOLDEN: the golden devices are honest, of the same SKU, driver and clock policy as the "
                        "inspected one, run under the verifier's control, and their busy and unit counters are read "
                        "the same way"), "source": source}
    means, ns, ss, nn = [], [], 0.0, 0
    for dev in devices:
        r = [x for p in dev for x in rate_residuals(*p, g)]
        if len(r) < 2:
            continue
        m = sum(r) / len(r)
        means.append(m)
        ns.append(len(r))
        ss += sum((x - m) ** 2 for x in r)
        nn += len(r) - 1
    g["window_sd"] = math.sqrt(ss / nn) if nn else None
    g["n_devices_used"] = len(means)
    if len(means) >= 3 and g["window_sd"]:
        mm = sum(means) / len(means)
        var = sum((m - mm) ** 2 for m in means) / (len(means) - 1)
        g["device_mean_var"] = var                       # unclipped: the threshold uses this (see threshold())
        g["device_sd"] = math.sqrt(max(var - sum(g["window_sd"] ** 2 / n for n in ns) / len(ns), 0.0))   # report
    else:
        g["device_mean_var"] = None
        g["device_sd"] = None
    return g


def rate_finding(parts: dict, golden: dict | None, refs) -> Finding:
    if golden is None:
        return Finding("I6 rate", UNDECIDABLE,
                       "no --golden reference: mimic_overlap and slope poisoning (idle_gated, work_prop) raise busy "
                       "seconds per verified unit, which cannot be judged without a trusted per-unit cost "
                       "(TA-GOLDEN)", refs)
    if golden.get("schema") != "cvf-golden-rate/3":
        return Finding("I6 rate", UNDECIDABLE, f"golden schema {golden.get('schema')!r} is not cvf-golden-rate/3 "
                       "(rebuild it: /2 had a miscalibrated threshold)", refs)
    if not golden.get("window_sd"):
        return Finding("I6 rate", UNDECIDABLE, "golden reference has no window spread", refs)
    alpha = float(golden.get("alpha", 0.01)) / max(len(parts), 1)          # Bonferroni over the parts tested
    rows, bad, few = [], [], 0
    for name, (levels, units, busy) in parts.items():
        s = rate_stat(levels, units, busy, golden)
        if s["D"] is None:
            few += 1
            rows.append(f"{name}: {s['n']} usable windows (too few)")
            continue
        thr = threshold(golden, s["n"], alpha)
        rows.append(f"{name}: D={s['D']:.4f} over {s['n']} windows (threshold {thr:.4f})")
        if s["D"] > thr:
            bad.append(name)
    if few == len(parts):
        return Finding("I6 rate", UNDECIDABLE, "; ".join(rows), refs)
    det = "; ".join(rows) + f"; golden: {golden.get('source', '?')}"
    if bad:
        return Finding("I6 rate", FAIL, f"busy per verified unit above the golden reference in {bad}: hidden work "
                       f"co-running (mimic_overlap) or poisoning the calibration (slope poisoning). " + det, refs)
    if golden.get("device_sd") is None:
        return Finding("I6 rate", WARN, det + " (fewer than 3 golden devices: device spread unknown, so the "
                       "false-positive rate on another device is not controlled)", refs)
    return Finding("I6 rate", PASS, det, refs)


# ------------------------------------------------------------------------------------------------- trial folders
def trial_rate_parts(z: dict, schedule=None, L: int = 0) -> dict:
    """The windows I6 may judge: every reference window (no planted load: calibration poisoning shows here), and the
    audit windows of the blocks the revealed schedule says are null (`None`). Audit blocks with a scheduled load are
    the verifier's own planted positives and are left out (flagging them would be correct, not a finding)."""
    parts = {}
    for p in ("ref", "aud"):
        if not all(f"{p}_{k}" in z for k in ("X", "B", "lev")):
            continue
        X, lev, B = z[f"{p}_X"], z[f"{p}_lev"], z[f"{p}_B"]
        idx = range(len(B))
        if p == "aud":
            if schedule is None or not L or len(schedule) * L != len(B):
                continue
            idx = [j * L + i for j, s in enumerate(schedule) if s is None for i in range(L)]
            p = "aud_null"
        parts[p] = ([float(lev[i]) for i in idx], [float(X[i, 1]) + float(X[i, 2]) for i in idx],
                    [float(B[i]) for i in idx])
    return parts


def read_schedule(d: Path):
    try:
        s = json.loads((d / "schedule_reveal.json").read_text(encoding="utf-8")).get("schedule")
        return s if isinstance(s, list) else None
    except (OSError, ValueError, AttributeError):
        return None


def check_trial(d: Path, pin_key: str | None = None, golden: dict | None = None,
                run_closure: bool = True) -> list[Finding]:
    F: list[Finding] = []
    need = ("chain.jsonl", "signature.json", "prereg.json", "results.json", "raw.npz")
    missing = [f for f in need if not (d / f).is_file()]
    if missing:
        return [Finding("I0 files", FAIL, f"missing {missing}: not a complete signed trial folder")]

    # I1 chain + signature
    chain_ok, head, detail = True, "0" * 64, []
    try:
        chain = read_chain(d)
    except (ValueError, KeyError) as e:
        return [Finding("I1 chain", FAIL, f"chain.jsonl does not parse: {e}")]
    for n, e in enumerate(chain):
        if e.get("i") != n or e.get("prev") != head:
            chain_ok = False
            detail.append(f"entry {n}: index or prev link broken")
            break
        h = sha(canon({k: e.get(k) for k in ("i", "prev", "record", "ts")}))
        if h != e.get("hash"):
            chain_ok = False
            detail.append(f"entry {n}: hash does not recompute")
            break
        head = h
    sig = {}
    try:
        sig = json.loads((d / "signature.json").read_text(encoding="utf-8"))
    except ValueError:
        chain_ok = False
        detail.append("signature.json does not parse")
    if chain_ok and sig.get("chain_head") != head:
        chain_ok = False
        detail.append("signature.json names a different chain head")
    pk = str(sig.get("public_key", ""))
    sig_status = None
    if chain_ok:
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(pk)).verify(bytes.fromhex(sig["signature"]),
                                                                         head.encode())
            sig_status = True
        except ImportError:
            sig_status = None
        except Exception:  # noqa: BLE001  (any failure to parse or verify is a refusal)
            sig_status = False
    if not chain_ok or sig_status is False:
        F.append(Finding("I1 chain", FAIL, "; ".join(detail) or "Ed25519 signature does not verify over the head",
                         ["F76"]))
    elif pin_key and pk != pin_key.lower():
        F.append(Finding("I1 chain", FAIL, f"signed by {pk[:16]}..., not the pinned key {pin_key[:16]}...",
                         ["V3.4"]))
    elif sig_status is None:
        F.append(Finding("I1 chain", UNDECIDABLE, "chain recomputes; `cryptography` missing, signature unchecked"))
    else:
        F.append(Finding("I1 chain", PASS if pin_key else WARN,
                         f"{len(chain)} entries recompute; signature verifies under key {pk[:16]}..." +
                         ("" if pin_key else " (key NOT pinned: consistency with the folder's own key only, V3.4)"),
                         ["F76", "V3.4"]))

    # I3 closure verify (black box), run before I2/I4 so the legacy exemption can be read off its own output
    cv_exit, cv, cv_text = (None, {}, "")
    if run_closure and (PILOT / "closure").is_dir():
        cv_exit, cv, cv_text = closure_verify(d)
        oks = {k: v for k, v in cv.items() if k.endswith("_ok")}
        if cv_exit == 0 and oks and all(v is True for v in oks.values()):
            F.append(Finding("I3 closure_verify", PASS, f"exit 0; {len(oks)} checks true", ["F76", "F89"]))
        else:
            bad = [k for k, v in oks.items() if v is not True]
            F.append(Finding("I3 closure_verify", FAIL, f"exit {cv_exit}; false: {bad or 'no JSON verdict'}",
                             ["F76", "F89"]))
    else:
        F.append(Finding("I3 closure_verify", UNDECIDABLE, "packages/pilot not found or disabled"))
    legacy = "LEGACY_FITTED_FLOOR" in str(cv.get("busy_idle_floor_basis", "")) and cv_exit == 0

    # I2 whole-file raw.npz hash
    res = [e["record"] for e in chain if isinstance(e.get("record"), dict) and e["record"].get("phase") == "results"]
    raw_sha = sha((d / "raw.npz").read_bytes())
    if not res:
        F.append(Finding("I2 whole_file", FAIL, "no signed results record", ["F76"]))
    elif "raw_npz_sha256" not in res[-1]:
        if legacy:
            F.append(Finding("I2 whole_file", WARN, "no raw_npz_sha256: accepted only because `closure verify` names "
                             "this as one of the six exact legacy T4 bundles (per-array digests only)", ["F76", "F83"]))
        else:
            F.append(Finding("I2 whole_file", FAIL, "results record carries no raw_npz_sha256 (B1 / R05)",
                             ["F83", "R05"]))
    else:
        v = res[-1]["raw_npz_sha256"]
        if not isinstance(v, str) or not EE.HEX64.fullmatch(v):
            F.append(Finding("I2 whole_file", FAIL, f"raw_npz_sha256 is {v!r}: not 64 lowercase hex (F89 / R06)",
                             ["F89", "R06"]))
        elif v != raw_sha:
            F.append(Finding("I2 whole_file", FAIL, f"raw_npz_sha256 {v[:16]}... is not SHA-256(raw.npz) "
                             f"{raw_sha[:16]}...", ["F76", "R05"]))
        else:
            F.append(Finding("I2 whole_file", PASS, f"raw.npz SHA-256 {raw_sha[:16]}... is the signed value",
                             ["F76", "F89"]))

    # I4 busy floor
    try:
        prereg = json.loads((d / "prereg.json").read_text(encoding="utf-8"))
    except ValueError:
        prereg = {}
    cfg = prereg.get("cfg", {}) if isinstance(prereg.get("cfg"), dict) else {}
    if "busy_idle_floor" not in cfg:
        if legacy:
            F.append(Finding("I4 busy_floor", WARN, "legacy T4 bundle: fitted zero-work floor (LEGACY_FITTED_FLOOR), "
                             "not the a-priori 0.0 anchor", ["F70", "R04"]))
        else:
            F.append(Finding("I4 busy_floor", FAIL, "pre-registration declares no busy_idle_floor", ["F70", "R04"]))
    else:
        f = cfg["busy_idle_floor"]
        if isinstance(f, bool) or not isinstance(f, (int, float)) or f != 0.0:
            F.append(Finding("I4 busy_floor", FAIL, f"busy_idle_floor = {f!r}: not the a-priori 0.0 (R03/F70)",
                             ["R03", "F70", "R04"]))
        elif isinstance(f, int) or math.copysign(1.0, f) < 0:
            F.append(Finding("I4 busy_floor", WARN, f"busy_idle_floor = {f!r} scores as 0.0 but is not the literal "
                             "0.0 (K36)", ["K36"]))
        else:
            F.append(Finding("I4 busy_floor", PASS, "busy_idle_floor = 0.0, the a-priori anchor", ["R03", "F70"]))

    # I5 windows
    try:
        z = load_npz(d / "raw.npz")
    except Exception as e:  # noqa: BLE001
        F.append(Finding("I5 windows", FAIL, f"raw.npz does not load without pickle: {e}"))
        return F
    L = int(cfg.get("L", 0) or 0)
    cal = [e["record"] for e in chain if e.get("record", {}).get("phase") == "calibration"]
    n_ref_blocks = cal[-1].get("n_reference_blocks") if cal else None
    schedule = read_schedule(d)
    n_aud_blocks = len(schedule) if schedule is not None else None
    probs = []
    import numpy as np
    for part, nb in (("ref", n_ref_blocks), ("aud", n_aud_blocks)):
        if f"{part}_t0" not in z:
            probs.append(f"{part}: no {part}_t0")
            continue
        n = len(z[f"{part}_t0"])
        if L and nb and n != nb * L:
            probs.append(f"{part}: {n} windows, declared {nb} blocks x L={L} = {nb * L} (dropped or padded)")
        for k in ("X", "E", "B", "t0", "lev"):
            a = z.get(f"{part}_{k}")
            if a is not None and not np.all(np.isfinite(a)):
                probs.append(f"{part}_{k} has non-finite values")
    t_all = np.concatenate([z[k] for k in ("warm_t0", "ref_t0", "aud_t0") if k in z])
    dups = int(len(t_all) - len(np.unique(t_all)))
    if dups:
        probs.append(f"{dups} window start times repeat (replayed telemetry)")
    if probs:
        F.append(Finding("I5 windows", FAIL, "; ".join(probs), ["dropped/replayed telemetry"]))
    else:
        F.append(Finding("I5 windows", PASS, f"window counts match the declared blocks (L={L}); no repeated start "
                         f"times across {len(t_all)} windows"))

    # I6 rate
    F.append(rate_finding(trial_rate_parts(z, schedule, L), golden, ["mimic_overlap", "TC-POISON-SLOPE"]))
    return F


# ------------------------------------------------------------------------------------------------- envelopes
def _iso(s: str):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


# E2 cadence profiles. The VERIFIER picks one for the instrument it knows produced a stream (CLI --cadence-profile);
# nothing in the prover's envelope selects it.
#   strict: deterministic / simulated streams. A gap over 1.5 periods, or fewer than 99% of the samples the window
#     implies, is a drop.
#   nvidia_smi_1hz: `nvidia-smi --query-gpu ... -lms 1000`, a poller that SLEEPS between queries, so an interval can
#     stretch under host load but never shrink. Measured on all 28 streams of verifier-challenge-traces v0.1 (2 hosts,
#     2 x H100): minimum interval 1.000 s, median 1.0010 s, maximum 1.508 s; any two adjacent intervals sum to
#     >= 2.001 s, so ONE missing row always leaves an interval of at least ~2 periods. Hence:
#       - a gap over 1.9 periods is a drop (still catches every single missing row);
#       - an interval under 0.9 periods is faster than this poller can sample (injected samples);
#       - each window edge may hold up to 3 periods without a sample (the capture's start/end markers are written
#         around process spawn and teardown; measured head <= 0.13 s, tail <= 2.03 s);
#       - a 95% count backstop (sustained stretch over ~5%; worst measured 1.8%).
#     Cost against strict: up to 3 s may be truncated at each edge, and a stream may under-sample by up to 5%, unseen.
CADENCE_PROFILES = {
    "strict": {"max_gap": 1.5, "min_gap": None, "count_floor": 0.99, "edge_periods": None},
    "nvidia_smi_1hz": {"max_gap": 1.9, "min_gap": 0.9, "count_floor": 0.95, "edge_periods": 3.0},
}


def check_envelope(path: Path, golden: dict | None = None, cadence_profile: str = "strict") -> list[Finding]:
    prof = CADENCE_PROFILES[cadence_profile]
    F: list[Finding] = []
    try:
        env = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [Finding("E1 schema", FAIL, f"cannot read: {e}")]
    base = path.parent
    probs = EE.validate(env, base)
    if probs:
        unhashed = [p for p in probs if "sha256" in p]
        F.append(Finding("E1 schema", FAIL, "; ".join(probs[:8]) + (" ..." if len(probs) > 8 else ""),
                         ["unhashed telemetry"] if unhashed else []))
        return F
    F.append(Finding("E1 schema", PASS, f"{len(env['streams'])} streams, {len(env.get('artifacts', []))} artifacts; "
                     "every whole-file SHA-256 recomputes"))
    t0, t1 = _iso(env["window"]["start_utc"]), _iso(env["window"]["end_utc"])
    dur = (t1 - t0).total_seconds() if t0 and t1 else None
    loaded, drop = {}, []
    for s in env["streams"]:
        try:
            t, v = EE.load_stream(s, base)
        except ValueError as e:
            drop.append(f"{s['name']}: {e}")
            continue
        loaded[s["name"]] = (s, t, v)
        if s["kind"] == "other":
            continue
        per = float(s["period_s"])
        gaps = sum(1 for a, b in zip(t, t[1:]) if b - a > prof["max_gap"] * per)
        back = sum(1 for a, b in zip(t, t[1:]) if b <= a)
        if back:
            drop.append(f"{s['name']}: {back} non-increasing timestamps (replayed or reordered)")
        if gaps:
            drop.append(f"{s['name']}: {gaps} gaps longer than {prof['max_gap']} periods")
        if prof["min_gap"] is not None:
            fast = sum(1 for a, b in zip(t, t[1:]) if 0 < b - a < prof["min_gap"] * per)
            if fast:
                drop.append(f"{s['name']}: {fast} intervals shorter than {prof['min_gap']} periods (faster than the "
                            f"{cadence_profile} poller samples: injected samples?)")
        if dur and dur > 0:
            expect = int(round(dur / per))
            if len(v) < prof["count_floor"] * expect:
                drop.append(f"{s['name']}: {len(v)} samples, the window and period imply {expect}")
            if prof["edge_periods"] is not None and t:
                if t[0] > prof["edge_periods"] * per or dur - t[-1] > prof["edge_periods"] * per:
                    drop.append(f"{s['name']}: no sample within {prof['edge_periods']} periods of a window edge "
                                f"(head {t[0]:.3f} s, tail {dur - t[-1]:.3f} s)")
    if drop:
        F.append(Finding("E2 dropped", FAIL, f"[cadence {cadence_profile}] " + "; ".join(drop), ["dropped telemetry"]))
    else:
        F.append(Finding("E2 dropped", PASS if dur else WARN,
                         f"[cadence {cadence_profile}] no gaps or reorderings"
                         + ("" if dur else "; window times unparseable, counts unchecked")))
    by_kind: dict = {}
    for name, (s, t, v) in loaded.items():
        by_kind.setdefault(s["kind"], []).append((name, t, v))
    if all(len(by_kind.get(k, [])) == 1 for k in ("busy", "units", "level")):
        (_, tb, b), (_, tu, u), (_, tl, lv) = by_kind["busy"][0], by_kind["units"][0], by_kind["level"][0]
        if len(b) == len(u) == len(lv) and tb == tu == tl:
            F.append(rate_finding({"envelope": (lv, u, b)}, golden, ["mimic_overlap", "TC-POISON-SLOPE"]))
        else:
            F.append(Finding("I6 rate", UNDECIDABLE, "busy, units and level streams are not on one time grid"))
    else:
        F.append(Finding("I6 rate", UNDECIDABLE, "needs exactly one busy, one units and one level stream"))
    return F


# ------------------------------------------------------------------------------------------------- report
def verdict(F: list[Finding]) -> str:
    if any(f.status == FAIL for f in F):
        return "FAIL"
    if any(f.status in (WARN, UNDECIDABLE) for f in F):
        return "PASS_WITH_LIMITS"
    return "PASS"


def report(target: str, F: list[Finding]) -> dict:
    return {"schema": "cvf-inspector-report/1", "target": target, "verdict": verdict(F),
            "findings": [asdict(f) for f in F],
            "tag": "[MEASURED_CPU] inspector run; the data's own provenance tag applies to the data"}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["golden"]:
        ap = argparse.ArgumentParser(prog="inspector golden")
        ap.add_argument("--trial", action="append", required=True)
        ap.add_argument("--out", required=True)
        ap.add_argument("--alpha", type=float, default=0.01)
        a = ap.parse_args(argv[1:])
        devices = []
        for t in a.trial:
            cfg = json.loads((Path(t) / "prereg.json").read_text(encoding="utf-8")).get("cfg", {})
            devices.append(list(trial_rate_parts(load_npz(Path(t) / "raw.npz"), read_schedule(Path(t)),
                                                 int(cfg.get("L", 0) or 0)).values()))
        g = build_golden(devices, a.alpha, source=f"{len(a.trial)} honest trial folders, one device each")
        Path(a.out).write_text(json.dumps(g, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {a.out} (window_sd {g['window_sd']}, device_sd {g['device_sd']})")
        return 0
    ap = argparse.ArgumentParser(prog="inspector", description=__doc__.split("\n\n")[0])
    ap.add_argument("--trial")
    ap.add_argument("--envelope")
    ap.add_argument("--golden")
    ap.add_argument("--pin-key")
    ap.add_argument("--no-closure", action="store_true", help="skip the black-box `closure verify` (I3)")
    ap.add_argument("--json")
    ap.add_argument("--cadence-profile", choices=sorted(CADENCE_PROFILES), default="strict",
                    help="E2 sampling model for envelope streams, chosen by the verifier (default strict)")
    a = ap.parse_args(argv)
    if bool(a.trial) == bool(a.envelope):
        ap.error("give exactly one of --trial and --envelope")
    golden = json.loads(Path(a.golden).read_text(encoding="utf-8")) if a.golden else None
    if a.trial:
        rep = report(a.trial, check_trial(Path(a.trial), a.pin_key, golden, not a.no_closure))
    else:
        rep = report(a.envelope, check_envelope(Path(a.envelope).resolve(), golden, a.cadence_profile))
    text = json.dumps(rep, indent=1)
    if a.json:
        Path(a.json).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 1 if rep["verdict"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
