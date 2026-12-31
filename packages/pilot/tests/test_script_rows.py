"""Functions of the vendored scripts that rows of the coverage pages cite, run on toy inputs: honest cases pass and changed ones are refused, as
evidence/phase19_pilot/SCRIPT_ROWS.md says. The checks themselves are in script_rows_check.py beside that page."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_the_cited_scripts_do_what_their_rows_say():
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", str(ROOT / "evidence/phase19_pilot/script_rows_check.py")],
                       capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, p.stdout + p.stderr
