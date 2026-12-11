"""Keeps each user's work safe in the private cloud repository and brings it back when the disk is empty.

Layout in the repository (below the configured folder):
    system/users.db                      the accounts and login sessions (small)
    users/<user id>/projects/<project>/  a written book: plan, chapters, images, front matter, audio
    users/<user id>/audiobooks/<book>/   an uploaded ebook: its reading plan, chapter MP3s, manifest and sample

Local disk stays the working copy, so nothing gets slower. A background thread uploads files that changed; large WAV files, scratch
pieces and exports are left out (MP3 is the durable audio copy, about five times smaller, and exports can be made again at any time).
Nothing is ever deleted in the cloud except through ``forget_project`` (a project the user deleted), so an empty new server can never
wipe a user's saved work.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import tempfile
import threading
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from services.cloud_store import MAX_FILE_BYTES, CloudError, GitHubStore, git_blob_sha

LOGGER = logging.getLogger("ai_book_studio.cloud")

SKIP_DIRS = {"parts", "exports", "__pycache__"}
SKIP_SUFFIXES = (".wav", ".pcm", ".part", ".pyc")
_OWNER = re.compile(r"^[A-Za-z0-9_\-]{6,80}$")
_PROJECT = re.compile(r"^[A-Za-z0-9_\-]{6,64}$")
_SEGMENT = re.compile(r"^[A-Za-z0-9_\-. ()]+$")


def syncable(relative: Path, size: int) -> bool:
    """Whether a file belongs in the cloud copy."""
    name = relative.name.lower()
    if any(part in SKIP_DIRS for part in relative.parts[:-1]):
        return False
    if name.endswith(SKIP_SUFFIXES) or ".tmp" in name or name.startswith("full_audiobook") or name == "pause.mp3":
        return False
    return 0 < size <= MAX_FILE_BYTES


@dataclass
class PushResult:
    uploaded: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class RestoreResult:
    downloaded: int = 0
    skipped: int = 0
    failed: int = 0
    total: int = 0


class CloudSync:
    def __init__(
        self,
        store: GitHubStore,
        base: str,
        projects_dir: Path,
        data_dir: Path,
        project_ids: Callable[[str], list[str]],
        users_db: Path,
        state_path: Path,
        throttle: float = 0.4,
    ) -> None:
        self.store, self.base = store, base.strip("/")
        self.projects_dir, self.data_dir, self.users_db = Path(projects_dir), Path(data_dir), Path(users_db)
        self.project_ids, self.state_path, self.throttle = project_ids, Path(state_path), throttle
        self._lock = threading.Lock()
        self._state: dict[str, dict] = self._load_state()

    # ------------------------------------------------------------------ state (what was last uploaded, so unchanged files cost nothing)
    def _load_state(self) -> dict[str, dict]:
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_state(self) -> None:
        with self._lock:
            try:
                self.state_path.parent.mkdir(parents=True, exist_ok=True)
                temp = self.state_path.with_name(self.state_path.name + ".tmp")
                temp.write_text(json.dumps(self._state), encoding="utf-8")
                temp.replace(self.state_path)
            except OSError:
                LOGGER.warning("Could not save the cloud sync state")

    # ------------------------------------------------------------------ paths
    def user_prefix(self, owner: str) -> str:
        return f"{self.base}/users/{owner}"

    def _roots(self, owner: str) -> list[tuple[Path, str]]:
        roots = [(self.projects_dir / pid, f"{self.user_prefix(owner)}/projects/{pid}") for pid in self.project_ids(owner) if _PROJECT.match(pid)]
        roots.append((self.data_dir / "audiobooks" / owner, f"{self.user_prefix(owner)}/audiobooks"))
        return roots

    # ------------------------------------------------------------------ upload
    def push_owner(self, owner: str) -> PushResult:
        """Upload this user's new or changed files."""
        result = PushResult()
        if not _OWNER.match(owner):
            return result
        for local, remote in self._roots(owner):
            if not local.is_dir():
                continue
            for path in sorted(local.rglob("*")):
                if not path.is_file():
                    continue
                relative = path.relative_to(local)
                try:
                    stat = path.stat()
                except OSError:
                    continue
                if not syncable(relative, stat.st_size):
                    continue
                key = f"{remote}/{relative.as_posix()}"
                known = self._state.get(key)
                if known and known.get("size") == stat.st_size and known.get("mtime") == stat.st_mtime_ns:
                    continue
                try:
                    data = path.read_bytes()
                except OSError:
                    continue
                sha = git_blob_sha(data)
                if known and known.get("sha") == sha:
                    self._state[key] = {**known, "size": stat.st_size, "mtime": stat.st_mtime_ns}
                    continue
                try:
                    new_sha = self.store.write(key, data, sha=known.get("sha") if known else None, message=f"Save {relative.name}")
                except CloudError as exc:
                    result.failed += 1
                    result.errors.append(str(exc))
                    LOGGER.warning("Cloud upload failed for %s: %s", relative.name, exc)
                    if "refused access" in str(exc) or "could not find the repository" in str(exc):
                        break  # a wrong token or repository will fail for every file: stop early
                    continue
                self._state[key] = {"sha": new_sha, "size": stat.st_size, "mtime": stat.st_mtime_ns}
                result.uploaded += 1
                time.sleep(self.throttle)  # GitHub asks clients not to create content in rapid bursts
            self._save_state()
        return result

    def push_accounts(self) -> bool:
        """Upload the accounts database (a consistent snapshot) when it changed. Returns whether anything was uploaded."""
        if not self.users_db.exists():
            return False
        with tempfile.TemporaryDirectory() as folder:
            snapshot = Path(folder) / "users.db"
            source = sqlite3.connect(self.users_db, timeout=15)
            target = sqlite3.connect(snapshot)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            data = snapshot.read_bytes()
        key = f"{self.base}/system/users.db"
        sha = git_blob_sha(data)
        known = self._state.get(key)
        if known and known.get("sha") == sha:
            return False
        new_sha = self.store.write(key, data, sha=known.get("sha") if known else None, message="Save accounts")
        self._state[key] = {"sha": new_sha, "size": len(data), "mtime": 0}
        self._save_state()
        return True

    # ------------------------------------------------------------------ download
    def _accounts_exist(self) -> bool:
        if not self.users_db.exists():
            return False
        try:
            with closing(sqlite3.connect(self.users_db, timeout=15)) as db:
                return int(db.execute("SELECT COUNT(*) FROM users").fetchone()[0]) > 0
        except sqlite3.Error:
            return False

    def restore_accounts(self) -> bool:
        """When this server has no accounts (a fresh disk), bring them back. Returns whether they were restored."""
        if self._accounts_exist():
            return False
        key = f"{self.base}/system/users.db"
        data = self.store.read(key)
        if not data:
            return False
        self.users_db.parent.mkdir(parents=True, exist_ok=True)
        temp = self.users_db.with_name("users.restore.tmp")
        temp.write_bytes(data)
        temp.replace(self.users_db)
        self._state[key] = {"sha": git_blob_sha(data), "size": len(data), "mtime": 0}
        self._save_state()
        return True

    def _local_for(self, owner: str, relative: str) -> Path | None:
        """Where a cloud file belongs on this disk (``None`` for anything unexpected or unsafe)."""
        parts = relative.split("/")
        if any(not _SEGMENT.match(p) or p in (".", "..") for p in parts):
            return None
        if parts[0] == "projects" and len(parts) >= 3 and _PROJECT.match(parts[1]):
            root, rest = self.projects_dir / parts[1], parts[2:]
        elif parts[0] == "audiobooks" and len(parts) >= 3:
            root, rest = self.data_dir / "audiobooks" / owner, parts[1:]
        else:
            return None
        target = root.joinpath(*rest)
        try:
            target.resolve().relative_to(root.resolve())
        except ValueError:
            return None
        return target

    def restore_owner(self, owner: str, progress: Callable[[int, int], None] | None = None) -> RestoreResult:
        """Download this user's files that are missing on this disk (files already here are never overwritten)."""
        result = RestoreResult()
        if not _OWNER.match(owner):
            return result
        prefix = self.user_prefix(owner) + "/"
        remote = self.store.listing(prefix.rstrip("/"))
        wanted = []
        for path, (sha, size) in sorted(remote.items(), key=lambda item: item[1][1]):  # small files first: the book's text before its audio
            local = self._local_for(owner, path[len(prefix):]) if path.startswith(prefix) else None
            if local is None:
                continue
            wanted.append((path, sha, size, local))
        result.total = len(wanted)
        for index, (path, sha, size, local) in enumerate(wanted, start=1):
            try:
                if local.exists() and local.stat().st_size > 0:
                    result.skipped += 1
                else:
                    data = self.store.read(path)
                    if data is None:
                        result.failed += 1
                        continue
                    local.parent.mkdir(parents=True, exist_ok=True)
                    temp = local.with_name(local.name + ".restore.tmp")
                    temp.write_bytes(data)
                    temp.replace(local)
                    stat = local.stat()
                    self._state[path] = {"sha": sha, "size": stat.st_size, "mtime": stat.st_mtime_ns}
                    result.downloaded += 1
            except (CloudError, OSError) as exc:
                result.failed += 1
                LOGGER.warning("Cloud restore failed for %s: %s", path.rsplit("/", 1)[-1], exc)
            if progress:
                progress(index, len(wanted))
        self._save_state()
        return result

    # ------------------------------------------------------------------ deleting a project the user deleted
    def forget_project(self, owner: str, project_id: str) -> int:
        return self._forget(owner, "projects", project_id)

    def forget_audiobook(self, owner: str, book_id: str) -> int:
        return self._forget(owner, "audiobooks", book_id)

    def _forget(self, owner: str, kind: str, item_id: str) -> int:
        if not _OWNER.match(owner) or not _PROJECT.match(item_id):
            return 0
        prefix = f"{self.user_prefix(owner)}/{kind}/{item_id}"
        removed = 0
        for path, (sha, _size) in self.store.listing(prefix).items():
            self.store.remove(path, sha, message=f"Delete {path.rsplit('/', 1)[-1]}")
            self._state.pop(path, None)
            removed += 1
        self._save_state()
        return removed


