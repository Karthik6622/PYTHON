"""Private file storage. Supabase Storage in production; a local folder only for development and tests.

Every object key starts with the owner's id: ``{user_id}/{uuid}/{name}``. Keys are random, never user-supplied.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from app.core.config import get_settings
from app.core.errors import ApiError

LOG = logging.getLogger("rk.storage")
BUCKETS = ("user-resumes", "generated-resumes", "analysis-reports")


def safe_key(user_id: str, *parts: str) -> str:
    """Build an object key and refuse anything that could escape the owner's folder."""
    for p in (user_id, *parts):
        if not p or ".." in p or "/" in p or "\\" in p or "\x00" in p:
            raise ApiError(400, "bad_path", "Invalid file path.")
    return "/".join((user_id, *parts))


def owns_key(user_id: str, key: str) -> bool:
    return key.startswith(user_id + "/") and ".." not in key


class LocalStorage:
    """Development and tests only. Not for production: Render's disk is ephemeral."""

    def __init__(self) -> None:
        self.root = Path(get_settings().local_storage_dir).resolve()

    def _path(self, bucket: str, key: str) -> Path:
        p = (self.root / bucket / key).resolve()
        if self.root not in p.parents:
            raise ApiError(400, "bad_path", "Invalid file path.")
        return p

    def put(self, bucket: str, key: str, data: bytes, content_type: str) -> None:
        p = self._path(bucket, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, bucket: str, key: str) -> bytes:
        p = self._path(bucket, key)
        if not p.exists():
            raise ApiError(404, "file_missing", "That file is no longer available.")
        return p.read_bytes()

    def delete(self, bucket: str, key: str) -> None:
        self._path(bucket, key).unlink(missing_ok=True)

    def delete_prefix(self, bucket: str, prefix: str) -> None:
        import shutil

        shutil.rmtree(self._path(bucket, prefix), ignore_errors=True)

    def signed_url(self, bucket: str, key: str, seconds: int) -> str:
        exp = int(time.time()) + seconds
        sig = _sign(f"{bucket}|{key}|{exp}")
        return f"/api/files/local?bucket={quote(bucket)}&key={quote(key)}&exp={exp}&sig={sig}"


def _sign(msg: str) -> str:
    return base64.urlsafe_b64encode(hmac.new(get_settings().storage_secret.encode(), msg.encode(), hashlib.sha256).digest()).decode().rstrip("=")


def verify_local_signature(bucket: str, key: str, exp: int, sig: str) -> bool:
    return exp > time.time() and hmac.compare_digest(_sign(f"{bucket}|{key}|{exp}"), sig)


class SupabaseStorage:
    def __init__(self) -> None:
        s = get_settings()
        self.base = f"{s.supabase_url}/storage/v1"
        self.h = {"Authorization": f"Bearer {s.supabase_secret_key}", "apikey": s.supabase_secret_key}

    def _req(self, method: str, url: str, **kw):  # noqa: ANN003, ANN202
        try:
            r = httpx.request(method, url, headers={**self.h, **kw.pop("headers", {})}, timeout=30, **kw)
        except httpx.HTTPError as exc:
            LOG.warning("storage network error %s", type(exc).__name__)
            raise ApiError(503, "storage_unavailable", "File storage is temporarily unavailable. Please try again.") from exc
        return r

    def put(self, bucket: str, key: str, data: bytes, content_type: str) -> None:
        r = self._req("POST", f"{self.base}/object/{bucket}/{quote(key)}", content=data, headers={"Content-Type": content_type, "x-upsert": "false"})
        if r.status_code >= 300:
            raise ApiError(502, "storage_failed", "Your file could not be saved. Please try again.")

    def get(self, bucket: str, key: str) -> bytes:
        r = self._req("GET", f"{self.base}/object/authenticated/{bucket}/{quote(key)}")
        if r.status_code == 404:
            raise ApiError(404, "file_missing", "That file is no longer available.")
        if r.status_code >= 300:
            raise ApiError(502, "storage_failed", "The file could not be read. Please try again.")
        return r.content

    def delete(self, bucket: str, key: str) -> None:
        self._req("DELETE", f"{self.base}/object/{bucket}", json={"prefixes": [key]})

    def delete_prefix(self, bucket: str, prefix: str) -> None:
        r = self._req("POST", f"{self.base}/object/list/{bucket}", json={"prefix": prefix, "limit": 1000})
        if r.status_code < 300:
            names = [f"{prefix}/{o['name']}" for o in r.json()]
            if names:
                self._req("DELETE", f"{self.base}/object/{bucket}", json={"prefixes": names})

    def signed_url(self, bucket: str, key: str, seconds: int) -> str:
        r = self._req("POST", f"{self.base}/object/sign/{bucket}/{quote(key)}", json={"expiresIn": seconds})
        if r.status_code >= 300:
            raise ApiError(502, "storage_failed", "The download link could not be created.")
        return f"{get_settings().supabase_url}/storage/v1{r.json()['signedURL']}"


_storage = None


def get_storage():  # noqa: ANN201
    global _storage
    if _storage is None:
        _storage = SupabaseStorage() if get_settings().storage_backend == "supabase" else LocalStorage()
    return _storage


def reset_storage() -> None:
    global _storage
    _storage = None
