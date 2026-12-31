"""Black-box probe of auditor_triage whitelist: learn schema from errors."""
import sys, os, json, subprocess, tempfile
sys.stdout.reconfigure(encoding="utf-8")
ROOT = str(__import__('pathlib').Path(__file__).resolve().parents[4])
AUD = os.path.join(ROOT, "benchmarks", "verifier_challenge", "auditor_triage.py")
SCRATCH = str(__import__('pathlib').Path(__import__('tempfile').gettempdir()) / 'cvf_rt18'); os.makedirs(SCRATCH, exist_ok=True)

def wf(obj):
    fd, path = tempfile.mkstemp(suffix=".json", dir=SCRATCH); os.close(fd)
    with open(path, "w", encoding="utf-8", newline="") as f:
        json.dump(obj, f)
    return path

def run_whitelist(ledger, whitelist, threshold=None, lag=None):
    lp, wp = wf(ledger), wf(whitelist)
    jo = os.path.join(SCRATCH, "aud_out.json")
    args = [sys.executable, "-I", AUD, "whitelist", "--ledger", lp, "--whitelist", wp, "--json", jo]
    if threshold is not None: args += ["--threshold", str(threshold)]
    if lag is not None: args += ["--lag-days", str(lag)]
    r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    out = None
    if os.path.exists(jo):
        try: out = json.load(open(jo, encoding="utf-8"))
        except Exception: out = "<unreadable>"
        os.remove(jo)
    os.remove(lp); os.remove(wp)
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip(), out

if __name__ == "__main__":
    # minimal trial to learn schema
    ledger = {"metered": {"period_start": "2026-06-01T00:00:00Z", "gpu_seconds": 1000.0, "peak_flops": 1e15},
              "jobs": [{"model_commitment": "modelA", "verdict": "accept",
                        "evidence_sha256": "a"*64, "gpu_seconds": 950.0}]}
    whitelist = {"commitments": {"modelA": {"admitted_by": "2026-01-01T00:00:00Z", "admission_sha256": "b"*64}}}
    code, out, err, j = run_whitelist(ledger, whitelist, threshold=0.90)
    print("exit", code)
    print("STDOUT", out)
    print("STDERR", err[:800])
    print("JSON", json.dumps(j, indent=1)[:1500] if j else None)
