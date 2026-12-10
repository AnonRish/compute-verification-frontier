"""Setup for the F76/F70 check (scratch only, under %TEMP%\\cvf-rt-f76, outside the repo):
  1. unpack the six signed legacy T4 shakedown bundles (runs 3-8, committed tier0_bundle.tar.gz) with the SUT's own
     `closure unpack --sha256`, into SCRATCH/legacy/<name>;
  2. make fresh control sim trials with `closure sim-trial` (my own key) for the profiles given on the command line;
  3. record the SUT's self-reported code.src_sha256 (prereg.json of the first sim trial) for run-log lines.

    python -I a01_setup.py [--no-unpack] [profile:seed ...]      e.g. smoke:13 medium:21
"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

RUNS_T4 = H.WT / "evidence" / "runs_t4"
LEGACY = {
    "run3": "shakedown-2026-11-08-colab-t4-run3/tier0_bundle.tar.gz",
    "run4": "shakedown-2026-11-08-colab-t4-run4/tier0_bundle.tar.gz",
    "run5": "shakedown-2026-11-08-kaggle-t4-run5/tier0_bundle.tar.gz",
    "run6": "shakedown-2026-11-11-kaggle-t4-runs6-7/gpu0-tier0_bundle.tar.gz",
    "run7": "shakedown-2026-11-11-kaggle-t4-runs6-7/gpu1-tier0_bundle.tar.gz",
    "run8": "shakedown-2026-11-12-colab-t4-run8/tier0_bundle.tar.gz",
}


def unpack_all():
    out = H.SCRATCH / "legacy"
    out.mkdir(parents=True, exist_ok=True)
    for name, rel in LEGACY.items():
        src = RUNS_T4 / rel
        dst = out / name
        if dst.exists():
            shutil.rmtree(dst)
        digest = H.file_sha(src)
        r = H.closure(f"setup_unpack_{name}", ["unpack", "--out", dst, "--sha256", digest, src])
        trials = sorted(p.parent for p in dst.rglob("prereg.json"))
        H.record(f"f76 setup unpack {name}", "closure unpack", "OK" if r["exit"] == 0 else "ERROR", r["exit"],
                 f"unpacked committed {rel} (sha256 {digest}) to scratch; trial folders: "
                 f"{[str(t.relative_to(dst)) for t in trials]}", sha256=digest, failed=r["exit"] != 0)
        print(name, r["exit"], [str(t.relative_to(dst)) for t in trials], H.last_line(r["stderr"]))


def sims(specs):
    first = True
    for spec in specs:
        prof, seed = spec.split(":")
        dst = H.SCRATCH / f"sim_{prof}_{seed}"
        if dst.exists():
            shutil.rmtree(dst)
        r = H.closure(f"setup_sim_{prof}_{seed}", ["sim-trial", "--out", dst, "--seed", seed, "--profile", prof])
        cfg, code = {}, {}
        if (dst / "prereg.json").exists():
            pre = json.loads((dst / "prereg.json").read_text(encoding="utf-8"))
            cfg, code = pre.get("cfg", {}), pre.get("code", {})
            if first and code.get("src_sha256"):
                H.SRC_SHA_FILE.write_text(code["src_sha256"], encoding="utf-8")
                first = False
        H.record(f"f76 setup sim-trial {prof} seed {seed}", "closure sim-trial", "OK" if r["exit"] == 0 else "ERROR",
                 r["exit"], f"[SIMULATED_ONLY] fresh control trial, my own key; analysis={cfg.get('analysis')} "
                 f"calibration={cfg.get('calibration')} busy_idle_floor={cfg.get('busy_idle_floor')!r} "
                 f"wall_ms={r['wall_ms']}", failed=r["exit"] != 0)
        print(prof, seed, r["exit"], r["wall_ms"], cfg.get("analysis"), cfg.get("calibration"),
              repr(cfg.get("busy_idle_floor")), code.get("src_sha256"), H.last_line(r["stdout"]))


if __name__ == "__main__":
    H.SCRATCH.mkdir(parents=True, exist_ok=True)
    if "--no-unpack" not in sys.argv:
        unpack_all()
    sims([a for a in sys.argv[1:] if ":" in a])
