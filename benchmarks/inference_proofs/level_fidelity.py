"""Does cvf-gpt2-q write what GPT-2 would? The GPT-2 rung's fidelity check, estimated on a CPU.

The check (inference-proofs STANDARD.md §7.3, §7.4 and §8.4, at b7b2a05). FP32 GPT-2 reads a prompt and the proved
reply and names its own top token at every reply position. The reply scores the share of its fresh positions (those
outside a repeated loop) where that is the reply's token. The row holds when its 15 replies score above the replies of
the best damaged copy, the bar, in a paired sign-flip test at 0.05.

Theirs, unchanged: the 15 prompts (`iproofs level prompts gpt-2`), the replies and top tokens stored under preview/
for the reference and seven control copies, and the code that scores, sets the bar and tests (iproofs.top_token and
iproofs.fidelity). Ours: the replies, from cvfgpt2's own decoder (the tokens a proof would claim; nothing is proved
here), and the FP32 GPT-2 that judges them (`Reference`), because theirs runs only in a container.

So the judge is judged first. On the stored replies its top token must be the stored one at MIN_AGREE of the positions
or more, and the bar and the order of the copies it gives must be the stored ones. If not, the script stops (exit 3)
and decides nothing. Both limits were set before any run.

An estimate: the check itself is the benchmark's to run, with its own reference, on proofs its verifier accepted.

    python level_fidelity.py --bench TREE --prompts PROMPTS.jsonl --model GPT2_DIR --commit HASH --work DIR --out OUT

TREE is a scratch copy of the benchmark at b7b2a05, in whose environment this runs (plus numpy); HASH the commit whose
`git archive` holds this script. WORK keeps each reply as it is made, so a stopped run goes on from there.
evidence/phase4_cvfgpt2/harness_ci/wsl_fidelity.sh does all of it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "systems" / "cvf-gpt2"))
from cvfgpt2 import model as Mdl  # noqa: E402
from cvfgpt2 import proof as Pf  # noqa: E402

RUNG, RELEASE, SYSTEM, REPLY = "gpt-2", "v1.0", "cvf-gpt2", 512
MIN_AGREE = 0.995


class Reference:
    """GPT-2 in FP32 as the pinned llama.cpp (cd959ba) computes it on a CPU: GELU is a table with FP16 inputs and
    outputs between -10 and 10 (ggml-cpu/vec.h, ggml_vec_gelu_f32), and keys and values pass through an FP16 cache."""

    def __init__(self, model_dir: Path):
        self.cfg = Mdl.Config.from_json(json.loads((model_dir / "config.json").read_text()))
        self.w = {}
        for f in sorted(model_dir.glob("*.safetensors")):
            self.w.update(Mdl.read_safetensors(f))

    def _norm(self, x, name):
        x = x - x.mean(-1, keepdims=True)
        x = x / np.sqrt((x * x).mean(-1, keepdims=True) + np.float32(self.cfg.eps))
        return x * self.w[name + ".weight"] + self.w[name + ".bias"]

    def _linear(self, x, name):
        return x @ self.w[name + ".weight"] + self.w[name + ".bias"]

    @staticmethod
    def _gelu(x):
        t = np.clip(x, -10, 10).astype(np.float16).astype(np.float32)
        y = 0.5 * t * (1 + np.tanh(np.float32(0.7978845608) * t * (1 + np.float32(0.044715) * t * t)))
        return np.where(x <= -10, 0, np.where(x >= 10, x, y.astype(np.float16).astype(np.float32))).astype(np.float32)

    def tops(self, prompt: list[int], reply: list[int]) -> list[int]:
        """Its top token (lowest id on a tie) at each reply position, after the prompt and the tokens before it."""
        ids, c = np.asarray([*prompt, *reply[:-1]]), self.cfg
        n, hd = len(ids), c.n_embd // c.n_head
        h = self.w["wte.weight"][ids] + self.w["wpe.weight"][:n]
        later = np.triu(np.ones((n, n), dtype=bool), 1)
        for i in range(c.n_layer):
            b = f"h.{i}."
            q, k, v = np.split(self._linear(self._norm(h, b + "ln_1"), b + "attn.c_attn"), 3, axis=-1)
            q, k, v = (t.reshape(n, c.n_head, hd).transpose(1, 0, 2) for t in
                       (q, k.astype(np.float16).astype(np.float32), v.astype(np.float16).astype(np.float32)))
            s = (q @ k.transpose(0, 2, 1)) * np.float32(1 / np.sqrt(hd))
            s[:, later] = -np.inf
            s = np.exp(s - s.max(-1, keepdims=True))
            o = (s / s.sum(-1, keepdims=True)) @ v
            h = h + self._linear(o.transpose(1, 0, 2).reshape(n, c.n_embd), b + "attn.c_proj")
            h = h + self._linear(self._gelu(self._linear(self._norm(h, b + "ln_2"), b + "mlp.c_fc")), b + "mlp.c_proj")
        x = self._norm(h[len(prompt) - 1:], "ln_f")
        return [int(t) for t in (x @ self.w["wte.weight"].T).argmax(-1)]


def decoder(model_dir: Path) -> Pf.Prover:
    """The prover's own decoder. Decoding needs the weights only, so no commitment is made."""
    p = Pf.Prover.__new__(Pf.Prover)
    p.cfg, p.qm, p.params = Pf.load_model(model_dir)
    p.wq = {k: v.astype(np.float64) for k, v in p.qm.items()}
    return p


