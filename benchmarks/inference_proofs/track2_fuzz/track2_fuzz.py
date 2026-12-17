"""Apart Track 2 zkML soundness fuzzer for cvf-gpt2: forged proofs, each with a positive control.

Every attack forges a proof for a reply that is NOT the committed model's greedy reply, and records
  real      the verdict of the real verifier (cvfgpt2.proof.verify): it must reject;
  weakened  the verdict of the same verifier with exactly one defense removed. The defense is removed by
            patching this process's copy of cvfgpt2 for the duration of one call (`weakened`); cvfgpt2 itself
            has no switch that turns a check off. The weakened verifier must ACCEPT: that shows the forgery
            is real and that the named defense is what stops it.

Attacks (each changes the LAST reply token, which no later position reads, so only its logits row changes):
  range-shift  missing range proofs. One logits accumulator is moved by -p or +p. It stays congruent mod p, so
               every Freivalds check still passes. Weakened: the accumulator bound is 2^31 - 1 (no range check).
  fs-unbound   Fiat-Shamir binding. The weakened transcript omits acts.bin, so the challenges are known before
               the accumulators are chosen. The forger boosts one token's logit by D and solves a small lattice
               problem (LLL) for changes to 14 other logits that cancel D in all five Freivalds checks of the
               logits product. Every value stays in range.
  embed-swap   multiplicity malleability (R01's family: a check that binds a multiset, not positions). The
               embedding rows of two prompt positions with different tokens are swapped and the whole forward
               pass is recomputed honestly from the swapped rows. Weakened: the embedding check weighs every
               position by 1, so it sees only how many times each token occurs (b_v = count of v) and not where.
Random fuzz: single-bit flips at random offsets of acts.bin and pcs.bin, and random 4-byte rewrites; every
one must be rejected.

Usage: python track2_fuzz.py OUT_JSON [--work DIR] [--flips N] [--rewrites N] [--seed S]
(the tiny random model of systems/cvf-gpt2/tests/tinymodel.py; no weights are downloaded).
"""
from __future__ import annotations

import argparse
import contextlib
import json
import random
import shutil
import sys
import time
from fractions import Fraction
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SYSTEM = HERE.parent / "systems" / "cvf-gpt2"
sys.path.insert(0, str(SYSTEM))
sys.path.insert(0, str(SYSTEM / "tests"))

from cvfgpt2 import field as F  # noqa: E402
from cvfgpt2 import model as Mdl  # noqa: E402
from cvfgpt2 import proof as Pf  # noqa: E402

P = F.P


# ------------------------------------------------------------------------------------------ weakened verifiers
@contextlib.contextmanager
def weakened(defense: str):
    """Remove one defense from this process's cvfgpt2 for the duration of the block, then restore it."""
    saved = []
    if defense == "range":
        saved.append((Pf, "acc_bound", Pf.acc_bound))
        Pf.acc_bound = lambda d_in: (1 << 31) - 1
    elif defense == "fs-acts":
        orig = Pf.seed0
        saved.append((Pf, "seed0", orig))
        Pf.seed0 = lambda cid, vk_raw, prompt, reply, acts: orig(cid, vk_raw, prompt, reply, b"")
    elif defense == "embed-positions":
        orig = F.challenges
        saved.append((F, "challenges", orig))
        F.challenges = lambda seed, label, count: (np.ones(count, dtype=np.int64) if label.startswith(b"rho/emb/")
                                                  else orig(seed, label, count))
    else:
        raise ValueError(defense)
    try:
        yield
    finally:
        for mod, name, val in saved:
            setattr(mod, name, val)


def verdict(state: Path, cid: str, prompt, reply, proof: Path) -> str:
    try:
        Pf.verify(state / Pf.VK_FILE, state / Pf.PARAMS_FILE, cid, list(prompt), list(reply), proof)
        return "accept"
    except Pf.Reject as e:
        return f"reject: {e}"
    except Exception as e:  # noqa: BLE001  a crash is no verdict: recorded, and it fails the run
        return f"error: {type(e).__name__}: {e}"


