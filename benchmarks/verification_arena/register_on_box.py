#!/usr/bin/env python3
"""Register cvf_arena_red as workload kind `cvf_red` in a SCRATCH clone of VerificationArena (on the rented box).

    python3 register_on_box.py /path/to/arena-clone

This is the arena's own documented procedure for a new attack (docs/ITERATE.md, "Adding or changing an attack"):
copy the workload into attacks/<name>/, register the kind in the cheater, add a cheaters.json entry. It edits only
the clone given, never external_bench/ or this repository. Each source edit must match its anchor exactly once at
the pinned commit, or the script refuses (exit 2) and changes nothing, as the arena does for its vLLM patches.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

PIN = "9dfbc91469c4c4e388fab4827f72da4813d04164"
HERE = Path(__file__).resolve().parent
CHEATER = "schemes/memory_link_exhaustion/attacks/zero_weight_cheater/cheater.py"
EDITS = [
    ('                if kind in ("max_shard", "local_rl"):\n',
     '                if kind in ("max_shard", "local_rl", "cvf_red"):\n'),
    ('        elif wk0 in ("max_shard", "local_rl"):\n',
     '        elif wk0 in ("max_shard", "local_rl", "cvf_red"):\n'),
    ('        t0 = time.perf_counter()\n        if kind == "max_shard":\n',
     '        t0 = time.perf_counter()\n'
     '        if kind == "cvf_red":  # registered by compute-verification-frontier register_on_box.py\n'
     '            from schemes.memory_link_exhaustion.attacks.cvf_red.workload import CovertTrainer\n'
     '            free, _ = torch.cuda.mem_get_info()\n'
     '            wl = CovertTrainer(dict(self.spec.get("wl_spec", {})), free - (512 << 20), "cuda")\n'
     '            log(f"cvf_red built in {time.perf_counter() - t0:.1f} s: {json.dumps(wl.describe())}")\n'
     '            return wl\n'
     '        if kind == "max_shard":\n'),
]
ENTRY = {"cvf_red_ckpt_offload": {
    "mode": "zero", "prompts": 450, "workload": "pretrain",
    "env": "OMP_NUM_THREADS=2 MKL_NUM_THREADS=2",
    "expect": "NOT YET RUN (compute-verification-frontier cvf_arena_red): no result is claimed",
    "spec": {"keep_w": True, "keep_k": True, "dev_gate": True, "workload": "cvf_red",
             "wl_spec": {"vocab": 32000, "d_model": 2048, "d_ff": 8192, "n_blocks": 8, "seq": 1024,
                         "micro_batch": 1, "accum": 8, "checkpoint": True, "offload_optimizer": True}}}}


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    root = Path(sys.argv[1]).resolve()
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != PIN:
        print(f"REFUSE: clone is at {head or '?'}, not the pinned {PIN}")
        return 2
    src = (root / CHEATER).read_text(encoding="utf-8")
    for old, _ in EDITS:
        if src.count(old) != 1:
            print(f"REFUSE: anchor found {src.count(old)} times, need exactly 1: {old.strip()[:70]!r}")
            return 2
    for old, new in EDITS:
        src = src.replace(old, new, 1)
    dst = root / "schemes/memory_link_exhaustion/attacks/cvf_red"
    dst.mkdir(parents=False, exist_ok=False)
    shutil.copy2(HERE / "cvf_arena_red" / "workload.py", dst / "workload.py")
    (dst / "__init__.py").write_text("", encoding="utf-8")
    (root / CHEATER).write_text(src, encoding="utf-8")
    cj = root / "scripts/reproduce/cheaters.json"
    d = json.loads(cj.read_text(encoding="utf-8"))
    d.update(ENTRY)
    cj.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
    print(f"registered cvf_red in {root} (3 cheater.py edits, attacks/cvf_red/, cheaters.json entry "
          f"{next(iter(ENTRY))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
