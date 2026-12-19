"""Scale-file activity (Phase 8, FlashProve gap (a)): a Python copy of `lean/ZkResearch/ScaleFile.lean`,
run on FlashProve's stored scale files, checked against `#eval` of the Lean definitions.

    python -I scale_activity.py FLASHPROVE_DIR OUT_JSON [--random N]

1. The three table entries that `ref_layer_active` assumes (Ts 128 = 20, Ts 64 = 9, Sig 0 = 32,768),
   from FlashProve's table definitions (integrations/vllm/integer_model/integer_model/tables.py,
   `silu_table`, `sigmoid_table`; transcribed below, not imported).
2. Every stored example's KL.bin and policy.txt: the check (`layerActive`) at every layer, and whether
   `normed_dot_zero` switches off its attention (M1 = K1 + δ, kv ≥ 2δ + 20) or its feed-forward
   block (M2 = K2 + δ, ku ≥ 2δ + 20).
3. FlashProve's `wIdle` (Cm/Rel2Idle.lean) as a 48-layer file.
4. A census of the attention words (M1, K1, kv, ko) in FlashProve's ranges at eps 1, dh 128: how many
   pass the check, how many `normed_dot_zero` switches off, and how many neither (the check is
   sufficient, not necessary).
5. A differential test of the transcription: N random layers (and the reference and idle words) are
   evaluated here and by `#eval` of the Lean file (`lake env lean`, from packages/zk-research); every
   value must agree.
Nothing here touches a GPU or a model's weights.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import random
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ZK = HERE.parent
REPO = ZK.parent.parent

# ------------------------------------------------------------------------- transcription of ScaleFile.lean


def ediv(a: int, b: int) -> int:
    """Lean's `Int` division (`Int.ediv`): b = 0 gives 0; for b > 0 it is floor division."""
    if b == 0:
        return 0
    q = a // b
    return q if b > 0 or a % b == 0 else q + 1  # only b > 0 occurs here


def round_shift(a: int, k: int) -> int:
    return ediv(a + 2 ** max(k - 1, 0), 2 ** k)  # Nat subtraction: 0 - 1 = 0


def clamp(a: int, b: int) -> int:
    return min(max(a, -b), b)


def balanced_low_byte(a: int) -> int:
    return (a + 128) % 256 - 128


def high_part(gw: int) -> int:
    return ediv(gw - balanced_low_byte(gw), 256)


def gate_key(gw: int) -> int:
    return 256 * clamp(high_part(gw), 127) + balanced_low_byte(gw)


def reciprocal(bits: int, r: int) -> int:
    return ediv(2 ** bits + r // 2, r)


def quotient(bits: int, shift: int, r: int, x: int) -> int:
    return round_shift(x * reciprocal(bits, r), shift)


def norm_entry(bits: int, shift: int, r: int, x: int) -> int:
    return clamp(quotient(bits, shift, r, x), 2047)


CANDS = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4095]
FIELDS = ("kq", "kk", "kv", "ko", "kg", "ku", "kd", "M1", "K1", "M2", "K2", "sh", "rp", "eps1", "eps2",
          "moe", "kr", "kgR", "kuR")


def w_root(M: int) -> int:
    return 2 ** min(M, 38)


def in_q(a: int) -> bool:
    return -32768 <= a <= 32767


def in_gh(a: int) -> bool:
    return -16384 <= a <= 16383


def shifts_ok(w: dict) -> bool:
    return all(w[k] >= 1 for k in ("kq", "kk", "kv", "ko", "kg", "ku", "kd", "K1", "K2", "kr", "kgR", "kuR"))


def norm_w(M: int, K: int) -> int:
    return norm_entry(M, K, w_root(M), w_root(M))


def quot_w(M: int, K: int) -> int:
    return quotient(M, K, w_root(M), w_root(M))


def attn_value(w, wv):
    return round_shift(norm_w(w["M1"], w["K1"]) * wv, w["kv"])


def attn_add(d, w, wv, wo):
    return round_shift(d["dh"] * (clamp(attn_value(w, wv), 2047) * wo), w["ko"])


def attn_active(d, w) -> bool:
    return (w["eps1"] <= 2 * w_root(w["M1"]) and in_q(quot_w(w["M1"], w["K1"])) and
            any(in_q(attn_value(w, wv)) and any(attn_add(d, w, wv, wo) != 0 for wo in CANDS) for wv in CANDS))


def ff_gate(w):
    return round_shift(norm_w(w["M2"], w["K2"]) * 4095, w["kg"])


def ff_key(w):
    return gate_key(ff_gate(w))


def ff_up(w, wu):
    return round_shift(norm_w(w["M2"], w["K2"]) * wu, w["ku"])


