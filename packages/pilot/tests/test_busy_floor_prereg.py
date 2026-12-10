"""The busy-floor anchor of Step 4.4 (R03) cannot be dropped through the pre-registration (AUDIT_REPORT F70).

The operator writes and signs prereg.json. A trial whose pre-registration leaves busy_idle_floor out, sets it to null,
or raises it above the a-priori level would be scored with the fitted zero-work level, which calibration poisoning
inflates. Only the signed runs registered before Step 4.4 (cli.LEGACY_FITTED_FLOOR) may be read that way.
"""
import json
from dataclasses import asdict

import pytest

from closure import cli, link


def _prereg(tmp_path, **cfg_over):
    cfg = asdict(cli._cfg("smoke", 1, "test"))
    cfg.update(cfg_over)
    for k, v in list(cfg.items()):
        if v is _DROP:
            del cfg[k]
    pre = {"cfg": cfg, "schedule_commitment": "0" * 64}
    (tmp_path / "prereg.json").write_text(json.dumps(pre))
    return pre


_DROP = object()


def test_a_new_trial_registers_the_a_priori_anchor_and_loads(tmp_path):
    pre = _prereg(tmp_path)
    assert pre["cfg"]["busy_idle_floor"] == link.IDLE_FLOOR["busy"] == 0.0
    assert cli.busy_floor_problem(pre) is None
    assert cli._load_cfg(tmp_path).busy_idle_floor == 0.0


@pytest.mark.parametrize("value", [_DROP, None, 0.2, -0.1])
def test_a_pre_registration_without_the_anchor_is_refused(tmp_path, value):
    pre = _prereg(tmp_path, busy_idle_floor=value)
    assert cli.busy_floor_problem(pre) is not None
    with pytest.raises(SystemExit, match="refusing"):
        cli._load_cfg(tmp_path)
