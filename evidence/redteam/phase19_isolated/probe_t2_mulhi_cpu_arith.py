"""CPU arithmetic for fault M5: device mul_hi64 replaced by (a >> 32) * (b & 0xffffffff) >> 32 (64-bit wrap).
How often does granule_index differ from the exact high product, per step, for a few granule counts?"""
import random

M = (1 << 64) - 1
rng = random.Random(7)
for g in (64, 96, 1 << 26, 78_125_000, 3_000_000_000):
    n, diff = 200_000, 0
    for _ in range(n):
        a = rng.getrandbits(64)
        exact = (a * g) >> 64
        approx = (((a >> 32) * (g & 0xFFFFFFFF)) & M) >> 32
        diff += exact != approx
    print(f"granules={g:>13,d}: {diff / n:.6f} of steps pick another granule")
