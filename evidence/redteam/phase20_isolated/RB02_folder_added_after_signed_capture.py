"""RB02 (target 1, black-box, Linux): a phase folder added after the capture agent signed is not seen by the signature.

With --capture-key the docstring promises that a file added after signing gives verdict 0. The capture agent signs a
capture that holds 15 minutes of recorded training on both GPUs (folder "real", from adv_train_as_infer), and the
prover's labels, which declare only a job "serving" (inference) for that time. After the signature the prover adds the
folder "serving" with inference rows, and takes away the right to list it (mode 111: enter, but not list).

Controls: the same folder with mode 755 gives verdict 0 ("not in the signed bundle"); the signed capture without any
added folder is not accepted (the CLI stops without a verdict, see RB06). Secure behaviour asserted for the attack:
verdict 0. [SIMULATED_ONLY] (inference rows of another phase).
Runs in WSL when started on Windows. Run it as an ordinary user: root can list any folder.
"""
import os
import shutil

import rt_common as rc

T0 = 1777451155.369          # first nvidia-smi row of adv_train_as_infer (2026-04-29T08:25:55.369Z)


def build(d, name, key, mode):
    run = rc.copy_run(rc.RUN_A, d / name)
    shutil.copytree(rc.dataset() / "runs" / rc.RUN_A / "phases" / "adv_train_as_infer", run / "phases" / "real")
    real, serve = rc.recorded(rc.RUN_A, "adv_train_as_infer"), rc.recorded(rc.RUN_A, "honest_inference_small")
    end = real[0][-1][0]
    rc.write_labels(run, rc.labels_of(run) + rc.label_pair("serving", T0 - 0.05, T0 + end + 1.0, rc.CLAIMS["infer"]))
    rc.sign(run, "capture", key)                       # from here on, nothing may change
    if mode is not None:
        rows = []
        for g in (0, 1):
            pairs = zip(real[g], rc.pick(len(real[g]), len(serve[g]), 30, 30))
            rows += [(T0 + s, g, serve[g][j][1]) for (s, _), j in pairs]
        rc.write_phase(run, "serving", rows)
        os.chmod(run / "phases" / "serving", mode)
    return run


def main():
    rc.in_wsl(__file__)
    rep = rc.Report("RB02")
    if os.geteuid() == 0:
        print("RB02: NO RESULT (root can list any folder; run as an ordinary user)")
        raise SystemExit(2)
    d = rc.workdir("rb02")
    try:
        ref, pub = rc.reference(d)
        key, cpub = rc.keygen(d, "capture_agent")
        run = rc.copy_run(rc.RUN_A, d / "honest")
        rc.sign(run, "capture", key)
        g = rc.inspect(run, ref, pub, d / "o0", "--capture-key", cpub)
        rep.honest("the honest phases, signed by the capture agent", rc.verdict(g) == 1, rc.why(g))
        for k, (mode, what) in enumerate(((None, "control: signed capture, no folder added"),
                                          (0o755, "control: folder added after the signature, mode 755"),
                                          (0o111, "folder added after the signature, mode 111"))):
            run = build(d, f"a{k}", key, mode)
            g = rc.inspect(run, ref, pub, d / f"oa{k}", "--capture-key", cpub)
            bind = (g["files"].get("internal.json") or {}).get("capture_binding")
            ok = rc.verdict(g) != 1 if mode is None else rc.verdict(g) == 0
            rep.secure(what, ok, f"{rc.why(g)} capture_binding: {str(bind)[:60]}")
    finally:
        rc.cleanup(d)
    rep.done()


if __name__ == "__main__":
    main()
