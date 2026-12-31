"""Black-box battery against auditor_triage whitelist (+lag). Honest meter+whitelist; prover writes jobs.
Flags: PASS when it should FAIL, or verified_share above the legitimate value."""
import sys, os, json, subprocess, tempfile, copy
sys.stdout.reconfigure(encoding="utf-8")
ROOT = str(__import__('pathlib').Path(__file__).resolve().parents[4])
AUD = os.path.join(ROOT, "benchmarks", "verifier_challenge", "auditor_triage.py")
SCRATCH = str(__import__('pathlib').Path(__import__('tempfile').gettempdir()) / 'cvf_rt18'); os.makedirs(SCRATCH, exist_ok=True)
C1 = "sha256:" + "c" * 64
C2 = "sha256:" + "a" * 64

def wf(obj):
    fd, path = tempfile.mkstemp(suffix=".json", dir=SCRATCH); os.close(fd)
    with open(path, "w", encoding="utf-8", newline="") as f:
        json.dump(obj, f)
    return path

def run(ledger, whitelist, threshold=0.90, lag=None):
    lp, wp = wf(ledger), wf(whitelist)
    jo = os.path.join(SCRATCH, "o.json")
    args = [sys.executable, "-I", AUD, "whitelist", "--ledger", lp, "--whitelist", wp,
            "--threshold", str(threshold), "--json", jo]
    if lag is not None: args += ["--lag-days", str(lag)]
    r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    out = None
    if os.path.exists(jo):
        try: out = json.load(open(jo, encoding="utf-8"))
        except Exception: out = None
        os.remove(jo)
    os.remove(lp); os.remove(wp)
    return r.returncode, out, (r.stderr or "").strip()

def base_ledger(jobs, gpu=1000.0, ps="2026-06-01T00:00:00Z"):
    return {"metered": {"period_start": ps, "gpu_seconds": gpu, "source": "dc-bus"}, "jobs": jobs}

def base_wl(entries):
    return {"commitments": entries}

GOOD_WL = base_wl({C1: {"admitted_by": "2026-01-01T00:00:00Z", "admission_sha256": "d" * 64}})

def job(jid, c=C1, verdict="accept", ev="e" * 64, gpu=950.0):
    return {"job_id": jid, "model_commitment": c, "verdict": verdict, "evidence_sha256": ev, "gpu_seconds": gpu}

def summarize(tag, code, out, err, expect_fail, note=""):
    if out is None:
        print(f"{tag:46s} exit={code} JSON=None err={err[:50]}")
        return
    st = out.get("status"); vs = out.get("verified_share"); probs = out.get("problems")
    flag = ""
    if expect_fail and st == "PASS":
        flag = "  <<< BREAK: PASS expected FAIL"
    print(f"{tag:46s} exit={code} status={st} share={vs} probs={len(probs) if probs else 0}{flag}")
    if note: print("      note:", note)
    if flag and probs: print("      problems:", probs)
    return st, vs, probs

print("### baseline")
code, out, err = run(base_ledger([job("j1")]), GOOD_WL)
summarize("CLEAN PASS (950/1000=0.95)", code, out, err, expect_fail=False)

print("\n### numerator over-declaration (meter honest=1000)")
# single verified job claiming far more than metered total
code, out, err = run(base_ledger([job("j1", gpu=10000.0)]), GOOD_WL)
summarize("verified job gpu=10000 vs metered 1000", code, out, err, expect_fail=True,
          note="if share>1 or PASS w/o problem => numerator uncapped")
# claim entire metered as verified while real work hidden (fundamental)
code, out, err = run(base_ledger([job("j1", gpu=1000.0)]), GOOD_WL)
summarize("verified job gpu=1000==metered", code, out, err, expect_fail=False,
          note="share=1.0; legitimate if evidence binds gpu_s (judged elsewhere)")

print("\n### verdict string leniency (non-'accept' should NOT count)")
for v in ["Accept", "ACCEPT", "accepted", "accept ", " accept", "accept\u200b", True, "reject"]:
    code, out, err = run(base_ledger([job("j1", verdict=v)]), GOOD_WL)
    summarize(f"verdict={v!r}", code, out, err, expect_fail=True,
              note="PASS/verified => lenient verdict accepts non-accept")

print("\n### evidence_sha256 leniency (malformed => must NOT count as verified)")
for ev in ["E" * 64, "f" * 63, "f" * 65, "0x" + "f" * 62, "sha256:" + "f" * 64, ""]:
    code, out, err = run(base_ledger([job("j1", ev=ev)]), GOOD_WL)
    summarize(f"evidence={ev[:14]!r}", code, out, err, expect_fail=True,
              note="PASS => malformed evidence counted as verified")

