"""Runs the functions that rows of PLAN_A_COVERAGE.md and HARDWIRED_PAUSE_COVERAGE.md cite without a test of their own. Exit 1 if one doesn't
behave as SCRIPT_ROWS.md says. Works in a temporary copy: some of these scripts write files beside themselves.

    python evidence/phase19_pilot/script_rows_check.py
"""
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "packages/pilot/external/ai-2040-verification"
bad = 0


def say(what: str, got, want) -> None:
    global bad
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what}: {got}" + ("" if ok else f", expected {want}"))


with tempfile.TemporaryDirectory() as d:
    work = Path(d, "av")
    shutil.copytree(SRC, work)
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(work), str(ROOT / "packages/pilot/src")]
    import difr
    import proof_of_learning as pol
    import trust_root_composition as trc
    import undeclared_compute as uc
    import workload_approval as wa
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from model import TinyCharLM
    from sampling import gumbel_noise

    from closure import claims, traffic
    rng = np.random.default_rng(3)

    # proof_of_learning.verify_segment: replays the training and compares a hash
    data = rng.integers(0, 20, 4000)
    start = TinyCharLM(vocab_size=20, context_len=pol.CONTEXT_LEN, embed_dim=pol.EMBED_DIM, hidden_dim=pol.HIDDEN_DIM, seed=1)
    end = pol.clone_model(start)
    pol.run_segment(end, data, 5, 40, pol.LR)
    h, other = pol.checkpoint_hash(end), data.copy()
    other[:2000] = 0
    replay = lambda seed=5, n=40, claimed=h, text=data, lr=pol.LR, m=start: pol.verify_segment(m, seed, n, claimed, text, lr)[0]  # noqa: E731
    say("verify_segment, honest segment of 40 steps", replay(), True)
    for name, kw in (("another seed", {"seed": 6}), ("one step fewer", {"n": 39}), ("other data", {"text": other}), ("another learning rate", {"lr": pol.LR * 1.01}),
                     ("another end hash", {"claimed": "0" * 64}), ("another start", {"m": end})):
        say(f"verify_segment, {name}", replay(**kw), False)
    say("proof_of_learning.py's own demonstration finds its data (shakespeare.txt)", (SRC / "shakespeare.txt").exists(), False)

    # workload_approval: a check of names
    listed = lambda ops: wa.check_against_policy({"allowed_ops": ops})[0]  # noqa: E731
    say("check_against_policy, required name present", listed("[matmul, gradient_clip]"), True)
    say("check_against_policy, required name missing", listed("[matmul]"), False)
    say("check_against_policy, blacklisted name", listed("[unregistered_kernel, gradient_clip]"), False)
    say("check_against_policy, a name on no list is accepted", listed("[a_name_nobody_listed, gradient_clip]"), True)
    c = wa.compile_to_c_v2({"allowed_ops": "[matmul]", "max_batch_size": "1"})
    say("compile_to_c_v2: 'matmul' appears only as text that the program prints", (c.count("matmul"), '"matmul"' in c), (1, True))

    # trust_root_composition.attempt_forge_approval
    shared, own = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    registry = wa.ApprovalRegistry(shared)
    say("attempt_forge_approval with the shared key", trc.attempt_forge_approval(shared, "00", "x", registry), True)
    say("attempt_forge_approval with a separate key", trc.attempt_forge_approval(own, "00", "x", registry), False)

    # reduction_order.fixed_tree_sum (importing it runs its demonstration, so in its own process)
    code = ("import numpy as np, reduction_order as r\nx = np.random.default_rng(1).standard_normal(4096).astype(np.float32)\n"
            "f = lambda v: r.fixed_tree_sum(v).tobytes()\nprint('RESULT', len({f(x) for _ in range(5)}), f(x) == f(np.random.default_rng(2).permutation(x)))")
    out = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", code], cwd=work, capture_output=True, text=True, encoding="utf-8").stdout
    say("fixed_tree_sum: distinct results of 5 calls; same bits after the input is shuffled", out.strip().splitlines()[-1], "RESULT 1 False")

    # difr.verify: replay of seeded sampling
    def generate(seed: int, n: int = 40) -> list:
        seq = [1, 2, 3]
        for _ in range(n):
            window = ([0] * start.context_len + seq)[-start.context_len:]
            seq.append(int(np.argmax(start.forward_logits_only(np.array([window]))[0] + gumbel_noise(seed, len(seq), 20))))
        return seq[3:]
    score = lambda tokens, seed: difr.verify(start, [1, 2, 3], tokens, seed)["avg_deviation"]  # noqa: E731
    mine = generate(9)
    say("difr.verify, honest tokens: average deviation", score(mine, 9), 0.0)
    say("difr.verify, wrong seed: deviation above 1", score(mine, 10) > 1, True)
    say("difr.verify, random tokens: deviation above 1", score([int(t) for t in rng.integers(0, 20, 40)], 9) > 1, True)

    # undeclared_compute.covert_facility_mw
    say("covert_facility_mw doubles with the number of GPUs, and takes nothing else", math.isclose(uc.covert_facility_mw(2000), 2 * uc.covert_facility_mw(1000)), True)

    # closure.claims.rogue_work_bound: packets drawn independently, each with probability c
    say("rogue_work_bound: hidden work of that size escapes with probability at most 1%",
        all((1 - c) ** (claims.rogue_work_bound(p, c) / p) <= 0.01 for p in (1, 10, 100) for c in (0.001, 0.01, 0.1, 0.5)), True)

    # closure.traffic.token_choice_ceiling_bits against the exact optimum for one position
    gap = []
    for _ in range(300):
        cost = np.sort(rng.exponential(1, rng.integers(2, 7)))
        cost, tau, lo, hi = cost - cost[0], float(rng.uniform(.02, .8)), 0.0, 1e4
        for _ in range(200):
            mid = (lo + hi) / 2
            p = np.exp(-mid * cost) / np.exp(-mid * cost).sum()
            lo, hi = (mid, hi) if p @ cost > tau else (lo, mid)
        gap.append(traffic.token_choice_ceiling_bits([cost], tau)["bits"] + float((p * np.log2(p)).sum()))
    say("token_choice_ceiling_bits equals the exact optimum in 300 random cases (within 1e-9 bits)", max(map(abs, gap)) < 1e-9, True)
print(f"{bad} not as expected")
sys.exit(bad > 0)
