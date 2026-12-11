"""Reading and creating KAVACH's 32-byte key files (Paper DNA, packages, distribution, evidence, trustees).

A key file holds either the 32 raw bytes (as created locally) or the same 32 bytes as base64 text — the form
used for cloud secret files, which are stored as text. Keys are created on first use only while
ALLOW_KEY_CREATION is on (the default locally). In production it is off: a missing key stops with a clear
error instead of silently making a new key that would not match existing data.
"""

from __future__ import annotations

import base64
import binascii
from pathlib import Path

from config import settings


def read_key(path: Path, label: str) -> bytes:
    raw = path.read_bytes()
    if len(raw) == 32:
        return raw
    try:
        decoded = base64.b64decode(raw.strip(), validate=True)
    except (binascii.Error, ValueError):
        decoded = b""
    if len(decoded) != 32:
        raise RuntimeError(f"{label} at {path} is not 32 bytes.")
    return decoded


def ensure_creatable(path: Path, label: str) -> None:
    """Raise unless this deployment may create a brand-new key at `path`."""
    if not settings.key_creation_allowed:
        raise RuntimeError(f"{label} is missing ({path}). Keys are never created automatically in production — "
                           "add the backed-up key as a secret file (see docs/DEPLOYMENT.md).")


def create_once(path: Path, data: bytes) -> None:
    """Write a new key file; never overwrite an existing one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "xb") as f:
            f.write(data)
    except FileExistsError:
        pass