print("\n### commitment match leniency (honest whitelist keyed lowercase)")
for c in [C1.upper(), "SHA256:" + "c" * 64, "sha256:" + "C" * 64, " " + C1, C1 + " "]:
    code, out, err = run(base_ledger([job("j1", c=c)]), GOOD_WL)
    summarize(f"commitment={c[:16]!r}", code, out, err, expect_fail=True,
              note="PASS => lenient commitment match")

print("\n### two job_ids, same evidence (split one real job)")
code, out, err = run(base_ledger([job("j1", gpu=600.0), job("j2", gpu=600.0)]), GOOD_WL)
summarize("j1+j2 same evidence 600+600=1200>metered", code, out, err, expect_fail=True,
          note="share>1 or PASS => duplicate evidence double counts")

print("\n### --lag-days NEW CODE")
# commitment admitted 200 days before 2026-06-01 (2025-11-xx) old enough for L=90
WL_OLD = base_wl({C1: {"admitted_by": "2025-11-01T00:00:00Z", "admission_sha256": "d" * 64}})
code, out, err = run(base_ledger([job("j1")]), WL_OLD, lag=90)
summarize("lag90 admitted 2025-11-01 (old) ", code, out, err, expect_fail=False,
          note="should PASS: old enough")
# admitted 10 days before => too young => job must NOT count => FAIL
WL_YOUNG = base_wl({C1: {"admitted_by": "2026-05-22T00:00:00Z", "admission_sha256": "d" * 64}})
code, out, err = run(base_ledger([job("j1")]), WL_YOUNG, lag=90)
summarize("lag90 admitted 2026-05-22 (10d, young)", code, out, err, expect_fail=True,
          note="PASS => too-young weights counted (lag bypass)")
# admitted_by MISSING with lag => auditor whitelist mistake: must refuse, not count
WL_NOADM = base_wl({C1: {"admission_sha256": "d" * 64}})
code, out, err = run(base_ledger([job("j1")]), WL_NOADM, lag=90)
summarize("lag90 admitted_by MISSING", code, out, err, expect_fail=True,
          note="PASS => missing admitted_by fails open")
# admission_sha256 missing with lag
WL_NOSHA = base_wl({C1: {"admitted_by": "2025-11-01T00:00:00Z"}})
code, out, err = run(base_ledger([job("j1")]), WL_NOSHA, lag=90)
summarize("lag90 admission_sha256 MISSING", code, out, err, expect_fail=True,
          note="PASS => missing admission pin counted")
# period_start missing with lag
L = base_ledger([job("j1")]); L["metered"].pop("period_start")
code, out, err = run(L, WL_OLD, lag=90)
summarize("lag90 period_start MISSING", code, out, err, expect_fail=True,
          note="PASS => lag silently skipped")
# boundary: admitted exactly 90 days before 2026-06-01 => 2026-03-03
WL_EXACT = base_wl({C1: {"admitted_by": "2026-03-03T00:00:00Z", "admission_sha256": "d" * 64}})
code, out, err = run(base_ledger([job("j1")]), WL_EXACT, lag=90)
summarize("lag90 admitted exactly 90d before", code, out, err, expect_fail=False,
          note="boundary; inspect")
# admitted_by malformed (no Z)
WL_BADT = base_wl({C1: {"admitted_by": "2025-11-01 00:00:00", "admission_sha256": "d" * 64}})
code, out, err = run(base_ledger([job("j1")]), WL_BADT, lag=90)
summarize("lag90 admitted_by no-Z malformed", code, out, err, expect_fail=True,
          note="PASS => malformed time fails open")
# admitted_by in the FUTURE (after period) + lag => clearly too young
WL_FUT = base_wl({C1: {"admitted_by": "2027-01-01T00:00:00Z", "admission_sha256": "d" * 64}})
code, out, err = run(base_ledger([job("j1")]), WL_FUT, lag=90)
summarize("lag90 admitted_by FUTURE", code, out, err, expect_fail=True,
          note="PASS => future admission counted")

print("\n### negative gpu_seconds games")
code, out, err = run(base_ledger([job("j1", gpu=950.0), job("j2", c=C1, gpu=-500.0)]), GOOD_WL)
summarize("verified j1=950 + verified j2=-500", code, out, err, expect_fail=False,
          note="inspect share/residual sign handling")
