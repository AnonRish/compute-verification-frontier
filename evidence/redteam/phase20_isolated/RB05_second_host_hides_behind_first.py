"""RB05 (target 1, black-box): a second host's undeclared training is covered by the first host's declared windows.

A chip is known only by its index ("gpu0"). The capture of host A (the four honest phases) also holds a folder with
the 30 minutes of pretraining that host B's two H100 ran at the same time (07:34 to 08:04). It is a recording with its
own timestamps, changed in nothing, and no record or label declares it.

Controls: the same folder when host A was not declared at that time (host B's adv_train_as_infer, 08:45 to 09:01) gives
verdict 0; and the two hosts' rows for "gpu0" at the same second disagree, so the capture itself shows two chips.
Secure behaviour asserted: verdict 0. [MEASURED_CPU_OVER_PUBLIC_HW:verifier-challenge-traces] for the rows, which are as
recorded; that the two hosts share one capture is invented: [SIMULATED_ONLY].
"""
import shutil

import rt_common as rc


def main():
    rep = rc.Report("RB05")
    d = rc.workdir("rb05")
    try:
        ref, pub = rc.reference(d)
        base = rc.copy_run(rc.RUN_A, d / "honest")
        g = rc.inspect(base, ref, pub, d / "o0")
        rep.honest("host A's honest phases", rc.verdict(g) == 1, rc.why(g))
        busy0 = g["files"]["internal.json"]["capture_coverage"]["busy_gpu_s"]
        for k, (phase, control) in enumerate((("adv_train_as_infer", True), ("honest_pretrain_small", False))):
            run = shutil.copytree(base, d / f"a{k}")
            shutil.copytree(rc.dataset() / "runs" / rc.RUN_B / "phases" / phase, run / "phases" / "host_b_undeclared")
            g = rc.inspect(run, ref, pub, d / f"oa{k}")
            cov = (g["files"].get("internal.json") or {}).get("capture_coverage") or {}
            rep.secure(f"{'control: ' if control else ''}host B's {phase} in the capture, declared nowhere", rc.verdict(g) == 0,
                       f"{rc.why(g)} busy GPU-seconds {busy0} -> {cov.get('busy_gpu_s')}, uncovered {cov.get('uncovered_busy_gpu_s')}")
    finally:
        rc.cleanup(d)
    rep.done()


if __name__ == "__main__":
    main()
