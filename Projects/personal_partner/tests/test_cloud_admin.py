"""Chat backup (private GitHub repository), admin helpers and the kinder voice retries."""

from __future__ import annotations

import json

import pytest

from src import admin, cloud_sync, storage, voice
from src.cloud_store import CloudSettings, GitHubStore, git_blob_sha

UID = "a" * 32


class FakeStore(GitHubStore):
    def __init__(self):
        self.settings = CloudSettings(token="t", repo="o/r", base="personal_partner")
        self.files: dict[str, bytes] = {}

    def listing(self, directory):
        return {p: (git_blob_sha(d), len(d)) for p, d in self.files.items() if p.startswith(directory + "/")}

    def read(self, path):
        return self.files.get(path)

    def remote_sha(self, path):
        return git_blob_sha(self.files[path]) if path in self.files else None

    def write(self, path, data, sha=None, message=""):
        self.files[path] = data
        return git_blob_sha(data)

    def remove(self, path, sha, message=""):
        self.files.pop(path, None)


def _sync(tmp_path, store):
    (tmp_path / "conversations").mkdir(parents=True, exist_ok=True)
    return cloud_sync.CloudSync(store, tmp_path)


def test_chats_are_pushed_restored_on_a_fresh_disk_and_deleted_with_the_account(tmp_path):
    store = FakeStore()
    one = _sync(tmp_path / "one", store)
    (tmp_path / "one" / "users.json").write_text(json.dumps({"users": [{"user_id": UID}]}), encoding="utf-8")
    (tmp_path / "one" / "conversations" / f"{UID}.json").write_text('{"conversations": [{"title": "hi"}]}', encoding="utf-8")
    one.restore()
    assert one.push() == 2 and one.push() == 0  # unchanged files are not uploaded again
    fresh = _sync(tmp_path / "two", store)
    assert fresh.restore() == 2
    assert json.loads((tmp_path / "two" / "conversations" / f"{UID}.json").read_text())["conversations"][0]["title"] == "hi"
    (tmp_path / "one" / "conversations" / f"{UID}.json").unlink()
    one.push()
    assert not any("conversations/" in name for name in store.files) and any(name.endswith("users.json") for name in store.files)


def test_an_empty_new_disk_never_overwrites_the_saved_accounts(tmp_path):
    store = FakeStore()
    store.files["personal_partner/users.json"] = json.dumps({"users": [{"user_id": UID}]}).encode()

    class Down(FakeStore):
        def listing(self, directory):
            raise cloud_sync.CloudError("offline")

    broken = Down()
    broken.files = store.files
    sync = _sync(tmp_path, broken)
    (tmp_path / "users.json").write_text('{"users": []}', encoding="utf-8")
    with pytest.raises(cloud_sync.CloudError):
        sync.push()  # restore failed, so nothing is uploaded
    assert json.loads(store.files["personal_partner/users.json"])["users"]
    ok = _sync(tmp_path, store)
    assert ok.restore() == 1  # an empty local accounts file is replaced by the saved one
    assert json.loads((tmp_path / "users.json").read_text())["users"]


def test_only_the_admin_email_is_an_admin(monkeypatch):
    monkeypatch.setattr(admin, "_configured", lambda name, default="": "Boss@Example.com, other@x.io" if name == "ADMIN_EMAILS" else default)
    assert admin.is_admin("boss@example.com") and admin.is_admin(" OTHER@x.io ")
    assert not admin.is_admin("user@example.com") and not admin.is_admin("")


def test_admin_can_edit_and_remove_accounts_and_messages(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.setattr(storage, "USERS_FILE", tmp_path / "users.json")
    monkeypatch.setattr(storage, "CONVERSATIONS_DIR", tmp_path / "conversations")
    monkeypatch.setattr(cloud_sync, "boot", lambda d: None)
    storage.initialize_storage()
    for n, name in enumerate(("ann", "bob")):
        storage.create_user({"user_id": f"{n}" * 32, "username": name, "display_name": name.title(), "email": f"{name}@x.io", "password_hash": "h"})
    ann = "0" * 32
    chat = storage.create_conversation(ann, "Plans")
    storage.append_message(ann, chat["conversation_id"], {"message_id": "m" * 32, "role": "user", "content": "hello", "created_at": "2026-01-01T00:00:00+00:00"})
    rows = {u["username"]: u for u in storage.admin_list_users()}
    assert rows["ann"]["chats"] == 1 and rows["ann"]["messages"] == 1 and "password_hash" not in rows["ann"]
    assert storage.admin_update_user(ann, {"email": "bob@x.io"}) == "Another account already uses that email address."
    assert storage.admin_update_user(ann, {"display_name": "Anna", "active": False, "preferences": {"mode": "Friend", "evil": 1}}) is None
    updated = storage.get_user_by_id(ann)
    assert updated["display_name"] == "Anna" and updated["active"] is False and updated["preferences"] == {"mode": "Friend"}
    assert storage.admin_delete_message(ann, chat["conversation_id"], "m" * 32)
    assert storage.admin_list_users()[0]["messages"] == 0
    assert storage.delete_all_user_data(ann) and len(storage.admin_list_users()) == 1


def test_a_busy_voice_service_is_retried_then_reported_kindly(monkeypatch):
    calls = []

    class Response:
        def __init__(self, status):
            self.status_code, self.headers, self.content = status, {}, b"RIFF"

        def json(self):
            return {}

    answers = iter([429, 429, 200])
    monkeypatch.setattr(voice.httpx, "post", lambda *a, **k: (calls.append(1), Response(next(answers)))[1])
    monkeypatch.setattr(voice.time, "sleep", lambda s: None)
    monkeypatch.setattr(voice, "_BACKOFF", (0.0, 0.0, 0.0))
    assert voice._speech_chunk("k", "en-US", "Aria", "hello") == b"RIFF" and len(calls) == 3
    monkeypatch.setattr(voice.httpx, "post", lambda *a, **k: Response(429))
    with pytest.raises(voice.VoiceError, match="very busy"):
        voice._speech_chunk("k", "en-US", "Aria", "hello")

def test_a_save_waits_for_a_briefly_busy_file_on_windows(tmp_path, monkeypatch):
    real_replace, attempts = storage.os.replace, []

    def busy_twice(source, target):
        attempts.append(1)
        if len(attempts) <= 2:
            raise PermissionError("[WinError 5] Access is denied")
        real_replace(source, target)

    monkeypatch.setattr(storage.os, "replace", busy_twice)
    monkeypatch.setattr(storage.time, "sleep", lambda s: None)
    target = tmp_path / "users.json"
    storage._write_atomic(target, {"users": []})
    assert json.loads(target.read_text()) == {"users": []} and len(attempts) == 3