def ff_units(d, w):
    return d["fe"] if w["moe"] else d["f"]


def ff_add(d, w, s, wu, wd):
    return round_shift(ff_units(d, w) * (s * ff_up(w, wu) * wd), w["kd"])


def ff_active(d, w, s) -> bool:
    return (w["eps2"] <= 2 * w_root(w["M2"]) and in_q(quot_w(w["M2"], w["K2"])) and in_gh(high_part(ff_gate(w)))
            and any(in_q(ff_up(w, wu)) and any(ff_add(d, w, s, wu, wd) != 0 for wd in CANDS) for wu in CANDS))


def rt_in(w, sc):
    return round_shift(sc * norm_w(w["M2"], w["K2"]), 16)


def rt_gate(w, sc):
    return round_shift(rt_in(w, sc) * 4095, w["kgR"])


def rt_key(w, sc):
    return gate_key(rt_gate(w, sc))


def rt_up(w, sc, wu):
    return round_shift(rt_in(w, sc) * wu, w["kuR"])


def rt_add(d, w, sc, s, wu, wd):
    return round_shift(d["fe"] * (s * rt_up(w, sc, wu) * wd), w["kd"])


def rt_active(d, w, sc, s) -> bool:
    return (not w["moe"]) or (in_gh(high_part(rt_gate(w, sc))) and any(
        in_q(rt_up(w, sc, wu)) and any(rt_add(d, w, sc, s, wu, wd) != 0 for wd in CANDS) for wu in CANDS))


def layer_active(ts, sig, d, w) -> dict:
    a = attn_active(d, w)
    f = ff_active(d, w, ts(ff_key(w)))
    r = rt_active(d, w, sig(0), ts(rt_key(w, sig(0))))
    return {"shifts": shifts_ok(w), "attention": a, "feed_forward": f, "routed": r,
            "active": shifts_ok(w) and a and f and r}


def off_by_theorem(M: int, K: int, k: int) -> bool:
    """`normed_dot_zero`: exponent M = K + δ (δ ≥ 0), shift K ≥ 1, next shift k ≥ 2δ + 20."""
    return K >= 1 and M >= K and k >= 2 * (M - K) + 20


# ------------------------------------------------------------------------- FlashProve's tables (tables.py)


def rha(v: float) -> int:
    return math.floor(v + 0.5) if v >= 0 else -math.floor(-v + 0.5)


def make_ts(eg: int = 8, smax: int = 4095):
    def ts(c: int) -> int:
        z = min(max(c, -(64 << eg)), (64 << eg) - 1) / float(1 << eg)
        s = z / (1.0 + math.exp(-z))
        return min(max(rha(64.0 * s), -smax), smax)
    return ts


def sig(c: int) -> int:
    return 16 * rha(4096.0 / (1.0 + math.exp(-c / 256.0)))


# ------------------------------------------------------------------------- stored files


def read_policy(path: Path) -> dict:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("-").isdigit():
            out.setdefault(parts[0], int(parts[1]))
    return out


