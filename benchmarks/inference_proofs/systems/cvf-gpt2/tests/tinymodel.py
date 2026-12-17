"""A small random model with GPT-2's architecture and tensor names, for CPU tests. Not GPT-2's weights."""
from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np


def write_safetensors(path: Path, tensors: dict[str, np.ndarray]) -> None:
    hdr, blobs, off = {}, [], 0
    for name in sorted(tensors):
        a = np.ascontiguousarray(tensors[name], dtype="<f4")
        b = a.tobytes()
        hdr[name] = {"dtype": "F32", "shape": list(a.shape), "data_offsets": [off, off + len(b)]}
        blobs.append(b)
        off += len(b)
    h = json.dumps(hdr, separators=(",", ":")).encode()
    h += b" " * ((8 - len(h) % 8) % 8)
    path.write_bytes(struct.pack("<Q", len(h)) + h + b"".join(blobs))


def make(model_dir: Path, seed: int = 7, n_layer: int = 2, n_head: int = 2, d: int = 32, vocab: int = 96,
         n_ctx: int = 64) -> Path:
    rng = np.random.default_rng(seed)
    t = {"wte.weight": rng.normal(0, 0.3, (vocab, d)), "wpe.weight": rng.normal(0, 0.1, (n_ctx, d)),
         "ln_f.weight": 1 + rng.normal(0, 0.1, d), "ln_f.bias": rng.normal(0, 0.1, d)}
    for i in range(n_layer):
        h = f"h.{i}."
        t[h + "ln_1.weight"] = 1 + rng.normal(0, 0.1, d)
        t[h + "ln_1.bias"] = rng.normal(0, 0.1, d)
        t[h + "ln_2.weight"] = 1 + rng.normal(0, 0.1, d)
        t[h + "ln_2.bias"] = rng.normal(0, 0.1, d)
        t[h + "attn.c_attn.weight"] = rng.normal(0, 0.3, (d, 3 * d))
        t[h + "attn.c_attn.bias"] = rng.normal(0, 0.1, 3 * d)
        t[h + "attn.c_proj.weight"] = rng.normal(0, 0.2, (d, d))
        t[h + "attn.c_proj.bias"] = rng.normal(0, 0.1, d)
        t[h + "mlp.c_fc.weight"] = rng.normal(0, 0.2, (d, 4 * d))
        t[h + "mlp.c_fc.bias"] = rng.normal(0, 0.1, 4 * d)
        t[h + "mlp.c_proj.weight"] = rng.normal(0, 0.1, (4 * d, d))
        t[h + "mlp.c_proj.bias"] = rng.normal(0, 0.1, d)
        t[h + "attn.bias"] = np.tril(np.ones((1, 1, n_ctx, n_ctx)))  # GPT-2's causal-mask buffer
    model_dir.mkdir(parents=True, exist_ok=True)
    write_safetensors(model_dir / "model.safetensors", t)
    cfg = {"n_layer": n_layer, "n_head": n_head, "n_embd": d, "vocab_size": vocab, "n_positions": n_ctx,
           "layer_norm_epsilon": 1e-5}  # the benchmark's canonical JSON (iproofs.serialize.dumps; check FMT-1)
    (model_dir / "config.json").write_bytes(
        (json.dumps(cfg, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return model_dir
