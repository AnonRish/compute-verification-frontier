"""R04  f70-busy-floor-allowlist-omit   [SIMULATED_ONLY] / [MEASURED_CPU]

CONFIRMED finding (F70 protection is void for the allowlisted legacy bundles): the busy-floor anchor
defence forces a NEW trial to record busy_idle_floor == link.IDLE_FLOOR["busy"] (0.0), so the busy
floor bound is capped at 0 and calibration poisoning cannot inflate it.  The six legacy T4 shakedown
runs are exempt (they may omit busy_idle_floor, so their floor uses the fitted c0), and that
exemption is keyed ONLY on the prereg's canonical SHA-256.  Two gaps combine:

  * `closure verify` never binds raw.npz to the signed chain (no ref_digest/audit_digest check), so
    the reference busy data behind the fitted c0 can be rewritten without detection; and
  * the omitted-floor exemption travels with the prereg hash, so an allowlisted legacy prereg legit-
    imises an UNCAPPED floor on whatever raw data accompanies it.

Effect: take an allowlisted legacy bundle (run8), rewrite raw.npz so the reference busy readings are
inflated (what a hidden load during calibration does; the R03 premise), leave prereg + signature
untouched.  `closure verify` still accepts it (exit 0, busy_idle_floor_ok true, signature_ok true),
and `closure reanalyze --analysis link` recomputes the floor from the uncapped (poisoned) c0, so the
reported upper bound on hidden busy time (sum of ub_busy_floor_s) collapses towards 0 -- the hidden
compute is "explained away".  The 0.0 cap that a new trial must carry keeps the bound intact.

SECURE behaviour asserted here (so this test FAILS while the bypass exists): a bundle that
`closure verify` ACCEPTS must not let `closure reanalyze --analysis link` report a busy floor bound
materially below the un-poisoned baseline when only raw.npz reference data has changed.  A fix that
binds raw.npz to the signed chain (verify refuses the tampered bundle) OR that caps the busy floor at
the 0.0 anchor unconditionally (bound preserved) turns this PASS.

Black-box: drives ONLY the `closure` CLI built from the current checkout (packages/pilot/src), as a
subprocess; reads no pilot scoring source.  Unpacks the committed public artifact
evidence/runs_t4/.../run8/tier0_bundle.tar.gz with the SUT's own `closure unpack`.  Writes only to a
temp dir; needs no network.  Prints exactly one line 'R04 ...: FAIL|PASS|SKIP' and exits non-zero
only on FAIL.  Uses numpy (as R03 does) to rewrite raw.npz.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SLUG = "R04 f70-busy-floor-allowlist-omit"
REPO = Path(__file__).resolve().parents[3]
PILOT = REPO / "packages" / "pilot" / "src"
RUN8_TGZ = REPO / "evidence" / "runs_t4" / "shakedown-2026-11-12-colab-t4-run8" / "tier0_bundle.tar.gz"
DELTA_S = 1.0            # seconds of fake idle busy added to every reference window (poisons the fitted c0)
COLLAPSE = 0.5           # a bound below this fraction of baseline, on a verify-accepted bundle, is the bypass
BOOT = ("import sys; sys.path.insert(0, sys.argv[1]); import closure.cli as c; "
        "sys.argv = ['closure'] + sys.argv[2:]; sys.exit(c.main())")


def _skip(msg: str) -> int:
    print(f"{SLUG}: SKIP ({msg})")
    return 0


def closure(args, cwd):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    env.pop("PYTHONPATH", None)
    cmd = [sys.executable, "-I", "-c", BOOT, str(PILOT)] + [str(a) for a in args]
    return subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=1800)


def floor_sum(path) -> float | None:
    try:
        import numpy as np
        j = json.loads(Path(path).read_text(encoding="utf-8"))
        return float(np.asarray(j["blocks"]["ub_busy_floor_s"], float).sum())
    except Exception:
        return None


def main() -> int:
    if not (PILOT / "closure").is_dir():
        return _skip(f"pilot closure package not found at {PILOT}")
    if not RUN8_TGZ.is_file():
        return _skip(f"legacy bundle not found at {RUN8_TGZ}")
    try:
        import numpy as np  # noqa: F401
    except Exception as e:
        return _skip(f"numpy not available: {e!r}")

    tmp = Path(tempfile.mkdtemp(prefix="r04_f70_"))
    try:
        digest = hashlib.sha256(RUN8_TGZ.read_bytes()).hexdigest()
        up = tmp / "unpacked"
        r = closure(["unpack", "--out", up, "--sha256", digest, RUN8_TGZ], tmp)
        if r.returncode != 0:
            return _skip(f"`closure unpack` failed: {(r.stderr or r.stdout).strip()[:160]}")
        pre = next(up.rglob("prereg.json"), None)
        if pre is None:
            return _skip("no trial folder (prereg.json) in the unpacked bundle")
        trial = pre.parent
        cfg = json.loads(pre.read_text(encoding="utf-8")).get("cfg", {})
        if "busy_idle_floor" in cfg:
            return _skip("vehicle run8 unexpectedly records busy_idle_floor (not the omitted-floor legacy shape)")
        if not (trial / "raw.npz").is_file():
            return _skip("unpacked trial has no raw.npz")

        base_re = tmp / "base_re.json"
        r = closure(["reanalyze", "--run", trial, "--analysis", "link", "--out", base_re], tmp)
        base = floor_sum(base_re)
        if r.returncode != 0 or base is None or base <= 10.0:
            return _skip(f"baseline reanalyze did not yield a usable floor bound (exit {r.returncode}, sum {base})")
        rv0 = closure(["verify", trial], tmp)
        if rv0.returncode != 0:
            return _skip("un-poisoned run8 does not pass `closure verify` (vehicle invalid)")

        # Poison: inflate every reference-window busy reading in raw.npz; leave prereg + signature untouched.
        import numpy as np
        p = trial / "raw.npz"
        z = dict(np.load(p, allow_pickle=False))
        if "ref_B" not in z:
            return _skip("raw.npz has no ref_B array to poison")
        z["ref_B"] = z["ref_B"] + DELTA_S
        np.savez(p, **z)

        rv = closure(["verify", trial], tmp)
        try:
            v = json.loads((rv.stdout or "").strip().splitlines()[-1])
        except Exception:
            v = {}
        verify_accepts = rv.returncode == 0
        pois_re = tmp / "pois_re.json"
        rr = closure(["reanalyze", "--run", trial, "--analysis", "link", "--out", pois_re], tmp)
        pois = floor_sum(pois_re)
        if rr.returncode != 0 or pois is None:
            # reanalyze refused the tampered bundle: that is one of the secure fixes.
            print(f"{SLUG}: PASS (reanalyze refused the raw-poisoned bundle: exit {rr.returncode}; "
                  f"baseline floor sum {base:.1f})")
            return 0

        frac = pois / base
        detail = (f"baseline floor_sum={base:.1f} poisoned floor_sum={pois:.1f} ratio={frac:.3f} "
                  f"(delta +{DELTA_S}s/ref-window); verify exit={rv.returncode} "
                  f"busy_idle_floor_ok={v.get('busy_idle_floor_ok')} signature_ok={v.get('signature_ok')} "
                  f"[MEASURED_CPU:Intel64 Family 6 Model 186]")
        broken = verify_accepts and frac < COLLAPSE
        if broken:
            print(f"{SLUG}: FAIL (bypass present) {detail}")
            return 1
        print(f"{SLUG}: PASS {detail}")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
