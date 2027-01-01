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


C, P, R, E = load("cycles"), load("predict"), load("run_sim"), load("estimate")
OUTSIDE = json.loads((SIM / "outside.json").read_text(encoding="utf-8"))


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


def test_a_step_of_the_walk_is_counted_along_its_real_path():
    """The main loop runs twice, the loop for a remainder is skipped, and a path that doesn't read the whole granule is refused."""
    text = (["MOV R1, R2", "@P1 BRA 0xc"] + ["LDG.E.64 R4, [R6]"] * 8 + ["IMAD R1, R1, R4", "@!P0 BRA 0x2"]           # 0 to 11: head and main loop
            + ["@P0 BRA 0xf", "LDG.E.64 R4, [R6]", "@P2 BRA 0xd", "SHFL R1, R1", "@!P3 BRA 0x0", "EXIT"])               # 12 to 17
    code = [(i, t, 1) for i, t in enumerate(text)]
    assert [a for a, _, _ in C.walk_step(code)] == [0, 1, *range(2, 12), *range(2, 12), 12, 15, 16]
    with pytest.raises(ValueError, match="does not read"):
        C.walk_step([(a, "BRA 0xf" if a == 12 else "LDG.E.64 R4, [R6]" if a == 15 else t, s) for a, t, s in code])


def test_each_simulated_chip_has_its_published_bandwidth_and_a_shuffle_latency():
    """The H100 NVL had 48 memory parts and the clock for 40 until Phase 21: 20% more than its 3.9 TB/s."""
    for name, published in (("H100 NVL", 3900), ("H200 SXM", 4800), ("B300 SXM", 8000)):
        folder, slice_, mhz, x = R.CHIPS[name]
        assert int(x["gpgpu_n_mem"]) * slice_ * 32 * int(x["gpgpu_clock_domains"].split(":")[3]) / 1e3 == pytest.approx(published, rel=0.01)
        assert int(x["gpgpu_n_clusters"]) * slice_ == {"B300 SXM": 148}.get(name, 132) and x["gpgpu_clock_domains"].startswith(f"{mhz}:")
    assert set(R.TIMED) == set(R.CHIPS) and all(len(x["ptx_opcode_latency_int"].split(",")) == 6 for *_, x in R.CHIPS.values())
    pace = R.rate(["pace", "100", "512", "10", "2"], R.LAUNCH + 1000, 1000, 6)
    assert pace == {"bytes": 512 * 8 * 20, "gb_per_s_whole_chip": round(512 * 8 * 20 * 6 / 1000, 1)}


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


def fake_estimate():
    """Inputs for estimate.py: two compilers, one of them without Rubin, a simulator run and a T4."""
    archs = ("sm_90", "sm_100", "sm_103", "sm_107")
    cycles = [{"nvcc": v, "round": {a: {"cycles": c} for a in archs[:n]}, "walk_step": {a: {"instructions": 256} for a in archs[:n]}} for v, c, n in (("new", 5000, 4), ("old", 4000, 3))]
    sim = {"all_as_expected": True, "commit": "0" * 40, "timed": []}
    for chip, plain, walk in (("T4", 300.0, 180.0), ("H100 NVL", 3700.0, 3400.0), ("H200 SXM", 4000.0, 4000.0), ("B300 SXM", 5000.0, 5000.0)):
        sim["timed"] += [{"chip": chip, "args": ["answer"], "cycles_a_read": 1000.0}, {"chip": chip, "args": ["bulk"], "gb_per_s_whole_chip": plain},
                         {"chip": chip, "args": ["pace"], "gb_per_s_whole_chip": walk}]
    return cycles, sim, fake()[2]


def test_every_outside_figure_names_its_file_and_its_hash():
    used = {(m["source"], m["file"]) for g in OUTSIDE["gpus"].values() for m in g["measured"]}
    assert used == {(n, f) for n, s in OUTSIDE["sources"].items() for f in s["files"]}
    assert all(re.fullmatch("[0-9a-f]{40}", s["commit"]) and all(re.fullmatch("[0-9a-f]{64}", h) for h in s["files"].values()) for s in OUTSIDE["sources"].values())


