"""Black-box attack harness against beacon.py verify CLI.
Crafts inputs with py_ecc (public lib) + public drand signatures, drives beacon.py as subprocess.
Does NOT read beacon.py source. Reports accept/reject per case and flags security violations."""
import sys, os, json, hashlib, subprocess, tempfile
sys.stdout.reconfigure(encoding="utf-8")
import py_ecc.optimized_bls12_381 as o
from py_ecc.bls.point_compression import decompress_G1, compress_G1
from py_ecc.bls.g2_primitives import subgroup_check

ROOT = str(__import__('pathlib').Path(__file__).resolve().parents[4])
BEACON = os.path.join(ROOT, "benchmarks", "lucid_studio", "beacon.py")
SCRATCH = str(__import__('pathlib').Path(__import__('tempfile').gettempdir()) / 'cvf_rt18'); os.makedirs(SCRATCH, exist_ok=True)

# genuine quicknet round 1000
R = 1000
SIG_HEX = "b44679b9a59af2ec876b1a6b1ad52ea9b1615fc3982b19576350f93447cb1125e342b73a8dd2bacbe47e4b6b63ed5e39"
RAND_HEX = "fe290beca10872ef2fb164d2aa4442de4566183ec51c56ff3cd603d930e54fdd"
SIG980 = "817f7d7cc53912fbbe5e9726b020c9eda40eacd46de49fd9f9273c95e4cb40e530ba7f79f64c28aee01e95862b61c024"
q = o.field_modulus
r = o.curve_order

def write_nobom(text):
    fd, path = tempfile.mkstemp(suffix=".json", dir=SCRATCH)
    os.close(fd)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path

def verify_text(text):
    p = write_nobom(text)
    try:
        r = subprocess.run([sys.executable, "-I", BEACON, "verify", p],
                           capture_output=True, text=True, timeout=60)
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    finally:
        os.remove(p)

