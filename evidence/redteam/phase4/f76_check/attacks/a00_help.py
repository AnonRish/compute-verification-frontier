"""Capture the public CLI interface (`closure --help` and each relevant subcommand's --help) into ../logs/help_*.txt.

    python -I a00_help.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness as H  # noqa: E402

CMDS = ["verify", "reanalyze", "pool", "dcbus-analyze", "criteria", "drift", "physics", "sim-trial", "unpack"]


def main():
    r = H.closure("help_top", ["--help"])
    print("top", r["exit"])
    for c in CMDS:
        r = H.closure(f"help_{c}", [c, "--help"])
        print(c, r["exit"])
        print(r["stdout"])
        H.record(f"help {c}", f"closure {c} --help", "OK" if r["exit"] == 0 else "ERROR", r["exit"],
                 "public CLI usage captured", failed=r["exit"] != 0)


if __name__ == "__main__":
    main()
