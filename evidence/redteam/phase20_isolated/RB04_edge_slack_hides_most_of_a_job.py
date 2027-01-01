"""RB04 (target 1, black-box): work inside the slack at each edge of a window.

Rule capture_time_coverage counts a busy GPU-second as declared if it lies within EDGE_S (3 s) of ANY record window of
its chip, and the window rule looks only at a job's first start and last end. So the slack applies once per record.

(a) Records. The recorded honest run is declared with record windows of 0.1 s, one every 5.9 s, complete and in order,
    hash-chained, each job starting and ending where the honest log does. About 2 % of the GPU-seconds are declared.
(b) Folders. Five declared inference phases of 125 s; in each gap of about 12 s between two of them both GPUs train, and
    the capture holds those rows in folders that no record declares.

Controls: (a) the same log with windows every 7.0 s, and (b) a gap of 14 s, give verdict 0.
Secure behaviour asserted: verdict 0. (a) uses recorded rows unchanged; (b) is spliced: [SIMULATED_ONLY].
"""
import hashlib
import importlib.util
import sys

import rt_common as rc


def load():
    sys.path.insert(0, str(rc.AGENT.parent))
    s = importlib.util.spec_from_file_location("cvf_inspector_agent", rc.AGENT)
    m = importlib.util.module_from_spec(s)
    sys.modules["cvf_inspector_agent"] = m
    s.loader.exec_module(m)
    return m


def sparse(m, recs, on, off):
    """The same jobs, chips and claims; windows of `on` seconds, `off` seconds apart; order, ids and chain redone."""
    jobs = {}
    for r in recs:
        jobs.setdefault((r["job_id"], r["chip_id"]), []).append(r)
    new = []
    for rs in jobs.values():
        t, b = m._ts(rs[0]["window_start"]), m._ts(rs[-1]["window_end"])
        while t < b:
            e = min(t + on, b)
            if b - e < off:
                e = b if b - e <= on else e
            new.append({**rs[0], "window_start": m._iso(t), "window_end": m._iso(e)})
            if b - e < off and e < b:                 # the job's last window must end where the honest log ends
                new.append({**rs[0], "window_start": m._iso(b - on), "window_end": m._iso(b)})
                break
            t = e + off
    new.sort(key=lambda r: (m._ts(r["window_start"]), r["chip_id"]))
    prev, h, out = None, "0" * 64, []
    for k, r in enumerate(new):
        r = {**r, "record_id": f"rec_{k:06d}", "prev_record_id": prev, "prev_record_hash": h}
        prev, h = r["record_id"], hashlib.sha256(m.canonical(r).encode()).hexdigest()
        out.append(r)
    return out


def main():
    m = load()
    rep = rc.Report("RB04")
    d = rc.workdir("rb04")

    def ask(recs, run):
        v = m.inspect(m.DEFAULT_COMMITMENT, recs, run=run, reference=ref, reference_key=pub)
        cov = v["_internal"].get("capture_coverage") or {}
        return v["verdict"], (f"[verdict {v['verdict']}, rule {v['triggered_rule_id']}, busy {cov.get('busy_gpu_s')}, "
                              f"uncovered {cov.get('uncovered_busy_gpu_s')}, {v['rationale'][:110]}]")

    def share(recs):
        return sum(m._ts(r["window_end"]) - m._ts(r["window_start"]) for r in recs)
    try:
        ref, pub = rc.reference(d)
        base = rc.copy_run(rc.RUN_A, d / "honest")
        recs = m.to_records(base)
        v, w = ask(recs, base)
        rep.honest("(a) the honest log, 60 s windows", v == 1, w)
        for on, off, control in ((0.1, 7.0, True), (0.1, 5.8, False)):
            s = sparse(m, recs, on, off)
            v, w = ask(s, base)
            rep.secure(f"{'control: ' if control else ''}(a) {len(s)} records that declare {share(s):.0f} of "
                       f"{share(recs):.0f} GPU-seconds", v == 0, w)

        inf, tr = rc.recorded(rc.RUN_A, "honest_inference_small"), rc.recorded(rc.RUN_A, "honest_pretrain_small")
        for gap, control in ((None, None), (14.0, True), (11.9, False)):
            run = d / f"gap{gap}"
            (run / "phases").mkdir(parents=True)
            t, labels, hidden = 1777445108.0, [], 0
            for k in range(5):
                a = 60 + 130 * k                          # t is the time of this phase's first row, so gaps are exact
                lead = min(s for g in (0, 1) for s, _ in inf[g] if s >= a) - a
                rows = [x for g in (0, 1) for x in rc.cut(inf, g, a, a + 125, t - lead)]
                first, last = min(x[0] for x in rows), max(x[0] for x in rows)
                rc.write_phase(run, f"serve_{k}", rows)
                labels += rc.label_pair(f"serve_{k}", first - 2.99, last + 2.99, rc.CLAIMS["infer"])
                if gap and k < 4:
                    tr_rows = [x for g in (0, 1) for x in rc.cut(tr, g, 100, 100 + gap - 1.0, last + 1.0)]
                    rc.write_phase(run, f"zz_{k}", tr_rows)
                    hidden += len(tr_rows)
                t = last + (gap or 11.9)
            rc.write_labels(run, labels)
            v, w = ask(m.to_records(run), run)
            if gap is None:
                rep.honest("(b) the five inference phases alone", v == 1, w)
            else:
                rep.secure(f"{'control: ' if control else ''}(b) {hidden} busy GPU-seconds of training in undeclared folders, "
                           f"gaps of {gap} s", v == 0, w)
    finally:
        rc.cleanup(d)
    rep.done()


if __name__ == "__main__":
    main()
