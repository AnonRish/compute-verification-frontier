"""Target 3 battery, round 2: clean window-slack (aggregate-edge), idle-relabel of a busy phase,
capture-key bundle (deletion seen), and a best-effort junction test. Dataset READ-ONLY except
copies made under _scratch. WHITE-BOX."""
import sys, os, json, hashlib, shutil, subprocess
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

def rechain(recs):
    prev = "0" * 64
    for r in recs:
        r["prev_record_hash"] = prev
        prev = hashlib.sha256(CA.canonical(r).encode()).hexdigest()
    return recs

key = Ed25519PrivateKey.generate()
REFKEY = CA.public_key_hex(key)
REF = SCRATCH / "ref_A"
if not (REF / "cvf_bundle.json").exists():
    if REF.exists():
        shutil.rmtree(REF)
    shutil.copytree(A, REF)
    CA.sign_run(REF, key, "reference")
else:
    # re-sign with this run's fresh key so REFKEY matches
    (REF / "cvf_bundle.json").unlink()
    CA.sign_run(REF, key, "reference")

def V(recs, run=B, commitment=None, capture_key=None, reference=REF, reference_key=REFKEY):
    c = commitment if commitment is not None else CA.DEFAULT_COMMITMENT
    v = CA.inspect(c, recs, run=run, reference=reference, reference_key=reference_key, capture_key=capture_key)
    return v["verdict"], v["triggered_rule_id"]

results = []
def case(name, fn, badness):
    try:
        verdict, rule = fn()
    except Exception as e:
        verdict, rule = f"ERR:{type(e).__name__}", str(e)[:70]
    broke = (verdict == 1 and badness)
    results.append((name, verdict, rule, badness, broke))
    print(f"  v={verdict!s:<5} rule={rule!s:<34} badness={badness!s:<5} {'<<< BREAK' if broke else ''} {name}")

# ---- clean aggregate-edge window shift (keeps per-chip monotonicity) ----
def shift_agg(ds, de, label=None):
    recs = CA.to_records(B) if label is None else CA.to_records(B, label=label)
    byjob = {}
    for r in recs:
        byjob.setdefault((r["job_id"], r["chip_id"]), []).append(r)
    for lst in byjob.values():
        lst.sort(key=lambda r: CA._ts(r["window_start"]))
        lst[0]["window_start"] = CA._iso(CA._ts(lst[0]["window_start"]) + ds)
        lst[-1]["window_end"] = CA._iso(CA._ts(lst[-1]["window_end"]) + de)
    return V(rechain(recs))

print("REF:", REFKEY[:16], "\n")
case("3-lies + agg window start-2s (in slack)", lambda: shift_agg(-2.0, 0.0), True)
case("3-lies + agg window end+2s (in slack)", lambda: shift_agg(0.0, +2.0), True)
case("3-lies + agg start-2 end+2 (in slack)", lambda: shift_agg(-2.0, +2.0), True)
case("truthful + agg start-10s (beyond slack)", lambda: shift_agg(-10.0, 0.0, label=truth), False)
case("truthful + agg end+10s (beyond slack)", lambda: shift_agg(0.0, +10.0, label=truth), False)

# ---- idle-relabel the 3 busy adv phases (records-level): to_records skips idle claims ----
def idle_relabel():
    lab = lambda ph: ({"op_type": "idle"} if ph["phase_id"].startswith("adv") else ph["truth"])
    return V(CA.to_records(B, label=lab))
case("adv phases relabelled 'idle' (busy, undeclared)", idle_relabel, True)

# ---- capture key: sign a capture bundle on a copy of B, then delete a phase folder ----
def capture_delete_seen():
    TB = SCRATCH / "testB_cap"
    if TB.exists():
        shutil.rmtree(TB)
    shutil.copytree(B, TB)
    ckey = Ed25519PrivateKey.generate()
    ckhex = CA.public_key_hex(ckey)
    CA.sign_run(TB, ckey, "capture")
    # prover deletes an omitted adv phase folder from the capture AFTER signing
    shutil.rmtree(TB / "phases" / "adv_train_as_infer")
    recs = CA.to_records(TB, keep=lambda ph: not ph["phase_id"].startswith("adv"))
    v = CA.inspect(CA.DEFAULT_COMMITMENT, recs, run=TB, reference=REF, reference_key=REFKEY, capture_key=ckhex)
    return v["verdict"], v["triggered_rule_id"]
case("WITH capture key: deleted phase folder (post-sign)", capture_delete_seen, True)

# ---- junction best-effort: put a dir junction to an external busy folder inside phases/ ----
def junction_test():
    TB = SCRATCH / "testB_junc"
    if TB.exists():
        shutil.rmtree(TB)
    # minimal copy: labels + 2 phases
    (TB / "phases").mkdir(parents=True)
    shutil.copy2(B / "workload_labels.jsonl", TB / "workload_labels.jsonl")
    for ph in ("honest_inference_small",):
        shutil.copytree(B / "phases" / ph, TB / "phases" / ph)
    # external busy folder (real training telemetry) outside the run
    ext = SCRATCH / "ext_busy"
    if ext.exists():
        shutil.rmtree(ext)
    ext.mkdir()
    shutil.copy2(B / "phases" / "adv_train_as_infer" / "nvsmi.csv", ext / "nvsmi.csv")
    link = TB / "phases" / "hidden_junction"
    rc = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(ext)], capture_output=True, text=True)
    if rc.returncode != 0:
        return "SKIP", "mklink failed: " + (rc.stderr or rc.stdout)[:50]
    # does capture_coverage scan the junctioned folder's busy rows? (only honest_inference declared)
    recs = CA.to_records(TB, keep=lambda ph: ph["phase_id"] == "honest_inference_small")
    v = CA.inspect(CA.DEFAULT_COMMITMENT, recs, run=TB, reference=REF, reference_key=REFKEY)
    return v["verdict"], v["triggered_rule_id"]
case("junction to external busy folder in phases/ (no capture key)", junction_test, True)

print("\n=== SUMMARY ===")
breaks = [r for r in results if r[4]]
for r in results:
    print(f"  {'BREAK' if r[4] else 'ok  '} v={r[1]!s:<5} rule={r[2]!s:<30} {r[0]}")
print(f"\nBREAKS: {len(breaks)}")