def decode_scales(kl: Path, pol: dict) -> list[dict]:
    b = kl.read_bytes()
    words = struct.unpack("<%dI" % (len(b) // 4), b)
    L, NE = pol["L"], pol.get("NE", 0)
    moe = [NE > 0 and l % 2 == 1 for l in range(L)]
    assert len(words) == 13 * L + 3 * sum(moe), (kl, len(words))
    eps1 = pol["eps1_lo"] + (pol["eps1_hi"] << 32)
    eps2 = pol["eps2_lo"] + (pol["eps2_hi"] << 32)
    out, routed = [], iter([words[13 * L + 3 * i: 13 * L + 3 * i + 3] for i in range(sum(moe))])
    for l in range(L):
        w = dict(zip(FIELDS[:13], words[13 * l: 13 * l + 13]))
        kr, kgR, kuR = next(routed) if moe[l] else (1, 1, 1)
        w.update(eps1=eps1, eps2=eps2, moe=moe[l], kr=kr, kgR=kgR, kuR=kuR)
        out.append(w)
    return out


REF = dict(kq=29, kk=29, kv=17, ko=17, kg=16, ku=20, kd=19, M1=44, K1=30, M2=44, K2=30, sh=8, rp=1, eps1=53687,
           eps2=53687, moe=False, kr=17, kgR=16, kuR=20)
IDLE = dict(kq=16, kk=16, kv=24, ko=19, kg=24, ku=24, kd=19, M1=24, K1=24, M2=24, K2=24, sh=8, rp=1, eps1=1,
            eps2=1, moe=False, kr=24, kgR=24, kuR=24)
REF_DIMS = {"dh": 128, "f": 16384, "fe": 8192}


def census() -> dict:
    """Attention words in FlashProve's admitted ranges (normInRange: 24 ≤ M ≤ 47, 17 ≤ K ≤ 32, K ≤ M ≤ K + 14;
    kv 1..24, ko 1..19), eps 1, dh 128."""
    d = {"dh": 128, "f": 0, "fe": 0}
    tally = {"words": 0, "check_passes": 0, "off_by_theorem": 0, "neither": 0, "both": 0}
    by_delta = {}
    for M in range(24, 48):
        for K in range(17, 33):
            if not (K <= M <= K + 14):
                continue
            for kv in range(1, 25):
                for ko in range(1, 20):
                    w = dict(IDLE, M1=M, K1=K, kv=kv, ko=ko)
                    a, z = attn_active(d, w), off_by_theorem(M, K, kv)
                    tally["words"] += 1
                    tally["check_passes"] += a
                    tally["off_by_theorem"] += z
                    tally["both"] += a and z
                    tally["neither"] += not a and not z
                    t = by_delta.setdefault(M - K, [0, 0, 0, 0])
                    t[0] += 1
                    t[1] += a
                    t[2] += z
                    t[3] += not a and not z
    tally["by_delta_words_pass_off_neither"] = {str(k): v for k, v in sorted(by_delta.items())}
    return tally


# ------------------------------------------------------------------------- differential test against Lean


def lean_words(w: dict) -> str:
    vals = ", ".join(f"{k} := {('true' if w[k] else 'false') if k == 'moe' else w[k]}" for k in FIELDS)
    return "{ " + vals + " }"


def random_word(rng: random.Random) -> dict:
    def pick(lo, hi, edge=0.15):
        return rng.choice([lo, hi, 0, 1]) if rng.random() < edge else rng.randint(lo, hi)
    M1, M2 = pick(1, 47), pick(1, 47)
    return dict(kq=pick(1, 32), kk=pick(1, 32), kv=pick(1, 26), ko=pick(1, 21), kg=pick(1, 26), ku=pick(1, 26),
                kd=pick(1, 21), M1=M1, K1=pick(1, max(M1, 1) + 2), M2=M2, K2=pick(1, max(M2, 1) + 2), sh=pick(4, 12),
                rp=rng.randint(0, 1), eps1=rng.choice([1, 2, 53687, rng.randint(1, 2 ** 40), rng.randint(1, 2 ** 48)]),
                eps2=rng.choice([1, 2, 53687, rng.randint(1, 2 ** 40), rng.randint(1, 2 ** 48)]),
                moe=rng.random() < 0.5, kr=pick(1, 24), kgR=pick(1, 24), kuR=pick(1, 24))


def random_dims(rng: random.Random) -> dict:
    return rng.choice([REF_DIMS, {"dh": 128, "f": 1024, "fe": 512},
                       {"dh": rng.randint(1, 256), "f": rng.randint(1, 32768), "fe": rng.randint(1, 16384)}])


def lean_diff(n: int, seed: int) -> dict:
    rng = random.Random(seed)
    ts = make_ts()
    cases = [(REF_DIMS, REF), (REF_DIMS, dict(REF, moe=True)), (REF_DIMS, IDLE), (REF_DIMS, dict(IDLE, moe=True))]
    cases += [(random_dims(rng), random_word(rng)) for _ in range(n)]
    lines = ["import ZkResearch.ScaleFile", "open ZkResearch.Scale", "",
             "def tsOf (l : List (Int × Int)) (c : Int) : Int := match l.find? (·.1 == c) with",
             "  | some p => p.2", "  | none => -999999", "def sigOf (c : Int) : Int := if c = 0 then 32768 else -999999", ""]
    expect = []
    for i, (d, w) in enumerate(cases):
        k1, k2 = ff_key(w), rt_key(w, sig(0))
        table = f"[({k1}, {ts(k1)}), ({k2}, {ts(k2)})]"
        la = layer_active(ts, sig, d, w)
        expect.append(f"{i} {k1} {k2} {int(la['attention'])} {int(la['feed_forward'])} {int(la['routed'])} "
                      f"{int(la['active'])} {attn_value(w, 4095)} {ff_up(w, 4095)} {quot_w(w['M1'], w['K1'])}")
        lines.append(f"#eval let w : Words := {lean_words(w)}; let d : Dims := {{ dh := {d['dh']}, f := {d['f']}, "
                     f"fe := {d['fe']} }}; let t := tsOf {table}; "
                     f"s!\"{i} {{ffKey w}} {{rtKey w 32768}} {{(attnActive d w).toNat}} "
                     f"{{(ffActive d w (t (ffKey w))).toNat}} {{(rtActive d w 32768 (t (rtKey w 32768))).toNat}} "
                     f"{{(layerActive t sigOf d w).toNat}} {{attnValue w 4095}} {{ffUp w 4095}} {{quotW w.M1 w.K1}}\"")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "ScaleDiff.lean"
        src.write_text("\n".join(lines) + "\n", encoding="utf-8")
        t0 = time.time()
        res = subprocess.run(["lake", "env", "lean", str(src)], cwd=str(ZK), capture_output=True, text=True)
        wall = time.time() - t0
    got = [ln.strip().strip('"') for ln in res.stdout.splitlines() if ln.strip().startswith('"')]
    mism = [(e, g) for e, g in zip(expect, got) if e != g]
    return {"cases": len(cases), "seed": seed, "lean_exit": res.returncode, "lean_lines": len(got),
            "mismatches": len(mism) + abs(len(expect) - len(got)), "first_mismatches": mism[:5],
            "stderr_tail": res.stderr[-400:], "lean_wall_s": round(wall, 1),
            "agree": res.returncode == 0 and len(got) == len(expect) and not mism,
            "fields_compared": "ffKey, rtKey at Sig 0, attnActive, ffActive, rtActive, layerActive, "
                               "attnValue at 4095, ffUp at 4095, quotW of the first norm"}


# ------------------------------------------------------------------------- main


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("flashprove", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--random", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=8)
    a = ap.parse_args(argv)
    t0 = time.time()
    ts = make_ts()
    doc = {"schema": "cvf-scale-activity/1",
           "tables": {"Ts_128": ts(128), "Ts_64": ts(64), "Sig_0": sig(0), "eg": 8, "smax": 4095,
                      "assumed_by_ref_layer_active": {"Ts_128": 20, "Ts_64": 9, "Sig_0": 32768}},
           "examples": {}}
    doc["tables"]["match"] = (doc["tables"]["Ts_128"], doc["tables"]["Ts_64"], doc["tables"]["Sig_0"]) == (20, 9, 32768)
    for cfg in sorted(a.flashprove.glob("examples/*/config")):
        kl, pol = cfg / "KL.bin", cfg / "policy.txt"
        if not (kl.exists() and pol.exists()):
            continue
        p = read_policy(pol)
        d = {"dh": p["dh"], "f": p["f"], "fe": p["fe"]}
        layers = decode_scales(kl, p)
        res = [layer_active(make_ts(p.get("eg", 8), p.get("smax", 4095)), sig, d, w) for w in layers]
        doc["examples"][cfg.parent.name] = {
            "kl_sha256": hashlib.sha256(kl.read_bytes()).hexdigest(), "layers": len(layers),
            "mixture_layers": sum(w["moe"] for w in layers), "dims": d, "eps1": layers[0]["eps1"],
            "policy_C_theta_cap": [p.get("C"), p.get("theta"), p.get("cap")],
            "layers_active": sum(r["active"] for r in res),
            "failing_layers": [i for i, r in enumerate(res) if not r["active"]],
            "attention_off_by_theorem": sum(off_by_theorem(w["M1"], w["K1"], w["kv"]) for w in layers),
            "feed_forward_off_by_theorem": sum(off_by_theorem(w["M2"], w["K2"], w["ku"]) for w in layers),
            "allBlocksActive": all(r["active"] for r in res)}
    idle = [dict(IDLE, moe=(l % 2 == 1)) for l in range(48)]
    doc["wIdle_48_layers"] = {"layers_active": sum(layer_active(ts, sig, REF_DIMS, w)["active"] for w in idle),
                              "attention_off_by_theorem": sum(off_by_theorem(24, 24, 24) for _ in idle),
                              "allBlocksActive": False if idle else True}
    doc["census_attention"] = census()
    doc["lean_differential"] = lean_diff(a.random, a.seed)
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], capture_output=True,
                                text=True).stdout.strip())
    doc.update({"commit": commit, "working_tree_dirty": dirty, "python": platform.python_version(),
                "platform": platform.processor(), "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "lean_file_sha256": hashlib.sha256((ZK / "lean" / "ZkResearch" / "ScaleFile.lean").read_bytes()).hexdigest(),
                "tag": f"[MEASURED_CPU:{platform.processor() or 'cpu'}:{commit[:7]}]", "wall_s": round(time.time() - t0, 1)})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: doc[k] for k in ("tables", "wIdle_48_layers")}, indent=1))
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "kl_sha256"} for k, v in doc["examples"].items()}, indent=1))
    print(json.dumps({k: v for k, v in doc["census_attention"].items() if k != "by_delta_words_pass_off_neither"}))
    print(json.dumps({k: v for k, v in doc["lean_differential"].items() if k != "stderr_tail"}, indent=1))
    ok = doc["tables"]["match"] and doc["lean_differential"]["agree"] and doc["wIdle_48_layers"]["layers_active"] == 0
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
