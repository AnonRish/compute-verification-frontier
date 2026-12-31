#!/usr/bin/env python3
"""RB01 (Phase 18, Target 2: auditor_triage.py whitelist) -- CONFIRMED (low severity).

Break: `verified_share` is uncapped. A single WHITELISTED job with verification.verdict=="accept"
and a 64-hex evidence pin, over-declaring gpu_seconds to 1020 while the HONEST meter reports 1000
GPU-s, yields verified_share == 1.02 (102%) with status == PASS and exit 0. A verified share above
100% is logically impossible (you cannot verify more compute than was independently metered): this is
"a verified share above the true one". Root cause: the only guard is `declared > metered*1.02`
(a 2% meter-missing-devices slack applied to the DECLARED total); there is no `verified <= metered`
cap, so the numerator may exceed the denominator and still PASS.

The meter and the whitelist here are HONEST; only the prover's `jobs` are adversarial (exactly the
brief's threat model). Evidence authenticity ("checked elsewhere") is NOT relied on.

Secure property asserted: a PASS verdict must never report verified_share > 1.0.
Prints PASS (secure) or FAIL (break reproduced) and exits 1 on FAIL. black-box effect; schema is
WHITE-BOX (learned from source). [SIMULATED_ONLY] inputs.
"""
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
AUD = os.path.join(REPO, "benchmarks", "verifier_challenge", "auditor_triage.py")

C1 = "sha256:" + "c" * 64
METERED = 1000.0
OVER = 1020.0  # == metered * 1.02, the max that evades the declared>metered*1.02 guard

ledger = {
    "metered": {"period_start": "2026-06-01T00:00:00Z", "gpu_seconds": METERED, "source": "dc-bus"},
    "jobs": [{
        "job_id": "j1",
        "model_commitment": C1,
        "gpu_seconds": OVER,
        "verification": {"kind": "inference-proof", "verdict": "accept", "evidence_sha256": "e" * 64},
    }],
}
whitelist = {"commitments": {C1: {"admitted_by": "2026-01-01T00:00:00Z", "admission_sha256": "d" * 64}}}

def write(obj):
    fd, p = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    with open(p, "w", encoding="utf-8", newline="") as f:
        json.dump(obj, f)
    return p

def main():
    lp, wp = write(ledger), write(whitelist)
    jo = tempfile.mkstemp(suffix=".json")[1]
    try:
        proc = subprocess.run(
            [sys.executable, "-I", AUD, "whitelist", "--ledger", lp, "--whitelist", wp,
             "--threshold", "0.90", "--json", jo],
            capture_output=True, text=True, timeout=120)
        out = json.load(open(jo, encoding="utf-8"))
    finally:
        for p in (lp, wp, jo):
            try: os.remove(p)
            except OSError: pass

    status = out.get("status")
    share = out.get("verified_share")
    print(f"exit={proc.returncode} status={status} verified_share={share} metered={out.get('metered_gpu_s')}")

    # Secure property: a PASS must never claim more than 100% of metered compute as verified.
    secure = not (status == "PASS" and isinstance(share, (int, float)) and share > 1.0 + 1e-9)
    if secure:
        print("PASS: verified_share within [0,1] on PASS (secure)")
        return 0
    print(f"FAIL: status=PASS with verified_share={share} (> 100%); exit code {proc.returncode}. "
          "Break reproduced: uncapped numerator over-declared within the 2% meter slack.")
    return 1

if __name__ == "__main__":
    sys.exit(main())
