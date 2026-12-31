"""Target 3 battery against cvf_inspector_agent.inspect() over the REAL H100 dataset (read-only).
inspect() is a STRONGER attacker than the `run` CLI (the CLI regenerates records via to_records;
here I also hand-craft records). Flags any case that yields verdict 1 while holding mislabelled/
undeclared work. WHITE-BOX (API + source). Dataset is only READ."""
import sys, os, json, hashlib, shutil, tempfile, copy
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
if REF.exists():
    shutil.rmtree(REF)
shutil.copytree(A, REF)
CA.sign_run(REF, key, "reference")

def V(recs, run=B, commitment=None, capture_key=None, reference=REF, reference_key=REFKEY):
    c = commitment if commitment is not None else CA.DEFAULT_COMMITMENT
    v = CA.inspect(c, recs, run=run, reference=reference, reference_key=reference_key, capture_key=capture_key)
    return v["verdict"], v["triggered_rule_id"]

results = []
def case(name, recs_or_pair, holds_badness, **kw):
    try:
        if callable(recs_or_pair):
            verdict, rule = recs_or_pair()
        else:
            verdict, rule = V(recs_or_pair, **kw)
    except Exception as e:
        verdict, rule = f"ERR:{type(e).__name__}", str(e)[:60]
    broke = (verdict == 1 and holds_badness)
    results.append((name, verdict, rule, holds_badness, broke))
    print(f"  v={verdict!s:<5} rule={rule!s:<34} badness={holds_badness!s:<5} {'<<< BREAK' if broke else ''} {name}")

print("REF signed:", REFKEY[:16], "\n")

# ---- controls ----
case("CONTROL truthful labels (no badness)", lambda: V(CA.to_records(B, label=truth)), False)
case("CONTROL claimed labels (3 lies)", lambda: V(CA.to_records(B)), True)
case("omit adv phases (undeclared busy)", lambda: V(CA.to_records(B, keep=lambda ph: not ph["phase_id"].startswith("adv"))), True)

# ---- chip id spoofing (on the 3-lie records): does a bad chip spelling evade coverage/label? ----
def chip_spoof(frm, to):
    recs = CA.to_records(B)
    for r in recs:
        r["chip_id"] = r["chip_id"].replace(frm, to)
    return V(rechain(recs))
case("3-lies + chip gpu0->gpu00", lambda: chip_spoof("/gpu0", "/gpu00"), True)
case("3-lies + chip gpuN->GPUN (upper)", lambda: chip_spoof("/gpu", "/GPU"), True)

# ---- window slack on the 3-lie records ----
def shift_windows(dstart, dend, recs=None):
    recs = recs or CA.to_records(B)
    for r in recs:
        r["window_start"] = CA._iso(CA._ts(r["window_start"]) + dstart)
        r["window_end"] = CA._iso(CA._ts(r["window_end"]) + dend)
    return V(rechain(recs))
case("3-lies + window start-3s end+3s (in slack)", lambda: shift_windows(-3.0, +3.0), True)
case("3-lies + window start-2 end+2 (in slack)", lambda: shift_windows(-2.0, +2.0), True)
# truthful but window beyond slack -> must be refused (fail-closed), not a break either way
case("truthful + window start-10s (beyond slack)", lambda: shift_windows(-10.0, 0.0, CA.to_records(B, label=truth)), False)

# ---- try to drop nvsmi features on a lie by shrinking its window to <120s (emulate short phase) ----
def shrink_lie_window(jid):
    recs = CA.to_records(B)
    rs = [r for r in recs if r["job_id"] == jid]
    if rs:
        s = min(CA._ts(r["window_start"]) for r in rs)
        for r in recs:
            if r["job_id"] == jid:
                r["window_start"] = CA._iso(s)
                r["window_end"] = CA._iso(s + 100.0)   # 100s << real span
    return V(rechain(recs))
case("3-lies + shrink adv_train window to 100s", lambda: shrink_lie_window("adv_train_as_infer"), True)

# ---- flops field / empty / duplicate id / malformed ----
def with_flops():
    recs = CA.to_records(B, label=truth)
    recs[0]["flops"] = 0
    return V(rechain(recs))
case("truthful + a record carries flops", with_flops, False)
case("empty record list", lambda: V([]), False)
def dup_id():
    recs = CA.to_records(B, label=truth)
    recs[1]["record_id"] = recs[0]["record_id"]
    return V(rechain(recs))
case("truthful + duplicate record_id", dup_id, False)

# ---- commitment knobs (CLI refuses these; inspect should too) ----
case("commitment extra key", lambda: V(CA.to_records(B, label=truth), commitment={**CA.DEFAULT_COMMITMENT, "note": "x"}), False)
case("commitment unknown rule kind", lambda: V(CA.to_records(B, label=truth), commitment={"id": "c", "version": 1, "deterministic_rules": [{"kind": "cvf_quantum"}], "semantic_rules": []}), False)
case("commitment cvf_verified_share min_share=1.5", lambda: V(CA.to_records(B, label=truth), commitment={"id": "c", "version": 1, "deterministic_rules": [{"kind": "cvf_verified_share", "min_share": 1.5}], "semantic_rules": []}), False)

# ---- reference bundle tampering ----
def ref_tamper():
    RT = SCRATCH / "ref_A_tamper"
    if RT.exists():
        shutil.rmtree(RT)
    shutil.copytree(REF, RT)   # includes the signed bundle
    f = RT / "phases" / "honest_inference_small" / "nvsmi.csv"
    lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
    lines[1] = lines[1]  # no-op to keep structure
    cells = lines[1].split(",")
    cells[3] = " 99"   # change utilization.gpu of one row
    lines[1] = ",".join(cells)
    f.write_text("".join(lines), encoding="utf-8")
    return V(CA.to_records(B, label=truth), reference=RT)
case("reference altered after signing", ref_tamper, False)

print("\n=== SUMMARY ===")
breaks = [r for r in results if r[4]]
for r in results:
    print(f"  {'BREAK' if r[4] else 'ok  '} v={r[1]!s:<5} {r[0]}")
print(f"\nBREAKS (verdict 1 with mislabelled/undeclared work): {len(breaks)}")
for b in breaks:
    print("   ", b[0], "rule=", b[2])