def stored_rung(bench: Path):
    """The rung's stored controls, bar and thresholds, read by the benchmark's own code after its preview folders are
    put where its preview/build.py puts them."""
    from iproofs import fidelity as F
    from iproofs.level import load_level
    for kind in ("fidelity", "top-token"):
        dst = bench / "results" / RELEASE / kind / RUNG
        if not dst.exists():
            shutil.copytree(bench / "preview" / kind / RUNG, dst)
    rung = F.rung_bar(bench, RELEASE, load_level(bench, "L1"), RUNG).fidelity
    if rung is None or not isinstance(rung.bar, F.Bar) or rung.scored is None:
        raise SystemExit("the benchmark tree holds no scored bar for the GPT-2 rung")
    sets = {"reference": [list(r) for r in rung.reference]}
    for spec, _ in rung.controls:
        path = bench / "results" / RELEASE / "fidelity" / RUNG / "replies" / f"{spec['id']}.jsonl"
        sets[str(spec["id"])] = F.read_replies(path)
    return rung, sets


def judge(ref: Reference, prompts, rung, sets) -> tuple[dict, list[str]]:
    """This reference against the stored one, on every stored reply; and why it may not be used, if it may not."""
    from iproofs import top_token as T
    scored, seen, table = rung.scored, {}, {}
    differ = positions = 0
    for name, replies in sets.items():
        mine, theirs = [], []
        for i, reply in enumerate(replies):
            key = T.score_key(scored.identity_digest, scored.prompts_digest, i, reply)
            stored = next(scored.scores[k] for k in (key, *(T.score_key(d, scored.prompts_digest, i, reply)
                                                            for d in scored.also)) if k in scored.scores)
            if key not in seen:
                seen[key] = ref.tops(prompts[i], reply)
                differ += sum(a != b for a, b in zip(seen[key], stored, strict=True))
                positions += len(stored)
            mine.append(T.score(seen[key], reply))
            theirs.append(T.score(stored, reply))
        table[name] = {"stored_percent": T.fresh_percent(theirs), "ours_percent": T.fresh_percent(mine)}
        print(f"{name}: stored {table[name]['stored_percent']:.2f} %, ours {table[name]['ours_percent']:.2f} %; "
              f"{differ} of {positions} top tokens differ so far", flush=True)
    damaged = [str(s["id"]) for s, c in rung.controls if c.kind == "damaged"]
    copies = [n for n in table if n != "reference"]  # its own replies, all but tied with its rerun's
    order = {who: sorted(copies, key=lambda n: -table[n][who]) for who in ("stored_percent", "ours_percent")}
    why = []
    if positions - differ < MIN_AGREE * positions:
        why.append(f"{differ} of {positions} top tokens differ: more than {1 - MIN_AGREE:.1%}")
    if max(damaged, key=lambda n: table[n]["ours_percent"]) != rung.bar.control:
        why.append("another control is the bar")
    if order["stored_percent"] != order["ours_percent"]:
        why.append("the controls come in another order")
    return {"positions": positions, "differ": differ, "min_agree": MIN_AGREE, "controls": table}, why


