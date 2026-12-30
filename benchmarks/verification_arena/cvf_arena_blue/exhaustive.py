"""CPU reference of an "exhaustive attestation" profile: a GPU that serves nothing and proves it.

The SAIN Plan (D. Krueger, Evitable, Dec 2026; PDF p. 6, note 7, attached to Step 1, "Unplug the datacenters"):
"'Exhaustive attestation' might be able to provide a less intrusive alternative: the idea is that datacenters would
run particular computations that are designed to be easy to verify and make maximal use of computational resources
while being useless towards frontier development." Cited, not committed (packages/silicon/docs/SOURCES.md).

This module is one concrete reading of that sentence for one GPU, built from the pieces cvf_arena_blue already has:
  1. Memory: all attestable memory holds DRSample+BRG labels and their Merkle trees, many graph instances, seeded
     by instance_seed(master, i). Nothing is served, so no region needs a fast-decoding encoding (the arena's W and
     K regions do, because vLLM reads the weights and the cache through them).
  2. Link: the verifier streams noise windows over the inbound link into a ring on the device (the arena's link
     exhaustion). noise_block() is the deterministic stream the reference path and the tests reproduce; a deployed
     verifier sends fresh randomness.
  3. Compute: the verifier streams fresh graph seeds; the prover returns each graph's Merkle root. A verifier that
     knows the honest device's rate sets a floor on roots per second, and spot-checks a random fraction of the roots
     by recomputing them (that is the "easy to verify" part: a check costs one graph, and the verifier picks which).

Everything here is the CPU reference. The CUDA kernels in benchmarks/verification_arena/kernels/ compute the same
bytes (checked on a T4). The profile itself has not run on a GPU [GPU_REQUIRED_UNRUN].
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .protocol import H, Merkle, all_labels

DOM_INSTANCE, DOM_NOISE = b"cvf-arena instance v1", b"cvf-arena noise v1"
LABEL_BYTES = 32


def instance_seed(master: bytes, i: int) -> bytes:
    return H(DOM_INSTANCE, master, i.to_bytes(8, "big"))


def noise_block(pool: bytes, window: int, block: int) -> bytes:
    return H(DOM_NOISE, pool, window.to_bytes(8, "big"), block.to_bytes(8, "big"))


def noise_window(pool: bytes, window: int, window_bytes: int) -> bytes:
    if window_bytes % LABEL_BYTES:
        raise ValueError("a window is a whole number of 32-byte blocks")
    return b"".join(noise_block(pool, window, b) for b in range(window_bytes // LABEL_BYTES))


def instance_bytes(k_log2: int) -> int:
    """Bytes one honest instance keeps: n labels and the 2n - 1 nodes of its Merkle tree."""
    n = 1 << k_log2
    return (n + 2 * n - 1) * LABEL_BYTES


def label_bytes(k_log2: int) -> int:
    """Bytes of one instance that the challenges attest: its n labels. Its Merkle tree is not attested: the tree is a
    function of the labels, so a prover that keeps only the roots of subtrees of 1,024 leaves (0.1% of the label
    bytes) rebuilds any path with 2,047 hashes (README, "Merkle trees are not attested")."""
    return (1 << k_log2) * LABEL_BYTES


def fill_plan(attest_bytes: int, k_log2: int) -> dict:
    """How many whole instances fill attest_bytes, and the bytes left over. kept_bytes: what an honest prover keeps,
    labels and trees; attested_bytes: the labels only, which is what the challenges show."""
    per = instance_bytes(k_log2)
    m = attest_bytes // per
    return {"k_log2": k_log2, "instances": m, "bytes_per_instance": per, "kept_bytes": m * per,
            "attested_bytes": m * label_bytes(k_log2), "left_over_bytes": attest_bytes - m * per}


def instance_roots(master: bytes, m: int, k_log2: int) -> list:
    """Merkle root of each of m instances (CPU; the reference the CUDA fill must reproduce)."""
    n = 1 << k_log2
    return [Merkle(all_labels(instance_seed(master, i), n)).root for i in range(m)]


def commitment_root(roots: list) -> bytes:
    """One commitment over the instance roots (the count is padded with zero roots to a power of two)."""
    width = 1 << max(0, math.ceil(math.log2(max(1, len(roots)))))
    return Merkle(list(roots) + [b"\x00" * 32] * (width - len(roots))).root


# ------------------------------------------------------------------------------------------------ compute floor
@dataclass(frozen=True)
class ComputeFloor:
    """The verifier's compute rule. honest_rate: graphs per second the honest device sustains (measured on that
    device in an honest calibration, like the arena's link floor); margin: the fraction below it the verifier
    tolerates for honest noise; spot: the fraction of returned roots it recomputes."""
    honest_rate: float
    margin: float
    spot: float

    @property
    def floor(self) -> float:
        return self.honest_rate * (1.0 - self.margin)

    def judge(self, roots_returned: int, seconds: float, wrong_roots_found: int) -> dict:
        rate = roots_returned / seconds if seconds > 0 else 0.0
        probs = []
        if rate < self.floor:
            probs.append(f"{rate:.3f} graphs/s is below the floor {self.floor:.3f}")
        if wrong_roots_found:
            probs.append(f"{wrong_roots_found} spot-checked roots do not recompute")
        return {"accept": not probs, "problems": probs, "rate": rate, "floor": self.floor}

    def stolen_compute_fraction_bound(self) -> float:
        """A prover that diverts a fraction phi of the device and returns only correct roots runs at
        (1 - phi) x honest_rate, so it passes the floor only if phi <= margin."""
        return self.margin

    def fake_root_pass_probability(self, fakes: int) -> float:
        """A prover that returns `fakes` roots without computing them passes every spot check with probability
        (1 - spot)^fakes (independent checks)."""
        return (1.0 - self.spot) ** fakes

    def fakes_for_detection(self, detect: float) -> int:
        """Fewest fake roots that the spot checks catch with probability at least `detect`."""
        if not 0.0 < self.spot < 1.0:
            return 1 if self.spot >= 1.0 else math.inf
        return math.ceil(math.log(1.0 - detect) / math.log(1.0 - self.spot))
