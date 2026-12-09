"""STEP 4.4: build `.redteam_blackbox/` (git-ignored) for the isolated black-box red team.

Exports ONLY: compiled binaries, their CLI usage text, honest sample artefacts (public outputs), the
packages/contracts schemas + specs/RFCs, packages/silicon public interfaces (formal .sby property files,
README, gate reports, compiled Linux binaries, eBPF object), and the packages/pilot public time-channel
interface (link.py, criteria.py, timechannel.py).

Refuses to export any Lean source, any file under packages/zk-research/{src,lean,real}, or any
.rs/.c/.cpp/.h/.cu source. Writes MANIFEST.json with SHA-256 per file and the source commit.
Usage: python export_blackbox.py <repo_root> <wsl_stage_dir_as_windows_path>
"""
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

repo = pathlib.Path(sys.argv[1]).resolve()
wsl_stage = pathlib.Path(sys.argv[2])  # Linux binaries staged by export_blackbox_wsl.sh
out = repo / ".redteam_blackbox"
if out.exists():
    shutil.rmtree(out)
out.mkdir()

FORBIDDEN_SUFFIX = {".lean", ".rs", ".c", ".cpp", ".cc", ".h", ".hpp", ".cu", ".olean", ".ilean"}
FORBIDDEN_DIRS = ("packages/zk-research/src", "packages/zk-research/lean", "packages/zk-research/real",
                  "packages/zk-research/crates", "packages/zk-research/bridge", "packages/silicon/rtl",
                  "packages/silicon/firmware/flexheg/src")
manifest = {"files": {}, "excluded_policy": {"suffixes": sorted(FORBIDDEN_SUFFIX), "dirs": list(FORBIDDEN_DIRS)}}


def add(src: pathlib.Path, dest_rel: str, kind: str) -> None:
    rel_src = src.resolve().as_posix()
    if src.suffix.lower() in FORBIDDEN_SUFFIX:
        raise SystemExit(f"REFUSED (source suffix): {src}")
    for d in FORBIDDEN_DIRS:
        if (repo / d).resolve().as_posix() in rel_src:
            raise SystemExit(f"REFUSED (forbidden dir): {src}")
    dst = out / dest_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    manifest["files"][dest_rel] = {"sha256": hashlib.sha256(dst.read_bytes()).hexdigest(), "kind": kind,
                                   "from": src.resolve().relative_to(repo).as_posix() if repo in src.resolve().parents else str(src)}


def add_tree(src_dir: pathlib.Path, dest_rel: str, kind: str, pattern: str = "*") -> None:
    for f in sorted(src_dir.rglob(pattern)):
        if f.is_file() and "__pycache__" not in f.parts and ".pytest_cache" not in f.parts:
            add(f, f"{dest_rel}/{f.relative_to(src_dir).as_posix()}", kind)


zk = repo / "packages/zk-research"
# 1. Windows binaries (built on main by lake / cargo)
for name in ("cvf-bf16.exe", "cvf-lookup.exe"):
    add(zk / ".lake/build/bin" / name, f"bin/win/{name}", "binary")
add(zk / "target/release/pebble_bench.exe", "bin/win/pebble_bench.exe", "binary")
# 2. Linux binaries staged from WSL
for f in sorted(wsl_stage.glob("*")):
    if f.is_file():
        add(f, f"bin/linux/{f.name}", "binary" if not f.name.endswith(".txt") else "usage")
if (wsl_stage / "cp_verify_examples").is_dir():  # FlashProve 9e2bdd8 public example proofs
    add_tree(wsl_stage / "cp_verify_examples", "samples/cp_verify", "sample")
# 3. CLI usage text of the Windows binaries
usage_dir = out / "usage"
usage_dir.mkdir()
for exe, argsets in (("cvf-bf16.exe", [[], ["--help"], ["help"]]), ("cvf-lookup.exe", [[], ["--help"], ["help"]]),
                     ("pebble_bench.exe", [["--help"]])):
    txt = []
    for args in argsets:
        r = subprocess.run([str(out / "bin/win" / exe), *args], capture_output=True, text=True, timeout=60)
        txt.append(f"$ {exe} {' '.join(args)}\n(exit {r.returncode})\n{r.stdout}{r.stderr}\n")
    p = usage_dir / f"{exe}.txt"
    p.write_text("\n".join(txt), encoding="utf-8")
    manifest["files"][f"usage/{p.name}"] = {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "kind": "usage"}
# 4. Honest sample artefacts (public outputs, not source)
add_tree(repo / "evidence/track4_bf16/t1/case64", "samples/cvf-bf16/case64", "sample")
add_tree(repo / "evidence/track4_bf16/t1/case512", "samples/cvf-bf16/case512", "sample")
# 5. Contracts: schemas + specs/RFCs
add_tree(repo / "packages/contracts/schemas", "contracts/schemas", "schema")
add_tree(repo / "packages/contracts/spec", "contracts/spec", "spec")
# 6. Silicon public interfaces
sil = repo / "packages/silicon"
add(sil / "README.md", "silicon/README.md", "doc")
add_tree(sil / "formal", "silicon/formal_properties", "formal-spec", "*.sby")
for rep in ("gate_level.md", "gate2.md"):
    add(repo / "evidence/track4_silicon_posix/wsl_out/gate2_reports.run2" / rep, f"silicon/reports/{rep}", "report")
add(repo / "evidence/track4_silicon_posix/wsl_out/pod_limiter.bpf.o", "silicon/netgw/pod_limiter.bpf.o", "binary")
# 7. Pilot public time-channel interface
for f in ("link.py", "criteria.py", "timechannel.py"):
    add(repo / "packages/pilot/src/closure" / f, f"pilot_interface/closure/{f}", "public-interface")
add(repo / "evidence/track4_timechannel/README.md", "pilot_interface/TIMECHANNEL_README.md", "doc")

head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
manifest["source_commit"] = head
manifest["note"] = ("Black-box export for STEP 4.4. Isolation is by instruction: the red-team agent runs in a full "
                    "git worktree and is told to read only this directory plus the listed public interfaces; "
                    "it must log every path it reads (READ_LOG.txt). No Lean source, no zk-research src/lean/real/"
                    "crates/bridge source, no RTL or firmware source is exported.")
(out / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(f"exported {len(manifest['files'])} files at {head[:7]} -> {out}")
