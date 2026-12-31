#!/usr/bin/env python3
"""Mutation driver for target 4 (run inside WSL, sequentially): one change to the design part of awic_weight_auth.sv
(outside `ifdef FORMAL`), then `sby -f formal/awic_weight_auth.sby prove` on a private copy. Properties and sby file untouched."""
import json, os, shutil, subprocess, sys, time

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "packages", "silicon")
os.environ["PATH"] = os.path.expanduser("~/oss-cad-suite/bin") + os.pathsep + os.environ.get("PATH", "")
RT = os.path.expanduser("~/rt19/t4")

MUT = {
    "T4M0_none": [],
    "T4M1_digest_low128": [("assign digest_equal = ~|(sha_digest ^ REF_DIGEST);",
                            "assign digest_equal = ~|(sha_digest[127:0] ^ REF_DIGEST[127:0]);")],
    "T4M2_match_or_bit0": [("digest_match_q <= digest_equal;", "digest_match_q <= digest_equal | sha_digest[0];")],
    "T4M3_wipe_addr_plus1": [("wmem_waddr = wipe_cnt_q;", "wmem_waddr = wipe_cnt_q + 1'b1;")],
    "T4M4_load_addr_inverted": [("wmem_waddr = load_cnt_q;", "wmem_waddr = ~load_cnt_q;")],
    "T4M5_wipe_writes_data": [("wmem_waddr = wipe_cnt_q;\n      wmem_wdata = 8'h00;",
                               "wmem_waddr = wipe_cnt_q;\n      wmem_wdata = wl_valid ? wl_data : 8'h00;")],
    "T4M6_wipe_cut_by_last": [("if (wipe_cnt_q == LAST_ADDR) begin", "if (wipe_cnt_q == LAST_ADDR || (wl_valid && wl_last)) begin")],
    "T4M7_wipe_skips_when_busy": [("end else if (state_q == WA_WIPE) begin", "end else if (state_q == WA_WIPE && !core_busy) begin")],
    "T4M8_default_to_ready": [("state_q    <= WA_WIPE;  // illegal encoding", "state_q    <= WA_READY;  // illegal encoding")],
    "T4M9_wipe_stops_early": [("if (wipe_cnt_q == LAST_ADDR) begin", "if (wipe_cnt_q == LAST_ADDR - 1'b1) begin")],
    "T4M10_last_wipe_write_dropped": [("end else if (state_q == WA_WIPE) begin",
                                       "end else if (state_q == WA_WIPE && wipe_cnt_q != LAST_ADDR) begin")],
    # white-box (chosen after reading the FORMAL block)
    "T4M11_digest_always_equal": [("assign digest_equal = ~|(sha_digest ^ REF_DIGEST);", "assign digest_equal = 1'b1;")],
    "T4M12_hasher_input_rewired": [(".in_byte (wl_data),", ".in_byte (wl_data ^ 8'h01),")],
    "T4M13_hasher_skips_zero_bytes": [(".in_valid(sha_valid),", ".in_valid(sha_valid && (wl_data != 8'h00)),")],
    "T4M14_locked_flag_never_set": [("assign locked     = (state_q == WA_LOCKED) || (state_q == WA_WIPE);",
                                     "assign locked     = 1'b0;")],
}


def run(mid, timeout):
    root = os.path.join(RT, mid)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(os.path.join(root, "formal", "stubs"))
    os.makedirs(os.path.join(root, "rtl", "awic"))
    shutil.copy(os.path.join(REPO, "formal", "awic_weight_auth.sby"), os.path.join(root, "formal"))
    shutil.copy(os.path.join(REPO, "formal", "stubs", "stub_sha256_stream.sv"), os.path.join(root, "formal", "stubs"))
    sv = os.path.join(root, "rtl", "awic", "awic_weight_auth.sv")
    text = open(os.path.join(REPO, "rtl", "awic", "awic_weight_auth.sv")).read()
    formal_at = text.index("`ifdef FORMAL")
    for old, new in MUT[mid]:
        n = text.count(old)
        if n != 1 or text.index(old) > formal_at:
            raise SystemExit(f"{mid}: pattern count {n} or inside FORMAL")
        text = text.replace(old, new)
    open(sv, "w").write(text)
    t0 = time.time()
    try:
        r = subprocess.run(["sby", "-f", "awic_weight_auth.sby", "prove"], cwd=os.path.join(root, "formal"),
                           capture_output=True, text=True, timeout=timeout)
        code, out = r.returncode, r.stdout
    except subprocess.TimeoutExpired as e:
        code, out = "TIMEOUT", (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    dt = time.time() - t0
    status = [l for l in out.splitlines() if "DONE" in l or "Assert failed" in l or "failed assertion" in l.lower()
              or "summary" in l.lower() or "Status:" in l]
    rec = {"mutation": mid, "change": MUT[mid], "sby_exit": code, "seconds": round(dt, 1), "lines": status[-12:]}
    with open(os.path.join(RT, "results.jsonl"), "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"== {mid}: sby exit={code} ({dt:.0f}s)", flush=True)
    for l in status[-12:]:
        print("   ", l, flush=True)


if __name__ == "__main__":
    os.makedirs(RT, exist_ok=True)
    timeout = int(os.environ.get("T4_TIMEOUT", "900"))
    for mid in sys.argv[1:]:
        run(mid, timeout)
    print("DONE", flush=True)
