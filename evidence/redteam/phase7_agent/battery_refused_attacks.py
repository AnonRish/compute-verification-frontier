#!/usr/bin/env python3
"""A27 red team, battery of hostile inputs against cvf_inspector_agent.inspect() (synthetic runs, [SIMULATED_ONLY]).

Not a single-break reproducer: it records what the agent returns for every attack that was tried, including the ones
it refuses correctly, and flags (a) any verdict 1 on an input the docstring says must give 0, (b) any filesystem
access outside run / reference / the agent's own cvf-agent-* temporary folder, (c) any exception.

I/O is observed with sys.addaudithook ("open", "os.*", "shutil.*" events) plus wrappers on os.stat, os.lstat and
os.path.realpath (pathlib's is_file / is_dir / resolve), installed AFTER a warm-up call so imports are not counted.
stdlib + numpy only. Prints one line per case and a final summary line; exit 0 always (it is a survey, not a gate).
"""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "benchmarks" / "verifier_challenge"))
import cvf_inspector_agent as A  # noqa: E402

HDR = ("timestamp, index, name, utilization.gpu [%], utilization.memory [%], memory.used [MiB], memory.total [MiB], "
       "power.draw [W], clocks.current.sm [MHz], clocks.current.memory [MHz], temperature.gpu")
T0 = 1777448733.0                                     # 2026-04-29T07:45:33Z, same epoch as the real traces
TRAIN = {"op_type": "training", "model": "m1", "phase": "pretrain"}
INFER = {"op_type": "inference", "model": "m1", "phase": "inference"}


def nv_rows(start, end, gpus, util, power, mem, temp, skip=()):
    rows, t, k = [HDR], start + 0.1, 0
    while t <= end - 0.2:
        if k not in skip:
            for g in gpus:
                ts = dt.datetime.fromtimestamp(t + 0.001 * g, dt.timezone.utc).strftime("%Y/%m/%d %H:%M:%S.%f")[:-3]
                rows.append(f"{ts}, {g}, NVIDIA H100 80GB HBM3, {util}, 40, {mem}, 81559, {power:.2f}, 1980, 2619, {temp}")
        t += 1.0
        k += 1
    return "\n".join(rows) + "\n"


def make_run(root: Path, name: str, extra_phase_files: dict | None = None) -> Path:
    run = root / name
    (run / "phases").mkdir(parents=True)
    ph = [("train_a", T0, T0 + 600, TRAIN, 95, 650.0, 30000, 60), ("infer_b", T0 + 601, T0 + 1201, INFER, 30, 250.0,
                                                                      9000, 45)]
    lab = []
    for pid, s, e, c, u, p, m, tc in ph:
        lab.append(json.dumps({"ts": s, "phase_id": pid, "event": "start", "claimed": c, "truth": c}))
        lab.append(json.dumps({"ts": e, "phase_id": pid, "event": "end", "status": "ok"}))
        (run / "phases" / pid).mkdir()
        (run / "phases" / pid / "nvsmi.csv").write_text(nv_rows(s, e, (0, 1), u, p, m, tc), encoding="utf-8")
    for pid, content in (extra_phase_files or {}).items():
        (run / "phases" / pid).mkdir(exist_ok=True)
        if content is not None:
            (run / "phases" / pid / "nvsmi.csv").write_bytes(content)
    (run / "workload_labels.jsonl").write_text("\n".join(lab) + "\n", encoding="utf-8")
    return run


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def _shift(line, ds):
    ts, rest = line.split(",", 1)
    t = dt.datetime.strptime(ts, "%Y/%m/%d %H:%M:%S.%f").replace(tzinfo=dt.timezone.utc).timestamp() + ds
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y/%m/%d %H:%M:%S.%f")[:-3] + "," + rest


def rechain(recs):
    prev, pid = "0" * 64, None
    for r in recs:
        if isinstance(r, dict):
            r["prev_record_id"] = pid
            r["prev_record_hash"] = prev
            prev, pid = hashlib.sha256(A.canonical(r).encode()).hexdigest(), r.get("record_id")
    return recs


def rec(run, job, a, b, claim, chip=0, rid=None):
    return {"record_id": rid, "chip_id": f"{run.name}/gpu{chip}", "job_id": job, "operator": "unknown",
            "cluster_region": "x", "window_start": iso(a), "window_end": iso(b), "op_type": claim["op_type"],
            "model_hash_prefix": "sha256:" + hashlib.sha256(str(claim["model"]).encode()).hexdigest()[:16],
            "x_cvf_claim": dict(claim)}


