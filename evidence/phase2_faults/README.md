# Phase 2: fault injection on the telemetry readers  `[MEASURED_CPU:0216b50]`

[`packages/pilot/tests/test_reader_faults.py`](../../packages/pilot/tests/test_reader_faults.py) injects faults into
stand-ins for each reader the pilot has. No GPU, meter or network is used. The repository has no DCGM reader, so DCGM is
`NOT_IN_REPO` and nothing for it is tested or claimed.

| Reader | Fault injected | Before the fix | After the fix |
|---|---|---|---|
| NVML through `hw/source.py` `HwSource` | energy counter restarts (driver or GPU reset) | negative window energy recorded | `ReaderFault`; `run_trial` keeps the finished blocks in `raw_partial.npz` and logs the reason in the chain; nothing is scored |
| | NaN energy | recorded | `ReaderFault` |
| | utilisation above 1 | recorded | `ReaderFault` |
| | wall clock stepped back inside a window | window lasted about 6 s but was recorded as 1 s, with 6 s of energy in it | `ReaderFault` (more utilisation samples than a 1 s window can hold) |
| | wall clock stepped forward | no utilisation sample, so busy time became NaN | `ReaderFault` |
| | power limit lowered during a block (an operator, a thermal or site policy) | recorded at the new rate | `ReaderFault` naming both limits |
| | sampler starved of CPU (cgroup throttling: every sleep overruns threefold) | window recorded from 4 samples | `ReaderFault` (fewer than half the expected samples) |
| | NVML error (GPU lost, driver not loaded) | propagated | propagated (unchanged; tested) |
| DC-bus CSV (`dcbus.check_absolute_power`, `load_csv`) | a NaN or ±inf power sample, or a NaN time | trace accepted (`ok: True`), so window energies became NaN and the frozen `closure dcbus` scored them | refused (`ok: False`), so `closure dcbus` exits 2 |
| | empty file | `IndexError` | `ValueError` naming the file |
| PowerSensor3 dump (`dcbus._ps3_rows`) | `nan` or `inf` rows | integrated | skipped and counted (`rows_nonfinite`) |
| pcap (`traffic.iter_pcap`) | a record declaring a hostile length | read: the buffered read allocates the declared length up front (measured 256.0 MiB for a 64-byte payload, [`alloc_probe.log`](alloc_probe.log)), so 4 GiB for a 4 GiB length | refused before the read (`corrupt_record_length`, 0.0 MiB) |
| | a record longer than the file's own snaplen | read | refused (`corrupt_record_length`) |
| | file cut inside a 16-byte record header | ignored, uncounted | counted (`truncated_file`) |

**Before:** [`faults_before.log`](faults_before.log): 27 failed and 11 passed. That run used an untouched worktree of
`0216b50`. `ReaderFault` and `check_window` did not exist yet, so the copy of the test defines them as an exception that
nothing raises and a no-op, which is how the pre-fix code behaved.

**After:** [`faults_after.log`](faults_after.log): 38 passed.

**Not covered.** GPU clock droop under thermal throttling is not refused. In the unlocked-clock regime the SM clock
moves legitimately, `HwSource` does not know which regime a trial runs, and NVML's throttle-reason query is not read
anywhere in the pilot. Dropped pcap frames cannot be seen in a classic pcap file, which has no drop counter (only
pcapng interface statistics carry one), so nothing here claims to detect them. `scripts/run_sidechannel_cloud.sh` is
frozen, so it is not wrapped or changed here.

The fixes are in `hw/source.py`, `dcbus.py` and `traffic.py`. None of these files is pinned by FREEZE_v4. They change
what a v4 run does when a reader breaks: such a run now stops, with its finished blocks kept, where before it went on
recording impossible values.
