"""Target 1d (empirical): build the UNMODIFIED cp_verify.cpp twice with only flag changes, and diff
verdicts + stdout bytes against the stock -O2 binary on the honest example plus a mutation sample.

  Variant A: + -fsanitize=address,undefined -fno-sanitize-recover=all   (abort on any UB / bad read)
  Variant B: -ftrivial-auto-var-init=zero  ->  =pattern                 (expose any read-before-init:
             the stock build zero-fills auto vars, so an uninit read is masked as 0; pattern fills
             0xAA, so a verdict/byte divergence from stock reveals an uninitialised read)

Source is copied from the read-only bridge into /var/tmp/cvf-redteam/fp-build (never modified). Stdlib
only (WSL python3). Writes runs/t1d/sanitizer.json via --out. A '-Wdangling-reference' is a false
positive iff the -O2 optimiser did not miscompile the loop; divergence here would be evidence of a
real bug, agreement is evidence the warning is benign.
"""
from __future__ import annotations
import argparse, concurrent.futures as cf, hashlib, json, os, random, shutil, subprocess, time
from pathlib import Path

BRIDGE = "/var/tmp/cvf-bridge/FlashProve"
WORK = "/var/tmp/cvf-redteam/fp-build"
BIN = "/var/tmp/cvf-redteam/bin"
DIGEST = "93afdaf592393a54ebd17b681d1c03295eb883f0161ff0e6ab872a3b39939595"

BASE = ("-O2 -fno-ipa-modref -D_GLIBCXX_ASSERTIONS -fstack-protector-strong -fstack-clash-protection "
        "-fPIE -pie -fcf-protection=full -std=c++17 -Wall -Wextra -Wuninitialized -Werror=unused-result "
        "-Wno-misleading-indentation -pthread -I. -I../../blocks -I../../prover "
        "-DBLK_FIELD=2 -DBLK_COUNT_HASH_CALLS=1 -DSERVING_BUILD=1 -DDIGEST_WORDS=8").split() + [
    # argv is passed without a shell, so the quotes must be literal (no backslashes): this makes the
    # macro the string literal "93afdaf...", exactly as the stock build's shell-quoted flag does.
    f'-DVF_SOURCE_DIGEST="{DIGEST}"']
# note: _FORTIFY_SOURCE is dropped for the ASan variant (incompatible); kept at =3 for pattern.
VARIANTS = {
    "asan_ubsan": ["-U_FORTIFY_SOURCE", "-ftrivial-auto-var-init=zero",
                   "-fsanitize=address,undefined", "-fno-sanitize-recover=all"],
    "autovar_pattern": ["-U_FORTIFY_SOURCE", "-D_FORTIFY_SOURCE=3", "-ftrivial-auto-var-init=pattern"],
}


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def build(variant, extra, srcdir):
    outp = f"{BIN}/cp_verify.{variant}"
    cmd = ["g++"] + BASE + extra + ["-o", outp, "cp_verify.cpp"]
    r = sh(cmd, cwd=srcdir, timeout=900)
    ok = r.returncode == 0 and Path(outp).exists()
    return {"variant": variant, "built": ok, "cmd": " ".join(cmd),
            "stderr_tail": r.stderr[-1200:], "exe": outp if ok else None,
            "sha256": hashlib.sha256(Path(outp).read_bytes()).hexdigest() if ok else None}


def classify(code, out):
    lines = [l for l in out.splitlines() if l.strip()]
    last = lines[-1] if lines else ""
    if code == 0 and last == "YES":
        return "accept"
    if code == 1 and last.startswith("NO: "):
        return "reject"
    return f"other(exit={code})"


def mutations(honest: bytes, n: int, seed: int):
    rng = random.Random(seed)
    muts = [("honest", -1, honest)]
    # first 48 header bytes, bit 0
    for off in range(min(48, len(honest))):
        muts.append((f"lead{off}", off, honest[:off] + bytes([honest[off] ^ 1]) + honest[off + 1:]))
    # evenly spaced single-byte flips across the whole file
    while len(muts) < n + 1:
        off = rng.randrange(len(honest))
        bit = rng.randrange(8)
        muts.append((f"rand{off}.{bit}", off, honest[:off] + bytes([honest[off] ^ (1 << bit)]) + honest[off + 1:]))
    return muts[:n + 1]


