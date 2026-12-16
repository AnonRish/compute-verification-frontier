"""Redact machine-identifying text before it is written into an artifact. Python standard library only.

    from cvf_contracts.redact import redact, redact_obj
    redact(text, repo_root=REPO)        # str -> str
    redact_obj(payload, repo_root=REPO) # JSON-like value -> the same shape, every string redacted

Replacements, in order:
  * the repository root (forward-slash, backslash, JSON-escaped and WSL /mnt/<drive> forms) -> <REPO_ROOT>
  * this machine's home folder, in the same forms                                            -> <HOME>
  * any other home folder: X:\\Users\\<name>, /mnt/<d>/Users/<name>, /home/<name>, /Users/<name> -> <HOME>
  * this machine's host name, and default Windows names DESKTOP-xxxxxxx / LAPTOP-xxxxxxx       -> <HOST>
  * this account's user name where it stands as a whole word                                  -> <USER>

The GitHub runner's /home/runner is a public, shared path and is left as it is. Redaction is idempotent. It is a
safeguard for new artifacts, not a guarantee: free text that names a person some other way is not detected.
"""
from __future__ import annotations

import getpass
import os
import pathlib
import re
import socket

_SEP = r"(?:\\\\|\\|/)+"
_GENERIC = [
    (re.compile(r"\b[A-Za-z]:" + _SEP + r"Users" + _SEP + r"(?!<|Public\b|Default\b|runneradmin\b)[^\\/\s\"'<>`]+",
                re.I), "<HOME>"),
    (re.compile(r"/mnt/[a-z]/Users/(?!<|Public\b|Default\b)[^/\s\"'<>`]+", re.I), "<HOME>"),
    (re.compile(r"(?<![\w.])/home/(?!runner\b|<)[a-z_][a-z0-9_-]*"), "<HOME>"),
    (re.compile(r"(?<![\w:.])/Users/(?!<|Shared\b)[A-Za-z][^/\s\"'<>`]*(?=/)"), "<HOME>"),
    (re.compile(r"\b(?:DESKTOP|LAPTOP)-[A-Z0-9]{6,8}\b"), "<HOST>"),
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
