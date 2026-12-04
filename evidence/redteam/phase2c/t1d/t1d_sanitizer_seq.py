"""Phase 2C, T1d: sanitizer / pattern-init / coverage runs of the UNMODIFIED cp_verify.cpp, ONE
variant per invocation, so at most one large compile is alive at a time. (Phase 2B built ASan+UBSan
in one driver process, and Claude Code's low-memory reaper killed it mid-compile:
failed_runs.jsonl T1d-sanitizer-OOM-REAP.)

    python3 t1d_sanitizer_seq.py --variant ubsan|asan|pattern|gcov --out-dir DIR [--n 120] [--jobs 2]

Run order: ubsan, then asan, then pattern, then gcov. Each variant:
  1. copies the FlashProve verifier/blocks/prover sources from the read-only bridge into
     /var/tmp/cvf-phase2c/<variant>/ (the sources are never modified);
  2. builds cp_verify.cpp with ONE g++ call (one translation unit, so -j1 by construction) under
     `/usr/bin/time -v`; the build's exit code, wall time, and peak RSS ("Maximum resident set
     size") are recorded, together with MemAvailable before and after and any OOM lines from dmesg;
  3. runs the stock binary (/var/tmp/cvf-bridge/bin-x/cp_verify, SHA-256 55eed802...) and the variant
     on the honest example plus N mutations (the same generator and seed as Phase 2B: 48 header
     flips + seeded random single-bit flips), and diffs exit/verdict/last line/stdout bytes;
  4. gcov only: builds at -O0 --coverage and reports how many times lin_frame.h line 176 ran
     (the line with the three -Wdangling-reference warnings), to show that it is reached.
Writes DIR/<variant>.json and appends one line per step to DIR/phase2c_runs.jsonl.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import time
from pathlib import Path

BRIDGE = "/var/tmp/cvf-bridge/FlashProve"
STOCK = "/var/tmp/cvf-bridge/bin-x/cp_verify"
STOCK_SHA = "55eed8029abb2931e0ef0e1095382891d1c44a707ad899655a5f8b33d874ad3b"
ROOT = "/var/tmp/cvf-phase2c"
DIGEST = "93afdaf592393a54ebd17b681d1c03295eb883f0161ff0e6ab872a3b39939595"
EX = f"{BRIDGE}/examples/accepted-proof"
WARN_FILE, WARN_LINE = "lin_frame.h", 176

# The stock build command (evidence/track2_zk/bridge/build-x.gxx-command.txt), minus the
# per-variant flags. argv has no shell, so the digest macro's quotes are literal.
COMMON = ("-fno-ipa-modref -D_GLIBCXX_ASSERTIONS -fstack-protector-strong -fstack-clash-protection "
          "-fPIE -pie -Wl,-z,relro,-z,now,-z,noexecstack -fcf-protection=full -std=c++17 -Wall -Wextra "
          "-Wuninitialized -Werror=unused-result -Wno-misleading-indentation -pthread -I. -I../../blocks "
          "-I../../prover -DBLK_FIELD=2 -DBLK_COUNT_HASH_CALLS=1 -DSERVING_BUILD=1 -DDIGEST_WORDS=8").split() + [
    f'-DVF_SOURCE_DIGEST="{DIGEST}"']
VARIANTS = {
    # UBSan keeps the stock -O2, FORTIFY=3 and auto-var-init=zero; only the sanitizer is added.
    "ubsan": ["-O2", "-U_FORTIFY_SOURCE", "-D_FORTIFY_SOURCE=3", "-ftrivial-auto-var-init=zero",
              "-fsanitize=undefined", "-fno-sanitize-recover=all"],
    # ASan is incompatible with FORTIFY; use-after-scope (the dangling-reference class) is explicit.
    "asan": ["-O2", "-U_FORTIFY_SOURCE", "-ftrivial-auto-var-init=zero", "-fsanitize=address",
             "-fsanitize-address-use-after-scope", "-fno-sanitize-recover=all"],
    # zero -> pattern: an uninitialised read that the stock build masks as 0 would now diverge.
    "pattern": ["-O2", "-U_FORTIFY_SOURCE", "-D_FORTIFY_SOURCE=3", "-ftrivial-auto-var-init=pattern"],
    # -O0 coverage: is the warned loop executed at all on these inputs?
    "gcov": ["-O0", "--coverage", "-U_FORTIFY_SOURCE", "-ftrivial-auto-var-init=zero"],
}
RUN_ENV = dict(os.environ,
               ASAN_OPTIONS="detect_leaks=0:abort_on_error=0:halt_on_error=1:detect_stack_use_after_return=1",
               UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1")


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def mem_available_kib() -> int | None:
    for ln in Path("/proc/meminfo").read_text().splitlines():
        if ln.startswith("MemAvailable:"):
            return int(ln.split()[1])
    return None


def sha(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def log(out_dir: Path, rec: dict) -> None:
    rec = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **rec}
    with (out_dir / "phase2c_runs.jsonl").open("a") as f:
        f.write(json.dumps(rec) + "\n")


def build(variant: str, out_dir: Path) -> dict:
    work = Path(ROOT) / variant
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for d in ("verifier", "blocks", "prover"):
        shutil.copytree(f"{BRIDGE}/{d}", work / d, symlinks=True)
    src = work / "verifier" / "src"
    exe = work / f"cp_verify.{variant}"
    cmd = ["/usr/bin/time", "-v", "g++"] + VARIANTS[variant] + COMMON + ["-o", str(exe), "cp_verify.cpp"]
    before = mem_available_kib()
    t = time.time()
    try:
        r = sh(cmd, cwd=src, timeout=3000)
        rc, err = r.returncode, r.stderr
    except subprocess.TimeoutExpired as e:
        rc, err = "timeout", (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
    wall = time.time() - t
    m = re.search(r"Maximum resident set size \(kbytes\): (\d+)", err)
    sig = re.search(r"Command terminated by signal (\d+)", err)
    dm = sh(["bash", "-c", "dmesg 2>/dev/null | grep -iE 'out of memory|oom-kill|killed process' | tail -5"])
    warns = sorted(set(re.findall(r"([\w./-]+:\d+:\d+): warning: [^\n]*\[(-W[\w-]+)\]", err)))
    rec = {
        "variant": variant, "step": "build", "cmd": " ".join(cmd[2:]), "exit": rc,
        "terminated_by_signal": int(sig.group(1)) if sig else None,
        "wall_s": round(wall, 1), "peak_rss_kib": int(m.group(1)) if m else None,
        "mem_available_kib_before": before, "mem_available_kib_after": mem_available_kib(),
        "dmesg_oom_tail": dm.stdout.strip().splitlines(),
        "built": rc == 0 and exe.exists(), "exe": str(exe) if exe.exists() else None,
        "sha256": sha(exe) if rc == 0 and exe.exists() else None,
        "warnings": [{"site": s, "flag": f} for s, f in warns],
        "dangling_reference_warnings": err.count("[-Wdangling-reference]"),
        "stderr_tail": err[-1500:],
    }
    log(out_dir, {k: v for k, v in rec.items() if k != "stderr_tail"})
    return rec


def classify(code, out):
    lines = [l for l in out.splitlines() if l.strip()]
    last = lines[-1] if lines else ""
    if code == 0 and last == "YES":
        return "accept"
    if code == 1 and last.startswith("NO: "):
        return "reject"
    return f"other(exit={code})"


def mutations(honest: bytes, n: int, seed: int):
    """Identical to evidence/redteam/poc/t1d_sanitizer.py (Phase 2B)."""
    rng = random.Random(seed)
    muts = [("honest", -1, honest)]
    for off in range(min(48, len(honest))):
        muts.append((f"lead{off}", off, honest[:off] + bytes([honest[off] ^ 1]) + honest[off + 1:]))
    while len(muts) < n + 1:
        off = rng.randrange(len(honest))
        bit = rng.randrange(8)
        muts.append((f"rand{off}.{bit}", off, honest[:off] + bytes([honest[off] ^ (1 << bit)]) + honest[off + 1:]))
    return muts[:n + 1]


def run_one(exe, scratch, idx, data):
    p = Path(scratch) / f"m-{Path(exe).name.replace('.', '_')}-{idx}.proof"
    p.write_bytes(data)
    r = sh([exe, f"{EX}/config", f"{EX}/ivk", f"{EX}/example.req", f"{EX}/example.y", str(p),
            "-id", (Path(EX) / "ID.txt").read_text().strip(), "-q"], timeout=900, env=RUN_ENV)
    p.unlink(missing_ok=True)
    san = ""
    for key in ("runtime error:", "ERROR: AddressSanitizer", "AddressSanitizer", "UndefinedBehaviorSanitizer", "SUMMARY:"):
        if key in r.stderr:
            i = r.stderr.find(key)
            san = r.stderr[i:i + 300].replace("\n", " ")
            break
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    return {"exit": r.returncode, "verdict": classify(r.returncode, r.stdout), "last": (lines[-1] if lines else "")[:160],
            "stdout_sha": hashlib.sha256(r.stdout.encode()).hexdigest()[:16], "san": san}


def run_all(exe, muts, jobs, scratch):
    res = {}
    with cf.ThreadPoolExecutor(jobs) as pool:
        futs = {pool.submit(run_one, exe, scratch, i, data): tag for i, (tag, _o, data) in enumerate(muts)}
        for fut in cf.as_completed(futs):
            res[futs[fut]] = fut.result()
    return res


def gcov_line(work: Path, out_dir: Path) -> dict:
    """Execution count of lin_frame.h:176 from the -O0 --coverage build."""
    gcdas = list(work.rglob("*.gcda"))
    gdir = work / "gcov-out"
    gdir.mkdir(exist_ok=True)
    info = {"gcda": [str(g) for g in gcdas]}
    if not gcdas:
        info["error"] = "no .gcda written"
        return info
    r = sh(["gcov", "-o", str(gcdas[0].parent), str(gcdas[0])], cwd=gdir, timeout=600)
    info["gcov_exit"] = r.returncode
    cands = list(gdir.glob(f"*{WARN_FILE}.gcov"))
    info["gcov_files"] = [c.name for c in cands]
    for c in cands:
        for ln in c.read_text(errors="replace").splitlines():
            parts = ln.split(":", 2)
            if len(parts) == 3 and parts[1].strip() == str(WARN_LINE):
                info["line"] = ln[:260]
                cnt = parts[0].strip()
                info["count"] = cnt
                info["executed"] = cnt not in ("-", "#####", "=====") and cnt.rstrip("*").isdigit() and int(cnt.rstrip("*")) > 0
        (out_dir / "gcov").mkdir(exist_ok=True)
        shutil.copyfile(c, out_dir / "gcov" / c.name)
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True, choices=list(VARIANTS))
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--n", type=int, default=120)
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    stock_sha = sha(STOCK)
    b = build(a.variant, out_dir)
    summ = {"tag": "[MEASURED_CPU:Intel64 Family 6 Model 186:<see commit in README> / FlashProve 9e2bdd8]",
            "variant": a.variant, "build": b, "stock": STOCK, "stock_sha256": stock_sha,
            "stock_sha256_matches_phase2b": stock_sha == STOCK_SHA}
    if not b["built"]:
        summ["result"] = "BUILD_FAILED_OR_KILLED"
        (out_dir / f"{a.variant}.json").write_text(json.dumps(summ, indent=1))
        print(json.dumps({k: b[k] for k in ("variant", "exit", "terminated_by_signal", "wall_s", "peak_rss_kib",
                                             "mem_available_kib_before", "dmesg_oom_tail")}, indent=1))
        return 1

    honest = (Path(EX) / "example.proof").read_bytes()
    n = a.n if a.variant != "gcov" else min(a.n, 8)
    muts = mutations(honest, n, 0x1D)
    scratch = Path(ROOT) / f"scratch-{a.variant}"
    scratch.mkdir(parents=True, exist_ok=True)
    t = time.time()
    stock = run_all(STOCK, muts, a.jobs, scratch)
    var = run_all(b["exe"], muts, a.jobs, scratch)
    shutil.rmtree(scratch, ignore_errors=True)
    div, bdiv, san = [], [], []
    for tag, s in stock.items():
        v = var.get(tag, {})
        if (v.get("verdict"), v.get("last"), v.get("exit")) != (s["verdict"], s["last"], s["exit"]):
            div.append({"tag": tag, "stock": s, a.variant: v})
        if v.get("stdout_sha") != s["stdout_sha"]:
            bdiv.append({"tag": tag, "stock": s["stdout_sha"], a.variant: v.get("stdout_sha")})
        if v.get("san"):
            san.append({"tag": tag, "san": v["san"]})
    verdicts = {}
    for v in var.values():
        verdicts[v["verdict"]] = verdicts.get(v["verdict"], 0) + 1
    summ.update({
        "n_inputs": len(muts), "jobs": a.jobs, "run_wall_s": round(time.time() - t, 1),
        "stock_honest": stock.get("honest"), "variant_honest": var.get("honest"),
        "variant_verdict_counts": verdicts,
        "verdict_divergences_vs_stock": len(div), "divergence_detail": div,
        "stdout_byte_divergences_vs_stock": len(bdiv), "byte_divergence_detail": bdiv,
        "sanitizer_reports": len(san), "sanitizer_detail": san,
    })
    if a.variant == "gcov":
        summ["warned_line_coverage"] = gcov_line(Path(ROOT) / "gcov", out_dir)
    log(out_dir, {"variant": a.variant, "step": "run", "n_inputs": len(muts),
                  "verdict_divergences": len(div), "byte_divergences": len(bdiv), "sanitizer_reports": len(san),
                  "variant_verdict_counts": verdicts, "warned_line_coverage": summ.get("warned_line_coverage")})
    (out_dir / f"{a.variant}.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps({k: summ[k] for k in ("variant", "n_inputs", "variant_verdict_counts", "verdict_divergences_vs_stock",
                                           "stdout_byte_divergences_vs_stock", "sanitizer_reports")}
                     | {"peak_rss_kib": b["peak_rss_kib"], "build_wall_s": b["wall_s"], "build_exit": b["exit"],
                        "dangling_reference_warnings": b["dangling_reference_warnings"],
                        "honest": summ["variant_honest"], "warned_line_coverage": summ.get("warned_line_coverage")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