def test_the_estimates_follow_from_the_outside_figures():
    rows = E.estimate(OUTSIDE, *fake_estimate())
    for n, r in rows.items():
        for key in ("hash_cycles", "read_ns", "round_us", "memory_gb_s", "plain_read_gb_s", "walk_gb_s"):
            if key in r:
                assert r[key][1] <= r[key][0] <= r[key][2], (n, key)
        assert all(b[1] <= b[0] <= b[2] for b in r.get("missing_at_most", {}).values())
    assert rows["H200 SXM"]["hash_cycles"] == (5000, 0.98 * 4000, 1.02 * 5000) and rows["Rubin"]["hash_cycles"][1] == 0.98 * 5000
    assert "round_us" not in rows["Rubin"] and rows["H100 NVL"]["round_us"][0] == pytest.approx(5000 / 1785 + 0.45, abs=0.001)
    # 2,048 threads x 148 cores x 8 bytes on the way, for as long as the outside loop's 1,024 x 148 x 4 bytes took at 1,323.96 GB/s
    assert rows["B300 SXM"]["plain_read_gb_s"][0] == pytest.approx(4 * 1323.96, rel=1e-3) and rows["H200 SXM"]["plain_read_gb_s"][0] == 4305.4
    assert rows["B300 SXM"]["arithmetic_gb_s"] == pytest.approx((2 * 16 * 148 * 2.032, 4 * 16 * 148 * 2.032))
    assert rows["T4"]["walk_gb_s"][0] == pytest.approx(0.6 * 250)
    # the same formula and guesses as the H100 NVL's row in BULK.md, for a slightly larger arena
    assert E.missing(OUTSIDE["gpus"]["H100 NVL"], 3900.0, (150e9, 0.2e9)) == pytest.approx(P.bound(3900.0), abs=0.002)


def test_an_estimate_page_is_written_once_and_compared_with_the_right_gpu(tmp_path, capsys):
    cycles, sim, t4 = fake_estimate()
    for name, x in (("new", cycles[0]), ("old", cycles[1]), ("s", sim), ("t", t4)):
        (tmp_path / f"{name}.json").write_text(json.dumps(x))
    page = tmp_path / "page.md"
    arg = ["--cycles", str(tmp_path / "new.json"), str(tmp_path / "old.json"), "--sim", str(tmp_path / "s.json"), "--t4", str(tmp_path / "t.json"), "--out", str(page)]
    assert E.main(arg) == 0 and E.main(arg) == 2
    real = {"gpu": "NVIDIA B300 SXM6 AC", "lookup_s": 500e-9, "round_s": 2.7e-6, "bulk_bytes_per_s": 1.0e12}
    (tmp_path / "d.json").write_text(json.dumps(real))
    (tmp_path / "b.json").write_text(json.dumps({"honest": {"bytes_per_s_median": 5.0e12}}))
    capsys.readouterr()
    ask = ["--compare", str(page.with_suffix(".json")), "--device", str(tmp_path / "d.json"), "--gpu"]
    assert E.main([*ask, "B300 SXM", "--bulk", str(tmp_path / "b.json")]) == 0
    assert [line.split()[0] for line in capsys.readouterr().out.splitlines()] == ["inside", "OUTSIDE", "inside", "inside"]
    assert E.main([*ask, "H200 SXM"]) == 3
    (tmp_path / "d.json").write_text(json.dumps({**real, "gpu": "NVIDIA H100 NVL"}))
    assert E.main([*ask, "H100 SXM"]) == 3 and E.main([*ask, "H100 NVL"]) == 0
    sim["timed"].pop()
    (tmp_path / "s.json").write_text(json.dumps(sim))
    assert E.main([*arg[:-1], str(tmp_path / "other.md")]) == 3            # a simulator run without the last chip's walk
