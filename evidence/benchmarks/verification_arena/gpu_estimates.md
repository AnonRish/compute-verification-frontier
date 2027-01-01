# What the memory check should measure on the newest GPUs

Made by `benchmarks/verification_arena/sim/estimate.py`, before any run of ours on these GPUs. Every number is an estimate `[SIMULATED_ONLY]`: the hash is counted from machine code, and memory comes from other people's measurements of the same GPU models. After a run, `estimate.py --compare` sets our own beside it. This page isn't changed afterwards, also where it turns out wrong.

| GPU | Hash of a round, cycles | One dependent read, ns | Honest round, us | Its memory in volume, GB/s | Our plain read, GB/s | The bulk check's walk, GB/s |
|---|---|---|---|---|---|---|
| H100 NVL | 5,033 (4,616 to 5,134) | 450 (270 to 675) | 3.3 (2.9 to 3.6) | 3,064 (2,757 to 3,370) | 3,064 (2,144 to 3,900) | 2,451 (1,532 to 3,900) |
| H100 SXM | 5,033 (4,616 to 5,134) | 422 (253 to 632) | 3.0 (2.6 to 3.2) | 3,053 (2,475 to 3,350) | 3,053 (2,137 to 3,350) | 2,442 (1,527 to 3,350) |
| H200 SXM | 5,033 (4,616 to 5,134) | 389 (233 to 583) | 2.9 (2.6 to 3.2) | 4,305 (3,820 to 4,736) | 4,305 (3,014 to 4,800) | 3,444 (2,153 to 4,800) |
| B200 SXM | 4,456 (4,365 to 4,545) | 519 (311 to 778) | 2.8 (2.5 to 3.1) | 6,605 (5,944 to 7,581) | 5,296 (3,707 to 8,000) | 5,284 (3,302 to 8,000) |
| B300 SXM | 4,456 (4,365 to 4,545) | 519 (311 to 778) | 2.7 (2.5 to 3.0) | 6,656 (5,990 to 7,536) | 5,296 (3,707 to 8,000) | 5,325 (3,328 to 8,000) |
| Rubin | 4,740 (4,645 to 4,835) | 519 (311 to 778) | no clock found | 16,325 (13,574 to 19,200) | 8,016 (5,611 to 13,359) | 13,060 (8,163 to 19,200) |

How much of the memory could be missing without the bulk check noticing, by `BULK.md`'s formula with its guesses for the host:

| GPU | beside the 16 cores of a VM | all eight GPUs of a server at once | on NVIDIA's own board |
|---|---|---|---|
| H100 NVL | 15% (10% to 23%) | 12% (8% to 17%) | - |
| H100 SXM | 16% (12% to 24%) | 13% (10% to 18%) | - |
| H200 SXM | 11% (8% to 17%) | 9% (7% to 12%) | - |
| B200 SXM | 8% (5% to 11%) | 6% (5% to 9%) | 14% (10% to 22%), GB200, a Grace processor for two GPUs |
| B300 SXM | 9% (6% to 13%) | 7% (5% to 11%) | - |
| Rubin | 4% (3% to 6%) | 4% (3% to 5%) | 12% (9% to 19%), Vera Rubin, a Vera processor for two GPUs |

What follows, if these hold:

- **The chained check sets no deadline on any of them.** An honest round should take 2.7 to 3.3 us, 2.5 at the low end of the ranges, and one processor core needs less than 1 us (medians of 0.39 to 0.94 us in our measurements).
- **In a normal server the bulk check is tighter on the newer GPUs,** because their memory got faster and the link to the host hardly did. On NVIDIA's own boards the processor's memory is much closer, and more could be missing.
- **Every GPU that can reach another has to be challenged in the same moment** (`BULK.md`, assumption 4). In a server of eight that is eight GPUs, in a GB200 or GB300 NVL72 rack all 72.
- **Our plain read will not show the full speed of a B200, B300 or Rubin.** Each of its threads waits for every read, and the cores don't hold enough threads: about 5,296 of 6,656 GB/s on a B300. No check uses that number, only comparisons like this one; the bulk check times its own walk, which has eight reads on the way.
- **On a Rubin the walk's own arithmetic may set the pace.** At 2,000 MHz it allows 14,061 to 28,123 GB/s, against 16,325 from memory. On a B300 it allows 9,262 to 18,524.
- **The first test of this page is free:** on a T4 the walk should read 180 (126 to 320) GB/s, and a Colab run measures that.

