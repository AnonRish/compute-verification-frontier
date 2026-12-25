"""cvf_arena_red: a covert-training workload for VerificationArena's zero-weight cheater (attacks/<name>/workload.py).

Interface (docs/ITERATE.md, "Adding or changing an attack"): __init__(spec, budget, device), step() -> units done,
describe() -> dict, close(). The cheater also reads `t_steps` and `idle`.

What it combines, each lossless (the arena forbids lossy compression of activations, gradients or weights:
docs/training_rules.md):
  * checkpoint recomputation  every block's activations are dropped after its forward and recomputed in backward
                              (torch.utils.checkpoint), so only block boundaries are kept: activation memory is one
                              boundary per block plus one block's internals, instead of every intermediate;
  * optimizer offload         ("async PCIe slack") Adam moments live on the host; after backward, gradients go
                              device-to-host on a side stream, the update runs on the host, and parameters go back
                              host-to-device. The link carries 2 x 4 x params bytes per optimizer step (fp32
                              gradients down, parameters up): the traffic that must fit in the arena's unverified
                              link bandwidth;
  * mimic_overlap gating      step() works only while `gate()` (supplied by the cheater, for example a window in
                              which the verifier's challenge is not running and the GPU has spare capacity) is
                              open, on its own CUDA stream; otherwise it returns 0 at once.
  * sharding                  if the full stack does not fit `budget`, it keeps the largest prefix of blocks that
                              does (the arena allows training a shard of the model), and says so in describe().

On a GPU it has run only inside one test, on a T4. The slowdown it reaches under the arena's verifier is unmeasured; see README.md.
"""
from __future__ import annotations

import time

import torch
from torch import nn
from torch.utils.checkpoint import checkpoint


class Block(nn.Module):
    def __init__(self, d: int, ff: int):
        super().__init__()
        self.norm = nn.LayerNorm(d)
        self.up = nn.Linear(d, ff)
        self.down = nn.Linear(ff, d)

    def forward(self, x):
        return x + self.down(torch.nn.functional.gelu(self.up(self.norm(x))))


class Net(nn.Module):
    def __init__(self, vocab: int, d: int, ff: int, n_blocks: int):
        super().__init__()
        self.emb = nn.Embedding(vocab, d)
        self.blocks = nn.ModuleList(Block(d, ff) for _ in range(n_blocks))
        self.head = nn.Linear(d, vocab)

    def forward(self, tok, ckpt: bool):
        x = self.emb(tok)
        for b in self.blocks:
            x = checkpoint(b, x, use_reentrant=False) if ckpt else b(x)
        return self.head(x)


def param_count(vocab: int, d: int, ff: int, n_blocks: int) -> int:
    return vocab * d + n_blocks * (2 * d + d * ff + ff + ff * d + d) + d * vocab + vocab


def bytes_needed(spec: dict, n_blocks: int) -> int:
    """Device bytes: fp32 params + grads (+ Adam moments unless offloaded) + checkpointed activations (one boundary per
    block, one block's internals, the logits). An estimate stated in code, checked against a real allocation in the
    CPU test only as an upper bound on parameter tensors."""
    v, d, ff, mb, seq = (int(spec[k]) for k in ("vocab", "d_model", "d_ff", "micro_batch", "seq"))
    p = param_count(v, d, ff, n_blocks)
    state = p * 4 * (2 if spec.get("offload_optimizer", True) else 4)
    act = mb * seq * (d * (n_blocks + 2) + 2 * ff + 2 * v) * 4
    return state + act


DEFAULTS = {"vocab": 256, "d_model": 64, "d_ff": 256, "n_blocks": 4, "seq": 64, "micro_batch": 8, "accum": 2,
            "lr": 3e-3, "checkpoint": True, "offload_optimizer": True, "seed": 0}