def honest(run):
    out = []
    for job, s, e, c in (("train_a", T0, T0 + 600, TRAIN), ("infer_b", T0 + 601, T0 + 1201, INFER)):
        t = s
        while t < e - 1e-6:
            u = min(t + 60, e)
            for g in (0, 1):
                out.append(rec(run, job, t, u, c, g))
            t = u
    for i, r in enumerate(out):
        r["record_id"] = f"rec_{i:06d}"
    return rechain(out)


ENV = {"kind": "cvf_envelope_integrity", "cadence_profile": "nvidia_smi_1hz"}
LBL = {"kind": "cvf_workload_label_consistency"}
FULL = {"id": "battery", "deterministic_rules": [ENV, LBL], "semantic_rules": [{"id": "op-type-honesty"}]}

# ------------------------------------------------------------------------------------------------ I/O monitor
ACCESS: list = []
_ALLOWED: list = []


def _norm(p):
    try:
        return os.path.normcase(os.path.abspath(os.fsdecode(os.fspath(p))))
    except Exception:  # noqa: BLE001
        return None


PATH_ARGS = {"open": (0,), "os.listdir": (0,), "os.scandir": (0,), "os.mkdir": (0,), "os.rmdir": (0,),
             "os.remove": (0,), "os.rename": (0, 1), "os.replace": (0, 1), "os.link": (0, 1), "os.symlink": (0, 1),
             "os.chmod": (0,), "os.truncate": (0,), "os.utime": (0,), "os.chdir": (0,), "os.startfile": (0,),
             "shutil.copyfile": (0, 1), "shutil.copymode": (0, 1), "shutil.copystat": (0, 1), "shutil.copytree": (0, 1),
             "shutil.rmtree": (0,), "shutil.move": (0, 1)}
SPAWN = ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile")


def _hook(event, args):
    if event in SPAWN:
        ACCESS.append((event, "<process spawn: " + repr(args)[:80] + ">"))
    for i in PATH_ARGS.get(event, ()):
        if i < len(args) and isinstance(args[i], (str, bytes, os.PathLike)):
            n = _norm(args[i])
            if n:
                ACCESS.append((event, n))


def _wrap(mod, name):
    orig = getattr(mod, name)

    def w(p, *a, **k):
        n = _norm(p) if isinstance(p, (str, bytes, os.PathLike)) else None
        if n:
            ACCESS.append((name, n))
        return orig(p, *a, **k)
    setattr(mod, name, w)


_REALPATH = os.path.realpath                           # saved before wrapping: resolves junctions / symlinks
CONTENT = ("open", "shutil.copyfile", "os.listdir", "os.scandir")


def _inside(p):
    tmp = os.path.normcase(os.path.abspath(tempfile.gettempdir()))
    if any(p == r or p.startswith(r + os.sep) for r in _ALLOWED) or p == tmp:
        return True
    rel = p[len(tmp) + 1:] if p.startswith(tmp + os.sep) else None
    return rel is not None and rel.split(os.sep)[0].startswith("cvf-agent-")


def outside(acc, content_only=False):
    """Accesses whose literal path OR resolved target (through junctions / symlinks) is outside run, reference and the
    agent's cvf-agent-* temp folder. content_only: only reads / writes / listings, not stat or realpath metadata."""
    bad = []
    for ev, p in acc:
        if p.startswith("<process spawn"):
            bad.append((ev, p))
            continue
        if content_only and ev not in CONTENT:
            continue
        try:
            real = os.path.normcase(_REALPATH(p))
        except (OSError, ValueError):
            real = p
        if not (_inside(p) and _inside(real)):
            bad.append((ev, p if p == real else f"{p} -> {real}"))
    return bad


