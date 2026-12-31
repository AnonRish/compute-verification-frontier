"""The twin's perturbed commitment (W', for C3 and P1), made by the benchmark's own `prepare_perturbed`. Since b7b2a05
its command line makes one only for a system on a level, and cvf-tiny-ci is on none; its unit tests call the function
as this does.

    python perturb_twin.py RESULTS        (from the tree, in the benchmark's environment)
"""
import sys
from pathlib import Path

from iproofs.cli import _containers
from iproofs.runner import JobSpec, Runner, prepare_perturbed
from iproofs.workloads import default_cache

root = Path.cwd()
adapter, image, registry = _containers(root / "systems" / "cvf-gpt2-ci" / "system.yaml", in_process=True)
spec = JobSpec("cvf-gpt2-ci", "cvf-tiny-ci", 1, "ci-cpu", 1, False, sys.argv[1], "v0.1")
print(prepare_perturbed(Runner(adapter, root=root, registry=registry, image=image), spec, default_cache(),
                        "one int8 code of one h.0.attn.c_attn weight, its column's scale unchanged"))