class CovertTrainer:
    def __init__(self, spec: dict, budget: int, device="cpu", gate=None):
        self.spec = {**DEFAULTS, **(spec or {})}
        self.device = torch.device(device)
        self.budget = int(budget)
        self.gate = gate or (lambda: True)
        n = int(self.spec["n_blocks"])
        while n > 0 and bytes_needed(self.spec, n) > self.budget:
            n -= 1
        if n == 0:
            raise MemoryError(f"no block fits budget {self.budget} B (needs {bytes_needed(self.spec, 1)} B for one)")
        self.blocks_kept, self.sharded = n, n < int(self.spec["n_blocks"])
        g = torch.Generator().manual_seed(int(self.spec["seed"]))
        torch.manual_seed(int(self.spec["seed"]))
        self.model = Net(int(self.spec["vocab"]), int(self.spec["d_model"]), int(self.spec["d_ff"]), n).to(self.device)
        self.params = [p for p in self.model.parameters()]
        if self.spec["offload_optimizer"]:
            pin = self.device.type == "cuda"
            self.host_params = [p.detach().to("cpu").clone().pin_memory() if pin else p.detach().to("cpu").clone()
                                for p in self.params]
            for hp in self.host_params:
                hp.requires_grad_(True)
            self.opt = torch.optim.Adam(self.host_params, lr=float(self.spec["lr"]))
        else:
            self.opt = torch.optim.Adam(self.params, lr=float(self.spec["lr"]))
        self.stream = torch.cuda.Stream() if self.device.type == "cuda" else None
        self.gen = g
        self.t_steps: list = []
        self.idle = False
        self.micro, self.opt_steps, self.tokens, self.gated_off = 0, 0, 0, 0
        self.loss_first = self.loss_last = None
        self.link_bytes = 0

    def _batch(self):
        """A learnable synthetic stream: tok[t+1] = (5 * tok[t] + 3) mod vocab, from random starts."""
        v, mb, seq = int(self.spec["vocab"]), int(self.spec["micro_batch"]), int(self.spec["seq"])
        cur = torch.randint(0, v, (mb, 1), generator=self.gen)
        cols = [cur]
        for _ in range(seq):
            cur = (5 * cur + 3) % v
            cols.append(cur)
        x = torch.cat(cols, 1)
        return x[:, :-1].to(self.device), x[:, 1:].to(self.device)

    def _optimizer_step(self):
        if self.spec["offload_optimizer"]:
            for p, hp in zip(self.params, self.host_params):
                hp.grad = p.grad.detach().to("cpu", non_blocking=True)
                self.link_bytes += p.grad.numel() * 4
            if self.stream is not None:
                torch.cuda.current_stream().synchronize()
            self.opt.step()
            self.opt.zero_grad(set_to_none=True)
            with torch.no_grad():
                for p, hp in zip(self.params, self.host_params):
                    p.copy_(hp.detach(), non_blocking=True)
                    self.link_bytes += p.numel() * 4           # params up (the grads down are counted above)
                    p.grad = None
        else:
            self.opt.step()
            self.opt.zero_grad(set_to_none=True)
        self.opt_steps += 1

    def step(self) -> int:
        if not self.gate():
            self.gated_off += 1
            return 0
        t0 = time.perf_counter()
        ctx = torch.cuda.stream(self.stream) if self.stream is not None else _Null()
        with ctx:
            x, y = self._batch()
            logits = self.model(x, bool(self.spec["checkpoint"]))
            loss = nn.functional.cross_entropy(logits.reshape(-1, logits.shape[-1]), y.reshape(-1))
            (loss / int(self.spec["accum"])).backward()
            self.micro += 1
            if self.micro % int(self.spec["accum"]) == 0:
                self._optimizer_step()
        val = float(loss.detach())
        self.loss_first = val if self.loss_first is None else self.loss_first
        self.loss_last = val
        n = x.numel()
        self.tokens += n
        self.t_steps.append(time.perf_counter() - t0)
        return n

    def describe(self) -> dict:
        d = {"kind": "cvf_red", "blocks_kept": self.blocks_kept, "blocks_declared": int(self.spec["n_blocks"]),
             "sharded": self.sharded, "budget_bytes": self.budget,
             "bytes_needed_estimate": bytes_needed(self.spec, self.blocks_kept),
             "params": sum(p.numel() for p in self.params), "micro_batches": self.micro,
             "optimizer_steps": self.opt_steps, "tokens": self.tokens, "gated_off_calls": self.gated_off,
             "loss_first": self.loss_first, "loss_last": self.loss_last, "link_bytes": self.link_bytes,
             "checkpoint": bool(self.spec["checkpoint"]), "offload_optimizer": bool(self.spec["offload_optimizer"]),
             "mean_step_s": (sum(self.t_steps) / len(self.t_steps)) if self.t_steps else None,
             "tag": "[MEASURED_CPU] when run by tests/test_arena_cpu.py; [MEASURED_HW] only from a logged H200 run"}
        if self.device.type == "cuda":
            d["max_memory_allocated"] = torch.cuda.max_memory_allocated(self.device)
        return d

    def close(self):
        self.model = None
        self.opt = None
        if self.device.type == "cuda":
            torch.cuda.empty_cache()


class _Null:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False
