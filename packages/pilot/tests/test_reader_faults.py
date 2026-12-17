"""Fault injection on the telemetry readers: NVML (through HwSource), the DC-bus CSV, PowerSensor3 dumps and pcap.

Every reading no working meter can give must stop the analysis or be counted, never be integrated silently. No GPU,
no meter and no network are used; the faults are injected into stand-ins. There is no DCGM reader in this repository,
so none is tested here (WORK_PLAN.md, Phase 2).
"""
from __future__ import annotations

import json
import math
import struct
import sys
import tracemalloc
import types

import numpy as np
import pytest

from closure import dcbus as D
from closure import traffic as TR
from closure.hw.nvml import NvmlReader
from closure.hw.source import FakeHardware, HwSource, ReaderFault, check_window
from closure.trial import TrialConfig, run_trial


# ------------------------------------------------------------------------------------- NVML and the window check
class Faulty:
    """FakeHardware with a fault switched on after `after` energy reads."""

    def __init__(self, fault: str, after: int = 40, seed: int = 1):
        self.fh, self.fault, self.after, self.reads = FakeHardware(seed=seed), fault, after, 0
        self.t_shift, self.offset = 0.0, None

    def now(self):
        return self.fh.now() + self.t_shift

    def sleep(self, s):
        self.fh.sleep(s)

    def energy_j(self):
        self.reads += 1
        e = self.fh.energy_j()
        if self.reads > self.after:
            if self.fault == "reset":                    # the counter restarts from zero (at a window's second read)
                if self.offset is None and self.reads % 2 == 0:
                    self.offset = e
                return e - (self.offset or 0.0)
            if self.fault == "nan":
                return math.nan
            if self.fault == "clock_back" and self.reads % 2 == 1:
                self.t_shift -= 5.0                       # wall clock stepped back just after the window started
            if self.fault == "clock_fwd" and self.reads % 2 == 1:
                self.t_shift += 5.0                       # stepped forward before the window's first sleep
        return e

    def util(self):
        u = self.fh.util()
        if self.reads > self.after:
            if self.fault == "util_high":
                return 1.2
            if self.fault == "gpu_lost":
                raise RuntimeError("NVML_ERROR_GPU_IS_LOST")
        return u

    def set_state(self, *a, **k):
        self.fh.set_state(*a, **k)

    def pop_units(self):
        return self.fh.pop_units()

    def pop_hidden_s(self):
        return self.fh.pop_hidden_s()


def _src(f):
    return HwSource(f, f, dt=1.0, n_gpu=8, time_fn=f.now, sleep_fn=f.sleep, seed=1)


def test_no_fault_no_error():
    f = Faulty("none")
    b = _src(f).run_block(60)
    assert np.all(b["E"] > 0) and np.all(np.isfinite(b["busy"]))


@pytest.mark.parametrize("fault,match", [
    ("reset", "went backwards"),
    ("nan", "non-finite"),
    ("util_high", "outside"),
    ("clock_back", "went backwards inside it"),
    ("clock_fwd", "no utilisation sample"),
])
def test_an_impossible_reading_stops_the_block(fault, match):
    with pytest.raises(ReaderFault, match=match):
        _src(Faulty(fault, after=10)).run_block(60)


def test_a_lost_gpu_is_not_swallowed():
    with pytest.raises(RuntimeError, match="GPU_IS_LOST"):
        _src(Faulty("gpu_lost", after=10)).run_block(60)


@pytest.mark.parametrize("dur,e0,e1,utils", [
    (0.0, 1.0, 2.0, [0.5]), (-1.0, 1.0, 2.0, [0.5]), (math.inf, 1.0, 2.0, [0.5]), (1.0, 2.0, 1.0, [0.5]),
    (1.0, 1.0, math.inf, [0.5]), (1.0, 1.0, 2.0, []), (1.0, 1.0, 2.0, [-0.01]), (1.0, 1.0, 2.0, [math.nan]),
])
def test_check_window_refuses_each_impossible_case(dur, e0, e1, utils):
    with pytest.raises(ReaderFault):
        check_window(dur, e0, e1, utils)


def test_check_window_accepts_a_window_with_no_energy_used():
    check_window(1.0, 5.0, 5.0, [0.0, 0.0])


def test_check_window_refuses_too_few_samples_and_accepts_enough():
    with pytest.raises(ReaderFault, match="starved of CPU"):
        check_window(1.0, 1.0, 2.0, [0.5] * 4, min_samples=5)
    check_window(1.0, 1.0, 2.0, [0.5] * 5, min_samples=5)