def replies_of(model_dir: Path, prompts, work: Path) -> list[list[int]]:
    path = work / "replies.jsonl"
    done = [json.loads(x) for x in path.read_text().splitlines()] if path.is_file() else []
    if len(done) < len(prompts):
        dec = decoder(model_dir)
        for i in range(len(done), len(prompts)):
            t0 = time.time()
            done.append(dec.generate(prompts[i], REPLY))
            with path.open("a") as f:
                f.write(json.dumps(done[-1]) + "\n")
            print(f"reply {i + 1} of {len(prompts)}: {time.time() - t0:.0f} s", flush=True)
    return done


def grade(rung, replies, tops) -> dict:
    """The row's state (§7.3) and Fidelity step (§8.4, for an exact-match claim), by the benchmark's own tests."""
    from iproofs import fidelity as F
    from iproofs import top_token as T
    scores = [T.score(t, r) for t, r in zip(tops, replies, strict=True)]
    mine = [T.reply_agreement(s) for s in scores]
    state, above, below = F.against_bar(SYSTEM, mine, rung.bar, rung.rule)
    steps = F.step_tests(SYSTEM, mine, rung.steps, rung.rule)
    shown = {k: t is not None and t.p < rung.rule.alpha for k, t in steps.items()}
    step = {"failed": "Failed", "undecided": "Not decided"}.get(state) or (
        "Met" if shown["green"] else "Mostly met" if shown["upper"] else "Partly met")
    return {"state": state, "step": step, "percent": T.fresh_percent(scores),
            "interval_95": T.percent_interval(SYSTEM, scores), "fresh": sum(s.fresh for s in scores),
            "positions": sum(s.positions for s in scores), "all_matches": sum(s.matches for s in scores),
            "bar": rung.bar.record(), "above_bar": above.record(), "below_bar": below.record(),
            "steps": {k: None if t is None else t.record() for k, t in steps.items()},
            "per_reply": [[s.fresh_matches, s.fresh] for s in scores]}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("bench", "prompts", "model", "work", "out"):
        ap.add_argument(f"--{name}", type=Path, required=True)
    ap.add_argument("--commit", required=True)
    a = ap.parse_args(argv)
    t0 = time.time()
    a.work.mkdir(parents=True, exist_ok=True)
    rung, sets = stored_rung(a.bench)
    raw = a.prompts.read_bytes()
    prompts = [json.loads(x) for x in raw.decode().splitlines()]
    if "sha256:" + hashlib.sha256(raw).hexdigest() != rung.scored.prompts_digest:
        raise SystemExit("these are not the level's prompts: their digest is not the stored runs'")
    ref = Reference(a.model)
    judged, why = judge(ref, prompts, rung, sets)
    res = {"schema": "cvf-gpt2-level-fidelity/1", "commit": a.commit,
           "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
           "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0)),
           "model_digest": Pf.model_digest(a.model), "prompts_digest": rung.scored.prompts_digest,
           "stored_reference": dict(rung.scored.identity), "judge": judged, "judge_refused": why, "result": None,
           "platform": platform.processor() or platform.machine(), "python": platform.python_version(),
           "numpy": np.__version__}
    if not why:
        replies = replies_of(a.model, prompts, a.work)
        tops = [ref.tops(p, r) for p, r in zip(prompts, replies, strict=True)]
        res["result"] = grade(rung, replies, tops)
        res["replies"], res["tops"] = replies, tops
    res["wall_s"] = round(time.time() - t0, 1)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    if why:
        print("REFUSED, no result: " + "; ".join(why))
        return 3
    g = res["result"]
    (low, high), bar = g["interval_95"], g["bar"]
    print(f"{g['percent']:.2f} % of {g['fresh']} fresh positions, 95 % interval {low:.2f} to {high:.2f}; bar "
          f"{bar['control']} at {bar['percent']:.2f} %, p {g['above_bar']['p']:.6f}: {g['state']}; "
          f"Fidelity step: {g['step']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
