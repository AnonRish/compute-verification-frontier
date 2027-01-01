"""AUDIT_REPORT gap A12: a file of a finished trial that is swapped between `closure`'s check and its reading. Every command must report what
it checked. Fails on the frozen cli.py and passes with a12_private_copy.patch applied:

    python -m pytest -q -p no:cacheprovider evidence/redteam/phase20_isolated/fixes/test_a12_swap_after_check.py      # in the patched tree

The swap is made by the test itself, at the moment the check returns: no race has to be won. Simulated trial, no GPU [SIMULATED_ONLY].
"""
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "packages/pilot/src/closure/cli.py").exists())
sys.path[:0] = [str(ROOT / "packages/pilot/src"), str(ROOT / "packages/contracts")]
from closure import cli  # noqa: E402


@pytest.fixture(scope="module")
def pristine(tmp_path_factory):
    run = tmp_path_factory.mktemp("trial") / "t"
    assert cli.main(["sim-trial", "--profile", "smoke", "--seed", "13", "--out", str(run)]) == 0
    return run


def swap_results(run):
    res = json.loads((run / "results.json").read_text())
    res["false_positive"]["combined"]["k"] = res["false_positive"]["combined"]["n"]          # every honest block now counts as a false alarm
    (run / "results.json").write_text(json.dumps(res))


def swap_raw(run, ref="ref_E", aud="aud_E"):
    with np.load(run / "raw.npz", allow_pickle=False) as npz:
        z = {k: npz[k] for k in npz.files}
    for k in (ref, aud):                                            # a slope over the blocks, so that no scaling hides it
        z[k] = z[k] * np.linspace(0.5, 1.5, len(z[k])).reshape(-1, *[1] * (z[k].ndim - 1))
    np.savez(run / "raw.npz", **z)


def swap_schedule(run):
    rev = json.loads((run / "schedule_reveal.json").read_text())
    rev["schedule"] = rev["schedule"][::-1]
    (run / "schedule_reveal.json").write_text(json.dumps(rev))


@pytest.mark.parametrize("command,swap", [
    (["criteria", "--json", "--run"], swap_results),
    (["drift", "--run"], swap_raw),
    (["physics", "--json", "--run"], swap_raw),
    (["reanalyze", "--run"], swap_schedule),
], ids=lambda x: x[0] if isinstance(x, list) else x.__name__)
def test_a_file_swapped_after_the_check_changes_nothing(command, swap, pristine, tmp_path, monkeypatch, capsys):
    said = []
    for name, act in (("honest", None), ("swapped", swap)):
        run, check = tmp_path / name / "t", cli._bundle
        shutil.copytree(pristine, run)

        def check_then_swap(folder, check=check, run=run, act=act):
            out = check(folder)
            if act:
                act(run)
            return out

        with monkeypatch.context() as m:
            m.setattr(cli, "_bundle", check_then_swap)
            try:
                assert cli.main([*command, str(run)]) == 0
            except SystemExit as e:                                                              # a refusal is safe too
                said.append(f"refused: {e}"); continue
        text = capsys.readouterr().out
        made = run / "results_reanalysis.json"
        said.append(made.read_text() if command[0] == "reanalyze" else text)
    assert not said[0].startswith("refused") and (said[1] == said[0] or said[1].startswith("refused")), "it reported the swapped file"


def test_pool_reads_the_results_it_checked(pristine, tmp_path, monkeypatch):
    pooled, check = [], cli._bundle
    for name, act in (("honest", None), ("swapped", swap_results)):
        run, out = tmp_path / name / "t", tmp_path / f"{name}.json"
        shutil.copytree(pristine, run)

        def check_then_swap(folder, run=run, act=act):
            got = check(folder)
            if act:
                act(run)
            return got

        with monkeypatch.context() as m:
            m.setattr(cli, "_bundle", check_then_swap)
            assert cli.main(["pool", "--runs", str(run), "--allow-partial", "--out", str(out)]) == 0
        pooled.append(out.read_text().replace(f"{name}{chr(92) * 2}t", "t").replace(f"{name}/t", "t"))
    assert pooled[0] == pooled[1], "it pooled the swapped results"


def test_the_kit_reads_the_raw_data_it_checked(pristine, tmp_path, monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("a12_kit", ROOT / "scripts/sidechannel/kit.py")
    kit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kit)
    said, real = [], kit.subprocess.run
    for act in (None, lambda run: swap_raw(run, "ref_B", "aud_B")):
        run = tmp_path / ("swapped" if act else "honest") / "t"
        shutil.copytree(pristine, run)

        def check_then_swap(cmd, *args, run=run, act=act, **kw):
            got = real(cmd, *args, **kw)
            if act and "verify" in cmd:
                act(run)
            return got

        with monkeypatch.context() as m:
            m.setattr(kit.subprocess, "run", check_then_swap)
            m.setattr(sys, "argv", ["kit.py", "busy-idle", str(run)])
            kit.main()
        doc = json.loads(capsys.readouterr().out)
        said.append({k: doc[k] for k in ("ref", "aud")})
    assert said[0]["ref"].get("available", True) and said[0] == said[1], "it reported the swapped readings"
