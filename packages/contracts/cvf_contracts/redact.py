"""Redact machine-identifying text before it is written into an artifact. Python standard library only.

    from cvf_contracts.redact import redact, redact_obj
    redact(text, repo_root=REPO)        # str -> str
    redact_obj(payload, repo_root=REPO) # JSON-like value -> the same shape, every string redacted

    python3 -I packages/contracts/cvf_contracts/redact.py RUN_FOLDER REPO_ROOT

The command rewrites every text file of a run folder in place, then looks for the serial number and UUID that
nvidia-smi reports here. Run it on the machine that made the folder, before the checksums. It prints file names, never
a value. Exit 0: neither is left. Exit 1: one is left, or nvidia-smi gave nothing to look for.

Replacements, in order:
  * the repository root (forward-slash, backslash, JSON-escaped and WSL /mnt/<drive> forms) -> <REPO_ROOT>
  * this machine's home folder, in the same forms                                            -> <HOME>
  * any other home folder: X:\\Users\\<name>, /mnt/<d>/Users/<name>, /home/<name>, /Users/<name> -> <HOME>
  * this machine's host name, and default Windows names DESKTOP-xxxxxxx / LAPTOP-xxxxxxx       -> <HOST>
  * this account's user name where it stands as a whole word                                  -> <USER>
  * NVIDIA GPU and MIG UUIDs, and the serial number, PDI and fabric GUID lines of nvidia-smi -q -> <GPU_ID>

The GitHub runner's /home/runner is a public, shared path and is left as it is. Redaction is idempotent. It is a
safeguard for new artifacts, not a guarantee: free text that names a person some other way is not detected.
"""
from __future__ import annotations

import getpass
import os
import pathlib
import re
import socket
import subprocess
import sys

