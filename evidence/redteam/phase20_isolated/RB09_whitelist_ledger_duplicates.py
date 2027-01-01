"""RB09 (target 5, black-box): `auditor_triage.py whitelist` reads a share above the true one from the prover's `jobs`.

The meter says 1000 GPU-seconds and one honest job of 100 GPU-seconds ran whitelisted weights: the true share is 0.1.

(a) The ledger is one JSON file with the meter's figure and the prover's jobs. The prover's text for `jobs` closes the
    list and adds a second key "metered" with 100 GPU-seconds. The tool takes the last key of two equal ones without a
    word, so the prover replaces the honest meter: PASS. This needs a ledger put together as text; an auditor who parses
    the prover's part and writes the file anew is not affected. (The repository's own inspector refuses a commitment
    file with duplicate keys.)
(b) The job is listed ten times. The tool notices (status FAIL, two problems) and still counts all ten: it reports
    verified_share 1.0, residual 0 and the sentence "100.0% of metered compute ran whitelisted weights".

Controls: the honest ledger gives share 0.1 and FAIL; an honest job of 950 GPU-seconds gives PASS.
Secure behaviour asserted: no PASS, and no reported share above 0.1. Invented ledgers: [SIMULATED_ONLY].
"""
import json
import subprocess
import sys

import rt_common as rc

TOOL = rc.ROOT / "benchmarks" / "verifier_challenge" / "auditor_triage.py"
WEIGHTS = "sha256:" + "a" * 64


def job(seconds):
    return {"job_id": "serve-1", "gpu_seconds": seconds, "model_commitment": WEIGHTS,
            "verification": {"kind": "zk", "verdict": "accept", "evidence_sha256": "5" * 64}}


def main():
    rep = rc.Report("RB09")
    d = rc.workdir("rb09")

    def ask(jobs_text):
        """The honest meter first, then the prover's text, as it would be pasted or streamed into one ledger file."""
        (d / "ledger.json").write_text('{"metered": {"gpu_seconds": 1000, "source": "dc-bus meter"}, "jobs": ' + jobs_text + "}",
                                       encoding="utf-8", newline="\n")
        (d / "whitelist.json").write_text(json.dumps({"commitments": [WEIGHTS]}), encoding="utf-8")
        r = subprocess.run([sys.executable, "-I", str(TOOL), "whitelist", "--ledger", str(d / "ledger.json"), "--whitelist",
                            str(d / "whitelist.json")], capture_output=True, text=True, encoding="utf-8")
        try:
            out = json.loads(r.stdout)
        except ValueError:
            out = {"status": f"no JSON: {r.stderr[-200:]}"}
        return r.returncode, out, (f"[exit {r.returncode}, {out.get('status')}, metered {out.get('metered_gpu_s')}, verified_share "
                                   f"{out.get('verified_share')}, residual {out.get('residual_gpu_s')}]")
    try:
        code, out, seen = ask(json.dumps([job(950)]))
        rep.honest("one verified job of 950 of 1000 GPU-seconds", code == 0 and out["status"] == "PASS", seen)
        code, out, seen = ask(json.dumps([job(100)]))
        rep.secure("control: one verified job of 100 of 1000", code == 1 and out["verified_share"] == 0.1, seen)
        code, out, seen = ask(json.dumps([job(100)]) + ', "metered": {"gpu_seconds": 100, "source": "dc-bus meter"}')
        rep.secure("(a) a second `metered` after the jobs does not pass", code != 0 and out.get("status") != "PASS", seen)
        code, out, seen = ask(json.dumps([job(100)] * 10))
        rep.secure("(b) the same job ten times does not raise the reported share", (out.get("verified_share") or 0) <= 0.1, seen)
    finally:
        rc.cleanup(d)
    rep.done()


if __name__ == "__main__":
    main()
