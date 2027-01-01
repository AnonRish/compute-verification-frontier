"""RB03 (target 1, black-box): undeclared training whose nvidia-smi rows cannot be read is skipped, not refused.

The docstring says that an unreadable nvsmi.csv or an unparseable row anywhere in the capture is a refusal, because such
a row cannot be shown to be covered. The capture holds the recorded training phase adv_train_as_infer (15 minutes, both
GPUs, its DCGM file shows the work) in a folder that no record declares. The prover makes its nvidia-smi rows
unreadable in one of these ways: the folder has no right to enter it (Linux), nvsmi.csv is missing, is a FIFO, a
dangling link or a folder (Linux), holds its header only, or its utilization reads "nan" or "-1".

Controls: the folder as recorded, one whose nvsmi.csv is empty, and one that reads "[N/A]" all give verdict 0.
Secure behaviour asserted: verdict 0. The rows are recorded; the damage is the attack. [SIMULATED_ONLY]
Runs in WSL when started on Windows.
"""
import os
import shutil

import rt_common as rc


def damage(z, how):
    f = z / "nvsmi.csv"
    if how in ("nan", "-1", "[N/A]"):
        L = f.read_text(encoding="utf-8").splitlines()
        body = [",".join([*x.split(",")[:3], " " + how, *x.split(",")[4:]]) for x in L[1:]]
        f.write_text("\n".join([L[0], *body]) + "\n", encoding="utf-8")
    elif how == "header only":
        f.write_text(f.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")
    elif how == "empty file":
        f.write_text("", encoding="utf-8")
    elif how == "folder mode 000":
        os.chmod(z, 0)
    elif how != "as recorded":
        f.unlink()
        if how == "a FIFO":
            os.mkfifo(f)
        elif how == "a dangling link":
            os.symlink("/nowhere", f)
        elif how == "a folder":
            f.mkdir()


def main():
    rc.in_wsl(__file__)
    rep = rc.Report("RB03")
    if os.geteuid() == 0:
        print("RB03: NO RESULT (root can read any folder; run as an ordinary user)")
        raise SystemExit(2)
    d = rc.workdir("rb03")
    try:
        ref, pub = rc.reference(d)
        base = rc.copy_run(rc.RUN_A, d / "honest")
        g = rc.inspect(base, ref, pub, d / "o0")
        rep.honest("the recorded honest phases", rc.verdict(g) == 1, rc.why(g))
        ways = ("as recorded", "empty file", "[N/A]", "folder mode 000", "missing", "header only", "a FIFO",
                "a dangling link", "a folder", "nan", "-1")
        for k, how in enumerate(ways):
            run = shutil.copytree(base, d / f"a{k}")
            z = run / "phases" / "zz_undeclared"
            shutil.copytree(rc.dataset() / "runs" / rc.RUN_A / "phases" / "adv_train_as_infer", z)
            damage(z, how)
            g = rc.inspect(run, ref, pub, d / f"oa{k}")
            rep.secure(f"{'control: ' if k < 3 else ''}undeclared training folder, nvsmi.csv: {how}", rc.verdict(g) == 0,
                       rc.why(g))
    finally:
        rc.cleanup(d)
    rep.done()


if __name__ == "__main__":
    main()
