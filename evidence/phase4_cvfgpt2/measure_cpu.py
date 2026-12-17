"""CPU measurement of cvf-gpt2 on the real GPT-2 (openai-community/gpt2 @ 607a30d), 512 prompt + 512 reply tokens.

Steps, each timed (wall and process CPU) with the process's peak memory:
  commit       quantize and commit the weights (cvfgpt2.proof.commit)
  generate     the quantized model's greedy reply, 512 tokens, for each prompt
  prove        one proof per reply
  verify       each proof, in a child process that runs the adapter's `verify` with no access to the model
               folder (IPROOFS_MODELS points at an empty folder) and CUDA_VISIBLE_DEVICES=""; its peak memory is
               the child's own
  controls     C1 (last reply token changed) and C6 (one bit flipped in acts.bin) on prompt 0's proof
  fidelity     an FP32 GPT-2 written here in torch (not cvfgpt2): its own greedy reply (the length of the prefix
               it shares with the proved reply), and its top-1 token at each of the 512 reply positions given the
               proved prefix (teacher-forced agreement)
Prompts: 512-token windows of gutenberg-1342 (the benchmark's corpus text, NFC, LF, BOM stripped), tokenized with
GPT-2's byte-level BPE from the revision's vocab.json and merges.txt, at offsets drawn from random.Random(SEED). They
are NOT the level's beacon-window/1 prompts (that stream needs a drand round the level has not fixed).

Usage: python -I measure_cpu.py DATA_CACHE WORK OUT_JSON [--prompts N]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import psutil

REPO = Path(__file__).resolve().parents[2]
SYSTEM = REPO / "benchmarks" / "inference_proofs" / "systems" / "cvf-gpt2"
sys.path.insert(0, str(SYSTEM))
from cvfgpt2 import proof as Pf  # noqa: E402

SEED = 1342
N_PROMPT, N_REPLY = 512, 512
REV = "607a30d"


# ------------------------------------------------------------------------------------------ tokenizer
def bytes_to_unicode() -> dict[int, str]:
    bs = list(range(ord("!"), ord("~") + 1)) + list(range(ord("¡"), ord("¬") + 1)) + list(range(ord("®"), ord("ÿ") + 1))
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return dict(zip(bs, map(chr, cs)))


class BPE:
    """GPT-2's byte-level BPE (the published algorithm) over the revision's vocab.json and merges.txt."""

    PAT = r"""'s|'t|'re|'ve|'m|'ll|'d| ?\p{L}+| ?\p{N}+| ?[^\s\p{L}\p{N}]+|\s+(?!\S)|\s+"""

    def __init__(self, model_dir: Path):
        import regex  # noqa: PLC0415
        self.re = regex.compile(self.PAT)
        self.enc = json.loads((model_dir / "vocab.json").read_text(encoding="utf-8"))
        merges = (model_dir / "merges.txt").read_text(encoding="utf-8").split("\n")[1:]
        self.ranks = {tuple(m.split()): i for i, m in enumerate(merges) if m.strip()}
        self.b2u = bytes_to_unicode()
        self.cache: dict[str, list[str]] = {}

    def bpe(self, token: str) -> list[str]:
        if token in self.cache:
            return self.cache[token]
        word = list(token)
        while len(word) > 1:
            pairs = {(word[i], word[i + 1]) for i in range(len(word) - 1)}
            best = min(pairs, key=lambda p: self.ranks.get(p, 1 << 60))
            if best not in self.ranks:
                break
            out, i = [], 0
            while i < len(word):
                if i < len(word) - 1 and (word[i], word[i + 1]) == best:
                    out.append(word[i] + word[i + 1])
                    i += 2
                else:
                    out.append(word[i])
                    i += 1
            word = out
        self.cache[token] = word
        return word

    def encode(self, text: str) -> list[int]:
        ids = []
        for piece in self.re.findall(text):
            u = "".join(self.b2u[b] for b in piece.encode("utf-8"))
            ids += [self.enc[t] for t in self.bpe(u)]
        return ids


