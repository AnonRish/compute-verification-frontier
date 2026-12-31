"""Shared helper for the target-4 scripts (RB12-RB14). Run inside WSL, where the oss-cad-suite sby/yosys/z3 are.

mutation_case(name, edits, check, chparams, depth):
  1. copies packages/silicon/formal/awic_weight_auth.sby, formal/stubs/stub_sha256_stream.sv and rtl/awic/awic_weight_auth.sv of
     this checkout to ~/rt19-<name>/ and applies `edits` to the design part of the .sv (each old text must occur once, before
     `ifdef FORMAL`); the properties and the .sby file are not touched;
  2. runs `sby -f awic_weight_auth.sby prove` on that copy: this is the target;
  3. runs an independent bounded check (sby bmc, z3) of the security property `check` on the changed design and, as a control,
     on the unchanged design. In these check copies the repository's `ifdef FORMAL block is removed (so only `check` and its own
     assumptions apply) and the hasher's in_valid/in_byte connections are routed through named wires rt_in_valid/rt_in_byte
     (same expressions, so the same circuit) for the property to refer to.
Returns 1 (FAIL) when the target proof passes, the control check passes and the changed design violates the property;
0 (PASS) when the target proof does not pass; 2 (INCONCLUSIVE) otherwise.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

SILICON = Path(__file__).resolve().parents[3] / "packages" / "silicon"
_OSS = os.path.expanduser("~/oss-cad-suite/bin")    # the working sby; ~/.local/bin/sby is a copied wrapper that fails here
if os.path.isdir(_OSS):
    os.environ["PATH"] = _OSS + os.pathsep + os.environ.get("PATH", "")

CHECK_SBY = """[options]
mode bmc
depth {depth}

[engines]
smtbmc z3

[script]
read -formal stub_sha256_stream.sv
read -formal awic_weight_auth.sv
{chparam}
prep -top awic_weight_auth
async2sync

[files]
stubs/stub_sha256_stream.sv
../rtl/awic/awic_weight_auth.sv
"""


def _tree(root: Path, sv_text: str) -> None:
    shutil.rmtree(root, ignore_errors=True)
    (root / "formal" / "stubs").mkdir(parents=True)
    (root / "rtl" / "awic").mkdir(parents=True)
    shutil.copy(SILICON / "formal" / "awic_weight_auth.sby", root / "formal")
    shutil.copy(SILICON / "formal" / "stubs" / "stub_sha256_stream.sv", root / "formal" / "stubs")
    (root / "rtl" / "awic" / "awic_weight_auth.sv").write_text(sv_text)


def _sby(cwd: Path, sby: str, task=None, timeout=1800):
    cmd = ["sby", "-f", sby] + ([task] if task else [])
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "TIMEOUT", []
    lines = [l for l in r.stdout.splitlines() if "DONE" in l or "Assert failed" in l or "ERROR" in l]
    return ("PASS" if r.returncode == 0 else f"FAIL(rc={r.returncode})"), lines[-6:]


def _check_copy(text: str, check: str) -> str:
    start = text.index("`ifdef FORMAL")
    end = text.index("`endif", start) + len("`endif")
    text = text[:start] + text[end:]
    m_byte = re.search(r"\.in_byte \((.*)\),", text)
    m_valid = re.search(r"\.in_valid\((.*)\),", text)
    wires = (f"  logic [7:0] rt_in_byte;\n  logic rt_in_valid;\n  assign rt_in_byte = {m_byte.group(1)};\n"
             f"  assign rt_in_valid = {m_valid.group(1)};\n")
    text = text.replace(m_byte.group(0), ".in_byte (rt_in_byte),").replace(m_valid.group(0), ".in_valid(rt_in_valid),")
    inst = text.index("  sha256_stream u_sha (")
    text = text[:inst] + wires + text[inst:]
    i = text.rindex("endmodule")
    return text[:i] + "`ifdef FORMAL\n" + check + "\n`endif\n" + text[i:]


def mutation_case(name: str, edits: list, check: str, chparams: str, depth: int) -> int:
    original = (SILICON / "rtl" / "awic" / "awic_weight_auth.sv").read_text()
    formal_at = original.index("`ifdef FORMAL")
    text = original
    for old, new in edits:
        assert text.count(old) == 1 and text.index(old) < formal_at, f"edit site not found once before `ifdef FORMAL: {old}"
        text = text.replace(old, new)
        print(f"  design change:\n    - {old}\n    + {new}")
    base = Path(os.path.expanduser(f"~/rt19-{name}"))
    _tree(base / "target", text)
    prove, lines = _sby(base / "target" / "formal", "awic_weight_auth.sby", "prove")
    print(f"  target: sby -f formal/awic_weight_auth.sby prove on the changed design -> {prove}")
    for l in lines:
        print("     ", l)
    chparam = f"chparam {chparams} awic_weight_auth" if chparams else ""
    res = {}
    for label, src in (("control, unchanged design", original), ("changed design", text)):
        root = base / ("check_control" if src is original else "check_changed")
        _tree(root, _check_copy(src, check))
        (root / "formal" / "rt_check.sby").write_text(CHECK_SBY.format(depth=depth, chparam=chparam))
        res[label], lines = _sby(root / "formal", "rt_check.sby")
        print(f"  security property (bmc depth {depth}{', ' + chparams if chparams else ''}), {label} -> {res[label]}")
        for l in lines:
            print("     ", l)
    if prove != "PASS":
        print("PASS: the target proof does not pass on the changed design")
        return 0
    if res["control, unchanged design"] == "PASS" and res["changed design"].startswith("FAIL"):
        print("FAIL: sby prove passes on a design that violates the security property")
        return 1
    print("INCONCLUSIVE")
    return 2