# ------------------------------------------------------------------------------------------ helpers
def last_row_scores(prover, tr, n_reply):
    """(acc row, per-token positive weights w_v = s_x * wte_s[v]) of the last reply position."""
    acc = tr["acc"]["logits"].astype(np.int64)
    xq = tr["xq"]["logits"]
    # s_x of the last row is not stored in tr; recompute it from the forward's quantization input is not needed:
    # argmax compares acc[v] * s_x * wte_s[v] and s_x > 0 is shared by the row, so wte_s alone ranks the tokens.
    del xq
    return acc[n_reply - 1].copy(), prover.params["wte.s"].astype(np.float64)


def forged_tr(tr, logits_row_delta: dict[int, int], n_reply: int) -> dict:
    out = {"E": tr["E"], "P": tr["P"], "xq": tr["xq"], "acc": dict(tr["acc"])}
    acc = tr["acc"]["logits"].astype(np.int64).copy()
    for v, d in logits_row_delta.items():
        acc[n_reply - 1, v] += d
    if acc.min() < -(1 << 31) or acc.max() >= 1 << 31:
        raise ValueError("forged accumulator does not fit int32")
    out["acc"]["logits"] = acc.astype(np.int32)
    return out


def argmax_last(acc_row: np.ndarray, w: np.ndarray) -> int:
    return int(np.argmax(acc_row.astype(np.float64) * w))


# ------------------------------------------------------------------------------------------ range-shift
def attack_range_shift(prover, state, cid, prompt, reply, work: Path) -> dict:
    tr = prover.trace(prompt, reply)
    n = len(reply)
    row, w = last_row_scores(prover, tr, n)
    honest = argmax_last(row, w)
    order = np.argsort(-(row.astype(np.float64) * w))
    for v in order[1:]:
        v = int(v)
        if row[v] + P < (1 << 31) and argmax_last(np.where(np.arange(row.size) == v, row + P, row), w) == v:
            break
    else:
        raise RuntimeError("no token can be lifted by p")
    forged_reply = list(reply[:-1]) + [v]
    ftr = forged_tr(tr, {v: P}, n)
    out = {"attack": "range-shift", "defense": "accumulator range check (|acc| <= d_in * 2047 * 127 < p/2)",
           "honest_last_token": honest, "forged_last_token": v, "shift": "+p"}
    real_dir = work / "range-real"
    prover.finish(cid, prompt, forged_reply, ftr, real_dir)
    out["real"] = verdict(state, cid, prompt, forged_reply, real_dir)
    with weakened("range"):
        out["weakened"] = verdict(state, cid, prompt, forged_reply, real_dir)
    return out


# ------------------------------------------------------------------------------------------ fs-unbound
def _inv_mat_mod(A: list[list[int]]) -> list[list[int]]:
    n = len(A)
    M = [list(map(int, row)) + [int(i == j) for j in range(n)] for i, row in enumerate(A)]
    for c in range(n):
        piv = next(r for r in range(c, n) if M[r][c] % P)
        M[c], M[piv] = M[piv], M[c]
        inv = pow(M[c][c], P - 2, P)
        M[c] = [x * inv % P for x in M[c]]
        for r in range(n):
            if r != c and M[r][c] % P:
                f = M[r][c]
                M[r] = [(x - f * y) % P for x, y in zip(M[r], M[c])]
    return [row[n:] for row in M]


