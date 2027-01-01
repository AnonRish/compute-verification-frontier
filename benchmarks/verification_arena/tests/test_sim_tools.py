"""sim/: the parsers and the arithmetic, without NVIDIA's tools or the simulator."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

SIM = Path(__file__).resolve().parents[1] / "sim"


def load(name):
    spec = importlib.util.spec_from_file_location(f"cvf_sim_{name}", SIM / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C, P, R = load("cycles"), load("predict"), load("run_sim")


def sass(*code) -> str:
    """`cuobjdump -sass` text for (address, instruction, stall): two lines each, the stall in bits 41 to 44 of the second."""
    lines = ["\tFunction : answer_kernel", "\t.headerflags\t@\"EF_CUDA_SM75\""]
    for address, text, stall in code:
        lines += [f"        /*{address:04x}*/                   {text} ;        /* 0x{0x24:016x} */",
                  f"                                                           /* 0x{(0x000FE20000000F00 & ~(15 << 41)) | stall << 41:016x} */"]
    return "\n".join(lines) + "\n"


# A round: a short loop first, then the long loop. In it a conditional branch that is not taken and a jump over a block.
CODE = [(0x00, "MOV R1, c[0x0][0x28]", 1), (0x10, "IADD3 R2, R2, 0x1, RZ", 2), (0x20, "@P0 BRA 0x10", 5),
        (0x30, "LDG.E.SYS R4, [R2]", 4), (0x40, "@!P1 BRA 0x80", 5), (0x50, "SHF.L.W.U32.HI R5, R4, 0x7, R4", 2),
        (0x60, "LOP3.LUT R6, R5, R4, RZ, 0x3c, !PT", 0), (0x70, "BRA 0x90", 5), (0x80, "MOV R6, RZ", 9),
        (0x90, "IADD3 R7, R6, R5, RZ", 3), (0xA0, "@!P0 BRA 0x30", 5), (0xB0, "EXIT", 5), (0xC0, "BRA 0xc0", 0)]


def test_one_round_is_the_long_loop_without_the_skipped_block():
    code = C.functions(sass(*CODE))["answer_kernel"]
    assert [(a, s) for a, _, s in code] == [(a, s) for a, _, s in CODE]
    path = C.round_path(code)
    assert [a for a, _, _ in path] == [0x30, 0x40, 0x50, 0x60, 0x70, 0x90, 0xA0]
    got = C.count(path)
    assert (got["instructions"], got["cycles"]) == (7, 4 + 5 + 2 + 1 + 5 + 3 + 5)       # a stall of 0 still takes a cycle
    assert got["kinds"]["BRA"] == 3 and got["kinds"]["LDG"] == 1


def test_a_function_without_a_loop_is_refused():
    with pytest.raises(ValueError, match="no loop"):
        C.round_path(C.functions(sass(*CODE[:2], (0x20, "EXIT", 5)))["answer_kernel"])


def test_options_are_changed_exactly_once_or_refused():
    text = "# cores\n-gpgpu_n_clusters 30\n-gpgpu_n_mem   12 # channels\n-gpgpu_n_mem_per_ctrlr 1\n"
    new = R.settings(text, {"gpgpu_n_clusters": "10", "gpgpu_n_mem": "4"})
    assert "-gpgpu_n_clusters 10\n-gpgpu_n_mem 4\n-gpgpu_n_mem_per_ctrlr 1\n" in new
    assert R.network("network_count = 2;\nk = 52;\nn = 1;\n", new) == "network_count = 2;\nk = 18;\nn = 1;\n"
    with pytest.raises(ValueError, match="gpgpu_n_cluster_ejection"):
        R.settings(text, {"gpgpu_n_cluster_ejection": "1"})


def test_rates_leave_out_the_launch_and_scale_the_slice():
    read = R.rate(["answer", "4096", "100", "0"], R.LAUNCH + 70_000, 1590, 4)
    assert read == {"cycles_a_read": 700.0, "read_us": round(700 / 1590, 4)}          # one thread: nothing to scale
    bulk = R.rate(["bulk", "524288", "10240"], R.LAUNCH + 1000, 1000, 4)
    assert bulk["bytes"] == 8 * 524288 and bulk["gb_per_s_whole_chip"] == round(8 * 524288 * 4 / 1000, 1)


def test_the_byte_check_covers_every_mode_of_the_driver():
    modes = set(re.findall(r'if \(k == "(\w+)"\)', (SIM / "emulator_check.cu").read_text(encoding="utf-8")))
    assert modes == {k[0] for k in R.BYTES}
    assert modes == {k[0] for k in R.CONTROLS}                              # and a changed byte has to be noticed in each


def fake():
    t4 = {"gpu": "Tesla T4", "nvidia_smi_after_tau": {"clocks.sm": "1000 MHz"}, "lookup_s": 4e-7, "step_s": 2e-6, "round_s": 2.4e-6,
          "bulk_bytes_per_s": 250e9}
    row = lambda chip, kind, **k: {"chip": chip, "args": [kind], **k}  # noqa: E731
    sim = {"all_as_expected": True, "commit": "0" * 40, "timed": [
        row("T4", "answer", cycles_a_read=500.0), row("T4", "bulk", gb_per_s_whole_chip=312.5),
        row("H100 NVL", "answer", cycles_a_read=1000.0), row("H100 NVL", "bulk", gb_per_s_whole_chip=5000.0)]}
    return {"round": {"sm_90": {"cycles": 4000}}}, sim, t4


def test_a_prediction_is_corrected_by_the_t4_and_capped_by_the_memory():
    rows = P.predict(*fake())
    assert rows["read of one label"][0] == pytest.approx(800.0)              # 400 cycles measured, 500 simulated
    assert rows["honest round"][0] == pytest.approx(4800.0)
    assert rows["bulk read of the GPU's own memory"][0] == pytest.approx(3120.0)  # the simulator can't exceed the memory's own rate
    assert rows["bulk check's walk on a T4"][0] == 250.0
    assert all(lo <= v <= hi for v, lo, hi, _, _ in rows.values())


def test_a_faster_answer_gives_a_tighter_bound():
    assert P.bound(3900.0) == pytest.approx(0.106, abs=0.001)              # BULK.md's row for the H100 NVL and the VM's 16 cores
    assert P.bound(3900.0) < P.bound(2700.0) < P.bound(1350.0) < 0.3


def test_the_comparison_says_when_a_measurement_is_outside(tmp_path, capsys):
    cycles, sim, t4 = fake()
    for name, x in (("c", cycles), ("s", sim), ("t", t4)):
        (tmp_path / f"{name}.json").write_text(json.dumps(x))
    page = tmp_path / "page.md"
    arg = ["--cycles", str(tmp_path / "c.json"), "--sim", str(tmp_path / "s.json"), "--t4", str(tmp_path / "t.json"), "--out", str(page)]
    assert P.main(arg) == 0 and P.main(arg) == 2                           # a page is written once
    real = {**t4, "gpu": "NVIDIA H100 NVL", "step_s": 4.0e-6, "lookup_s": 0.8e-6, "round_s": 9.9e-6, "bulk_bytes_per_s": 3.1e12}
    (tmp_path / "d.json").write_text(json.dumps(real))
    capsys.readouterr()
    assert P.main(["--compare", str(page.with_suffix(".json")), "--device", str(tmp_path / "d.json")]) == 0
    said = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in said[1:]] == ["inside", "inside", "OUTSIDE", "inside"]
    (tmp_path / "d.json").write_text(json.dumps({**real, "gpu": "NVIDIA H200"}))
    assert P.main(["--compare", str(page.with_suffix(".json")), "--device", str(tmp_path / "d.json")]) == 3
    (tmp_path / "b.json").write_text(json.dumps({"honest": {"bytes_per_s_median": 100e9}}))
    capsys.readouterr()
    assert P.main(["--compare", str(page.with_suffix(".json")), "--device", str(tmp_path / "t.json"), "--bulk", str(tmp_path / "b.json")]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["OUTSIDE bulk check's walk on a T4: measured 100 GB/s, predicted 250 (125 to 320)"]


def test_the_byte_runs_reach_what_the_red_team_found_untested():
    """RB08 to RB11 of Phase 19: faults that every size of the first list let through."""
    walks = [[int(x) for x in k[1:]] for k in R.BYTES if k[0] == "walk"]                # granules, words, walks, steps
    assert any(words > 256 and words % 256 > 192 for _, words, _, _ in walks)           # both loops of lane_fold, one read short of eight
    assert any(g & (g - 1) for g, _, _, _ in walks) and any(n > 8 for _, _, n, _ in walks)
    assert any(int(k[1]) > 128 for k in R.BYTES if k[0] == "label")


def test_a_program_that_ends_badly_is_not_as_expected():
    good = {"said": ["walk: bytes equal the CPU path"], "exit": 0}
    assert R.as_expected(good, "bytes equal the CPU path")
    assert not any(R.as_expected({**good, "exit": x}, "bytes equal the CPU path") for x in (1, 139, -6, "timeout"))
    assert not R.as_expected({"said": [], "exit": 0}, "bytes equal the CPU path")
    assert R.as_expected({"said": ["walk: BYTES DIFFER"], "exit": 1}, "BYTES DIFFER", 1)


def test_a_run_uses_programs_compiled_from_this_checkout(tmp_path, monkeypatch):
    """RB07 of Phase 19: it ran whatever lay in --dir, and named the current commit."""
    (tmp_path / "paths.sh").write_text("CU=/cu\nLIB=/lib\nG=/g\n")
    calls = []
    monkeypatch.setattr(R.subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw)))
    sim = R.Sim(tmp_path)
    sim.build(tmp_path / "new")
    assert sim.programs == tmp_path / "new" and all(kw["check"] for _, kw in calls)
    assert [cmd[cmd.index("-o") - 1] for cmd, _ in calls] == [str(SIM / "emulator_check.cu"), str(SIM / "ops_check.cu")]
    assert all(f"-I{SIM.parent / 'kernels'}" in cmd for cmd, _ in calls)


def test_the_environment_chooses_no_kernels(monkeypatch):
    """RB10 of Phase 20: with NVCC_PREPEND_FLAGS=-I<other folder> the run compiled other kernels, and its file did not say so."""
    for name in ("NVCC_PREPEND_FLAGS", "NVCC_APPEND_FLAGS", "CPATH", "PTX_SIM_USE_PTX_FILE", "PTX_SIM_KERNELFILE"):
        monkeypatch.setenv(name, "-I/other")
    assert "-I/other" not in R.environment().values() and R.environment(A="1")["A"] == "1"
    named = R.sources()
    assert {"kernels/cvf_arena_cuda.cu", "kernels/cvf_arena_core.h", "sim/emulator_check.cu", "sim/ops_check.cu"} <= set(named)
    assert named["kernels/cvf_arena_cuda.cu"] == hashlib.sha256((SIM.parent / "kernels/cvf_arena_cuda.cu").read_bytes()).hexdigest()


def test_the_byte_runs_leave_the_settings_of_the_first_list():
    """RB10 of Phase 20: every slow label had cost 8, no session had more than 200 rounds and no run more than 16 walks."""
    assert {int(k[2]) for k in R.BYTES if k[0] == "fill"} > {8, 64} and max(int(k[2]) for k in R.BYTES if k[0] == "fill") > 64
    assert max(int(k[2]) for k in R.BYTES if k[0] == "answer") >= 1000 and max(int(k[3]) for k in R.BYTES if k[0] == "walk") > 32
