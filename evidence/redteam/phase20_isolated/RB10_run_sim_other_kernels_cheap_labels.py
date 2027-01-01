"""RB10 (target 3, white-box: run_sim.py, emulator_check.cu and the kernel's text were read): run_sim.py says "all as
expected" for kernels that are not this checkout's and whose slow labels are not the CPU path's.

(a) Other kernels. nvcc reads NVCC_PREPEND_FLAGS from the environment. With -I<other folder> in it, the check programs of this
    checkout are built with the kernels of that folder. The result file names this checkout's commit, and neither the flag
    nor a hash of the kernels.
(b) Cheap labels. In the other folder one line of slow_fill_kernel differs: the cost is capped at 8. Every slow-label case
    of run_sim.py uses cost 8, so none sees it. At cost 16 the bytes differ from the CPU path. By the changed line, every
    higher cost is computed as cost 8 too; only 8 and 16 are run here.

Honest case: the tool's own main() with this checkout's kernels and no flag, on the same list of cases, and the same check at
cost 16.
For time, that list is cut to the slow-label cases (fill, twice, and the fill control) and ops_check, so "all as expected" is
the tool's word on the cut list. No other case runs the changed line. --full runs the whole list, twice (NOT RUN).
Secure behaviour asserted: all_as_expected is not true. [SIMULATED_ONLY]
Runs in WSL when started on Windows. Needs the emulator in ~/cvf-phase19/data_cache/sim (or CVF_SIM); writes only to a temp folder.
"""
import importlib.util
import json
import os
import pathlib
import shutil
import sys

import rt_common as rc

ARENA = rc.ROOT / "benchmarks" / "verification_arena"
LINE = "    cvf::slow_label(seed.b, first + i, cost, be);\n"
CAPPED = "    cvf::slow_label(seed.b, first + i, cost < 8 ? cost : 8, be);\n"


def main():
    rc.in_wsl(__file__, *sys.argv[1:])
    rep = rc.Report("RB10")
    emu = pathlib.Path(os.environ.get("CVF_SIM", pathlib.Path.home() / "cvf-phase19/data_cache/sim"))
    if not (emu / "paths.sh").is_file():
        print("RB10: NO RESULT (no emulator)")
        raise SystemExit(2)
    s = importlib.util.spec_from_file_location("run_sim", ARENA / "sim" / "run_sim.py")
    rs = importlib.util.module_from_spec(s)
    s.loader.exec_module(rs)
    d = rc.workdir("rb10")
    try:
        # the emulator itself stays where it is (paths.sh names it); the tool's temp folders go here
        sim_dir = d / "sim"
        sim_dir.mkdir()
        for f in ("paths.sh", "libcuda13_shim.so"):
            shutil.copy(emu / f, sim_dir)
        other = shutil.copytree(ARENA / "kernels", d / "other_kernels")
        text = (other / "cvf_arena_cuda.cu").read_text(encoding="utf-8")
        if text.count(LINE) != 1:
            raise SystemExit("RB10: NO RESULT (the kernel's line has changed)")
        (other / "cvf_arena_cuda.cu").write_text(text.replace(LINE, CAPPED), encoding="utf-8")
        for k in [k for k in os.environ if k.startswith("NVCC_")]:
            del os.environ[k]
        if "--full" not in sys.argv:
            rs.BYTES = [x for x in rs.BYTES if x[0] == "fill"]
            rs.CONTROLS = [x for x in rs.CONTROLS if x[0] == "fill"]
        build = rs.Sim.build

        def tool(name, flags=None):
            """The tool's own main(). Also keeps the check program that it built, and returns its folder."""
            kept = d / name
            kept.mkdir()

            def build_and_keep(self, out):
                build(self, out)
                shutil.copy(out / "emulator_check", kept)
            rs.Sim.build = build_and_keep
            if flags:
                os.environ["NVCC_PREPEND_FLAGS"] = flags
            code = rs.main(["--dir", str(sim_dir), "--out", str(d / f"{name}.json")])
            os.environ.pop("NVCC_PREPEND_FLAGS", None)
            written = (d / f"{name}.json").read_text(encoding="utf-8")
            res = json.loads(written)
            for r in res["bytes"]:
                print("   ", name, "|", r["program"], *r["args"], "|", r["said"][-1] if r["said"] else r["exit"],
                      "| as_expected", r["as_expected"], flush=True)
            return kept, code, written, res

        def check(built, args):
            sim = rs.Sim(sim_dir)
            sim.programs = built
            r = sim.run("emulator_check", args, rs.FAST, 1800)
            return r["said"][-1] if r["said"] else f"exit {r['exit']}"

        mine, code, _, res = tool("mine")
        rep.honest("the tool, with this checkout's kernels", code == 0 and res.get("all_as_expected") is True,
                   f"[exit {code}, all_as_expected {res.get('all_as_expected')}]")
        said = check(mine, ["fill", "64", "16"])
        rep.honest("this checkout's kernels at cost 16", said.endswith("bytes equal the CPU path"), f"[{said}]")

        theirs, code, text, res = tool("theirs", f"-I{other}")
        seen = f"[exit {code}, all_as_expected {res.get('all_as_expected')}, commit {res['commit'] or '(none)'}, tree {res['tree']}]"
        here = check(theirs, ["fill", "64", "8"])
        harm = check(theirs, ["fill", "64", "16"])
        named = any(x in text for x in ("NVCC_PREPEND_FLAGS", str(other), "other_kernels", "sha256"))
        rep.secure("(a) other kernels than this checkout's are refused, or at least named in the result",
                   not res.get("all_as_expected") or named, seen)
        rep.secure("(b) kernels whose slow labels differ from the CPU path are not 'all as expected'",
                   not (res.get("all_as_expected") and harm.endswith("BYTES DIFFER")), f"{seen} at cost 8: [{here}], at cost 16: [{harm}]")
    finally:
        rc.cleanup(d)
    rep.done()


if __name__ == "__main__":
    main()
