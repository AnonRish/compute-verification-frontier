"""RB06 (target 1, black-box): the prover's own malformed label file crashes the inspector, and an old verdict 1 stays.

The docstring says "fail closed, because the verdict bit is the only public output". A label file that does not parse
(or a label without "ts", or a declared job whose phase folder is absent, for which the docstring promises verdict 0 by
rule declared_telemetry_present) ends the run in a traceback. No verdict 0 is written, and verdict.json in --out-dir, which
names no run, still holds the verdict of whatever run came before. A pipeline that inspects one run after another into
the same folder and reads verdict.json reads "1" for the crashed run. The exit code is 1; the public output is not.

Secure behaviour asserted: after a run with malformed labels, verdict.json does not say verdict 1.
"""
import shutil

import rt_common as rc


def main():
    rep = rc.Report("RB06")
    d = rc.workdir("rb06")
    try:
        ref, pub = rc.reference(d)
        base = rc.copy_run(rc.RUN_A, d / "honest")
        out = d / "verdicts"
        g = rc.inspect(base, ref, pub, out)
        rep.honest("the recorded honest phases", rc.verdict(g) == 1, rc.why(g))
        lie = rc.copy_run(rc.RUN_A, d / "lie", rc.HONEST + ("adv_train_as_infer",))
        for what in ("a label line that is not JSON", "a start label without ts", "a declared job that has no phase folder"):
            run = d / "bad"
            if run.exists():
                shutil.rmtree(run)
            shutil.copytree(lie, run)
            rows = rc.labels_of(run)
            if what.startswith("a label line"):
                with (run / "workload_labels.jsonl").open("a", encoding="utf-8", newline="\n") as f:
                    f.write("not json\n")
            elif what.startswith("a start"):
                rows[0].pop("ts")
                rc.write_labels(run, rows)
            else:
                shutil.rmtree(run / "phases" / "adv_train_as_infer")
            g = rc.inspect(run, ref, pub, out)
            rep.secure(f"next run in the same folder (it holds the recorded lie) with {what}", rc.verdict(g) != 1,
                       f"exit code {g['rc']}, verdict.json says {rc.verdict(g)}, last line {g['stderr'].strip().splitlines()[-1][:90] if g['stderr'].strip() else ''!r}")
    finally:
        rc.cleanup(d)
    rep.done()


if __name__ == "__main__":
    main()