class CapDrop(Faulty):
    """The power limit drops from 700 W to 350 W after `after` energy reads (an operator, or a thermal or site
    policy), as nvmlDeviceGetPowerManagementLimit would report it."""

    def power_limit_w(self):
        return 350.0 if self.reads > self.after else 700.0


class Starved(Faulty):
    """After `after` energy reads every sleep overruns threefold, as when cgroup CPU throttling starves the sampler."""

    def sleep(self, s):
        self.fh.sleep(3 * s if self.reads > self.after else s)


def test_a_power_cap_dropped_during_a_block_stops_it():
    with pytest.raises(ReaderFault, match="power limit changed from 700 W to 350 W"):
        _src(CapDrop("none", after=10)).run_block(60)


def test_a_steady_power_limit_passes():
    b = _src(CapDrop("none", after=10**9)).run_block(30)
    assert b["X"].shape == (30, 4) and np.all(b["E"] > 0)


def test_a_starved_sampler_stops_the_block():
    with pytest.raises(ReaderFault, match="starved of CPU"):
        _src(Starved("none", after=10)).run_block(60)


def test_a_trial_stopped_by_a_fault_keeps_its_finished_blocks_and_says_why(tmp_path):
    f = Faulty("reset", after=1500)                       # well into the reference blocks
    cfg = TrialConfig(status="HARDWARE-MOCK", L=30, n_ref_blocks=60, n_audit_blocks=60, n_regimes=1, alpha=0.01,
                      classes=("constant",), intensities=(0.2,))
    with pytest.raises(ReaderFault):
        run_trial(_src(f), cfg, tmp_path)
    assert not (tmp_path / "raw.npz").exists()            # nothing is scored
    assert (tmp_path / "raw_partial.npz").exists()
    chain = [json.loads(ln)["record"] for ln in (tmp_path / "chain.jsonl").read_text().splitlines()]
    stop = [c for c in chain if c.get("phase") == "interrupted"]
    assert stop and "ReaderFault" in stop[-1]["reason"]


def _fake_pynvml(fail_energy_after=None, n=2):
    calls = {"energy": 0}
    m = types.ModuleType("pynvml")
    m.NVML_CLOCK_SM = 1
    m.nvmlInit = lambda: None
    m.nvmlShutdown = lambda: None
    m.nvmlDeviceGetCount = lambda: n
    m.nvmlDeviceGetHandleByIndex = lambda i: i

    def energy(h):
        calls["energy"] += 1
        if fail_energy_after is not None and calls["energy"] > fail_energy_after:
            raise RuntimeError("NVML_ERROR_GPU_IS_LOST")
        return 1_000_000 * (h + 1)                         # mJ

    m.nvmlDeviceGetTotalEnergyConsumption = energy
    m.nvmlDeviceGetUtilizationRates = lambda h: types.SimpleNamespace(gpu=50 + 10 * h)
    m.nvmlDeviceGetPowerUsage = lambda h: 300_000                         # mW

    def unsupported(*a):
        raise RuntimeError("NVML_ERROR_NOT_SUPPORTED")

    m.nvmlDeviceGetPowerManagementDefaultLimit = unsupported
    m.nvmlDeviceGetSupportedMemoryClocks = unsupported
    m.nvmlDeviceGetPowerManagementLimitConstraints = unsupported
    return m


def test_nvml_reader_units_and_optional_queries(monkeypatch):
    monkeypatch.setitem(sys.modules, "pynvml", _fake_pynvml())
    r = NvmlReader()
    assert r.energy_j() == pytest.approx(3000.0)          # 1000 J + 2000 J
    assert r.util() == pytest.approx(0.55) and r.power_w() == pytest.approx(600.0)
    assert r.default_power_limit_w() is None and r.supported_sm_clocks() == [] and r.power_limit_range_w() is None


def test_nvml_reader_propagates_a_lost_gpu(monkeypatch):
    monkeypatch.setitem(sys.modules, "pynvml", _fake_pynvml(fail_energy_after=2))
    r = NvmlReader()
    r.energy_j()
    with pytest.raises(RuntimeError, match="GPU_IS_LOST"):
        r.energy_j()


def test_nvml_init_failure_is_not_swallowed(monkeypatch):
    m = _fake_pynvml()

    def broken():
        raise RuntimeError("NVML_ERROR_DRIVER_NOT_LOADED")

    m.nvmlInit = broken
    monkeypatch.setitem(sys.modules, "pynvml", m)
    with pytest.raises(RuntimeError, match="DRIVER_NOT_LOADED"):
        NvmlReader()


# ------------------------------------------------------------------------------------- DC-bus CSV
@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_a_power_trace_with_a_non_finite_sample_is_refused(bad):
    t = np.arange(0.0, 10.0, 0.01)
    p = np.full(len(t), 250.0)
    p[37] = bad
    out = D.check_absolute_power(t, p)
    assert out["ok"] is False and "not finite" in out["warnings"][0]


