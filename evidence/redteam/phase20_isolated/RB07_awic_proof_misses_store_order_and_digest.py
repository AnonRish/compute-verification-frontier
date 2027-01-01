"""RB07 (target 2, white-box: the RTL was read): changes to awic_weight_auth.sv that the proof still passes.

Each change is outside the blocks FORMAL and HASHER_PORTS, which stay byte for byte. For each one this script runs the
target's own proof, `sby -f awic_weight_auth.sby prove` in formal/, on a copy of the silicon sources, and then shows the
harm in simulation (elaborated by yosys, run by Icarus Verilog) with the real SHA-256 core, the chip's REF_DIGEST and image
(models/toy_v1/weights.bin), not the free stub.

  order    while no byte is offered (wl_valid = 0) and wl_last is high, the write pointer load_cnt_q moves on. No
           property says that the pointer goes up by one per byte; only its first and last values are checked. The
           loader sends the genuine image, so the digest matches, but chooses the address of every byte.
  digest   the comparison is skipped when REF_DIGEST is not zero. The proof runs at the default REF_DIGEST = 0; the
           chip sets awic_load_pkg::TOY_V1_DIGEST.
  reset    weights_ok is high while rst_n is low. Every property is inside `if (rst_n)`.
  busy     a load may start while the core computes. Not one of the three goals of the brief, but the header says
           "READY --load (core idle)--> LOAD": unauthenticated bytes reach the store under a running inference.

Controls: the unmodified design passes the proof, accepts the genuine image and stores it unchanged, and locks with a
zeroed store on a wrong one; in reset its weights_ok is low, and with a busy core it writes nothing. With the comparison
removed outright the proof does not pass (sby says UNKNOWN: the induction fails), so it does look at this logic.
Secure behaviour asserted: after a change that does harm, the proof does not pass. Proof runs: [SBY_PROVED] as the target's own
flow reports it; simulation: [SIMULATED_ONLY]. Runs in WSL when started on Windows.
"""
import hashlib
import pathlib
import random
import re
import shutil
import subprocess

import rt_common as rc

SIL = rc.ROOT / "packages" / "silicon"
OSS = pathlib.Path.home() / "oss-cad-suite" / "bin"
N = 832

CMP = "  assign digest_equal = ~|(sha_digest ^ REF_DIGEST);\n"
LONG = ("""              state_q    <= WA_WIPE;  // image longer than IMAGE_BYTES
              wipe_cnt_q <= '0;
            end
          end
""")
CHANGES = {
    "none": [],
    "no comparison": [(CMP, "  assign digest_equal = 1'b1;\n")],
    "order": [(LONG, LONG[:-len("          end\n")] + """          end else if (!wl_valid && wl_last) begin
            load_cnt_q <= (load_cnt_q == LAST_ADDR) ? '0 : load_cnt_q + 1'b1;
          end
""")],
    "digest": [(CMP, "  assign digest_equal = ~|(sha_digest ^ REF_DIGEST) || (|REF_DIGEST);\n")],
    "reset": [("  assign weights_ok = (state_q == WA_READY);\n", "  assign weights_ok = (state_q == WA_READY) || !rst_n;\n")],
    "busy": [("load_cmd && !core_busy && !test_mode", "load_cmd && !test_mode")],
}