_SEP = r"(?:\\\\|\\|/)+"
_GENERIC = [
    (re.compile(r"\b[A-Za-z]:" + _SEP + r"Users" + _SEP + r"(?!<|Public\b|Default\b|runneradmin\b)[^\\/\s\"'<>`]+",
                re.I), "<HOME>"),
    (re.compile(r"/mnt/[a-z]/Users/(?!<|Public\b|Default\b)[^/\s\"'<>`]+", re.I), "<HOME>"),
    (re.compile(r"(?<![\w.])/home/(?!runner\b|<)[a-z_][a-z0-9_-]*"), "<HOME>"),
    (re.compile(r"(?<![\w:.])/Users/(?!<|Shared\b)[A-Za-z][^/\s\"'<>`]*(?=/)"), "<HOME>"),
    (re.compile(r"\b(?:DESKTOP|LAPTOP)-[A-Z0-9]{6,8}\b"), "<HOST>"),
    (re.compile(r"\b(?:GPU|MIG)-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I), "<GPU_ID>"),
    (re.compile(r"^([ \t]*(?:Serial Number|Chassis Serial Number|GPU PDI|GPU Fabric GUID)[ \t]*:[ \t]*)(?!N/A\b|<)\S.*$",
                re.M), r"\1<GPU_ID>"),
]


def _path_forms(path: str) -> list[str]:
    """The spellings a path takes in logs: native, forward slashes, backslashes, JSON-escaped, WSL mount."""
    p = str(path).rstrip("\\/")
    if not p:
        return []
    fwd, back = p.replace("\\", "/"), p.replace("/", "\\")
    forms = {p, fwd, back, back.replace("\\", "\\\\")}
    m = re.match(r"^([A-Za-z]):/(.*)$", fwd)
    if m:
        forms.add(f"/mnt/{m.group(1).lower()}/{m.group(2)}")
    return sorted(forms, key=len, reverse=True)


def _sub_path(text: str, path: str | None, token: str) -> str:
    if not path:
        return text
    for form in _path_forms(path):
        text = re.sub(re.escape(form), token.replace("\\", r"\\"), text, flags=re.I if os.name == "nt" or ":" in form else 0)
    return text


def _identity() -> tuple[str | None, str | None]:
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001 - no user name is a fine outcome here
        user = None
    try:
        host = socket.gethostname()
    except OSError:
        host = None
    return user, host


def redact(text: str, repo_root: str | os.PathLike | None = None, *, home: str | os.PathLike | None = None,
           user: str | None = None, host: str | None = None) -> str:
    """Return `text` with the repository root, home folders, host and user names replaced by placeholders.
    `home`, `user` and `host` default to this machine's; pass them explicitly in tests."""
    if not isinstance(text, str) or not text:
        return text
    auto_user, auto_host = _identity()
    user = auto_user if user is None else user
    host = auto_host if host is None else host
    home = str(pathlib.Path.home()) if home is None else str(home)
    out = _sub_path(text, str(repo_root) if repo_root else None, "<REPO_ROOT>")
    out = _sub_path(out, home, "<HOME>")
    for rx, token in _GENERIC:
        out = rx.sub(token, out)
    if host and len(host) >= 3 and host.lower() not in {"localhost", "runner"}:
        out = re.sub(r"(?<![\w-])" + re.escape(host) + r"(?![\w-])", "<HOST>", out, flags=re.I)
    if user and len(user) >= 3 and user.lower() not in {"runner", "root", "user", "admin"}:
        out = re.sub(r"(?<![\w])" + re.escape(user) + r"(?![\w])", "<USER>", out, flags=re.I)
    return out


def redact_obj(obj, repo_root: str | os.PathLike | None = None, **kw):
    """Redact every string (keys too) in a JSON-like value. Other types pass through unchanged."""
    if isinstance(obj, str):
        return redact(obj, repo_root, **kw)
    if isinstance(obj, dict):
        return {redact(k, repo_root, **kw) if isinstance(k, str) else k: redact_obj(v, repo_root, **kw)
                for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return type(obj)(redact_obj(v, repo_root, **kw) for v in obj)
    return obj


def gpu_ids() -> list[str]:
    """The serial number and bare UUID of every GPU nvidia-smi lists here; [] when it gives none."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=serial,uuid", "--format=csv,noheader"], capture_output=True,
                             text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    values = {v.strip().removeprefix("GPU-") for v in out.replace("\n", ",").split(",")}
    return sorted(v for v in values if re.fullmatch(r"[0-9A-Za-z-]{8,}", v))


def redact_folder(folder: str | os.PathLike, repo_root: str | os.PathLike | None = None, ids: list[str] | tuple = (),
                  **kw) -> tuple[list[str], list[str]]:
    """Redact every text file under `folder` in place, and `ids` wherever they stand. Returns the files changed and
    the files, binary ones included, that still hold one of `ids`."""
    root, changed, left = pathlib.Path(folder), [], []
    for p in sorted(q for q in root.rglob("*") if q.is_file() and not q.is_symlink()):
        data = p.read_bytes()
        if b"\0" not in data[:8192]:
            text = data.decode("utf-8", errors="surrogateescape")
            new = redact(text, repo_root, **kw)
            for v in ids:
                new = new.replace(v, "<GPU_ID>")
            if new != text:
                data = new.encode("utf-8", errors="surrogateescape")
                p.write_bytes(data)
                changed.append(p.relative_to(root).as_posix())
        if any(v.encode() in data for v in ids):
            left.append(p.relative_to(root).as_posix())
    return changed, left


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not pathlib.Path(argv[0]).is_dir():
        print(__doc__)
        return 2
    ids = gpu_ids()
    changed, left = redact_folder(argv[0], argv[1], ids)
    for name in changed:
        print(f"redacted: {name}")
    for name in left:
        print(f"STILL HOLDS A GPU ID: {name}")
    if not ids:
        print("NOT CHECKED: nvidia-smi gave no serial number or UUID to look for")
    print(f"{len(changed)} file(s) redacted, {len(left)} still hold a GPU ID")
    return 1 if left or not ids else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