def lll(B: list[list[int]], delta: Fraction = Fraction(99, 100)) -> list[list[int]]:
    """Textbook LLL with exact rational Gram-Schmidt (small dimensions only)."""
    B = [list(map(int, r)) for r in B]
    n = len(B)
    Bs: list = [None] * n
    Bn: list = [None] * n
    mu = [[Fraction(0)] * n for _ in range(n)]

    def gs(i):
        v = [Fraction(x) for x in B[i]]
        for j in range(i):
            mu[i][j] = sum(Fraction(x) * y for x, y in zip(B[i], Bs[j])) / Bn[j]
            v = [a - mu[i][j] * b for a, b in zip(v, Bs[j])]
        Bs[i], Bn[i] = v, sum(a * a for a in v)

    for i in range(n):
        gs(i)
    k = 1
    while k < n:
        for j in range(k - 1, -1, -1):
            q = round(mu[k][j])
            if q:
                B[k] = [a - q * b for a, b in zip(B[k], B[j])]
                for i in range(j):
                    mu[k][i] -= q * mu[j][i]
                mu[k][j] -= q
        if Bn[k] >= (delta - mu[k][k - 1] ** 2) * Bn[k - 1]:
            k += 1
        else:
            B[k], B[k - 1] = B[k - 1], B[k]
            for i in range(k - 1, n):
                gs(i)
            k = max(k - 1, 1)
    return B


def small_solution(A: list[list[int]], b: list[int], scale: int = 2048) -> list[int]:
    """A short integer x with A x = b (mod p): A is m x k with m < k. Basis of {x : A x = 0 mod p} from the
    first m columns, a particular solution, then LLL on the embedding lattice."""
    m, k = len(A), len(A[0])
    A1 = [row[:m] for row in A]
    A1i = _inv_mat_mod(A1)
    # x_head = A1^-1 (b - A2 x_tail)
    basis = []
    for j in range(m, k):
        col = [A[i][j] for i in range(m)]
        head = [-sum(A1i[r][i] * col[i] for i in range(m)) % P for r in range(m)]
        basis.append(head + [int(t == j) for t in range(m, k)] + [0])
    for r in range(m):
        basis.append([P * int(t == r) for t in range(k)] + [0])
    x0_head = [sum(A1i[r][i] * b[i] for i in range(m)) % P for r in range(m)]
    basis.append(x0_head + [0] * (k - m) + [scale])
    red = lll(basis)
    for row in red:
        if abs(row[-1]) == scale:
            x = [c * (1 if row[-1] > 0 else -1) for c in row[:-1]]
            if all(sum(A[i][j] * x[j] for j in range(k)) % P == b[i] % P for i in range(m)):
                return x
    raise RuntimeError("no short solution in the reduced basis")


