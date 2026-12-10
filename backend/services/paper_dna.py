"""Paper DNA (Phase 5): centre-specific variants of a finalised paper.

Every centre gets the same 90 questions, but
- the questions are shuffled inside each topic section (sections keep the exam's topic order), and
- the four options of every question are shuffled independently.

The original-to-variant mapping is what lets a leaked copy be traced back to a centre (Phase 8).
It is stored ONLY encrypted (AES-256-GCM, a 256-bit key kept in backend/keys/, git-ignored), bound
to its paper, variant and centre through the GCM associated data, and no API ever returns it.
This is a prototype: the key sits on the same machine as the database, so it protects against a
copied database or export, not against someone who controls the server.
"""

import json
import os
import secrets
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from config import settings
from utils.hashing import canonical_json, sha256_hex

ALGORITHM = "AES-256-GCM"
LETTERS = "ABCD"


# ---------- key ----------

def _key_path() -> Path:
    return Path(settings.dna_key_file)


def load_key() -> bytes:
    """Read the Paper DNA key, creating a random one the first time."""
    path = _key_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(path, "xb") as f:  # "x": never overwrite an existing key
                f.write(AESGCM.generate_key(bit_length=256))
        except FileExistsError:
            pass
    key = path.read_bytes()
    if len(key) != 32:
        raise RuntimeError(f"Paper DNA key at {path} is not 32 bytes.")
    return key


def key_id(key: bytes) -> str:
    return sha256_hex(key)[:16]


# ---------- encryption ----------

def associated_data(paper_code: str, variant_code: str, centre_code: str) -> bytes:
    """Binds a ciphertext to its variant: moving it to another row makes decryption fail."""
    return f"KAVACH-DNA|{paper_code}|{variant_code}|{centre_code}".encode()


def encrypt_mapping(mapping: dict, aad: bytes) -> tuple[bytes, bytes, str]:
    key = load_key()
    nonce = os.urandom(12)
    ciphertext = AESGCM(key).encrypt(nonce, canonical_json(mapping).encode("utf-8"), aad)
    return nonce, ciphertext, key_id(key)


def decrypt_mapping(nonce: bytes, ciphertext: bytes, aad: bytes) -> dict:
    """Raises cryptography.exceptions.InvalidTag if the data, key or binding is wrong."""
    return json.loads(AESGCM(load_key()).decrypt(nonce, ciphertext, aad).decode("utf-8"))


# ---------- variants ----------

def shuffled_order(sections: list[list[int]], rng: secrets.SystemRandom) -> list[list]:
    """sections: master positions grouped by topic section, in paper order.
    Returns [[master_position, option_permutation], ...] in variant order, where
    option_permutation[j] = index of the master option shown at variant letter j."""
    order: list[list] = []
    for positions in sections:
        positions = list(positions)
        rng.shuffle(positions)
        for pos in positions:
            perm = [0, 1, 2, 3]
            rng.shuffle(perm)
            order.append([pos, perm])
    return order


def fingerprint(paper_sha256: str, order: list[list]) -> str:
    return sha256_hex(canonical_json({"paper_sha256": paper_sha256, "order": order}))


def variant_correct_index(master_correct: int, perm: list[int]) -> int:
    """Where the correct answer ends up after shuffling the options."""
    return perm.index(master_correct)


def build_orders(sections: list[list[int]], count: int, paper_sha256: str) -> list[tuple[list[list], str]]:
    """`count` distinct variant orders with their fingerprints (re-shuffles on the
    astronomically unlikely event of a repeat)."""
    rng = secrets.SystemRandom()
    seen: set[str] = set()
    out: list[tuple[list[list], str]] = []
    while len(out) < count:
        order = shuffled_order(sections, rng)
        fp = fingerprint(paper_sha256, order)
        if fp in seen:
            continue
        seen.add(fp)
        out.append((order, fp))
    return out
