"""eval_oneclass.py without its data: the alarm rule, how an episode is counted, and features with no scale in them.
Whether features25() is the paper's is checked by the script itself, against the 300 published rows, on every run."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import eval_oneclass as O  # noqa: E402

DT = 5.0048e-06


def on(flags: str) -> str:
    return "".join("#" if x else "." for x in O.alarm([c == "1" for c in flags]))


def test_the_alarm_starts_at_three_of_five_and_stops_after_five_clear():
    assert on("0000000") == "......."
    assert on("0110000") == "......."                    # two of five
    assert on("0111000000") == "...#####.."                # off again once five in a row are clear
    assert on("1010100000") == "....#####."
    assert on("100010001") == "........."                # never three within five
    assert on("11101000010") == "..#########"            # a flag inside the count of five keeps it on


def test_an_episode_is_seen_only_by_an_alarm_in_its_own_time():
    ends = np.arange(5.0, 65.0)                           # one window a second
    state = np.zeros(60, bool); state[(ends >= 23) & (ends < 34)] = True
    r = O.score_episodes(ends, state, [(20.0, 25.0), (40.0, 45.0)])
    assert (r["episodes"], r["seen"], r["began_in_alarm"], r["new_alarms"], r["delays_s"]) == (2, 1, 0, 1, [3.0])
    r = O.score_episodes(ends, np.ones(60, bool), [(20.0, 25.0), (40.0, 45.0)])
    assert (r["seen"], r["began_in_alarm"], r["new_alarms"]) == (2, 2, 0)      # always on: seen, but it says nothing


def test_the_features_have_no_scale_and_find_the_beat():
    rng = np.random.default_rng(3); t = np.arange(int(round(O.WIN_S / DT))) * DT
    x = (1 + 4 * (np.mod(t * 2.5, 1) < 0.5)) * rng.standard_normal(len(t))       # bursts, 2.5 a second
    f = dict(zip(O.NAMES, O.features25(x, DT)))
    assert len(f) == 25 and all(np.isfinite(v) for v in f.values())
    np.testing.assert_allclose(O.features25(7.3 * x + 11, DT), list(f.values()), rtol=1e-6)
    beats = f["env_ac_peak_lag_s"] * 2.5
    assert f["env_ac_peak"] > 0.5 and abs(beats - round(beats)) < 0.02 and round(beats) >= 1


def test_the_splits_are_the_dataset_s_days():
    """From the dataset's splits/*.json: development up to 23 September 2026, test the 24th, calibration the 25th."""
    core = {"1": "development", "2": "test", "3": "test", "4": "calibration"}          # the cycles of the core panel
    for name, part in O.SPLIT.items():
        for run in (r for runs in part.values() for r in runs):
            late = "test" if run.startswith("negative-4h") else "development"
            assert (core[run[-1]] if run.startswith("panel-core-") else late) == name, run