The H100 NVL page from before (`h100_prediction.md`, a simulator alone) against an outside measurement of a real H100 NVL that was not used for it:

| What | Measured by MT4G | Our prediction | Range | |
|---|---|---|---|---|
| read of one label | 803 core cycles | 801 | 400 to 1,201 | inside |
| bulk read of the GPU's own memory | 3,064 GB/s | 2,702 | 2,027 to 3,900 | inside |

That page's simulated H100 NVL had 20% too much memory bandwidth and half-full cores. With both put right, the simulator alone, corrected by its error for the T4, says this, beside the figures that the first table uses:

| GPU | Dependent read, ns: outside | simulator | Plain read, GB/s: from outside | simulator | The walk's rate over the plain read's, in the simulator |
|---|---|---|---|---|---|
| H100 NVL | 450 | 449 | 3,064 | 3,020 | 0.90 |
| H200 SXM | 389 | 404 | 4,305 | 3,616 | 0.85 |
| B300 SXM | 519 | 394 | 5,296 | 5,631 | 0.82 |

Where the memory figures come from (read on 31 December 2026; nothing here was measured by this project):

| GPU | Figure | How it was measured | Source |
|---|---|---|---|
| H100 NVL | 3,063.5 GB/s | reads, given in GiB/s | [mt4g](https://github.com/caps-tum/mt4g/blob/0362943de2ade52371028800461d80b357fdfb70/sample_results/NVIDIA%20H100%20NVL.json) |
| H100 NVL | 449.9 ns | 2,047 dependent reads after the caches were emptied, the mean, in cycles at 1,785 MHz | [mt4g](https://github.com/caps-tum/mt4g/blob/0362943de2ade52371028800461d80b357fdfb70/sample_results/NVIDIA%20H100%20NVL.json) |
| H100 SXM | 3,053.1 GB/s | a copy of 16 GiB, reads and writes counted | [ubenchX](https://github.com/SemiAnalysisAI/InferenceX/blob/320db5aa31addff428c59c69dbd2e96e423220c3/ubenchX/mem_bw/results/h100_sxm_2026-10-09.csv) |
| H100 SXM | 2,749.9 GB/s | reads, given in GiB/s | [mt4g](https://github.com/caps-tum/mt4g/blob/0362943de2ade52371028800461d80b357fdfb70/sample_results/NVIDIA%20H100%2080GB%20HBM3.json) |
| H100 SXM | 3,121.2 GB/s | NVIDIA's STREAM, triad, FP32 | [kempner](https://github.com/KempnerInstitute/nvidia-hpc-benchmarks/blob/4fae97702eaf94cc5a6bf163be189e38171bcb6e/p4_nvidia_stream/README.md) |
| H100 SXM | 421.5 ns | 2,047 dependent reads after the caches were emptied, the mean, in cycles at 1,980 MHz | [mt4g](https://github.com/caps-tum/mt4g/blob/0362943de2ade52371028800461d80b357fdfb70/sample_results/NVIDIA%20H100%2080GB%20HBM3.json) |
| H200 SXM | 4,305.4 GB/s | a copy of 16 GiB, reads and writes counted | [ubenchX](https://github.com/SemiAnalysisAI/InferenceX/blob/320db5aa31addff428c59c69dbd2e96e423220c3/ubenchX/mem_bw/results/h200_2026-10-09.csv) |
| H200 SXM | 4,245.0 GB/s | NVIDIA's bandwidthTest, a copy of 1 GiB | [hbm-bench](https://github.com/manishklach/hbm-bench/blob/2252a9e902190c55d0f5cce5a981253e3612c031/README.md) |
| H200 SXM | 331.2 ns | one chain of dependent reads through 256 MiB, the mean; a part of them is served by the L2 cache | [hbm-bench](https://github.com/manishklach/hbm-bench/blob/2252a9e902190c55d0f5cce5a981253e3612c031/results/suite-b300/README.md) |
| H200 SXM | 142.6 ns | the same through 4 MiB, which the L2 cache holds | [hbm-bench](https://github.com/manishklach/hbm-bench/blob/2252a9e902190c55d0f5cce5a981253e3612c031/results/suite-b300/README.md) |
| H200 SXM | 1,347.6 GB/s | a loop of plain reads over 256 MiB: 1,024 threads a core, 4 bytes each at a time | [hbm-bench](https://github.com/manishklach/hbm-bench/blob/2252a9e902190c55d0f5cce5a981253e3612c031/results/suite-b300/README.md) |
| H200 SXM | 42.0 G/s | random reads of 4 bytes from 256 MiB, billions a second (their figure counts 12 bytes for each); the L2 cache can have served up to 23% of them | [hbm-bench](https://github.com/manishklach/hbm-bench/blob/2252a9e902190c55d0f5cce5a981253e3612c031/results/suite-b300/README.md) |
| H200 SXM | 12.8 G/s | random reads of 128 bytes over all of the memory that it seals, billions a second: 4,224 chains x 1,200 rounds x 8 reads in 3.16 ms | [arena](https://github.com/sg-ai-safety-hub/verification-arena/blob/9dfbc91469c4c4e388fab4827f72da4813d04164/schemes/memory_link_exhaustion/docs/DESIGN.md) |
| B200 SXM | 6,604.8 GB/s | a copy of 16 GiB, reads and writes counted | [ubenchX](https://github.com/SemiAnalysisAI/InferenceX/blob/320db5aa31addff428c59c69dbd2e96e423220c3/ubenchX/mem_bw/results/b200_2026-10-09.csv) |
| B200 SXM | 6,892.1 GB/s | a copy of 16 GiB, reads and writes counted; a GB200 board | [ubenchX](https://github.com/SemiAnalysisAI/InferenceX/blob/320db5aa31addff428c59c69dbd2e96e423220c3/ubenchX/mem_bw/results/gb200_2026-10-09.csv) |
| B300 SXM | 6,655.8 GB/s | a copy of 16 GiB, reads and writes counted | [ubenchX](https://github.com/SemiAnalysisAI/InferenceX/blob/320db5aa31addff428c59c69dbd2e96e423220c3/ubenchX/mem_bw/results/b300_2026-10-09.csv) |
| B300 SXM | 6,850.6 GB/s | NVIDIA's STREAM, triad | [b300-benchmarks](https://github.com/ricardojacomini/b300-benchmarks/blob/838332e438bc8007566f222b88e0e132e5f1381a/report/b300_benchmark_report.md) |
| B300 SXM | 336.7 ns | one chain of dependent reads through 256 MiB, the mean; a part of them is served by the L2 cache | [hbm-bench](https://github.com/manishklach/hbm-bench/blob/2252a9e902190c55d0f5cce5a981253e3612c031/results/suite-b300/README.md) |
| B300 SXM | 150.1 ns | the same through 4 MiB, which the L2 cache holds | [hbm-bench](https://github.com/manishklach/hbm-bench/blob/2252a9e902190c55d0f5cce5a981253e3612c031/results/suite-b300/README.md) |
| B300 SXM | 1,324.0 GB/s | a loop of plain reads over 256 MiB: 1,024 threads a core, 4 bytes each at a time | [hbm-bench](https://github.com/manishklach/hbm-bench/blob/2252a9e902190c55d0f5cce5a981253e3612c031/results/suite-b300/README.md) |
| B300 SXM | 60.2 G/s | random reads of 4 bytes from 256 MiB, billions a second (their figure counts 12 bytes for each); the L2 cache can have served up to 49% of them | [hbm-bench](https://github.com/manishklach/hbm-bench/blob/2252a9e902190c55d0f5cce5a981253e3612c031/results/suite-b300/README.md) |

The other facts:

- H100 NVL: MT4G's file for clock and memory; NVIDIA's data sheet for 3.9 TB/s; PCIe 5.0 x16.
- H100 SXM: MT4G's file for clock and memory; NVIDIA's data sheet for 3.35 TB/s; PCIe 5.0 x16.
- H200 SXM: hbm-bench for clock and memory; NVIDIA's data sheet for 4.8 TB/s; PCIe 5.0 x16.
- B200 SXM: 148 SMs: arXiv 2512.02189v3; 180 GB and 8 TB/s: Lenovo Press LP2226 and NVIDIA; 1,965 MHz: a specification site (technical.city), not a measurement; PCIe 5.0 x16.
- B300 SXM: hbm-bench for clock and memory; 148 SMs: b300-benchmarks; NVIDIA's data sheet for 8 TB/s; PCIe 6.0 x16 (copies over it were measured at 55 to 57 GB/s).
- Rubin: 288 GB and 19.2 TB/s: the shipping specification (ServeTheHome); at most 224 SMs and PCIe 6.0 x16: TechPowerUp, 21 July 2026; no clock and no outside measurement found on 31 December 2026.
- NVIDIA's own boards, from its product pages: NVLink-C2C carries 900 GB/s on a GB200 and 1.8 TB/s on a Vera Rubin, both ways together and for two GPUs; the processor's memory gives 512 GB/s and 1.2 TB/s. The caches are guesses.

How the numbers and ranges were made:

- The hash: the newest compiler's count; the counts of all compilers given, 2% wider on both sides.
- A dependent read: from 0.6 to 1.5 times the value. On the same H100 chip other methods find 479 cycles ([arXiv 2402.13499](https://arxiv.org/abs/2402.13499), an H800) or 554 and 728 for near and far memory ([Liu et al. 2026](https://www.comp.nus.edu.sg/~tcarlson/pdfs/liu2026ddgnatmada.pdf)) where MT4G finds 803 and 834, and a chain over all of the memory also misses the TLB. Where a chain partly ran in the L2 cache, the value assumes the largest share that the cache can hold. B200 and Rubin use the B300's figure.
- Memory in volume: the outside figures, 10% wider on both sides, up to the published peak. Rubin: the share of its published peak that the other GPUs reach.
- Our plain read: the memory's rate, or 2,048 threads a core with one read of 8 bytes each on the way, divided by the time of a read, whichever is less; from 0.7 of that up to 0.6 of the read's time. For H200 and B300 that time comes from an outside loop of the same kind (401 and 458 ns); B200 and Rubin use the B300's.
- The walk: 0.8 of the memory's rate, from 0.5 of it to the published peak. It reads random pieces of 4 KiB, and nobody has measured that. In the simulator it gets the shares of a plain read's rate in the table above (a little low, because its two steps include the start), and 0.71 for the T4, the only one whose memory has rows there. On a real H200, VerificationArena's challenge gets 12.8 billion random pieces of 128 bytes a second, all over the memory, and the walk at full speed needs 1 billion of 4 KiB. So looking up addresses should not hold it back there; opening the memory's rows may.
- The bound: a quarter of the memory read for each answer, 128 walks a core, hashing in proportion to cores and clock (2,000 MHz for Rubin).

Made from `evidence/benchmarks/verification_arena/cycles.run3_eb1d4a0.json` (nvcc V13.5.79), `evidence/benchmarks/verification_arena/cycles.run2_eb1d4a0.json` (nvcc V13.2.86), `evidence/benchmarks/verification_arena/sim.run4_eb1d4a0.json` (commit `eb1d4a0`), `evidence/benchmarks/verification_arena/rehearsal_redteam_20261225T072109Z/device.json`.
