"""Federated-workspace plumbing for the pilot suite (no test logic or assertions here).

1. Import paths. closure is used in place from packages/pilot/src and cvf_contracts from packages/contracts
   (pyproject.toml `pythonpath` puts both on sys.path for this process). Several tests start `python -m closure.cli`
   subprocesses, which see only the environment, so the same two directories are prepended to PYTHONPATH for them.
   In the source repository CI got the same effect from `pip install -e .`.

2. POSIX-only tests on native Windows. The tests listed in POSIX_ONLY ran and FAILED on native Windows in the Phase 1
   run (evidence/phase1_logs/pilot_pytest_run1.log) for the reason given, which is a property of the host OS, not of
   the code under test; upstream CI runs them on ubuntu-24.04. On win32 only they are reported as SKIPPED with that
   reason (never as passed); on any other platform nothing here changes. Every entry is listed in evidence/BLOCKER.md.
"""
import os
import sys
from pathlib import Path

import pytest

_PILOT = Path(__file__).resolve().parents[1]
_PATHS = [str(_PILOT / "src"), str(_PILOT.parent / "contracts")]
_old = os.environ.get("PYTHONPATH")
os.environ["PYTHONPATH"] = os.pathsep.join(_PATHS + ([_old] if _old else []))

_FAKE_SMI = ("the fake rig's nvidia-smi is an extensionless '#!python' script on PATH, which Windows CreateProcess "
             "cannot execute (WinError 2)")
_SIGNALS = "needs POSIX SIGTERM delivery to a handler (Windows send_signal(SIGTERM) is TerminateProcess)"
_BASH = ("runs `bash <script>`; here `bash` is C:\\WINDOWS\\system32\\bash.exe (WSL), which cannot open a Windows "
         "path (exit 127), and Git Bash fails with the MSYS fork error 0xC0000142")
_PROC = "closure.treaty.mockrun's CPU meter uses POSIX-only `resource`, os.sysconf('SC_CLK_TCK') and /proc"

POSIX_ONLY = {
    "test_hw_rehearsal.py::test_a_signal_mid_probe_unlocks_the_clock_and_restores_the_power_limit":
        f"{_FAKE_SMI}; {_SIGNALS}",
    "test_hw_rehearsal.py::test_after_a_sigkill_hw_restore_puts_the_gpu_back": _FAKE_SMI,
    "test_hw_rehearsal.py::test_without_root_clock_and_power_variants_are_dropped_and_the_rest_is_still_measured":
        _FAKE_SMI,
    "test_hw_rehearsal.py::test_a_clock_lock_that_does_not_take_effect_is_not_counted": _FAKE_SMI,
    "test_hw_rehearsal.py::test_tier0_rehearsal_runs_every_hardware_step_and_leaves_the_gpu_as_found": _FAKE_SMI,
    "test_hw_rehearsal.py::test_tier0_without_root_runs_through_and_has_nothing_to_restore": _FAKE_SMI,
    "test_hw_rehearsal.py::test_tier0_passes_a_signal_to_the_running_step_skips_the_rest_and_still_restores":
        f"{_FAKE_SMI}; {_SIGNALS}",
    "test_hw_rehearsal.py::test_a_trial_can_lock_sm_clocks_and_records_and_releases_the_lock": _FAKE_SMI,
    "test_launchers.py::test_execute_keeps_every_attempt_and_never_returns_the_private_key": _BASH,
    "test_launchers.py::test_execute_reports_a_failed_pilot": _BASH,
    "test_launchers.py::test_slurm_script_is_valid_bash_and_asks_for_a_whole_h100": _BASH,
    "test_launchers.py::test_slurm_dry_run_prints_the_job": _BASH,
    "test_launchers.py::test_slurm_job_refuses_a_time_limit_shorter_than_the_profile": _BASH,
    "test_launchers.py::test_slurm_job_needs_a_checkout_and_a_setup": _BASH,
    "test_run_anywhere.py::test_it_parses_and_its_help_names_every_mode": _BASH,
    "test_run_anywhere.py::test_bad_arguments_are_refused_before_anything_is_installed": _BASH,
    "test_treaty_torch.py::test_the_provider_stops_the_job_within_its_budget_and_checks_its_start": _PROC,
    "test_treaty_torch.py::test_a_floor_that_is_not_a_floor_lets_the_job_run_past_its_budget": _PROC,
    "test_treaty_torch.py::test_weights_that_do_not_start_from_the_seed_are_flagged": _PROC,
    "test_treaty_torch.py::test_charging_from_spawn_counts_start_up_against_the_budget": _PROC,
}


def pytest_collection_modifyitems(config, items):
    if sys.platform != "win32":
        return
    for item in items:
        key = f"{Path(item.fspath).name}::{item.originalname}"
        if key in POSIX_ONLY:
            item.add_marker(pytest.mark.skip(reason=f"POSIX-only on native Windows (evidence/BLOCKER.md): "
                                                    f"{POSIX_ONLY[key]}"))