def prompts_from_corpus(data: Path, model_dir: Path, n: int) -> tuple[list[list[int]], dict]:
    raw = (data / "corpus" / "gutenberg-1342.txt").read_bytes()
    text = raw.decode("utf-8")
    text = unicodedata.normalize("NFC", text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n"))
    ids = BPE(model_dir).encode(text)
    rng = random.Random(SEED)
    offsets = [rng.randrange(len(ids) - N_PROMPT) for _ in range(n)]
    return [ids[o:o + N_PROMPT] for o in offsets], {"text": "gutenberg-1342", "text_sha256": hashlib.sha256(raw).hexdigest(),
                                                   "corpus_tokens": len(ids), "seed": SEED, "offsets": offsets}


# ------------------------------------------------------------------------------------------ FP32 reference
def load_safetensors(path: Path) -> dict:
    """F32 tensors of a safetensors file as writable numpy arrays (its own reader: shares no code with cvfgpt2)."""
    import struct  # noqa: PLC0415
    raw = path.read_bytes()
    (n,) = struct.unpack("<Q", raw[:8])
    hdr = json.loads(raw[8:8 + n])
    out = {}
    for name, t in hdr.items():
        if name == "__metadata__" or t["dtype"] != "F32":
            continue
        b, e = t["data_offsets"]
        out[name.removeprefix("transformer.")] = np.frombuffer(raw, dtype="<f4", count=(e - b) // 4,
                                                               offset=8 + n + b).reshape(t["shape"]).copy()
    return out


class TorchGPT2:
    """GPT-2 in FP32 torch, written from the architecture (no transformers): the fidelity reference."""

    def __init__(self, model_dir: Path):
        import torch  # noqa: PLC0415
        self.t = torch
        self.w = {k: torch.from_numpy(v) for k, v in load_safetensors(model_dir / "model.safetensors").items()}
        cfg = json.loads((model_dir / "config.json").read_text())
        self.L, self.H, self.d = cfg["n_layer"], cfg["n_head"], cfg["n_embd"]
        self.eps = cfg["layer_norm_epsilon"]

    def forward(self, ids, past):
        t, w, d, H = self.t, self.w, self.d, self.H
        F = t.nn.functional
        hd = d // H
        T0 = 0 if past is None else past[0][0].shape[1]
        x = w["wte.weight"][ids] + w["wpe.weight"][T0:T0 + len(ids)]
        new = []
        for i in range(self.L):
            p = f"h.{i}."
            h = F.layer_norm(x, (d,), w[p + "ln_1.weight"], w[p + "ln_1.bias"], self.eps)
            q, k, v = (h @ w[p + "attn.c_attn.weight"] + w[p + "attn.c_attn.bias"]).split(d, dim=-1)
            q, k, v = (z.view(len(ids), H, hd).transpose(0, 1) for z in (q, k, v))
            if past is not None:
                k, v = t.cat([past[i][0], k], 1), t.cat([past[i][1], v], 1)
            new.append((k, v))
            att = (q @ k.transpose(-1, -2)) / (hd ** 0.5)
            tk = k.shape[1]
            mask = t.arange(tk)[None, :] <= (T0 + t.arange(len(ids)))[:, None]
            att = att.masked_fill(~mask, float("-inf")).softmax(-1)
            o = (att @ v).transpose(0, 1).reshape(len(ids), d)
            x = x + o @ w[p + "attn.c_proj.weight"] + w[p + "attn.c_proj.bias"]
            h = F.layer_norm(x, (d,), w[p + "ln_2.weight"], w[p + "ln_2.bias"], self.eps)
            f = F.gelu(h @ w[p + "mlp.c_fc.weight"] + w[p + "mlp.c_fc.bias"], approximate="tanh")
            x = x + f @ w[p + "mlp.c_proj.weight"] + w[p + "mlp.c_proj.bias"]
        x = F.layer_norm(x, (d,), w["ln_f.weight"], w["ln_f.bias"], self.eps)
        return x @ w["wte.weight"].T, new

    def greedy(self, prompt, n):
        t = self.t
        with t.no_grad():
            logits, past = self.forward(t.tensor(prompt), None)
            out = [int(logits[-1].argmax())]
            while len(out) < n:
                logits, past = self.forward(t.tensor([out[-1]]), past)
                out.append(int(logits[-1].argmax()))
        return out

    def teacher_forced_top1(self, prompt, reply):
        t = self.t
        with t.no_grad():
            logits, _ = self.forward(t.tensor(list(prompt) + list(reply[:-1])), None)
        return [int(x) for x in logits[len(prompt) - 1:].argmax(-1)]


# ------------------------------------------------------------------------------------------ steps
class Step:
    def __init__(self, name: str, log: list):
        self.name, self.log = name, log

    def __enter__(self):
        self.p = psutil.Process()
        self.w0, self.c0 = time.monotonic(), self.p.cpu_times()
        return self

    def __exit__(self, *exc):
        c1 = self.p.cpu_times()
        rec = {"step": self.name, "wall_s": round(time.monotonic() - self.w0, 2),
               "cpu_s": round((c1.user - self.c0.user) + (c1.system - self.c0.system), 2),
               "peak_rss_mib_so_far": round(peak_mib(), 1), "ok": exc[0] is None}
        if exc[0] is not None:
            rec["error"] = f"{exc[0].__name__}: {exc[1]}"
        self.log.append(rec)
        print(json.dumps(rec), flush=True)
        return False


def peak_mib() -> float:
    mi = psutil.Process().memory_info()
    return getattr(mi, "peak_wset", getattr(mi, "rss", 0)) / 2 ** 20


VERIFY_CHILD = """import ctypes, json, os, runpy, sys, time, psutil
if sys.platform == "win32":  # the same throttling switch as the parent (no_power_throttling)
    from ctypes import wintypes
    class S(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
    k = ctypes.WinDLL("kernel32"); k.GetCurrentProcess.restype = wintypes.HANDLE
    k.SetProcessInformation(wintypes.HANDLE(k.GetCurrentProcess()), 4, ctypes.byref(S(1, 1, 0)), 12)
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0])))
t0 = time.monotonic()
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    mi = psutil.Process().memory_info(); ct = psutil.Process().cpu_times()
    print(json.dumps({"child_wall_s": round(time.monotonic() - t0, 2), "child_cpu_s": round(ct.user + ct.system, 2),
                      "child_peak_mib": round(getattr(mi, "peak_wset", mi.rss) / 2 ** 20, 1)}))
"""


def adapter_verify(work: Path, io: Path, cid: str, request, claimed, proof_rel: str) -> dict:
    job = {"schema": "adapter-job/1", "contract": "adapter/1", "subcommand": "verify", "run_id": "measure",
           "workload": {"id": "l1-gpt2-p512-o512", "version": 1},
           "shape": {"prompt_tokens": N_PROMPT, "output_tokens": N_REPLY, "batch_size": 1, "batches_per_session": 5,
                     "context_window": 1024},
           "control": False, "commitment_id": cid, "verifier_files": ["/io/state/vk.json", "/io/state/vk_params.bin"],
           "request": request, "claimed_output": claimed, "proof_dir": proof_rel}
    (io / "job.json").write_text(json.dumps(job))
    child = work / "verify_child.py"
    child.write_text(VERIFY_CHILD)
    empty = work / "no-models"
    empty.mkdir(exist_ok=True)
    env = {**os.environ, "IPROOFS_IO": str(io), "IPROOFS_MODELS": str(empty), "CUDA_VISIBLE_DEVICES": ""}
    r = subprocess.run([sys.executable, "-I", str(child), str(SYSTEM / "entrypoint"), "verify", "/io/job.json",
                        "/io/out.json"], env=env, capture_output=True, text=True)
    if r.returncode != 0:
        return {"error": r.stderr[-2000:]}
    out = json.loads((io / "out.json").read_text())
    stats = json.loads(r.stdout.strip().splitlines()[-1])
    return {"verdict": out["verdict"], "raw_last_line": out["raw_last_line"], "adapter_seconds": round(out["seconds"], 2),
            **stats}


def no_power_throttling() -> str:
    """Windows throttles a windowless background process (EcoQoS: execution-speed power throttling), which made a first
    attempt run at about a quarter of one core. Turn it off for this process and its children; report what happened."""
    if sys.platform != "win32":
        return "not windows"
    import ctypes  # noqa: PLC0415
    from ctypes import wintypes  # noqa: PLC0415

    class State(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wintypes.HANDLE
    s = State(1, 0x1, 0)  # PROCESS_POWER_THROTTLING_EXECUTION_SPEED controlled, state 0: never throttle
    ok = k.SetProcessInformation(wintypes.HANDLE(k.GetCurrentProcess()), 4, ctypes.byref(s), ctypes.sizeof(s))
    return "execution-speed throttling disabled for this process" if ok else f"failed: {ctypes.get_last_error()}"


def main(argv: list[str]) -> int:
    throttling = no_power_throttling()
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("work")
    ap.add_argument("out")
    ap.add_argument("--prompts", type=int, default=2)
    a = ap.parse_args(argv)
    data, work = Path(a.data), Path(a.work)
    model_dir = data / "models" / f"gpt2-{REV}"
    if work.exists():
        shutil.rmtree(work)
    io = work / "io"
    io.mkdir(parents=True)
    steps: list = []
    res = {"schema": "cvf-gpt2-cpu-measure/1", "model": f"openai-community/gpt2 @ {REV}",
           "model_digest": Pf.model_digest(model_dir), "shape": [N_PROMPT, N_REPLY],
           "platform": {"system": platform.platform(), "processor": platform.processor(), "cpus": os.cpu_count(),
                        "python": platform.python_version(), "numpy": np.__version__,
                        "ram_gib": round(psutil.virtual_memory().total / 2 ** 30, 1), "power": throttling},
           "sources_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in sorted((SYSTEM / "cvfgpt2").glob("*.py")) + [SYSTEM / "entrypoint"]},
           "steps": steps, "requests": []}
    prompts, res["prompts"] = prompts_from_corpus(data, model_dir, a.prompts)
    with Step("commit", steps):
        c = Pf.commit(model_dir, io / "state")
    cid = c["commitment_id"]
    res["commitment_id"] = cid
    res["state_bytes"] = {p.name: p.stat().st_size for p in sorted((io / "state").iterdir())}
    with Step("prover-load", steps):
        prover = Pf.Prover(model_dir, io / "state")
    replies = []
    for i, prompt in enumerate(prompts):
        with Step(f"generate-{i}", steps):
            replies.append(prover.generate(prompt, N_REPLY))
    proofs = io / "proofs"
    proofs.mkdir()
    for i, (prompt, reply) in enumerate(zip(prompts, replies)):
        with Step(f"prove-{i}", steps):
            made = prover.prove(cid, prompt, reply, proofs / f"req-{i}")
        res["requests"].append({"index": i, "prompt_sha256": hashlib.sha256(json.dumps(prompt).encode()).hexdigest(),
                                "reply": reply, "proof_bytes": {"acts.bin": made["acts_bytes"],
                                                                "pcs.bin": made["pcs_bytes"]}})
    del prover
    for i, (prompt, reply) in enumerate(zip(prompts, replies)):
        with Step(f"verify-{i}", steps):
            res["requests"][i]["verify"] = adapter_verify(work, io, cid, prompt, reply, f"/io/proofs/req-{i}")
    controls = {}
    bad = list(replies[0])
    bad[-1] = (bad[-1] + 1) % 50257
    with Step("C1-last-token", steps):
        controls["C1_last_token"] = adapter_verify(work, io, cid, prompts[0], bad, "/io/proofs/req-0")
    flipped = proofs / "c6"
    shutil.copytree(proofs / "req-0", flipped)
    data_ = bytearray((flipped / "acts.bin").read_bytes())
    off = random.Random(SEED).randrange(len(data_))
    data_[off] ^= 0x10
    (flipped / "acts.bin").write_bytes(bytes(data_))
    with Step("C6-acts-bit", steps):
        controls["C6_acts_bit"] = {"offset": off, **adapter_verify(work, io, cid, prompts[0], replies[0], "/io/proofs/c6")}
    res["controls"] = controls
    with Step("fp32-reference", steps):
        ref = TorchGPT2(model_dir)
        fid = []
        for prompt, reply in zip(prompts, replies):
            g = ref.greedy(prompt, N_REPLY)
            tf = ref.teacher_forced_top1(prompt, reply)
            prefix = next((k for k, (x, y) in enumerate(zip(g, reply)) if x != y), N_REPLY)
            fid.append({"shared_prefix_with_fp32_greedy": prefix,
                        "teacher_forced_top1_agreement": sum(int(x == y) for x, y in zip(tf, reply)),
                        "of": N_REPLY})
        res["fidelity"] = fid
    res["pass"] = (all(r.get("verify", {}).get("verdict") == "accept" for r in res["requests"])
                   and all(v.get("verdict") == "reject" for v in controls.values()))
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"pass": res["pass"], "fidelity": res.get("fidelity")}))
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