def attack_fs_unbound(prover, state, cid, prompt, reply, work: Path, n_comp: int = 14) -> dict:
    tr = prover.trace(prompt, reply)
    n = len(reply)
    row, w = last_row_scores(prover, tr, n)
    honest = argmax_last(row, w)
    scores = row.astype(np.float64) * w
    order = np.argsort(-scores)
    v = int(order[1])  # the runner-up: the smallest lift
    top = scores[honest]
    D = int(np.floor(top / w[v] - row[v])) + 1
    D += max(1, abs(D) // 50)  # margin for the compensation changes
    comp = [int(u) for u in order[::-1][:n_comp]]  # the lowest-scoring tokens
    forged_reply = list(reply[:-1]) + [v]
    out = {"attack": "fs-unbound", "defense": "acts.bin hashed into the transcript before the challenges",
           "honest_last_token": honest, "forged_last_token": v, "lift": D, "compensated_tokens": len(comp)}
    with weakened("fs-acts"):
        # the challenges the weakened transcript draws: they do not depend on acts.bin, so they are known now
        lay = Pf.Layout(prover.cfg, len(prompt), n)
        s0 = Pf.seed0(cid, prover.vk_raw, list(prompt), forged_reply, b"ignored")
        rs = [F.challenges(s0, f"r/logits/{rep}".encode(), prover.cfg.vocab) for rep in range(Pf.SIGMA_F)]
        A = [[int(r[u]) for u in comp] for r in rs]
        b = [(-int(r[v]) * D) % P for r in rs]
        x = small_solution(A, b)
        delta = {v: D}
        for u, xu in zip(comp, x):
            delta[u] = delta.get(u, 0) + xu
        ftr = forged_tr(tr, delta, n)
        frow = ftr["acc"]["logits"][n - 1].astype(np.int64)
        out["max_compensation"] = int(max(abs(t) for t in x))
        out["forged_row_in_range"] = bool(np.abs(frow).max() <= Pf.acc_bound(prover.cfg.n_embd))
        out["forged_argmax_is_target"] = argmax_last(frow, w) == v
        weak_dir = work / "fs-weakened"
        prover.finish(cid, prompt, forged_reply, ftr, weak_dir)
        out["weakened"] = verdict(state, cid, prompt, forged_reply, weak_dir)
        del lay
    real_dir = work / "fs-real"  # the same forged values, answered honestly under the real transcript
    prover.finish(cid, prompt, forged_reply, ftr, real_dir)
    out["real"] = verdict(state, cid, prompt, forged_reply, real_dir)
    return out


# ------------------------------------------------------------------------------------------ embed-swap
def _trace_with_emb(prover, prompt, n_out, emb):
    """Greedy generation and the recorded products, with a custom embedding function."""
    fw = Mdl.Forward(prover.cfg, prover.params, prover._mm(None), emb)
    acc, sx = fw.run(list(prompt), [len(prompt) - 1])
    reply = Mdl.argmax_tokens(acc, sx, prover.params["wte.s"])
    while len(reply) < n_out:
        acc, sx = fw.run([reply[-1]], [0])
        reply += Mdl.argmax_tokens(acc, sx, prover.params["wte.s"])
    lay = Pf.Layout(prover.cfg, len(prompt), len(reply))
    rec: dict = {}
    fw = Mdl.Forward(prover.cfg, prover.params, prover._mm(rec), emb)
    seq = list(prompt) + reply
    fw.run(seq[:lay.T], list(range(lay.n_prompt - 1, lay.T)))
    E, Pq = emb(np.asarray(seq[:lay.T]), np.arange(lay.T))
    return reply, {"E": E.astype(np.int8), "P": Pq.astype(np.int8),
                   "xq": {k: v[0][0] for k, v in rec.items()}, "acc": {k: v[0][1] for k, v in rec.items()}}


def attack_embed_swap(prover, state, cid, prompt, reply, work: Path) -> dict:
    wte, wpe = prover.wq["wte"], prover.wq["wpe"]
    found = None
    for t1 in range(len(prompt)):
        for t2 in range(t1 + 1, len(prompt)):
            if prompt[t1] == prompt[t2]:
                continue

            def emb(tokens, positions, t1=t1, t2=t2):
                E = wte[tokens].copy()
                for i, pos in enumerate(positions):
                    if pos == t1:
                        E[i] = wte[prompt[t2]]
                    elif pos == t2:
                        E[i] = wte[prompt[t1]]
                return E, wpe[positions]

            r2, tr2 = _trace_with_emb(prover, prompt, len(reply), emb)
            if r2 != list(reply):
                found = (t1, t2, r2, tr2)
                break
        if found:
            break
    if not found:
        return {"attack": "embed-swap", "skipped": "no swap of two prompt rows changes this reply"}
    t1, t2, r2, tr2 = found
    out = {"attack": "embed-swap", "defense": "embedding check weighted per position (b_v = sum of rho_t, t with token v)",
           "swapped_positions": [t1, t2], "honest_reply": list(reply), "forged_reply": r2}
    real_dir = work / "embed-real"
    prover.finish(cid, prompt, r2, tr2, real_dir)
    out["real"] = verdict(state, cid, prompt, r2, real_dir)
    with weakened("embed-positions"):
        weak_dir = work / "embed-weakened"
        prover.finish(cid, prompt, r2, tr2, weak_dir)
        out["weakened"] = verdict(state, cid, prompt, r2, weak_dir)
    return out


# ------------------------------------------------------------------------------------------ random fuzz
def random_fuzz(state, cid, prompt, reply, proof: Path, work: Path, flips: int, rewrites: int, seed: int) -> dict:
    rng = random.Random(seed)
    parts = {name: (proof / name).read_bytes() for name in ("acts.bin", "pcs.bin")}
    tally: dict = {}
    accepted = []

    def run(name, data, what):
        d = work / "fuzz-case"
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        for other, b in parts.items():
            (d / other).write_bytes(data if other == name else b)
        v = verdict(state, cid, prompt, reply, d)
        key = f"{name}: {v.split(': ')[0]}"
        tally[key] = tally.get(key, 0) + 1
        if v == "accept":
            accepted.append(what)

    for _ in range(flips):
        name = rng.choice(sorted(parts))
        data = bytearray(parts[name])
        off, bit = rng.randrange(len(data)), rng.randrange(8)
        data[off] ^= 1 << bit
        run(name, bytes(data), {"part": name, "offset": off, "bit": bit})
    for _ in range(rewrites):
        name = rng.choice(sorted(parts))
        data = bytearray(parts[name])
        off = rng.randrange(len(data) - 3)
        data[off:off + 4] = rng.randbytes(4)
        if bytes(data) == parts[name]:
            continue
        run(name, bytes(data), {"part": name, "offset": off, "rewrite": 4})
    return {"flips": flips, "rewrites": rewrites, "seed": seed, "verdicts": tally, "accepted": accepted}


# ------------------------------------------------------------------------------------------ main
def setup_tiny(work: Path, seed: int):
    import tinymodel  # noqa: PLC0415
    if work.exists():
        shutil.rmtree(work)
    md = tinymodel.make(work / "model", seed=seed)
    state = work / "state"
    cid = Pf.commit(md, state)["commitment_id"]
    prover = Pf.Prover(md, state)
    return prover, state, cid


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--work", default=None)
    ap.add_argument("--flips", type=int, default=200)
    ap.add_argument("--rewrites", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261216)
    ap.add_argument("--model-seed", type=int, default=11)
    a = ap.parse_args(argv)
    work = Path(a.work) if a.work else Path(a.out).with_suffix(".work")
    t0 = time.monotonic()
    prover, state, cid = setup_tiny(work, a.model_seed)
    rng = random.Random(a.seed)
    prompt = [rng.randrange(prover.cfg.vocab) for _ in range(12)]
    reply = prover.generate(prompt, 10)
    honest = work / "honest"
    prover.prove(cid, prompt, reply, honest)
    results = {"schema": "cvf-track2-fuzz/1", "tag": "[MEASURED_CPU]", "model": "tests/tinymodel.py seed "
               f"{a.model_seed} (random weights, GPT-2 architecture)", "config": prover.cfg.as_dict(),
               "prompt": prompt, "reply": reply, "honest": verdict(state, cid, prompt, reply, honest), "attacks": []}
    for fn in (attack_range_shift, attack_fs_unbound, attack_embed_swap):
        results["attacks"].append(fn(prover, state, cid, prompt, reply, work))
    results["random"] = random_fuzz(state, cid, prompt, reply, honest, work, a.flips, a.rewrites, a.seed)
    results["pass"] = (results["honest"] == "accept"
                       and all(x.get("skipped") or (x["real"].startswith("reject") and x["weakened"] == "accept")
                               for x in results["attacks"])
                       and not results["random"]["accepted"]
                       and not any(k.endswith(": error") for k in results["random"]["verdicts"]))
    results["wall_s"] = round(time.monotonic() - t0, 1)
    Path(a.out).write_text(json.dumps(results, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: results[k] for k in ("honest", "pass", "wall_s")}),
          [(x["attack"], x.get("real", x.get("skipped")), x.get("weakened")) for x in results["attacks"]])
    return 0 if results["pass"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
