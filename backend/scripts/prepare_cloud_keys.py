"""Phase 12 - prepare KAVACH's backend keys for upload as Render "Secret Files".

    cd backend
    .\\.venv\\Scripts\\python.exe -m scripts.prepare_cloud_keys

The cloud server's disk is wiped on every deploy, so its keys must come from secret files, and production never
creates a key by itself. This script:

* creates, locally and only if missing, the keys that are not made yet (package master key, distribution key,
  and the signing keys of trustees who have never signed) — the same create-once rule the app uses, so the
  local and cloud deployments share exactly the same keys;
* writes each key as base64 text into backend/cloud-secrets/ (git-ignored), named as Render will mount them
  under /etc/secrets/;
* prints each key's ID (a hash, never the key) so the cloud copy can be compared.

Keys never leave this computer except through you pasting them into Render's secret-file form.
"""

from __future__ import annotations

import base64
import hashlib
import sqlite3
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def main() -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    from config import settings
    from utils.keyfile import create_once, read_key

    if not settings.is_sqlite:
        sys.exit("Run this against the local setup (DATABASE_URL must be the local SQLite database).")

    db_path = settings.database_url.removeprefix("sqlite:///")
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    trustees = con.execute("SELECT code, public_key FROM trustees ORDER BY code").fetchall()
    packages = con.execute("SELECT COUNT(*) FROM centre_packages").fetchone()[0]
    con.close()

    aes = lambda: AESGCM.generate_key(bit_length=256)  # noqa: E731
    ed = lambda: Ed25519PrivateKey.generate().private_bytes_raw()  # noqa: E731
    wanted = [
        ("paper-dna.key", Path(settings.dna_key_file), aes, "DNA_KEY_FILE"),
        ("package-master.key", Path(settings.package_key_file), aes, "PACKAGE_KEY_FILE"),
        ("distribution.ed25519", Path(settings.distribution_key_file), ed, "DISTRIBUTION_KEY_FILE"),
        ("evidence.key", Path(settings.evidence_key_file), aes, "EVIDENCE_KEY_FILE"),
    ]
    for code, _ in trustees:
        safe = "".join(ch for ch in code if ch.isalnum() or ch in "-_")
        wanted.append((f"{safe}.ed25519", Path(settings.trustee_key_dir) / f"{safe}.ed25519", ed, None))

    out = BACKEND / "cloud-secrets"
    out.mkdir(exist_ok=True)
    registered = {code: pub for code, pub in trustees}
    for name, path, make, _env in wanted:
        if not path.exists():
            trustee = name.removesuffix(".ed25519")
            if registered.get(trustee):
                sys.exit(f"{path} is missing but trustee {trustee} already has a public key - restore it from backup.")
            if name in ("package-master.key", "distribution.ed25519") and packages:
                sys.exit(f"{path} is missing but packages exist - restore it from backup.")
            if name in ("paper-dna.key", "evidence.key"):
                sys.exit(f"{path} is missing - restore it from backup (data encrypted under it would be lost).")
            create_once(path, make())
            print(f"  created missing key {path.relative_to(BACKEND)}")
        key = read_key(path, name)
        (out / name).write_text(base64.b64encode(key).decode() + "\n", encoding="ascii")
        print(f"  {name:22} key id {hashlib.sha256(key).hexdigest()[:16]}")

    print(f"\nWrote {len(wanted)} files to {out.relative_to(BACKEND)}/ (git-ignored).")
    print("Add each one in Render -> kavach-api -> Environment -> Secret Files, using the same file name.")
    print("Render mounts them in /etc/secrets/, which render.yaml already points the key settings to.")


if __name__ == "__main__":
    main()