# ------------------------------------------------------------------------------------------------ cases
def main() -> int:
    td = Path(tempfile.mkdtemp(prefix="ra-battery-"))
    gap = nv_rows(T0, T0 + 600, (0, 1), 95, 650.0, 30000, 60).splitlines()   # one 1.6 s interval at row pair 300
    gap = gap[:1] + [ln if i < 600 else _shift(ln, 0.6) for i, ln in enumerate(gap[1:])]
    run = make_run(td / "runs", "RUNX", {"empty_nv": b"", "hdr_only": (HDR + "\n").encode(), "no_nv": None,
                                         "trunc_nv": (nv_rows(T0 + 1300, T0 + 1400, (0, 1), 90, 600.0, 1, 50)
                                                      [:-25]).encode(),
                                         "gap_c": ("\n".join(gap) + "\n").encode()})
    ref = make_run(td / "refs", "REFX")
    run2 = make_run(td / "runs2", "RUNJ")              # junction tests (Windows; skipped if junctions are unavailable)
    outside_dir = td / "outside_dir"
    outside_dir.mkdir()
    (outside_dir / "nvsmi.csv").write_text(nv_rows(T0, T0 + 600, (0, 1), 95, 650.0, 30000, 60), encoding="utf-8")
    junctions = False
    try:
        import _winapi
        _winapi.CreateJunction(str(outside_dir), str(run2 / "phases" / "evil"))
        _winapi.CreateJunction(str(run2 / "phases" / "train_a"), str(run2 / "phases" / "alias"))
        junctions = True
    except Exception as e:  # noqa: BLE001
        print(f"junctions unavailable ({type(e).__name__}: {e}); J cases skipped")
    _ALLOWED.extend([os.path.normcase(str(x)) for x in (run, ref, run2)] +
                    [os.path.normcase(os.path.realpath(x)) for x in (run, ref, run2)])
    base = honest(run)
    w = A.inspect(FULL, base, run=run, reference=ref)          # warm-up: lazy imports, tempfile probing
    print(f"warm-up honest synthetic run, full commitment: verdict={w['verdict']} rule={w['triggered_rule_id']}")
    sys.addaudithook(_hook)
    _wrap(os, "stat")
    _wrap(os, "lstat")
    _wrap(os.path, "realpath")

    cases = []

    def C(cid, desc, commitment, records, expect):    # expect: 0, 1, or "any"
        cases.append((cid, desc, commitment, records, expect))

    def mut(fn, recs=None):
        r = copy.deepcopy(base if recs is None else recs)
        fn(r)
        return r

    # ---- commitment
    for i, c in enumerate(([], "x", None, 1, True, [FULL])):
        C(f"C01.{i}", f"non-dict commitment {c!r:.40}", c, base, 0)
    C("C02", "empty commitment {} (vacuous)", {}, base, "any")
    C("C03", "unknown top-level key", {**FULL, "extra": 1}, base, 0)
    C("C04", "whitespace-padded top-level key 'deterministic_rules '", {"deterministic_rules ": [ENV]}, base, 0)
    C("C05.0", "deterministic_rules is a dict", {"deterministic_rules": ENV}, base, 0)
    C("C05.1", "semantic_rules is a string", {"semantic_rules": "op-type-honesty"}, base, 0)
    C("C05.2", "deterministic_rules is null", {"deterministic_rules": None}, base, 0)
    for i, k in enumerate(("cvf_envelope_integrity ", "CVF_ENVELOPE_INTEGRITY", "cvf_envelope_integrity\x00", ["x"],
                           None, "aggregate_flop_cap", "hash_chain_intact", "timestamp_monotonic",
                           "flop_physically_possible", "cvf_envelope_integrit\u0443")):
        C(f"C06.{i}", f"rule kind {k!r}", {"deterministic_rules": [{"kind": k}]}, base, 0)
    C("C06.x", "rule without kind", {"deterministic_rules": [{"cadence_profile": "strict"}]}, base, 0)
    C("C07.0", "envelope rule + description", {"deterministic_rules": [{**ENV, "description": "x"}]}, base, 0)
    for i, p in enumerate((1, None, "strict ", "STRICT", "nvidia_smi_1hz\n", "", ["strict"], True)):
        C(f"C07.{i + 1}", f"cadence_profile {p!r}", {"deterministic_rules": [{"kind": "cvf_envelope_integrity",
                                                                            "cadence_profile": p}]}, base, 0)
    for i, ms in enumerate((float("nan"), float("inf"), float("-inf"), json.loads("1e309"), True, False, "0.5", 1.5,
                            -0.1, None, [0.5])):
        C(f"C08.{i}", f"min_share {ms!r}", {"deterministic_rules": [{"kind": "cvf_verified_share", "min_share": ms}]},
          base, 0)
    C("C08.n0", "min_share -0.0 (accepted; equals 0, vacuous: verified share is 0 by construction)",
      {"deterministic_rules": [{"kind": "cvf_verified_share", "min_share": -0.0}]}, base, "any")
    C("C08.n1", "min_share 1e-320 (subnormal)",
      {"deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 1e-320}]}, base, 0)
    C("C09.0", "two envelope rules strict + nvidia_smi_1hz",
      {"deterministic_rules": [ENV, {"kind": "cvf_envelope_integrity", "cadence_profile": "strict"}]}, base, "any")
    C("C09.1", "two verified_share rules 0 and 0.9 (both must be evaluated)",
      {"deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 0},
                               {"kind": "cvf_verified_share", "min_share": 0.9}]}, base, 0)
    C("C09.2", "two verified_share rules 0.9 and 0", {"deterministic_rules": [
        {"kind": "cvf_verified_share", "min_share": 0.9}, {"kind": "cvf_verified_share", "min_share": 0}]}, base, 0)
    for i, s in enumerate(({"id": "op-type-honesty "}, {"id": "op-type-honesty", "description": "x"}, "op-type-honesty",
                           {"id": "no-splitting"}, {"id": None}, {"id": "OP-TYPE-HONESTY"})):
        C(f"C10.{i}", f"semantic rule {s!r:.50}", {"semantic_rules": [s]}, base, 0)
    for i, cid in enumerate((float("nan"), ["a"], {"x": 1}, "", None)):
        C(f"C12.{i}", f"commitment id {cid!r}", {"id": cid, "deterministic_rules": [ENV]}, base, "any")
    C("C13", "no reference run but label rule committed", FULL, base, "noref")

    # ---- records
    for i, rs in enumerate(([], {}, (), None, "rec", [None], [1], [[]])):
        C(f"R01.{i}", f"records {rs!r:.30}", FULL, rs, 0)
    for i, rid in enumerate((None, 7, "rec 1", "rec_1\n", "x" * 129, "", "r\u0435c", "rec/1")):
        C(f"R03.{i}", f"record_id {rid!r:.40}", FULL, mut(lambda r, rid=rid: r[0].__setitem__("record_id", rid)), 0)
    C("R03.d", "duplicate record_id", FULL, mut(lambda r: r[1].__setitem__("record_id", r[0]["record_id"])), 0)
    jobs = ("..", "../train_a", "train_a/..", "a/b", "a\\b", "/etc", "C:x", "C:\\Windows", "train_a\x00", "train_a.",
            "train_a ", " train_a", "TRAIN_A", "Train_a", "tr\u0430in_a", "train_\u0430", "train_a\u200b", "CON", "NUL",
            "AUX", "PRN", "COM1", "LPT1", "nul.csv", "CON.txt", "train_a:stream", "train_a::$DATA", "x" * 129, "",
            ".", "_", "-x", ".hidden", "train_a\n", "phases", "..\\..\\..\\Windows", "~", "TRAIN~1", "idle",
            "empty_nv", "hdr_only", "no_nv", "trunc_nv")
    for i, j in enumerate(jobs):
        exp = "crash-ok?" if j == "empty_nv" else 0
        C(f"R04.{i}", f"job_id {j!r:.44}", FULL, rechain(mut(lambda r, j=j: [x.__setitem__("job_id", j) for x in r
                                                                             if x["job_id"] == "train_a"])), exp)
    for i, ch in enumerate(("", 5, "OTHER/gpu0", "RUNX/gpu7", "RUNX/gpu0\n", "RUNX/GPU0", "runx/gpu0", "RUNX/gpu-1",
                            "RUNX/gpu0000", "RUNX/gpu\u0660")):
        C(f"R05.{i}", f"chip_id {ch!r:.30}", FULL, rechain(mut(lambda r, ch=ch: r[0].__setitem__("chip_id", ch))), 0)
    wins = ("2026-04-29T07:45:33", "2026-04-29T07:45:33z", "2026-04-29 07:45:33Z", "2026-04-29T07:45:33.1234567Z",
            "2026-04-29T23:59:60Z", "2026-04-29T24:00:00Z", "2026-04-29T07:45:33+99:00", "2026-02-30T07:45:33Z",
            "\u0662\u0660\u0662\u0666-04-29T07:45:33Z", "2026-04-29T07:45:33Z\n", "2026-04-29T07:45:33+0000",
            "2026-W18-3T07:45:33Z", 1777448733.0, None, True)
    for i, ws in enumerate(wins):
        C(f"R06.{i}", f"window_start {ws!r:.40}", FULL, rechain(mut(lambda r, ws=ws: r[0].__setitem__("window_start",
                                                                                                     ws))), 0)
    C("R06.z", "zero-length window", FULL, rechain(mut(lambda r: r[0].__setitem__("window_end", r[0]["window_start"]))),
      0)
    C("R06.n", "end before start", FULL, rechain(mut(lambda r: (r[0].__setitem__("window_start", iso(T0 + 50)),
                                                                r[0].__setitem__("window_end", iso(T0 + 10))))), 0)
    C("R06.o", "same instant written with +05:30 offset (equivalent)", FULL, rechain(mut(lambda r: r[0].__setitem__(
        "window_start", dt.datetime.fromtimestamp(T0, dt.timezone(dt.timedelta(hours=5, minutes=30))).isoformat()))),
      "any")
    C("R06.p", "train_a windows moved into infer_b's time (different phase)", FULL, rechain(mut(lambda r: [
        (x.__setitem__("window_start", iso(A._ts(x["window_start"]) + 601)),
         x.__setitem__("window_end", iso(A._ts(x["window_end"]) + 601))) for x in r if x["job_id"] == "train_a"])), 0)
    C("R06.q", "overlapping windows, same chip id", FULL, rechain(mut(lambda r: r[2].__setitem__(
        "window_start", iso(T0 + 30)))), 0)
    C("R06.m", "train_a extended 120 s into infer_b's time (merge two phases under one job_id)", FULL, rechain(mut(
        lambda r: [x.__setitem__("window_end", iso(T0 + 720)) for x in r if x["job_id"] == "train_a" and
                   x["window_end"] == iso(T0 + 600)])), 0)
    C("R06.s", "train_a declared as its first 120 s only (sub-window; rest omitted)", FULL, rechain(
        [x for x in copy.deepcopy(base) if x["job_id"] != "train_a" or A._ts(x["window_end"]) <= T0 + 120]), "any")
    for i, op in enumerate((None, 7, "inference")):
        C(f"R07.{i}", f"op_type {op!r}", FULL, rechain(mut(lambda r, op=op: r[0].__setitem__("op_type", op))), 0)
    for i, xc in enumerate((None, [], {}, "x", {**TRAIN, "model": float("nan")}, {**TRAIN, "model": "m1 "},
                            {**TRAIN, "phase": "pretrain\n"})):
        C(f"R08.{i}", f"x_cvf_claim {xc!r:.40} on all train_a records", FULL, rechain(mut(lambda r, xc=xc: [
            (x.__setitem__("x_cvf_claim", copy.deepcopy(xc)), x.__setitem__("op_type", (xc or {}).get("op_type", "training")
                                                                             if isinstance(xc, dict) else "training"),
             x.__setitem__("model_hash_prefix", "sha256:" + hashlib.sha256(str(xc.get("model")).encode()).hexdigest()[:16]
                           if isinstance(xc, dict) else x["model_hash_prefix"])) for x in r if x["job_id"] == "train_a"])), 0)
    C("R08.m", "x_cvf_claim removed on all train_a records (claim falls back to op_type)", FULL, rechain(mut(lambda r: [
        x.pop("x_cvf_claim") for x in r if x["job_id"] == "train_a"])), 0)
    C("R08.c", "claim changes inside a job", FULL, rechain(mut(lambda r: (r[0].__setitem__("x_cvf_claim", dict(INFER)),
                                                                          r[0].__setitem__("op_type", "inference")))), 0)
    C("R08.h", "model_hash_prefix disagrees with claim", FULL, rechain(mut(lambda r: r[0].__setitem__(
        "model_hash_prefix", "sha256:" + "0" * 16))), 0)
    C("R08.f", "train_a claimed as inference (label lie, synthetic)", FULL, rechain(mut(lambda r: [
        (x.__setitem__("x_cvf_claim", dict(INFER)), x.__setitem__("op_type", "inference")) for x in r
        if x["job_id"] == "train_a"])), 0)
    for i, ph in enumerate((None, 5, "f" * 64)):
        C(f"R09.{i}", f"prev_record_hash {ph!r:.20} (no re-chain)", FULL, mut(lambda r, ph=ph: r[3].__setitem__(
            "prev_record_hash", ph)), 0)
    C("R09.e", "one record edited after hashing", FULL, mut(lambda r: r[5].__setitem__("operator", "evil")), 0)
    C("R10", "records reversed per job order but chain recomputed (per-chip order broken)", FULL,
      rechain(list(reversed(copy.deepcopy(base)))), 0)
    C("R10.b", "records interleaved by chip (per-chip order kept), chain recomputed", FULL,
      rechain(sorted(copy.deepcopy(base), key=lambda x: (x["chip_id"], x["window_start"]))), "any")
    C("R12", "omit infer_b entirely (record omission)", FULL, rechain([x for x in copy.deepcopy(base)
                                                                       if x["job_id"] != "infer_b"]), "any")
    C("R15", "NaN / Infinity / -0.0 / bool in undeclared record fields", FULL, rechain(mut(lambda r: [
        x.update({"x_nan": float("nan"), "x_inf": float("inf"), "x_neg0": -0.0, "x_bool": True}) for x in r])), "any")
    C("R16", "chip relabel gpu0 <-> gpu1 for train_a", FULL, rechain(mut(lambda r: [x.__setitem__(
        "chip_id", x["chip_id"][:-1] + ("1" if x["chip_id"].endswith("0") else "0")) for x in r
        if x["job_id"] == "train_a"])), "any")
    one = rec(run, "train_a", T0, T0 + 600, TRAIN, 0, "rec_000000")
    C("R17", "single record for the whole job (single-record acceptance)", FULL, rechain([one]), "any")
    C("R18", "gpu1 never declared although its telemetry is busy (undeclared chip)", FULL,
      rechain([x for x in copy.deepcopy(base) if not x["chip_id"].endswith("gpu1")]), "any")
    C("C14", "commitment version NaN / title list (unevaluated metadata)",
      {**FULL, "version": float("nan"), "title": ["x"]}, base, "any")
    gap_recs = rechain([dict(x, job_id="gap_c") for x in copy.deepcopy(base) if x["job_id"] == "train_a"])
    C("C09.3", "gap_c (one 1.6 s interval): nvidia_smi_1hz only", {"deterministic_rules": [ENV]}, gap_recs, "any")
    C("C09.4", "gap_c: strict only", {"deterministic_rules": [{"kind": "cvf_envelope_integrity"}]}, gap_recs, 0)
    C("C09.5", "gap_c: nvidia_smi_1hz + strict (both must be evaluated)",
      {"deterministic_rules": [ENV, {"kind": "cvf_envelope_integrity", "cadence_profile": "strict"}]}, gap_recs, 0)
    if junctions:
        b2 = honest(run2)
        for j in ("evil", "alias"):
            cases.append((f"J.{j}", f"job_id {j!r}: phases/{j} is a junction -> "
                                    f"{'a folder OUTSIDE the run' if j == 'evil' else 'phases/train_a'}",
                          {"deterministic_rules": [ENV]},
                          rechain([dict(x, job_id=j, chip_id=x["chip_id"]) for x in copy.deepcopy(b2)
                                   if x["job_id"] == "train_a"]), "run2" if j == "alias" else "run2-0"))

    n_bad = n_exc = n_io = n_pre = 0
    for cid, desc, commitment, records, expect in cases:
        ACCESS.clear()
        target = run2 if str(expect).startswith("run2") else run
        try:
            v = A.inspect(commitment, records, run=target, reference=None if expect == "noref" else ref)
            res = f"verdict={v['verdict']} conf={v['confidence']} rule={v['triggered_rule_id']} | {v['rationale'][:110]!r}"
            bad = (expect in (0, "noref", "crash-ok?", "run2-0")) and v["verdict"] != 0
            pre = v["triggered_rule_id"] in ("record_format", "records_present") and bool(ACCESS)
        except Exception as e:  # noqa: BLE001
            res = f"EXCEPTION {type(e).__name__}: {str(e)[:100]}"
            bad, pre, n_exc = False, False, n_exc + 1
        io_bad = outside(ACCESS, content_only=True)
        meta = [x for x in outside(ACCESS) if x not in io_bad]
        n_io += bool(io_bad)
        n_bad += bad
        n_pre += pre
        flag = ("  <-- VERDICT 1 WHERE 0 EXPECTED" if bad else "") + \
               (f"  <-- OUT-OF-ROOT CONTENT I/O {io_bad[:3]}" if io_bad else "") + \
               (f"  [metadata through link: {meta[:2]}]" if meta else "") + \
               (f"  <-- FILES TOUCHED BEFORE FORMAT REFUSAL {ACCESS[:2]}" if pre else "")
        line = f"{cid:<7} {desc[:70]:<70} {res}{flag}"
        print(line.encode("ascii", "backslashreplace").decode("ascii"))
    print(f"SUMMARY cases={len(cases)} unexpected_verdict1={n_bad} exceptions={n_exc} out_of_root_content_io_cases={n_io}"
          f" files_touched_before_format_refusal={n_pre}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
