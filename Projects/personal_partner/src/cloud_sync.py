"""Keeps every user's accounts and chats in a private GitHub repository, so nothing is lost when the host restarts or sleeps.

The app works on local files (fast). A background thread copies changed files to the repository about every 15 seconds, and
``restore`` brings them back on a fresh server before anything else reads them. A file is only removed from the repository
when the user deleted it locally (a deleted account), and restoring never overwrites a file that already exists locally.

Layout in the repository:  <base>/users.json   <base>/conversations/<user id>.json
Set CLOUD_STORE_TOKEN and CLOUD_STORE_REPO (the same values AI Book Studio uses).
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path

from filelock import FileLock, Timeout

from .cloud_store import CloudError, CloudSettings, GitHubStore, get_cloud_settings, git_blob_sha

LOGGER = logging.getLogger("personal_partner.cloud")
_TRACKED = re.compile(r"^(users\.json|conversations/[0-9a-f]{32}\.json)$")
INTERVAL = 15.0


class CloudSync:
    def __init__(self, store: GitHubStore, data_dir: Path) -> None:
        self.store = store
        self.data_dir = data_dir
        self.base = store.settings.base
        self._state_file = data_dir / "cloud_state.json"
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._started = False
        self.last_push = 0.0
        self.last_error = ""
        self.restored = 0
        self.restore_ok = False  # nothing is uploaded until the saved copy has been read, so a fresh empty disk can never overwrite it
        try:
            self._state: dict[str, str] = json.loads(self._state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._state = {}

    def _save_state(self) -> None:
        temp = self._state_file.with_suffix(".tmp")
        temp.write_text(json.dumps(self._state), encoding="utf-8")
        temp.replace(self._state_file)

    def _local_files(self) -> dict[str, Path]:
        found: dict[str, Path] = {}
        for path in [self.data_dir / "users.json", *(self.data_dir / "conversations").glob("*.json")]:
            relative = path.relative_to(self.data_dir).as_posix()
            if path.is_file() and _TRACKED.match(relative):
                found[relative] = path
        return found

    def restore(self) -> int:
        """Download every file that is in the repository but not on this disk."""
        count = 0
        remote = self.store.listing(self.base)
        for full, (sha, _size) in remote.items():
            relative = full[len(self.base) + 1:]
            target = self.data_dir / relative
            if not _TRACKED.match(relative) or (target.exists() and not self._is_empty_accounts(target)):
                continue
            data = self.store.read(full)
            if data is None:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_suffix(".tmp")
            temp.write_bytes(data)
            temp.replace(target)
            self._state[relative] = sha
            count += 1
        for relative, (sha, _size) in ((full[len(self.base) + 1:], v) for full, v in remote.items()):
            self._state.setdefault(relative, sha)
        self._save_state()
        self.restored = count
        self.restore_ok = True
        return count

    @staticmethod
    def _is_empty_accounts(path: Path) -> bool:
        if path.name != "users.json":
            return False
        try:
            return not json.loads(path.read_text(encoding="utf-8")).get("users")
        except (OSError, ValueError):
            return True

    def push(self) -> int:
        """Upload changed files and remove deleted ones. Returns how many remote changes were made."""
        changes = 0
        if not self.restore_ok:
            self.restore()
        with self._lock:
            local = self._local_files()
            for relative, path in local.items():
                try:
                    with FileLock(f"{path}.lock", timeout=10):  # the same lock the app holds while writing, so a save never meets an open file
                        data = path.read_bytes()
                except (OSError, Timeout):
                    continue
                digest = git_blob_sha(data)
                if self._state.get(relative) == digest:
                    continue
                self._state[relative] = self.store.write(f"{self.base}/{relative}", data, message=f"Save {relative.rsplit('/', 1)[-1]}")
                changes += 1
            for relative in [item for item in self._state if item not in local and _TRACKED.match(item)]:
                sha = self.store.remote_sha(f"{self.base}/{relative}")
                if sha:
                    self.store.remove(f"{self.base}/{relative}", sha)
                    changes += 1
                self._state.pop(relative, None)
            self._save_state()
        self.last_push = time.time()
        self.last_error = ""
        return changes

    def kick(self) -> None:
        self._wake.set()

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        threading.Thread(target=self._loop, name="chat-cloud-sync", daemon=True).start()

    def _loop(self) -> None:
        delay = INTERVAL
        while True:
            self._wake.wait(timeout=delay)
            self._wake.clear()
            try:
                self.push()
                delay = INTERVAL
            except (CloudError, OSError) as exc:
                self.last_error = str(exc)
                LOGGER.warning("Chat backup failed: %s", exc)
                delay = min(delay * 2, 300)


_instance: CloudSync | None = None
_boot_lock = threading.Lock()


def settings() -> CloudSettings:
    return get_cloud_settings()


def enabled() -> bool:
    return settings().enabled


def boot(data_dir: Path) -> CloudSync | None:
    """Restore saved chats on a fresh server and start the background copy. Safe to call on every run; it only works once."""
    global _instance
    with _boot_lock:
        if _instance is not None:
            return _instance
        config = settings()
        if not config.enabled:
            return None
        sync = CloudSync(GitHubStore(config), data_dir)
        try:
            count = sync.restore()
            if count:
                LOGGER.info("Restored %d saved chat file(s) from the private repository", count)
        except (CloudError, OSError) as exc:
            sync.last_error = str(exc)
            LOGGER.warning("Could not restore saved chats: %s", exc)
        sync.start()
        sync.kick()
        _instance = sync
        return sync


def instance() -> CloudSync | None:
    return _instance


def kick() -> None:
    if _instance is not None:
        _instance.kick()


def status_text() -> str:
    if not enabled():
        return "Chat backup is off: add CLOUD_STORE_TOKEN and CLOUD_STORE_REPO to keep chats safe across restarts."
    sync = _instance
    if sync is None:
        return "Chat backup is starting…"
    if sync.last_error:
        return f"Chat backup problem: {sync.last_error}"
    if sync.last_push:
        return f"All chats are backed up (last saved {max(int(time.time() - sync.last_push), 0)} s ago)."
    return "Chat backup is starting…"


def reset_for_tests() -> None:
    global _instance
    _instance = None
