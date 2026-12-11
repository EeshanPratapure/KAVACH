"""Persistent storage for the two kinds of files KAVACH keeps: sealed centre packages and leak evidence.

Both are already AES-256-GCM ciphertext before they reach this module, so storage never sees a readable paper
or evidence file.

* local (default) — files under PACKAGE_DIR / EVIDENCE_DIR on this computer, exactly as before Phase 12.
* supabase — a PRIVATE Supabase Storage bucket (Phase 12, used by the cloud deployment, whose own disk is
  wiped on every redeploy). Only the backend holds the service key; files are never given public or signed
  URLs, the API streams them to signed-in users after its usual permission checks.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import httpx

from config import settings

AREAS = ("packages", "evidence")


class StorageError(RuntimeError):
    """The storage service could not be reached or refused the request."""


def _local_root(area: str) -> Path:
    if area == "packages":
        return Path(settings.package_dir)
    if area == "evidence":
        return Path(settings.evidence_dir)
    raise ValueError(f"Unknown storage area {area!r}")


def _safe(name: str) -> str:
    parts = [p for p in name.replace("\\", "/").split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise ValueError(f"Unsafe storage name {name!r}")
    return "/".join(parts)


# ---------- Supabase Storage (REST) ----------

def _headers() -> dict[str, str]:
    key = settings.supabase_service_key
    headers = {"apikey": key}
    if key.startswith("eyJ"):  # legacy service_role JWT; new sb_secret_ keys go in apikey only
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _object_url(area: str, name: str) -> str:
    base = settings.supabase_url.rstrip("/")
    return f"{base}/storage/v1/object/{quote(settings.storage_bucket)}/{quote(f'{area}/{_safe(name)}')}"


def _missing(resp: httpx.Response) -> bool:
    if resp.status_code == 404:
        return True
    # Older Storage versions answer "not found" as 400 with a JSON body.
    return resp.status_code == 400 and "not_found" in resp.text.replace(" ", "_").lower()


def _request(method: str, url: str, **kwargs) -> httpx.Response:
    try:
        return httpx.request(method, url, headers={**_headers(), **kwargs.pop("headers", {})}, timeout=30, **kwargs)
    except httpx.HTTPError as exc:
        raise StorageError(f"Storage unreachable: {type(exc).__name__}") from exc


# ---------- public API ----------

def backend() -> str:
    return "supabase" if settings.storage_backend.strip().lower() == "supabase" else "local"


def put(area: str, name: str, data: bytes) -> None:
    """Store a new file. Never overwrites: KAVACH file names are unique per attempt."""
    if backend() == "local":
        path = _local_root(area) / _safe(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return
    resp = _request("POST", _object_url(area, name), content=data,
                    headers={"Content-Type": "application/octet-stream", "x-upsert": "false"})
    if resp.status_code not in (200, 201):
        raise StorageError(f"Storage refused the upload ({resp.status_code}).")


def get(area: str, name: str) -> bytes | None:
    """The stored bytes, or None if the file does not exist."""
    if backend() == "local":
        path = _local_root(area) / _safe(name)
        return path.read_bytes() if path.is_file() else None
    resp = _request("GET", _object_url(area, name))
    if resp.status_code == 200:
        return resp.content
    if _missing(resp):
        return None
    raise StorageError(f"Storage refused the download ({resp.status_code}).")


def delete(area: str, name: str) -> None:
    """Remove a file if it exists (used only for a replaced package's sealed copy)."""
    if backend() == "local":
        (_local_root(area) / _safe(name)).unlink(missing_ok=True)
        return
    base = settings.supabase_url.rstrip("/")
    resp = _request("DELETE", f"{base}/storage/v1/object/{quote(settings.storage_bucket)}",
                    json={"prefixes": [f"{area}/{_safe(name)}"]})
    if resp.status_code not in (200, 204) and not _missing(resp):
        raise StorageError(f"Storage refused the delete ({resp.status_code}).")


def bucket_status() -> dict:
    """Health information for the bucket (never the key). Used by the system status page and checks."""
    if backend() == "local":
        return {"backend": "local", "ok": True, "detail": "Files are stored on this computer."}
    base = settings.supabase_url.rstrip("/")
    try:
        resp = _request("GET", f"{base}/storage/v1/bucket/{quote(settings.storage_bucket)}")
    except StorageError as exc:
        return {"backend": "supabase", "ok": False, "detail": str(exc)}
    if resp.status_code != 200:
        return {"backend": "supabase", "ok": False, "detail": f"Bucket not available ({resp.status_code})."}
    public = bool(resp.json().get("public"))
    return {"backend": "supabase", "ok": not public,
            "detail": "PUBLIC bucket — make it private!" if public else "Private Supabase Storage bucket."}


def ensure_private_bucket() -> None:
    """Create the bucket as private if it does not exist; refuse to use a public one."""
    if backend() == "local":
        return
    base = settings.supabase_url.rstrip("/")
    resp = _request("GET", f"{base}/storage/v1/bucket/{quote(settings.storage_bucket)}")
    if resp.status_code == 200:
        if resp.json().get("public"):
            raise StorageError(f"Bucket {settings.storage_bucket} is PUBLIC. Make it private before using it.")
        return
    resp = _request("POST", f"{base}/storage/v1/bucket",
                    json={"id": settings.storage_bucket, "name": settings.storage_bucket, "public": False})
    if resp.status_code not in (200, 201):
        raise StorageError(f"Could not create the private bucket ({resp.status_code}): {resp.text[:200]}")
