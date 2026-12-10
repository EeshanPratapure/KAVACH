"""Hashing helpers shared by every module."""

import hashlib
import json
import re

GENESIS_HASH = "0" * 64


def sha256_hex(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def canonical_json(obj) -> str:
    """Deterministic JSON (sorted keys, no extra spaces) so the same data always hashes the same."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def normalise_text(text: str) -> str:
    """Lower-case, collapse whitespace and strip punctuation for duplicate comparison."""
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()
