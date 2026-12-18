"""Administrator access and user management: who counts as an admin, no password route to an admin account, credits and deletion."""

from __future__ import annotations

import hashlib

import pytest

from ats import admin_users, billing
from ats.accounts import admin, service, store
from ats.repository import Repository

ADMIN_EMAIL = "owner@example.org"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "db_path", lambda: tmp_path / "users.db")
    monkeypatch.setattr(billing, "_db_path", lambda: tmp_path / "users.db")
    monkeypatch.setattr(admin, "ADMIN_EMAIL_HASHES", frozenset({hashlib.sha256(ADMIN_EMAIL.encode()).hexdigest()}))
    monkeypatch.delenv("ADMIN_REQUIRE_PROVIDER", raising=False)


def _admin_user():
    user = service.social_sign_in("google", "g-owner", ADMIN_EMAIL, "Owner")
    return user


def test_an_admin_needs_the_listed_email_and_a_google_or_github_identity():
    assert admin.is_admin_email("OWNER@example.org") and not admin.is_admin_email("someone@example.org")
    assert admin.is_admin(_admin_user())
    plain = store.create_user("other@example.org", "Other", "x")
    assert not admin.is_admin({"id": plain["id"], "email": "other@example.org"})
    unlinked = store.create_user("owner2@example.org", "O2", "x")  # an admin-listed email with no provider identity is not an admin
    admin.ADMIN_EMAIL_HASHES = admin.ADMIN_EMAIL_HASHES | {hashlib.sha256(b"owner2@example.org").hexdigest()}
    assert not admin.is_admin({"id": unlinked["id"], "email": "owner2@example.org"})


def test_an_admin_email_cannot_be_registered_or_used_with_a_password():
    with pytest.raises(service.AuthError):
        service.create_account("Mallory", ADMIN_EMAIL, "Passw0rd!x", "Passw0rd!x")
    with pytest.raises(service.AuthError):
        service.authenticate(ADMIN_EMAIL, "anything")


def test_claiming_an_existing_admin_account_through_google_removes_its_password_and_logins():
    squatter = store.create_user(ADMIN_EMAIL, "Mallory", "$2b$12$hashhashhashhashhashhashhashhashhashhashhashhashhash")  # registered before the owner
    token = service.start_session(squatter["id"])
    user = _admin_user()
    assert user["id"] == squatter["id"]
    assert store.find_by_id(squatter["id"])["password_hash"] == "" and service.user_for_session(token) is None


def test_only_an_admin_can_list_grant_or_delete(tmp_path):
    repo = Repository(__import__("ats.db", fromlist=["Database"]).Database(tmp_path / "studio.db"))
    boss, member = _admin_user(), store.create_user("member@example.org", "Member", "x")
    nobody = {"id": member["id"], "email": member["email"]}
    for call in (lambda: admin_users.list_users(nobody, repo), lambda: admin_users.grant_credits(nobody, member["id"], 5), lambda: admin_users.delete_user(nobody, member["id"], repo)):
        with pytest.raises(admin_users.NotAllowed):
            call()
    rows = {r["email"]: r for r in admin_users.list_users(boss, repo)}
    assert set(rows) == {ADMIN_EMAIL, "member@example.org"} and rows[ADMIN_EMAIL]["is_admin"] and rows["member@example.org"]["credits"] == 0


def test_credits_are_added_and_a_user_is_deleted_with_everything(tmp_path):
    repo = Repository(__import__("ats.db", fromlist=["Database"]).Database(tmp_path / "studio.db"))
    boss, member = _admin_user(), store.create_user("member@example.org", "Member", "x")
    admin_users.grant_credits(boss, member["id"], 7, 30)
    assert billing.allowance(member["id"]).credits == 7
    billing.charge(member["id"], "scenarios", "k1")
    project = repo.create_project(member["id"], name="P", url="https://example.com")
    assert [p.id for p in repo.list_projects(member["id"])] == [project.id]
    assert admin_users.delete_user(boss, member["id"], repo) == "member@example.org"
    assert store.find_by_id(member["id"]) is None and repo.list_projects(member["id"]) == []
    assert billing.allowance(member["id"]).credits == 0 and billing.allowance(member["id"]).free_used == 0
    with pytest.raises(admin_users.NotAllowed):  # an administrator cannot be deleted, not even by themselves
        admin_users.delete_user(boss, boss["id"], repo)
