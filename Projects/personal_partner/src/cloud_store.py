"""A private GitHub repository used as durable storage (``GET/PUT/DELETE /repos/{repo}/contents/...``).

Hosts with a temporary file system lose everything when they restart or go to sleep. The app keeps working on local disk (fast) and
``cloud_sync`` copies each user's files here, then restores them when the disk is empty. The token is read from the secrets/environment
(``CLOUD_STORE_TOKEN``) and is never logged.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import re
import time
from dataclasses import dataclass
from urllib.parse import quote

import requests

from .model_client import _configured


def redact(text: object) -> str:
    return re.sub(r"(ghp_|github_pat_|nvapi-)[A-Za-z0-9_\-]+", r"\1***", str(text))

LOGGER = logging.getLogger("personal_partner.cloud")
API = "https://api.github.com"
MAX_FILE_BYTES = 40 * 1024 * 1024  # larger files stay local only (the contents API tops out near 100 MB)


class CloudError(Exception):
    """A cloud-storage call failed; the message is safe to show (it never contains the token)."""


@dataclass(frozen=True)
class CloudSettings:
    token: str = ""
    repo: str = ""  # "owner/name"
    branch: str = ""  # empty = the repository's default branch
    base: str = "personal_partner"  # folder inside the repository

    @property
    def enabled(self) -> bool:
        placeholder = self.token.lower().startswith(("paste", "your", "<", "ghp_xxxx"))
        return bool(self.token and self.repo and "/" in self.repo and not placeholder)


def get_cloud_settings() -> CloudSettings:
    return CloudSettings(
        token=_configured("CLOUD_STORE_TOKEN"),
        repo=_configured("CLOUD_STORE_REPO").strip().strip("/"),
        branch=_configured("CLOUD_STORE_BRANCH").strip(),
        base=_configured("CLOUD_STORE_DIR_PP", "personal_partner").strip().strip("/") or "personal_partner",
    )


def git_blob_sha(data: bytes) -> str:
    """The sha GitHub shows for a file's content (so unchanged files are recognised without downloading them)."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()  # noqa: S324 - this is git's own object id, not a security hash


class GitHubStore:
    def __init__(self, settings: CloudSettings, session: requests.Session | None = None) -> None:
        self.settings = settings
        self._session = session or requests.Session()

    # ------------------------------------------------------------------ plumbing
    def _url(self, path: str) -> str:
        return f"{API}/repos/{self.settings.repo}/contents/{quote(path.strip('/'), safe='/')}"

    def _headers(self, raw: bool = False) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.token}",
            "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _request(self, method: str, path: str, *, raw: bool = False, params: dict | None = None, body: dict | None = None) -> requests.Response:
        params = dict(params or {})
        if self.settings.branch and method == "GET":
            params["ref"] = self.settings.branch
        if self.settings.branch and body is not None:
            body = {**body, "branch": self.settings.branch}
        last = "no answer"
        for attempt in range(5):
            try:
                response = self._session.request(method, self._url(path), headers=self._headers(raw), params=params or None, json=body, timeout=(10, 120))
            except requests.RequestException as exc:
                last = type(exc).__name__
                time.sleep(min(2 ** attempt, 20))
                continue
            limited = response.status_code == 429 or (response.status_code == 403 and "rate limit" in (response.text or "").lower())
            if limited or response.status_code >= 500:
                wait = float(response.headers.get("retry-after", 0) or 0) or min(2 ** (attempt + 1), 60)
                last = f"HTTP {response.status_code}"
                time.sleep(min(wait, 60))
                continue
            return response
        raise CloudError(f"The cloud storage did not answer ({last}).")

    @staticmethod
    def _fail(response: requests.Response, what: str) -> CloudError:
        try:
            detail = str(response.json().get("message", ""))[:160]
        except ValueError:
            detail = ""
        if response.status_code in (401, 403):
            return CloudError(f"GitHub refused access while {what}. Check CLOUD_STORE_TOKEN (it needs read and write access to the repository).")
        if response.status_code == 404:
            return CloudError(f"GitHub could not find the repository while {what}. Check CLOUD_STORE_REPO.")
        return CloudError(f"GitHub could not finish {what} (HTTP {response.status_code}{': ' + redact(detail) if detail else ''}).")

    # ------------------------------------------------------------------ operations
    def listing(self, directory: str) -> dict[str, tuple[str, int]]:
        """Every file below ``directory`` as {path: (sha, size)}. Empty when the folder does not exist yet."""
        found: dict[str, tuple[str, int]] = {}
        pending = [directory.strip("/")]
        while pending:
            current = pending.pop()
            response = self._request("GET", current)
            if response.status_code == 404:
                continue
            if response.status_code != 200:
                raise self._fail(response, "listing files")
            items = response.json()
            if isinstance(items, dict):  # a single file at this path
                items = [items]
            for item in items:
                if item.get("type") == "dir":
                    pending.append(item["path"])
                elif item.get("type") == "file":
                    found[item["path"]] = (str(item.get("sha", "")), int(item.get("size", 0)))
        return found

    def read(self, path: str) -> bytes | None:
        response = self._request("GET", path, raw=True)
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise self._fail(response, "downloading a file")
        return response.content

    def remote_sha(self, path: str) -> str | None:
        response = self._request("GET", path)
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise self._fail(response, "checking a file")
        data = response.json()
        return str(data.get("sha", "")) if isinstance(data, dict) else None

    def write(self, path: str, data: bytes, sha: str | None = None, message: str = "") -> str:
        """Create or update a file and return its new sha. ``sha`` is the version being replaced (looked up when it is not known)."""
        if len(data) > MAX_FILE_BYTES:
            raise CloudError("That file is too large for cloud storage.")
        body = {"message": message or f"Save {path.rsplit('/', 1)[-1]}", "content": base64.b64encode(data).decode("ascii")}
        if sha:
            body["sha"] = sha
        response = self._request("PUT", path, body=body)
        if response.status_code in (409, 422) and "sha" in (response.text or "").lower():  # it exists with another version: fetch that and retry once
            current = self.remote_sha(path)
            if current:
                if current == git_blob_sha(data):
                    return current
                response = self._request("PUT", path, body={**body, "sha": current})
        if response.status_code not in (200, 201):
            raise self._fail(response, "saving a file")
        return str(response.json().get("content", {}).get("sha", "")) or git_blob_sha(data)

    def remove(self, path: str, sha: str, message: str = "") -> None:
        response = self._request("DELETE", path, body={"message": message or f"Delete {path.rsplit('/', 1)[-1]}", "sha": sha})
        if response.status_code not in (200, 404):
            raise self._fail(response, "deleting a file")
