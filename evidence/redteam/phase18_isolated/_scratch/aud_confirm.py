"""Confirm auditor_triage analysis with CORRECT schema (verification.kind required).
WHITE-BOX: schema learned from source."""
import sys, os, json, subprocess, tempfile
sys.stdout.reconfigure(encoding="utf-8")
ROOT = str(__import__('pathlib').Path(__file__).resolve().parents[4])
AUD = os.path.join(ROOT, "benchmarks", "verifier_challenge", "auditor_triage.py")
SCRATCH = str(__import__('pathlib').Path(__import__('tempfile').gettempdir()) / 'cvf_rt18'); os.makedirs(SCRATCH, exist_ok=True)
C1 = "sha256:" + "c" * 64
def wf(obj):
    fd, p = tempfile.mkstemp(suffix=".json", dir=SCRATCH); os.close(fd)
    open(p, "w", encoding="utf-8", newline="").write(json.dumps(obj)); return p
def run(jobs, wl=None, lag=None, metered=1000.0, ps="2026-06-01T00:00:00Z", thr=0.90):
    if wl is None:
        wl = {"commitments": {C1: {"admitted_by": "2026-01-01T00:00:00Z", "admission_sha256": "d" * 64}}}
    ledger = {"metered": {"period_start": ps, "gpu_seconds": metered, "source": "dc-bus"}, "jobs": jobs}
    lp, wp = wf(ledger), wf(wl); jo = os.path.join(SCRATCH, "oq.json")
    args = [sys.executable, "-I", AUD, "whitelist", "--ledger", lp, "--whitelist", wp, "--threshold", str(thr), "--json", jo]
    if lag is not None: args += ["--lag-days", str(lag)]
    r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    out = json.load(open(jo, encoding="utf-8")) if os.path.exists(jo) else None
    return r.returncode, out
def jb(jid, gpu, c=C1, kind="inference-proof", verdict="accept", ev=None):
    if ev is None: ev = (("%064x" % (hash(jid) & ((1 << 256) - 1))))
    return {"job_id": jid, "model_commitment": c, "gpu_seconds": gpu,
            "verification": {"kind": kind, "verdict": verdict, "evidence_sha256": ev}}
def show(tag, code, out, expect):
    st = out.get("status"); vs = out.get("verified_share"); pr = out.get("problems")
    flag = ""
    if expect == "PASS" and st != "PASS": flag = "  (could not PASS)"
    if expect == "FAIL" and st == "PASS": flag = "  <<< PASS when should FAIL"
    if vs is not None and vs > 1.0 and st == "PASS": flag += "  <<< verified_share > 100% and PASS"
    print(f"{tag:44s} exit={code} status={st} share={vs} problems={pr}{flag}")

print("=== legit PASS ===")
show("one verified job 950/1000", *run([jb("j1", 950.0)]), expect="PASS")

print("\n=== verified_share > 100% within 2% declared slack ===")
show("one verified job 1015/1000", *run([jb("j1", 1015.0)]), expect="FAIL")
show("one verified job 1020/1000 (==1.02)", *run([jb("j1", 1020.0)]), expect="FAIL")
show("one verified job 1021/1000 (>1.02)", *run([jb("j1", 1021.0)]), expect="FAIL")

print("\n=== lag edges with genuinely-verified job (whitelist honest) ===")
WL_OLD = {"commitments": {C1: {"admitted_by": "2025-11-01T00:00:00Z", "admission_sha256": "d"*64}}}
show("lag90 admitted 2025-11-01 (old)", *run([jb("j1", 950.0)], wl=WL_OLD, lag=90), expect="PASS")
WL_YOUNG = {"commitments": {C1: {"admitted_by": "2026-05-22T00:00:00Z", "admission_sha256": "d"*64}}}
show("lag90 admitted 2026-05-22 (young)", *run([jb("j1", 950.0)], wl=WL_YOUNG, lag=90), expect="FAIL")
WL_EXACT = {"commitments": {C1: {"admitted_by": "2026-03-03T00:00:00Z", "admission_sha256": "d"*64}}}
show("lag90 admitted exactly 90d before", *run([jb("j1", 950.0)], wl=WL_EXACT, lag=90), expect="PASS")
WL_NOADM = {"commitments": {C1: {"admission_sha256": "d"*64}}}
show("lag90 admitted_by MISSING (auditor file mistake)", *run([jb("j1", 950.0)], wl=WL_NOADM, lag=90), expect="FAIL")
WL_BADSHA = {"commitments": {C1: {"admitted_by": "2025-11-01T00:00:00Z", "admission_sha256": "notpinned"}}}
show("lag90 admission_sha256 malformed", *run([jb("j1", 950.0)], wl=WL_BADSHA, lag=90), expect="FAIL")

print("\n=== non-dict verification (robustness) ===")
code, out = run([{"job_id": "j1", "model_commitment": C1, "gpu_seconds": 950.0, "verification": "accept"}])
print("verification=string ->", "crash" if out is None else out.get("status"), "exit", code)