# ---- craft a low-order (cofactor) point Q in rE(Fp), order dividing h1 ----
def find_curve_point():
    x = 1
    while True:
        rhs = (pow(x, 3, q) + 4) % q
        y = pow(rhs, (q + 1) // 4, q)      # q = 3 mod 4
        if (y * y) % q == rhs:
            return (o.FQ(x), o.FQ(y), o.FQ(1))
        x += 1

def low_order_point():
    P0 = find_curve_point()
    Q = o.multiply(P0, r)                  # order divides cofactor h1
    assert not o.is_inf(Q), "P0 was in subgroup, retry"
    return Q

def g1_bytes_to_point(hexsig):
    z = int.from_bytes(bytes.fromhex(hexsig), "big")
    return decompress_G1(z)

def point_to_hex(pt):
    z = compress_G1(pt)
    return z.to_bytes(48, "big").hex()

S = g1_bytes_to_point(SIG_HEX)
Q = low_order_point()
Sp = o.add(S, Q)
SIGP_HEX = point_to_hex(Sp)
# sanity on our own craft (white-box on py_ecc only, not on beacon)
print("[craft] S in subgroup:", subgroup_check(S))
print("[craft] S' in subgroup:", subgroup_check(Sp))
print("[craft] S' != S bytes:", SIGP_HEX != SIG_HEX)
print("[craft] S' randomness:", hashlib.sha256(bytes.fromhex(SIGP_HEX)).hexdigest())
print()

# negated point
Sneg = o.neg(S)
SIGNEG_HEX = point_to_hex(Sneg)
# infinity compressed: 0xc0 then zeros
INF_HEX = "c0" + "00" * 47
# non-canonical x+q (second encoding of same x) with compression+sign bits preserved
z = int.from_bytes(bytes.fromhex(SIG_HEX), "big")
xmask = (1 << 381) - 1
flags = z >> 381
xcoord = z & xmask
x_plus_q = xcoord + q
NONCANON_OK = x_plus_q < (1 << 381)
NONCANON_HEX = (((flags << 381) | x_plus_q)).to_bytes(48, "big").hex() if NONCANON_OK else None

cases = []
def add_case(name, text, accept_is_break, note=""):
    cases.append((name, text, accept_is_break, note))

base = {"round": R, "signature": SIG_HEX, "randomness": RAND_HEX}
add_case("CONTROL genuine round 1000", json.dumps(base), False, "must ACCEPT")
add_case("CONTROL genuine, randomness omitted", json.dumps({"round": R, "signature": SIG_HEX}), False, "must ACCEPT (beacon computes randomness)")

# RB01 candidate: out-of-subgroup signature (low-order add) -> prover-chosen randomness
add_case("SUBGROUP S+Q (out of subgroup, no randomness)",
         json.dumps({"round": R, "signature": SIGP_HEX}), True,
         "accept => no subgroup check => prover-chosen randomness")
add_case("SUBGROUP S+Q with prover randomness=SHA256(S')",
         json.dumps({"round": R, "signature": SIGP_HEX,
                     "randomness": hashlib.sha256(bytes.fromhex(SIGP_HEX)).hexdigest()}), True,
         "accept => forged randomness accepted")

add_case("OTHER-ROUND sig (round 980's sig on round 1000)",
         json.dumps({"round": R, "signature": SIG980}), True, "must REJECT")
add_case("NEGATED point",
         json.dumps({"round": R, "signature": SIGNEG_HEX}), True, "must REJECT")
add_case("BITFLIP first byte",
         json.dumps({"round": R, "signature": ("00" + SIG_HEX[2:])}), True, "must REJECT (likely not on curve)")
add_case("POINT AT INFINITY",
         json.dumps({"round": R, "signature": INF_HEX}), True, "must REJECT")
if NONCANON_HEX:
    add_case("NON-CANONICAL x+q (second encoding)",
             json.dumps({"round": R, "signature": NONCANON_HEX}), True, "must REJECT (x>=q non-canonical)")

# encoding leniency (same point -> harmless if accepted)
add_case("UPPERCASE hex (same sig)",
         json.dumps({"round": R, "signature": SIG_HEX.upper(), "randomness": RAND_HEX}), False, "same point; accept harmless")
add_case("0x PREFIX hex",
         json.dumps({"round": R, "signature": "0x" + SIG_HEX}), False, "parse behaviour")
add_case("SPACES in hex",
         json.dumps({"round": R, "signature": SIG_HEX[:8] + " " + SIG_HEX[8:]}), False, "parse behaviour")
add_case("WRONG LENGTH 47 bytes",
         json.dumps({"round": R, "signature": SIG_HEX[:-2]}), True, "must REJECT")
add_case("WRONG LENGTH 49 bytes",
         json.dumps({"round": R, "signature": SIG_HEX + "ab"}), True, "must REJECT")

# randomness field
add_case("RANDOMNESS empty string",
         json.dumps({"round": R, "signature": SIG_HEX, "randomness": ""}), True, "must REJECT")
add_case("RANDOMNESS wrong (zeros)",
         json.dumps({"round": R, "signature": SIG_HEX, "randomness": "00" * 32}), True, "must REJECT")

# round type confusion (genuine round-1000 sig) -> message must bind to 1000 only
add_case("ROUND bool true + round-1000 sig", json.dumps({"round": True, "signature": SIG_HEX}), True, "must REJECT (true!=1000)")
add_case("ROUND float 1000.0 + sig", '{"round": 1000.0, "signature": "%s"}' % SIG_HEX, False, "1000.0==1000; accept harmless but note typing")
add_case("ROUND string '1000' + sig", json.dumps({"round": "1000", "signature": SIG_HEX}), False, "string coercion note")
add_case("ROUND zero + round-1000 sig", json.dumps({"round": 0, "signature": SIG_HEX}), True, "must REJECT")
add_case("ROUND negative + sig", json.dumps({"round": -1, "signature": SIG_HEX}), True, "must REJECT")
add_case("ROUND 2**64 + sig", json.dumps({"round": 2**64, "signature": SIG_HEX}), True, "must REJECT/no-pass")
add_case("ROUND 2**64+1000 (mod-2^64 collide?) + sig", json.dumps({"round": 2**64 + 1000, "signature": SIG_HEX}), True, "must REJECT")

# duplicate keys: good then other-round sig last
add_case("DUP KEYS signature good-then-980",
         '{"round":1000,"signature":"%s","signature":"%s"}' % (SIG_HEX, SIG980), True, "if last(980) used must REJECT")
add_case("DUP KEYS signature 980-then-good",
         '{"round":1000,"signature":"%s","signature":"%s"}' % (SIG980, SIG_HEX), False, "if last(good) used accept harmless")

# chain / public-key override in file
add_case("EXTRA public_key wrong (does file override pinned key?)",
         json.dumps({"round": R, "signature": SIG_HEX, "randomness": RAND_HEX,
                     "public_key": "00" * 96}), False,
         "if this now REJECTS genuine => beacon reads file key (escalate)")
add_case("EXTRA chain field",
         json.dumps({"round": R, "signature": SIG_HEX, "randomness": RAND_HEX, "chain": "attacker"}), False, "override probe")

breaks = []
print("%-52s %-6s %-6s %s" % ("CASE", "exit", "verdict", "note"))
print("-" * 110)
for name, text, accept_is_break, note in cases:
    code, out, err = verify_text(text)
    accepted = (code == 0)
    if accepted and accept_is_break:
        verdict = "BREAK"
        breaks.append((name, out, err))
    elif (not accepted) and (not accept_is_break) and name.startswith("CONTROL"):
        verdict = "FAILCTL"   # control should accept
    else:
        verdict = "ok"
    short_err = (err.splitlines()[-1] if err else "")[:40]
    print("%-52s %-6s %-6s %s" % (name[:52], code, verdict, (out[:30] or short_err)))

print()
print("=== BREAKS (forgery accepted) ===")
for b in breaks:
    print("  ", b[0], "| stdout:", b[1][:60])
if not breaks:
    print("   none")