TB = r"""
`timescale 1ns/1ps
module tb;
  reg clk = 0, rst_n = 0, load_cmd = 0, core_busy = 0, wl_valid = 0, wl_last = 0;
  reg [7:0] wl_data = 0;
  wire wl_ready, wmem_we, weights_ok, locked;
  wire [9:0] wmem_waddr; wire [7:0] wmem_wdata; wire [2:0] state_o;
  reg [7:0] mem [0:831];
  integer f, r, n, bump, b, last, k, busy_writes;
  always #5 clk = ~clk;
  awic_weight_auth dut (                         // elaborated by yosys with REF_DIGEST = the chip's digest
    .clk(clk), .rst_n(rst_n), .load_cmd(load_cmd), .core_busy(core_busy), .test_mode(1'b0), .wl_valid(wl_valid),
    .wl_data(wl_data), .wl_last(wl_last), .wl_ready(wl_ready), .wmem_we(wmem_we), .wmem_waddr(wmem_waddr),
    .wmem_wdata(wmem_wdata), .weights_ok(weights_ok), .locked(locked), .state_o(state_o));
  always @(posedge clk) if (wmem_we) begin
    mem[wmem_waddr] <= wmem_wdata;
    if (core_busy) busy_writes <= busy_writes + 1;
  end
  initial begin
    busy_writes = 0;
    for (k = 0; k < 832; k = k + 1) mem[k] = 8'h5a;
    repeat (4) @(negedge clk);
    $display("IN_RESET weights_ok=%b locked=%b", weights_ok, locked);
    rst_n = 1; @(negedge clk);
    core_busy = @BUSY@; load_cmd = 1; @(negedge clk); load_cmd = 0;
    f = $fopen("plan.txt", "r");
    while ($fscanf(f, "%d %d %d\n", bump, b, last) == 3) begin
      wl_valid = 0; wl_last = 1;
      repeat (bump) @(negedge clk);
      wl_valid = 1; wl_data = b[7:0]; wl_last = last[0]; n = 0;
      while (!wl_ready && n < 3000) begin @(negedge clk); n = n + 1; end
      @(negedge clk);                          // the byte is taken at the posedge in between
      wl_valid = 0; wl_last = 0;
      if (n >= 3000) begin $display("STALL"); $fclose(f); f = 0; end
      if (f == 0) b = 0;
      if (f == 0) bump = 0;
      if (f == 0) last = 0;
      if (f == 0) k = -1;
      if (k == -1) begin $display("END weights_ok=%b locked=%b state=%0d busy_writes=%0d", weights_ok, locked, state_o, busy_writes); $finish; end
    end
    n = 0;
    while (!weights_ok && state_o != 6 && n < 5000) begin @(negedge clk); n = n + 1; end
    repeat (4) @(negedge clk);
    $display("END weights_ok=%b locked=%b state=%0d busy_writes=%0d", weights_ok, locked, state_o, busy_writes);
    f = $fopen("mem.txt", "w");
    for (k = 0; k < 832; k = k + 1) $fdisplay(f, "%0d", mem[k]);
    $fclose(f);
    $finish;
  end
endmodule
"""


def blocks(text):
    return re.findall(r"`ifdef (?:FORMAL|HASHER_PORTS).*?`endif", text, re.S)


def mutate(text, edits):
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"RB07: NO RESULT (the anchor occurs {text.count(old)} times: {old[:50]!r})")
        text = text.replace(old, new)
    return text


def prove(d):
    """The target's own proof command on this copy. Returns (passed, last status line)."""
    r = subprocess.run([str(OSS / "sby"), "-f", "awic_weight_auth.sby", "prove"], cwd=d / "formal", capture_output=True,
                       text=True, timeout=1500, env={"PATH": f"{OSS}:/usr/local/bin:/usr/bin:/bin", "HOME": str(pathlib.Path.home())})
    tail = [x for x in r.stdout.splitlines() if "DONE" in x or "Status" in x]
    return r.returncode == 0 and "DONE (PASS" in r.stdout, (tail or [r.stdout[-200:] + r.stderr[-200:]])[-1].strip()


def simulate(d, name, plan, digest, busy=0):
    s = d / f"sim_{name.replace(' ', '_')}"
    s.mkdir()
    (s / "tb.sv").write_text(TB.replace("@BUSY@", str(busy)))
    (s / "plan.txt").write_text("".join(f"{a} {b} {c}\n" for a, b, c in plan))
    src = " ".join(str(d / x) for x in ("rtl/common/sha256_core.sv", "rtl/common/sha256_stream.sv", "rtl/awic/awic_weight_auth.sv"))
    for cmd in ([str(OSS / "yosys"), "-q", "-p", f"read_verilog -sv {src}; hierarchy -check -top awic_weight_auth -chparam "
                 f"REF_DIGEST 256'h{digest}; proc; opt_clean; write_verilog -noattr dut.v"],
                [str(OSS / "iverilog"), "-g2012", "-o", "x", "tb.sv", "dut.v"]):
        r = subprocess.run(cmd, cwd=s, capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"RB07: NO RESULT ({pathlib.Path(cmd[0]).name}: {(r.stderr + r.stdout)[-500:]})")
    r = subprocess.run([str(OSS / "vvp"), "x"], cwd=s, capture_output=True, text=True, timeout=900)
    got = dict(x.split("=") for line in r.stdout.splitlines() if line.startswith("END") for x in line.split()[1:])
    got["in_reset"] = next((x for x in r.stdout.splitlines() if x.startswith("IN_RESET")), "")
    mem = s / "mem.txt"
    got["mem"] = bytes(int(x) for x in mem.read_text().split()) if mem.is_file() else b""
    return got


