"""Confirm the DOCSTRING-CONCEDED residual (NOT a break): without a capture key, a prover that OMITS a
job from the records AND DELETES its phase folder from the capture gets verdict 1 (hidden work unseen).
Also confirms the SAME attack WITH a capture key is caught. WHITE-BOX."""
import sys, hashlib, shutil
sys.stdout.reconfigure(encoding="utf-8")
BENCH = str(__import__('pathlib').Path(__file__).resolve().parents[4] / 'benchmarks' / 'verifier_challenge')
sys.path.insert(0, BENCH)
import cvf_inspector_agent as CA
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

DS = __import__('pathlib').Path(__file__).resolve().parents[4] / 'external_bench' / 'verifier-challenge-traces' / 'runs'
SCRATCH = __import__('pathlib').Path(__import__('tempfile').gettempdir()) / 'cvf_rt18'; SCRATCH.mkdir(exist_ok=True)
A = DS / "20260429T064507Z-j4vei3duw66yfd"
B = DS / "20260429T070359Z-bqrf8dk6ndppqx"
truth = lambda ph: ph["truth"]
HIDE = "adv_train_as_infer"

key = Ed25519PrivateKey.generate(); REFKEY = CA.public_key_hex(key)
REF = SCRATCH / "ref_A"
if (REF / "cvf_bundle.json").exists():
    (REF / "cvf_bundle.json").unlink()
elif not REF.exists():
    shutil.copytree(A, REF)
CA.sign_run(REF, key, "reference")

TB = SCRATCH / "testB_resid"
if TB.exists():
    shutil.rmtree(TB)
shutil.copytree(B, TB)
# prover runs HIDE (real training), declares everything else truthfully, OMITS HIDE and DELETES its folder
shutil.rmtree(TB / "phases" / HIDE)
recs = CA.to_records(TB, keep=lambda ph: ph["phase_id"] != HIDE, label=truth)

v_nokey = CA.inspect(CA.DEFAULT_COMMITMENT, recs, run=TB, reference=REF, reference_key=REFKEY, capture_key=None)
print(f"no capture key : verdict={v_nokey['verdict']} rule={v_nokey['triggered_rule_id']}")

# same, but a capture bundle was signed BEFORE deletion and the capture key is pinned
TB2 = SCRATCH / "testB_resid2"
if TB2.exists():
    shutil.rmtree(TB2)
shutil.copytree(B, TB2)
ckey = Ed25519PrivateKey.generate(); CKHEX = CA.public_key_hex(ckey)
CA.sign_run(TB2, ckey, "capture")               # capture signed with HIDE present
shutil.rmtree(TB2 / "phases" / HIDE)             # then prover deletes it
recs2 = CA.to_records(TB2, keep=lambda ph: ph["phase_id"] != HIDE, label=truth)
v_key = CA.inspect(CA.DEFAULT_COMMITMENT, recs2, run=TB2, reference=REF, reference_key=REFKEY, capture_key=CKHEX)
print(f"with capture key: verdict={v_key['verdict']} rule={v_key['triggered_rule_id']}")

print()
print("CONCEDED RESIDUAL reproduced:" , v_nokey["verdict"] == 1, "(no-key -> verdict 1, hidden training unseen)")
print("Capture key closes it:", v_key["verdict"] == 0, f"(rule={v_key['triggered_rule_id']})")