# --------------------------------------------------------------------------------------
# Background manager (one per server process)
# --------------------------------------------------------------------------------------
@dataclass
class SyncStatus:
    enabled: bool = False
    restoring: bool = False
    restored: bool = False
    restore_done: int = 0
    restore_total: int = 0
    last_push: float = 0.0
    last_error: str = ""


class SyncManager:
    def __init__(self, sync: CloudSync | None, interval: float = 30.0) -> None:
        self.sync, self.interval = sync, interval
        self._owners: set[str] = set()
        self._status: dict[str, SyncStatus] = {}
        self._failed_at: dict[str, float] = {}
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._accounts_tried = False

    @property
    def enabled(self) -> bool:
        return self.sync is not None

    def status(self, owner: str) -> SyncStatus:
        with self._lock:
            current = self._status.get(owner)
            return SyncStatus(**vars(current)) if current else SyncStatus(enabled=self.enabled)

    def _set(self, owner: str, **changes) -> None:
        with self._lock:
            current = self._status.setdefault(owner, SyncStatus(enabled=self.enabled))
            for name, value in changes.items():
                setattr(current, name, value)

    def restore_accounts_once(self) -> None:
        """Run before anyone signs in: a fresh server gets its accounts (and login sessions) back."""
        if self.sync is None or self._accounts_tried:
            return
        self._accounts_tried = True
        try:
            if self.sync.restore_accounts():
                LOGGER.info("Accounts restored from the cloud copy")
        except (CloudError, OSError, sqlite3.Error) as exc:
            LOGGER.warning("Accounts could not be restored: %s", exc)

    def attach(self, owner: str) -> None:
        """Called on every page run for a signed-in user: keep their files backed up and restore them once."""
        if self.sync is None or not _OWNER.match(owner):
            return
        with self._lock:
            self._owners.add(owner)
            state = self._status.setdefault(owner, SyncStatus(enabled=True))
            retry = not state.restored and not state.restoring and time.time() - self._failed_at.get(owner, 0) > 60
            if retry:
                state.restoring = True
        if retry:
            threading.Thread(target=self._restore, args=(owner,), name="cloud-restore", daemon=True).start()
        self.start()

    def _restore(self, owner: str) -> None:
        assert self.sync is not None
        try:
            self.sync.restore_owner(owner, lambda done, total: self._set(owner, restore_done=done, restore_total=total))
            self._set(owner, restoring=False, restored=True, last_error="")
        except (CloudError, OSError) as exc:
            self._failed_at[owner] = time.time()
            self._set(owner, restoring=False, restored=False, last_error=str(exc))
            LOGGER.warning("Restore failed: %s", exc)

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._loop, name="cloud-sync", daemon=True)
            self._thread.start()

    def kick(self) -> None:
        """Back up now instead of waiting for the next round (for example when a chapter has just finished)."""
        self._wake.set()

    def _loop(self) -> None:
        assert self.sync is not None
        delay = self.interval
        while True:
            self._wake.wait(timeout=delay)
            self._wake.clear()
            failed = False
            with self._lock:
                owners = [o for o in self._owners if not self._status.get(o, SyncStatus()).restoring]
            for owner in owners:
                try:
                    result = self.sync.push_owner(owner)
                    if result.failed:
                        failed = True
                        self._set(owner, last_error=result.errors[0] if result.errors else "Some files could not be saved to the cloud.")
                    else:
                        self._set(owner, last_push=time.time(), last_error="")
                except (CloudError, OSError) as exc:
                    failed = True
                    self._set(owner, last_error=str(exc))
            try:
                self.sync.push_accounts()
            except (CloudError, OSError, sqlite3.Error) as exc:
                failed = True
                LOGGER.warning("Accounts could not be saved: %s", exc)
            delay = min(delay * 2, 300) if failed else self.interval  # back off while the cloud is unreachable

    def forget_project(self, owner: str, project_id: str) -> None:
        self._forget("projects", owner, project_id)

    def forget_audiobook(self, owner: str, book_id: str) -> None:
        self._forget("audiobooks", owner, book_id)

    def _forget(self, kind: str, owner: str, item_id: str) -> None:
        if self.sync is None:
            return
        sync = self.sync

        def work() -> None:
            try:
                sync._forget(owner, kind, item_id)
            except (CloudError, OSError) as exc:
                LOGGER.warning("Could not remove a deleted item from the cloud copy: %s", exc)

        threading.Thread(target=work, name="cloud-forget", daemon=True).start()