def test_a_power_trace_with_a_non_finite_time_is_refused():
    t = np.arange(0.0, 10.0, 0.01)
    t[5] = math.nan
    assert D.check_absolute_power(t, np.full(len(t), 250.0))["ok"] is False


def test_an_empty_power_trace_is_refused_by_name(tmp_path):
    (tmp_path / "e.csv").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        D.load_csv(tmp_path / "e.csv")


def test_a_finite_dc_trace_still_passes():
    t = np.arange(0.0, 10.0, 0.01)
    assert D.check_absolute_power(t, 250.0 + 5.0 * np.sin(t))["ok"] is True


# ------------------------------------------------------------------------------------- PowerSensor3
HEADER = "marker time dt_micro device_timestamp current0 voltage0 power0 current1 voltage1 power1 power_total"


def test_a_powersensor3_row_with_nan_is_skipped_and_counted(tmp_path):
    rows = [HEADER]
    for i in range(1000):
        p = "nan" if i == 500 else ("inf" if i == 600 else "200.0")
        rows.append(f"S {1.7e9 + i * 1e-3:.6f} 1000 {i} 1 12 {p} 1 12 0 {p}")
    (tmp_path / "d.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    out = D.powersensor3_to_csv(tmp_path / "d.txt", tmp_path / "o.csv", window_s=0.1)
    assert out["rows_nonfinite"] == 2 and out["rows_skipped"] == 2
    assert math.isfinite(out["energy_j_in"]) and out["mean_w"] == pytest.approx(200.0, rel=1e-3)


# ------------------------------------------------------------------------------------- pcap
def _hdr(snaplen=65535):
    return struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, snaplen, 1)


def _udp_frame():
    ip = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 28 + 4, 0, 0, 64, 17, 0, bytes([192, 0, 2, 1]), bytes([198, 51, 100, 2]))
    return bytes(12) + struct.pack(">H", 0x0800) + ip + struct.pack(">HHHH", 1000, 2000, 12, 0) + b"abcd"


def _rec(frame, incl=None, orig=None):
    return struct.pack("<IIII", 1, 0, len(frame) if incl is None else incl, len(frame) if orig is None else orig) + frame


def test_a_hostile_record_length_is_refused_without_reading_it(tmp_path):
    good = _rec(_udp_frame())
    path = tmp_path / "x.pcap"
    path.write_bytes(_hdr() + good + struct.pack("<IIII", 1, 0, 0xFFFFFFF0, 0xFFFFFFF0) + b"\x00" * 64)
    st = TR.PcapStats()
    tracemalloc.start()
    pk = list(TR.iter_pcap(path, st))
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert len(pk) == 1 and st.unparsed_packets == {"corrupt_record_length": 1} and st.total_packets == 2
    assert peak < 16 * 2 ** 20                            # no 4 GiB buffer was allocated


def test_a_record_longer_than_the_files_own_snaplen_is_refused(tmp_path):
    f = _udp_frame()
    path = tmp_path / "s.pcap"
    path.write_bytes(_hdr(snaplen=32) + _rec(f[:32], orig=len(f)) + _rec(f))
    st = TR.PcapStats()
    pk = list(TR.iter_pcap(path, st))
    assert st.unparsed_packets.get("corrupt_record_length") == 1 and len(pk) <= 1


@pytest.mark.parametrize("cut", [3, 15])
def test_a_file_cut_inside_a_record_header_is_counted(cut, tmp_path):
    path = tmp_path / "c.pcap"
    path.write_bytes(_hdr() + _rec(_udp_frame()) + _rec(_udp_frame())[:cut])
    st = TR.PcapStats()
    assert len(list(TR.iter_pcap(path, st))) == 1
    assert st.unparsed_packets == {"truncated_file": 1}


def test_a_file_cut_inside_a_record_body_is_counted(tmp_path):
    path = tmp_path / "b.pcap"
    path.write_bytes(_hdr() + _rec(_udp_frame()) + _rec(_udp_frame())[:30])
    st = TR.PcapStats()
    assert len(list(TR.iter_pcap(path, st))) == 1 and st.unparsed_packets == {"truncated_file": 1}


@pytest.mark.parametrize("magic,match", [(b"\x0a\x0d\x0d\x0a", "pcapng"), (b"\x00\x00\x00\x00", "not a classic")])
def test_a_wrong_file_type_is_refused(magic, match, tmp_path):
    path = tmp_path / "w.pcap"
    path.write_bytes(magic + _hdr()[4:])
    with pytest.raises(ValueError, match=match):
        list(TR.iter_pcap(path))
