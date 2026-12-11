"""Cloud backup: files and accounts are saved to a private repository and come back on an empty disk."""

from __future__ import annotations

import base64
import json
import sqlite3
import time
from pathlib import Path

import pytest

from services.audio_book import AudioSection, AudiobookBuilder, existing_audio, merge_mp3, mp3_available
from services.cloud_store import CloudError, CloudSettings, GitHubStore, git_blob_sha
from services.cloud_sync import CloudSync, SyncManager, syncable

OWNER = "u" + "a1b2c3d4e5f6" * 2
PID = "proj_2024_abcdef"
BASE = "ai_book_studio"
TOKEN = "github_pat_test_token_value"


class FakeResponse:
    def __init__(self, status: int, data=None, content: bytes = b"") -> None:
        self.status_code, self._data, self.content = status, data, content
        self.text = json.dumps(data) if data is not None else content.decode("utf-8", "ignore")[:200]
        self.headers: dict[str, str] = {}

    def json(self):
        return self._data


class FakeGitHub:
    """Just enough of the contents API: list, read, create/update with sha rules, delete."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.puts: list[str] = []
        self.deletes: list[str] = []

    def request(self, method, url, headers=None, params=None, json=None, timeout=None):  # noqa: A002 - mirrors requests
        if headers.get("Authorization") != f"Bearer {TOKEN}":
            return FakeResponse(401, {"message": "Bad credentials"})
        path = url.split("/contents/", 1)[1].replace("%20", " ")
        if method == "GET":
            if path in self.files:
                if "raw" in headers.get("Accept", ""):
                    return FakeResponse(200, content=self.files[path])
                return FakeResponse(200, {"type": "file", "path": path, "sha": git_blob_sha(self.files[path]), "size": len(self.files[path])})
            children: dict[str, dict] = {}
            for name, data in self.files.items():
                if name.startswith(path + "/"):
                    head = name[len(path) + 1:].split("/")[0]
                    full = f"{path}/{head}"
                    if name == full:
                        children[full] = {"type": "file", "path": full, "sha": git_blob_sha(data), "size": len(data)}
                    else:
                        children[full] = {"type": "dir", "path": full}
            return FakeResponse(200, list(children.values())) if children else FakeResponse(404, {"message": "Not Found"})
        if method == "PUT":
            exists = path in self.files
            if exists and "sha" not in json:
                return FakeResponse(422, {"message": 'Invalid request. "sha" wasn\'t supplied.'})
            if exists and json["sha"] != git_blob_sha(self.files[path]):
                return FakeResponse(409, {"message": f"{path} does not match sha"})
            data = base64.b64decode(json["content"])
            self.files[path] = data
            self.puts.append(path)
            return FakeResponse(200 if exists else 201, {"content": {"sha": git_blob_sha(data)}})
        if method == "DELETE":
            if path in self.files and json["sha"] == git_blob_sha(self.files[path]):
                del self.files[path]
                self.deletes.append(path)
                return FakeResponse(200, {})
            return FakeResponse(404, {"message": "Not Found"})
        raise AssertionError(method)


def _make(tmp_path: Path, name: str, remote: FakeGitHub, owners=(OWNER,)):
    root = tmp_path / name
    projects, data = root / "projects", root / "data"
    projects.mkdir(parents=True, exist_ok=True)
    data.mkdir(parents=True, exist_ok=True)
    store = GitHubStore(CloudSettings(token=TOKEN, repo="me/private", base=BASE), session=remote)
    ids: dict[str, list[str]] = {o: [PID] for o in owners}
    sync = CloudSync(store, BASE, projects, data, lambda owner: ids.get(owner, []), data / "users.db", data / "cloud_state.json", throttle=0)
    return sync, projects, data


def _fill(projects: Path, data: Path) -> dict[str, bytes]:
    files = {
        projects / PID / "project.json": b'{"owner": "%s", "title": "My Book"}' % OWNER.encode(),
        projects / PID / "book_plan.json": b'{"chapters": 12}',
        projects / PID / "chapters" / "chapter_01.md": b"# One\nOnce upon a time.",
        projects / PID / "images" / "cover_art.png": b"\x89PNG" + b"x" * 5000,
        projects / PID / "audio" / "000_opening.mp3": b"ID3" + b"m" * 3000,
        projects / PID / "audio" / "manifest.json": b'{"000_opening": {"title": "Opening", "seconds": 3.0}}',
        data / "audiobooks" / OWNER / "abcd1234abcd1234" / "plan.json": b'{"name": "novel.pdf"}',
        data / "audiobooks" / OWNER / "abcd1234abcd1234" / "audio" / "001_chapter_1.mp3": b"ID3" + b"c" * 4000,
        data / "audiobooks" / OWNER / "abcd1234abcd1234" / "sample" / "sample.mp3": b"ID3" + b"s" * 2000,
    }
    skipped = {
        projects / PID / "exports" / "book.pdf": b"%PDF" * 100,
        projects / PID / "audio" / "000_opening.wav": b"RIFF" * 500,
        projects / PID / "audio" / "parts" / "001_0000_ab.pcm": b"\x00\x01" * 100,
        projects / PID / "audio" / "full_audiobook.mp3": b"ID3" * 100,
        projects / PID / "audio" / "x.tmp.wav": b"RIFF",
    }
    for path, content in {**files, **skipped}.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return files


def test_what_belongs_in_the_cloud_copy():
    assert syncable(Path("chapters/chapter_01.md"), 100) and syncable(Path("audio/001_chapter_1.mp3"), 5_000_000)
    for relative in ("audio/001.wav", "audio/parts/001_0000.pcm", "exports/book.pdf", "audio/full_audiobook.mp3", "audio/pause.mp3", "audio/a.tmp.mp3"):
        assert not syncable(Path(relative), 100)
    assert not syncable(Path("audio/huge.mp3"), 50 * 1024 * 1024) and not syncable(Path("empty.json"), 0)


def test_work_is_saved_and_comes_back_on_an_empty_disk(tmp_path):
    remote = FakeGitHub()
    sync, projects, data = _make(tmp_path, "server1", remote)
    files = _fill(projects, data)
    result = sync.push_owner(OWNER)
    assert result.uploaded == len(files) and result.failed == 0
    assert all(path.startswith(f"{BASE}/users/{OWNER}/") for path in remote.files)
    assert not any(name.endswith((".wav", ".pcm")) or "/exports/" in name or "full_audiobook" in name for name in remote.files)

    fresh, projects2, data2 = _make(tmp_path, "server2", remote)  # a new server: nothing on disk, nothing remembered
    done = fresh.restore_owner(OWNER)
    assert done.downloaded == len(files) and done.failed == 0 and done.total == len(files)
    for original, content in files.items():
        relative = original.relative_to(projects) if projects in original.parents else original.relative_to(data)
        restored = (projects2 if projects in original.parents else data2) / relative
        assert restored.read_bytes() == content
    again = fresh.restore_owner(OWNER)
    assert again.downloaded == 0 and again.skipped == len(files)


def test_unchanged_files_cost_nothing_and_a_change_uploads_only_that_file(tmp_path):
    remote = FakeGitHub()
    sync, projects, data = _make(tmp_path, "s", remote)
    _fill(projects, data)
    sync.push_owner(OWNER)
    uploaded = len(remote.puts)
    assert sync.push_owner(OWNER).uploaded == 0 and len(remote.puts) == uploaded
    (projects / PID / "chapters" / "chapter_01.md").write_bytes(b"# One\nA better first chapter.")
    result = sync.push_owner(OWNER)
    assert result.uploaded == 1 and remote.puts[-1].endswith("chapters/chapter_01.md")
    key = f"{BASE}/users/{OWNER}/projects/{PID}/chapters/chapter_01.md"
    assert remote.files[key] == b"# One\nA better first chapter."


def test_a_server_that_forgot_its_state_does_not_fail_or_duplicate(tmp_path):
    remote = FakeGitHub()
    sync, projects, data = _make(tmp_path, "s", remote)
    _fill(projects, data)
    sync.push_owner(OWNER)
    (tmp_path / "s" / "data" / "cloud_state.json").unlink()
    forgetful, _, _ = _make(tmp_path, "s", remote)  # same disk, state file gone: every file already exists in the cloud
    (projects / PID / "book_plan.json").write_bytes(b'{"chapters": 13}')
    result = forgetful.push_owner(OWNER)
    assert result.failed == 0 and remote.files[f"{BASE}/users/{OWNER}/projects/{PID}/book_plan.json"] == b'{"chapters": 13}'


def test_restoring_never_overwrites_local_work_and_pushing_never_deletes(tmp_path):
    remote = FakeGitHub()
    sync, projects, data = _make(tmp_path, "a", remote)
    _fill(projects, data)
    sync.push_owner(OWNER)
    other, projects2, data2 = _make(tmp_path, "b", remote)
    local = projects2 / PID / "book_plan.json"
    local.parent.mkdir(parents=True)
    local.write_bytes(b'{"chapters": 99}')  # newer work done on this disk
    other.restore_owner(OWNER)
    assert local.read_bytes() == b'{"chapters": 99}'
    empty, _, _ = _make(tmp_path, "c", remote)  # an empty server pushing must never wipe the cloud copy
    before = dict(remote.files)
    empty.push_owner(OWNER)
    assert remote.files == before and remote.deletes == []


def test_unsafe_cloud_paths_are_ignored(tmp_path):
    remote = FakeGitHub()
    sync, projects, data = _make(tmp_path, "a", remote)
    for bad in (f"{BASE}/users/{OWNER}/projects/{PID}/../../../evil.txt", f"{BASE}/users/{OWNER}/projects/../x/y.json", f"{BASE}/users/{OWNER}/other/a.txt"):
        remote.files[bad] = b"evil"
    remote.files[f"{BASE}/users/{OWNER}/projects/{PID}/ok.json"] = b"{}"
    result = sync.restore_owner(OWNER)
    assert result.downloaded == 1 and (projects / PID / "ok.json").exists()
    assert not (tmp_path / "evil.txt").exists() and not list(tmp_path.rglob("evil.txt"))


def test_a_deleted_project_is_removed_from_the_cloud_and_does_not_come_back(tmp_path):
    remote = FakeGitHub()
    sync, projects, data = _make(tmp_path, "a", remote)
    _fill(projects, data)
    sync.push_owner(OWNER)
    removed = sync.forget_project(OWNER, PID)
    assert removed > 0 and not any(f"/projects/{PID}/" in name for name in remote.files)
    assert any("/audiobooks/" in name for name in remote.files)  # the user's other work is untouched
    fresh, projects2, _ = _make(tmp_path, "b", remote)
    fresh.restore_owner(OWNER)
    assert not (projects2 / PID).exists()


def test_accounts_are_saved_and_restored_but_never_overwritten(tmp_path):
    remote = FakeGitHub()
    sync, projects, data = _make(tmp_path, "a", remote)
    with sqlite3.connect(data / "users.db") as db:
        db.execute("CREATE TABLE users (id TEXT, email TEXT)")
        db.execute("INSERT INTO users VALUES ('u1', 'reader@example.com')")
    assert sync.push_accounts() is True and sync.push_accounts() is False  # the second time nothing changed
    fresh, _, data2 = _make(tmp_path, "b", remote)
    assert fresh.restore_accounts() is True
    with sqlite3.connect(data2 / "users.db") as db:
        assert db.execute("SELECT email FROM users").fetchone()[0] == "reader@example.com"
    assert fresh.restore_accounts() is False  # this server now has accounts: leave them alone


def test_a_wrong_token_gives_a_clear_message_and_stops_early(tmp_path):
    remote = FakeGitHub()
    store = GitHubStore(CloudSettings(token="wrong", repo="me/private"), session=remote)
    with pytest.raises(CloudError, match="CLOUD_STORE_TOKEN"):
        store.listing("x")
    assert "wrong" not in str(CloudError("x"))
    sync, projects, data = _make(tmp_path, "a", remote)
    _fill(projects, data)
    sync.store = store
    result = sync.push_owner(OWNER)
    assert result.failed >= 1 and result.uploaded == 0


def test_settings_placeholders_keep_the_backup_off():
    assert not CloudSettings().enabled
    assert not CloudSettings(token="paste-your-new-token-here", repo="a/b").enabled
    assert not CloudSettings(token="github_pat_real", repo="").enabled
    assert CloudSettings(token="github_pat_real", repo="a/b").enabled
    off = SyncManager(None)
    off.attach(OWNER)
    off.restore_accounts_once()
    assert off.status(OWNER).enabled is False and not off.enabled


def test_the_manager_restores_a_users_files_in_the_background(tmp_path):
    remote = FakeGitHub()
    sync, projects, data = _make(tmp_path, "a", remote)
    _fill(projects, data)
    sync.push_owner(OWNER)
    fresh, projects2, data2 = _make(tmp_path, "b", remote)
    manager = SyncManager(fresh, interval=3600)
    manager.attach(OWNER)
    deadline = time.time() + 10
    while not manager.status(OWNER).restored and time.time() < deadline:
        time.sleep(0.05)
    status = manager.status(OWNER)
    assert status.restored and not status.restoring and status.restore_done == status.restore_total > 0
    assert (projects2 / PID / "chapters" / "chapter_01.md").exists()


# ------------------------------------------------------------------ audio that only exists as MP3 (restored) counts as finished
@pytest.mark.skipif(not mp3_available(), reason="lameenc is not installed")
def test_a_restored_audiobook_is_continued_not_redone(tmp_path):
    class Engine:
        sample_rate = 22050
        max_chars = 450

        def __init__(self, fail: bool = False) -> None:
            self.fail, self.calls = fail, 0

        def synthesize(self, text, language_code):
            self.calls += 1
            if self.fail:
                raise AssertionError("a finished chapter must not be narrated again")
            return b"\x10\x00" * 22050

    sections = [AudioSection(f"00{i}_c", f"Chapter {i}", f"Chapter {i}. " + "The tide came in over the old harbour wall. " * 6) for i in range(3)]
    folder = tmp_path / "audio"
    AudiobookBuilder(None, folder, Engine(), "en-US", sections, voice="Aria", workers=2).build(lambda f, m: None, lambda: False)  # type: ignore[arg-type]
    for wav in folder.glob("*.wav"):
        wav.unlink()  # only the MP3s and the manifest survive in the cloud copy
    assert [f.path.suffix for f in existing_audio(folder)] == [".mp3"] * 3
    engine = Engine(fail=True)
    summary = AudiobookBuilder(None, folder, engine, "en-US", sections, voice="Aria", workers=2).build(lambda f, m: None, lambda: False)  # type: ignore[arg-type]
    assert engine.calls == 0 and [f.title for f in summary.files] == ["Chapter 0", "Chapter 1", "Chapter 2"]
    assert merge_mp3(folder).stat().st_size > 0


def test_deleting_an_audiobook_removes_only_that_book_from_the_cloud_copy(tmp_path):
    remote = FakeGitHub()
    sync, projects, data = _make(tmp_path, "a", remote)
    _fill(projects, data)
    sync.push_owner(OWNER)
    assert any("/audiobooks/abcd1234abcd1234/" in name for name in remote.files)
    assert sync.forget_audiobook(OWNER, "abcd1234abcd1234") > 0
    assert not any("/audiobooks/" in name for name in remote.files)
    assert any(f"/projects/{PID}/" in name for name in remote.files)