RUN_ENV = dict(os.environ,
               # leak detection off: a leak at exit would change the exit code of every run and be
               # mistaken for a verdict divergence; memory errors and UB still abort the run.
               ASAN_OPTIONS="detect_leaks=0:abort_on_error=0:halt_on_error=1",
               UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1")


def run_one(exe, ex, scratch, idx, data):
    p = Path(scratch) / f"m-{Path(exe).name.replace('.', '_')}-{idx}.proof"
    p.write_bytes(data)
    r = sh([exe, f"{ex}/config", f"{ex}/ivk", f"{ex}/example.req", f"{ex}/example.y", str(p),
            "-id", (Path(ex) / "ID.txt").read_text().strip(), "-q"], timeout=300, env=RUN_ENV)
    p.unlink(missing_ok=True)
    san = ""
    for key in ("runtime error:", "AddressSanitizer", "ERROR: AddressSanitizer", "UndefinedBehaviorSanitizer", "SUMMARY:"):
        if key in r.stderr:
            san = r.stderr[r.stderr.find(key):r.stderr.find(key) + 160].replace("\n", " ")
            break
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    return {"exit": r.returncode, "verdict": classify(r.returncode, r.stdout),
            "last": (lines[-1] if lines else "")[:160],
            "stdout_sha": hashlib.sha256(r.stdout.encode()).hexdigest()[:16], "san": san}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock", default=f"{BIN}/cp_verify")
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    # copy source (read-only bridge -> writable work dir), build both variants
    if Path(WORK).exists():
        shutil.rmtree(WORK)
    Path(WORK).mkdir(parents=True)
    for d in ("verifier", "blocks", "prover"):
        shutil.copytree(f"{BRIDGE}/{d}", f"{WORK}/{d}")
    srcdir = f"{WORK}/verifier/src"
    builds = [build(v, extra, srcdir) for v, extra in VARIANTS.items()]

    ex = f"{BRIDGE}/examples/accepted-proof"
    honest = (Path(ex) / "example.proof").read_bytes()
    muts = mutations(honest, a.n, 0x1D)
    scratch = f"{BIN}/t1d-scratch"
    Path(scratch).mkdir(parents=True, exist_ok=True)

    exes = {"stock": a.stock}
    for b in builds:
        if b["built"]:
            exes[b["variant"]] = b["exe"]

    results = {name: {} for name in exes}
    for name, exe in exes.items():
        with cf.ThreadPoolExecutor(a.jobs) as pool:
            futs = {pool.submit(run_one, exe, ex, scratch, i, data): (tag, i) for i, (tag, _off, data) in enumerate(muts)}
            for fut in cf.as_completed(futs):
                tag, i = futs[fut]
                results[name][tag] = fut.result()

    # diff each variant vs stock
    diffs = {}          # verdict or last-line (the decision) differs from stock
    byte_diffs = {}     # full stdout bytes differ from stock (stricter)
    san_hits = {}
    for name in exes:
        if name == "stock":
            continue
        d, bd, s = [], [], []
        for tag in results["stock"]:
            a_ = results["stock"][tag]
            b_ = results[name].get(tag, {})
            if b_.get("verdict") != a_["verdict"] or b_.get("last") != a_["last"] or b_.get("exit") != a_["exit"]:
                d.append({"tag": tag, "stock": a_, name: b_})
            if b_.get("stdout_sha") != a_["stdout_sha"]:
                bd.append({"tag": tag, "stock_sha": a_["stdout_sha"], name + "_sha": b_.get("stdout_sha")})
            if b_.get("san"):
                s.append({"tag": tag, "san": b_["san"]})
        diffs[name] = d
        byte_diffs[name] = bd
        san_hits[name] = s

    shutil.rmtree(scratch, ignore_errors=True)
    summ = {
        "tag": "[MEASURED_CPU:Intel64 Family 6 Model 186:2660d3d / FlashProve 9e2bdd8]",
        "builds": builds, "n_inputs": len(muts), "jobs": a.jobs,
        "stock_honest": results["stock"].get("honest"),
        "verdict_divergences_vs_stock": {k: len(v) for k, v in diffs.items()},
        "divergence_detail": diffs,
        "stdout_byte_divergences_vs_stock": {k: len(v) for k, v in byte_diffs.items()},
        "byte_divergence_detail": byte_diffs,
        "sanitizer_reports": {k: len(v) for k, v in san_hits.items()},
        "sanitizer_detail": san_hits,
        "per_binary_honest": {k: results[k].get("honest") for k in exes},
    }
    Path(a.out).write_text(json.dumps(summ, indent=1))
    print(json.dumps({"builds": {b["variant"]: b["built"] for b in builds},
                      "n_inputs": len(muts),
                      "verdict_divergences_vs_stock": summ["verdict_divergences_vs_stock"],
                      "stdout_byte_divergences_vs_stock": summ["stdout_byte_divergences_vs_stock"],
                      "sanitizer_reports": summ["sanitizer_reports"],
                      "stock_honest": summ["stock_honest"]}, indent=1))


if __name__ == "__main__":
    main()
