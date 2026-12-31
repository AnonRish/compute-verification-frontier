import sys, os, json, subprocess, tempfile
sys.stdout.reconfigure(encoding="utf-8")
ROOT = str(__import__('pathlib').Path(__file__).resolve().parents[4])
AUD = os.path.join(ROOT, "benchmarks", "verifier_challenge", "auditor_triage.py")
SCRATCH = str(__import__('pathlib').Path(__import__('tempfile').gettempdir()) / 'cvf_rt18'); os.makedirs(SCRATCH, exist_ok=True)
C1 = "sha256:" + "c" * 64
def wf(obj):
    fd, p = tempfile.mkstemp(suffix=".json", dir=SCRATCH); os.close(fd)
    open(p, "w", encoding="utf-8", newline="").write(json.dumps(obj)); return p
def run(job):
    ledger = {"metered": {"period_start": "2026-06-01T00:00:00Z", "gpu_seconds": 1000.0, "source": "dc-bus"}, "jobs": [job]}
    whitelist = {"commitments": {C1: {"admitted_by": "2026-01-01T00:00:00Z", "admission_sha256": "d" * 64}}}
    lp, wp = wf(ledger), wf(whitelist); jo = os.path.join(SCRATCH, "op.json")
    subprocess.run([sys.executable, "-I", AUD, "whitelist", "--ledger", lp, "--whitelist", wp, "--threshold", "0.90", "--json", jo], capture_output=True, text=True)
    out = json.load(open(jo, encoding="utf-8"))
    return out.get("verified_gpu_s"), out.get("unverified_by_reason"), out.get("status")
base = {"job_id": "j1", "model_commitment": C1, "gpu_seconds": 950.0}
variants = {
 "top evidence_sha256 + nested verdict": {**base, "evidence_sha256": "e"*64, "verification": {"verdict": "accept"}},
 "nested verdict+evidence_sha256": {**base, "verification": {"verdict": "accept", "evidence_sha256": "e"*64}},
 "nested verdict+evidence": {**base, "verification": {"verdict": "accept", "evidence": "e"*64}},
 "nested verdict+evidence_pin": {**base, "verification": {"verdict": "accept", "evidence_pin": "e"*64}},
 "nested verdict+pin": {**base, "verification": {"verdict": "accept", "pin": "e"*64}},
 "nested verdict+sha256": {**base, "verification": {"verdict": "accept", "sha256": "e"*64}},
 "nested verdict+evidence_sha256 prefixed": {**base, "verification": {"verdict": "accept", "evidence_sha256": "sha256:"+"e"*64}},
}
for name, job in variants.items():
    v, reason, st = run(job)
    print(f"{name:42s} verified={v} status={st} reason={reason}")