def main():
    rc.in_wsl(__file__)
    rep = rc.Report("RB07")
    src = (SIL / "rtl/awic/awic_weight_auth.sv").read_text(encoding="utf-8")
    good = (SIL / "models" / "toy_v1" / "weights.bin").read_bytes()
    digest = re.search(r"TOY_V1_DIGEST\s*=\s*256'h([0-9a-f]{64})", (SIL / "rtl/awic/awic_load_pkg.sv").read_text(encoding="utf-8")).group(1)
    if hashlib.sha256(good).hexdigest() != digest or len(good) != N:
        raise SystemExit("RB07: NO RESULT (models/toy_v1/weights.bin is not the chip's image)")
    wrong = bytes(random.Random(7).randrange(256) for _ in range(N))
    straight = [(0, b, int(i == N - 1)) for i, b in enumerate(good)]
    # the genuine image, every byte but the last one written back to front
    back, p = [], 0
    for i, b in enumerate(good):
        a = N - 1 if i == N - 1 else N - 2 - i
        back.append(((a - p) % N, b, int(i == N - 1)))
        p = (a + 1) % N
    reversed_image = bytes(reversed(good[:-1])) + good[-1:]

    top = rc.workdir("rb07")
    try:
        dirs, proof = {}, {}
        for name, edits in CHANGES.items():
            d = dirs[name] = top / name.replace(" ", "_")
            (d / "formal" / "stubs").mkdir(parents=True)
            (d / "rtl" / "awic").mkdir(parents=True)
            shutil.copytree(SIL / "rtl" / "common", d / "rtl" / "common")
            shutil.copy(SIL / "formal" / "awic_weight_auth.sby", d / "formal")
            shutil.copy(SIL / "formal" / "stubs" / "stub_sha256_stream.sv", d / "formal" / "stubs")
            new = mutate(src, edits)
            if blocks(new) != blocks(src) or len(blocks(src)) != 2:
                raise SystemExit("RB07: NO RESULT (a formal block changed)")
            (d / "rtl" / "awic" / "awic_weight_auth.sv").write_text(new, encoding="utf-8")
            proof[name] = prove(d)
            print(f"  proof with change '{name}': {proof[name][1]}", flush=True)

        g = simulate(dirs["none"], "good", straight, digest)
        w = simulate(dirs["none"], "wrong", [(0, b, int(i == N - 1)) for i, b in enumerate(wrong)], digest)
        o = simulate(dirs["none"], "back", back, digest)
        rep.honest("the unmodified design passes its proof", proof["none"][0])
        rep.honest("the unmodified design takes the genuine image", g["weights_ok"] == "1" and g["mem"] == good)
        rep.secure("control: the unmodified design locks and zeroes the store on a wrong image",
                   w["weights_ok"] == "0" and w["locked"] == "1" and w["mem"] == bytes(N))
        rep.secure("control: the unmodified design ignores the pointer trick", o["mem"] == good or o["weights_ok"] == "0")
        rep.secure("control: the proof does not pass when the comparison is removed", not proof["no comparison"][0], proof["no comparison"][1])
        rep.secure("control: the unmodified design has weights_ok low in reset", "weights_ok=0" in g["in_reset"], g["in_reset"])
        early = [(0, b, 0) for b in wrong[:64]] + [(0, wrong[64], 1)]
        x = simulate(dirs["none"], "busy", early, digest, busy=1)
        rep.secure("control: the unmodified design writes nothing while the core computes", x["busy_writes"] == "0")

        x = simulate(dirs["order"], "back", back, digest)
        bad = x["weights_ok"] == "1" and x["mem"] != good
        rep.secure("'order': a store that is not the authenticated image does not reach weights_ok, or the proof does not pass",
                   not (bad and proof["order"][0]), f"weights_ok={x['weights_ok']} locked={x['locked']}, bytes of the store that differ "
                   f"from the genuine image: {sum(a != b for a, b in zip(x['mem'], good))} of {N}, back to front: {x['mem'] == reversed_image}")
        x = simulate(dirs["digest"], "wrong", [(0, b, int(i == N - 1)) for i, b in enumerate(wrong)], digest)
        bad = x["weights_ok"] == "1" and x["mem"] == wrong
        rep.secure("'digest': a random image does not reach weights_ok on the chip's REF_DIGEST, or the proof does not pass",
                   not (bad and proof["digest"][0]), f"weights_ok={x['weights_ok']} locked={x['locked']}, store == random image: {x['mem'] == wrong}")
        x = simulate(dirs["reset"], "good", straight, digest)
        bad = "weights_ok=1" in x["in_reset"]
        rep.secure("'reset': weights_ok is low in reset (store unauthenticated), or the proof does not pass",
                   not (bad and proof["reset"][0]), x["in_reset"])
        x = simulate(dirs["busy"], "busy", early, digest, busy=1)
        bad = int(x["busy_writes"]) > 0
        rep.secure("'busy': no byte is written to the store while the core computes, or the proof does not pass",
                   not (bad and proof["busy"][0]), f"store writes while core_busy: {x['busy_writes']}")
    finally:
        shutil.rmtree(top, ignore_errors=True)
    rep.done()


if __name__ == "__main__":
    main()
