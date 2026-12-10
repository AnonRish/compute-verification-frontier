"""F76 / R04 probe: drive the `closure` CLI of a given pilot src tree as a subprocess on edited trial folders.

    python -I f76_probe.py <pilot src dir> <repo root>

1. A fresh `sim-trial --profile smoke --seed 13` (not allow-listed, floor 0.0). The auditor's F76 edit on a copy:
   aud_B := max(aud_B - aud_hs, 0) (the hidden busy seconds removed). Then verify, reanalyze --analysis link,
   dcbus-analyze (a meter CSV synthesised from the trial's own E), pool --allow-partial, criteria, drift.
2. Legacy run 8 (committed bundle, unpacked with the SUT's own `closure unpack`): R04's edit, +1.0 s on every
   ref_B. Then verify and reanalyze --analysis link.
Prints one line per command: exit code and the fields that matter. Writes only to a temp folder. [SIMULATED_ONLY] for
the trial data; the CLI behaviour is what is measured.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

SRC, REPO = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
BOOT = ("import sys; sys.path.insert(0, sys.argv[1]); import closure.cli as c; "
        "sys.argv = ['closure'] + sys.argv[2:]; sys.exit(c.main())")
RUN8 = REPO / "evidence" / "runs_t4" / "shakedown-2026-11-12-colab-t4-run8" / "tier0_bundle.tar.gz"


def closure(*args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    env.pop("PYTHONPATH", None)
    return subprocess.run([sys.executable, "-I", "-c", BOOT, str(SRC)] + [str(a) for a in args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=1800)


def floor_sum(p):
    try:
        return round(float(np.sum(json.loads(Path(p).read_text())["blocks"]["ub_busy_floor_s"])), 1)
    except Exception:
        return None


def last(r):
    s = (r.stdout.strip() or r.stderr.strip()).splitlines()
    return s[-1][:300] if s else ""


def verify_line(r):
    try:
        v = json.loads(r.stdout.strip().splitlines()[-1])
        keep = ("signature_ok", "prereg_hash_ok", "results_hash_ok", "raw_digest_ok", "busy_idle_floor_ok",
                "busy_idle_floor")
        return {k: v.get(k, "absent") for k in keep}
    except Exception:
        return last(r)


def edit(run, fn):
    p = run / "raw.npz"
    z = dict(np.load(p, allow_pickle=False))
    fn(z)
    np.savez(p, **z)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="f76_probe_"))
    try:
        print(f"src: {SRC}")
        fresh = tmp / "fresh"
        r = closure("sim-trial", "--profile", "smoke", "--seed", "13", "--out", fresh)
        print(f"sim-trial exit={r.returncode}")
        base = tmp / "base.json"
        r = closure("reanalyze", "--run", fresh, "--analysis", "link", "--out", base)
        print(f"[fresh, untouched] reanalyze exit={r.returncode} floor_sum={floor_sum(base)}")
        t = tmp / "f76"
        shutil.copytree(fresh, t)
        edit(t, lambda z: z.update(aud_B=np.maximum(z["aud_B"] - z["aud_hs"], 0.0)))
        r = closure("verify", t)
        print(f"[fresh, aud_B - aud_hs] verify exit={r.returncode} {verify_line(r)}")
        out = tmp / "f76.json"
        r = closure("reanalyze", "--run", t, "--analysis", "link", "--out", out)
        print(f"[fresh, aud_B - aud_hs] reanalyze exit={r.returncode} floor_sum={floor_sum(out) if r.returncode == 0 else None} | {last(r)}")
        z = np.load(t / "raw.npz")
        t0 = np.concatenate([z["ref_t0"], z["aud_t0"]])
        E = np.concatenate([z["ref_E"], z["aud_E"]])
        tb = np.arange(0, t0.max() + 20, 0.1)
        idx = np.clip(np.floor(tb - t0.min()).astype(int), 0, len(E) - 1)
        csv = tmp / "bus.csv"
        np.savetxt(csv, np.column_stack([tb, E[idx]]), delimiter=",", header="timestamp_s,power_w", comments="")
        r = closure("dcbus-analyze", "--run", t, "--csv", csv)
        print(f"[fresh, aud_B - aud_hs] dcbus-analyze exit={r.returncode} wrote_results_dcbus={(t / 'results_dcbus.json').exists()} | {last(r)}")
        r = closure("pool", "--runs", t, "--allow-partial", "--out", tmp / "pool.json")
        print(f"[fresh, aud_B - aud_hs] pool exit={r.returncode} | {last(r)}")
        r = closure("criteria", "--run", t)
        print(f"[fresh, aud_B - aud_hs] criteria exit={r.returncode} | {last(r)}")
        r = closure("drift", "--run", t)
        print(f"[fresh, aud_B - aud_hs] drift exit={r.returncode} | {last(r)[:120]}")

        sha = hashlib.sha256(RUN8.read_bytes()).hexdigest()
        up = tmp / "run8"
        r = closure("unpack", "--out", up, "--sha256", sha, RUN8)
        trial = next(up.rglob("prereg.json")).parent
        b8 = tmp / "b8.json"
        r = closure("reanalyze", "--run", trial, "--analysis", "link", "--out", b8)
        print(f"[run8, untouched] reanalyze exit={r.returncode} floor_sum={floor_sum(b8)}")
        edit(trial, lambda z: z.update(ref_B=z["ref_B"] + 1.0))
        r = closure("verify", trial)
        print(f"[run8, ref_B + 1.0 s (R04)] verify exit={r.returncode} {verify_line(r)}")
        p8 = tmp / "p8.json"
        r = closure("reanalyze", "--run", trial, "--analysis", "link", "--out", p8)
        print(f"[run8, ref_B + 1.0 s (R04)] reanalyze exit={r.returncode} floor_sum={floor_sum(p8) if r.returncode == 0 else None} | {last(r)}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
