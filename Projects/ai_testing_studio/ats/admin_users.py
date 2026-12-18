"""Administrator actions: list users, add credits, delete a user. Every function checks the administrator itself (never trust the menu)."""

from __future__ import annotations

import time
from contextlib import closing
from typing import Any

from ats import billing
from ats.accounts import admin as admin_access
from ats.accounts import store
from ats.repository import Repository


class NotAllowed(Exception):
    def __init__(self, message: str = "This action is for administrators only.") -> None:
        super().__init__(message)
        self.user_message = message


def _require(actor: dict[str, Any] | None) -> dict[str, Any]:
    if not admin_access.is_admin(actor):
        raise NotAllowed()
    return actor or {}


def list_users(actor: dict[str, Any] | None, repo: Repository) -> list[dict[str, Any]]:
    """Every account with its credits, today's free usage and number of projects."""
    _require(actor)
    users = store.list_users()
    with closing(billing._connect()) as db:
        wallets = {r["user_id"]: (int(r["credits"]), float(r["expires_at"])) for r in db.execute("SELECT user_id, credits, expires_at FROM wallets").fetchall()}
        used = {r["user_id"]: int(r["n"]) for r in db.execute(
            "SELECT user_id, COUNT(*) AS n FROM usage WHERE day = ? AND refunded = 0 GROUP BY user_id", (billing.today(),)).fetchall()}  # fmt: skip
        total = {r["user_id"]: int(r["n"]) for r in db.execute("SELECT user_id, COUNT(*) AS n FROM usage WHERE refunded = 0 GROUP BY user_id").fetchall()}
        paid = {r["user_id"]: int(r["amount"]) for r in db.execute("SELECT user_id, SUM(amount) AS amount FROM payments WHERE status = 'paid' GROUP BY user_id").fetchall()}
    now = time.time()
    out = []
    for user in users:
        credits, expires = wallets.get(user["id"], (0, 0.0))
        out.append({
            "id": user["id"], "email": user["email"], "name": user["name"], "joined": user["created_at"],
            "sign_in": ", ".join(filter(None, [user.get("providers") or "", "password" if user.get("has_password") else ""])),
            "projects": len(repo.list_projects(user["id"])), "credits": 0 if expires and expires < now else credits,
            "ai_today": used.get(user["id"], 0), "ai_total": total.get(user["id"], 0), "paid_inr": paid.get(user["id"], 0),
            "is_admin": admin_access.is_admin_email(user["email"]),
        })  # fmt: skip
    return out


def grant_credits(actor: dict[str, Any] | None, user_id: str, credits: int, valid_days: int = 365) -> None:
    admin = _require(actor)
    if store.find_by_id(user_id) is None:
        raise NotAllowed("That user does not exist.")
    if not 1 <= int(credits) <= 100000:
        raise NotAllowed("Enter between 1 and 100000 credits.")
    billing.add_credits(user_id, int(credits), int(valid_days))
    billing.audit(str(admin.get("email", "")), "credits.granted", {"user": user_id, "credits": int(credits), "valid_days": int(valid_days)})


def delete_user(actor: dict[str, Any] | None, user_id: str, repo: Repository) -> str:
    """Delete an account with its projects, documents, files, credits and usage. Payment records are kept for accounting. Returns the email."""
    admin = _require(actor)
    user = store.find_by_id(user_id)
    if user is None:
        raise NotAllowed("That user does not exist.")
    if admin_access.is_admin_email(user["email"]) or user_id == admin.get("id"):
        raise NotAllowed("An administrator account cannot be deleted here.")
    for project in repo.list_projects(user_id):
        repo.delete_project(project.id, user_id)
    with closing(billing._connect()) as db:
        db.execute("DELETE FROM wallets WHERE user_id = ?", (user_id,))
        db.execute("DELETE FROM usage WHERE user_id = ?", (user_id,))
    store.delete_user(user_id)
    billing.audit(str(admin.get("email", "")), "user.deleted", {"user": user_id})
    return str(user["email"])
