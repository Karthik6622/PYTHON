"""Plans, usage limits, credits and payments (Razorpay) for the public studio.

What counts as ONE AI generation: one user-started AI action that runs as a job - a website discovery, reading requirement documents,
generating scenarios, generating test cases, generating automation scripts, analysing a mobile app - and one "ask the AI to change this
file". Running tests, publishing to GitHub, reviewing, editing and exporting do not count. An action that fails is given back.

Every user gets a free daily allowance (``free_daily``). Credits bought with a pack are used after the free allowance of the day, and
expire after the pack's validity. Limits are checked and counted on the server, inside one database transaction, keyed by the job id: two
tabs or a double click cannot use the same allowance twice, and a retried action is never counted twice.
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ats.config import get_settings

AI_JOB_KINDS = {"discovery", "requirements", "scenarios", "testcases", "automation", "mobile_analysis"}

DEFAULT_PLANS: dict[str, Any] = {
    "currency": "INR",
    "free_daily": 5,
    "packs": [
        {"id": "starter", "name": "Starter", "price": 49, "credits": 5, "valid_days": 365, "active": True,
         "features": ["5 AI generations on top of the free daily ones", "Everything in Free", "Valid for a year"]},
        {"id": "professional", "name": "Professional", "price": 149, "credits": 20, "valid_days": 365, "active": True,
         "features": ["20 AI generations", "Best for one complete project", "Valid for a year"]},
        {"id": "premium", "name": "Premium", "price": 299, "credits": 50, "valid_days": 365, "active": True,
         "features": ["50 AI generations - lowest price per generation", "For teams of testers sharing one account", "Valid for a year"]},
    ],
}  # fmt: skip


class LimitReached(Exception):
    """The user has no free generation left today and no credits. The message is safe to show."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.user_message = message


# ----------------------------------------------------------------------------------------
# configuration (central: change prices and limits in config/plans.json inside the data folder, no code change)
# ----------------------------------------------------------------------------------------
def plans_path() -> Path:
    return get_settings().data_dir / "config" / "plans.json"


def load_plans() -> dict[str, Any]:
    try:
        data = json.loads(plans_path().read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("packs"), list):
            return {**DEFAULT_PLANS, **data}
    except (OSError, ValueError):
        pass
    return DEFAULT_PLANS


def save_plans(data: dict[str, Any]) -> None:
    path = plans_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def pack(pack_id: str) -> dict[str, Any] | None:
    return next((p for p in load_plans()["packs"] if p["id"] == pack_id and p.get("active", True)), None)


# ----------------------------------------------------------------------------------------
# storage (the accounts database, so a user and their balance live and are backed up together)
# ----------------------------------------------------------------------------------------
_SCHEMA = """
CREATE TABLE IF NOT EXISTS wallets (
    user_id TEXT PRIMARY KEY,
    credits INTEGER NOT NULL DEFAULT 0 CHECK (credits >= 0),
    expires_at REAL NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_key TEXT NOT NULL UNIQUE,
    user_id TEXT NOT NULL,
    feature TEXT NOT NULL,
    day TEXT NOT NULL,
    source TEXT NOT NULL,
    refunded INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_user_day ON usage(user_id, day);
CREATE TABLE IF NOT EXISTS payments (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    pack_id TEXT NOT NULL,
    amount INTEGER NOT NULL,
    currency TEXT NOT NULL,
    provider_link_id TEXT NOT NULL UNIQUE,
    provider_payment_id TEXT UNIQUE,
    link_url TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    credited INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS payments_user ON payments(user_id);
CREATE TABLE IF NOT EXISTS billing_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
"""


def _db_path() -> Path:
    return get_settings().users_db_path


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=20, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.executescript(_SCHEMA)
    return connection


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def audit(actor: str, action: str, detail: dict[str, Any] | None = None) -> None:
    with closing(_connect()) as db:
        db.execute("INSERT INTO billing_audit(ts, actor, action, detail) VALUES (?,?,?,?)", (time.time(), actor, action, json.dumps(detail or {})))


# ----------------------------------------------------------------------------------------
# entitlements
# ----------------------------------------------------------------------------------------
@dataclass
class Allowance:
    free_used: int
    free_daily: int
    credits: int
    expires_at: float

    @property
    def free_left(self) -> int:
        return max(self.free_daily - self.free_used, 0)

    @property
    def total_left(self) -> int:
        return self.free_left + self.credits


def _wallet(db: sqlite3.Connection, user_id: str) -> tuple[int, float]:
    row = db.execute("SELECT credits, expires_at FROM wallets WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        return 0, 0.0
    credits, expires = int(row["credits"]), float(row["expires_at"])
    return (0, expires) if expires and expires < time.time() else (credits, expires)


def allowance(user_id: str) -> Allowance:
    with closing(_connect()) as db:
        used = db.execute("SELECT COUNT(*) FROM usage WHERE user_id = ? AND day = ? AND source = 'free' AND refunded = 0", (user_id, today())).fetchone()[0]
        credits, expires = _wallet(db, user_id)
    return Allowance(int(used), int(load_plans()["free_daily"]), credits, expires)


def check(user_id: str) -> None:
    """Raise ``LimitReached`` when the user could not start an AI action now (used before showing a confirmation)."""
    if allowance(user_id).total_left <= 0:
        raise LimitReached(_limit_message())


def _limit_message() -> str:
    free = load_plans()["free_daily"]
    return (f"You have used your {free} free AI generations for today, and you have no credits. "
            "Open **Plan & billing** to buy a credit pack, or come back tomorrow (the free allowance resets at midnight UTC).")  # fmt: skip


def charge(user_id: str, feature: str, request_key: str) -> str:
    """Count one AI generation. Atomic and idempotent: the same ``request_key`` is counted once. Returns 'free' or 'credit'."""
    if not user_id:
        raise LimitReached("Sign in to use the AI features.")
    with closing(_connect()) as db:
        db.execute("BEGIN IMMEDIATE")  # one writer at a time: concurrent requests cannot both take the last free generation
        try:
            done = db.execute("SELECT source FROM usage WHERE request_key = ?", (request_key,)).fetchone()
            if done is not None:
                db.execute("COMMIT")
                return str(done["source"])
            used = db.execute("SELECT COUNT(*) FROM usage WHERE user_id = ? AND day = ? AND source = 'free' AND refunded = 0", (user_id, today())).fetchone()[0]
            if used < int(load_plans()["free_daily"]):
                source = "free"
            else:
                credits, _ = _wallet(db, user_id)
                if credits <= 0:
                    raise LimitReached(_limit_message())
                db.execute("UPDATE wallets SET credits = credits - 1, updated_at = ? WHERE user_id = ? AND credits > 0", (time.time(), user_id))
                source = "credit"
            db.execute("INSERT INTO usage(request_key, user_id, feature, day, source, created_at) VALUES (?,?,?,?,?,?)",
                       (request_key, user_id, feature, today(), source, time.time()))  # fmt: skip
            db.execute("COMMIT")
            return source
        except BaseException:
            db.execute("ROLLBACK")
            raise


def refund(request_key: str) -> None:
    """Give back a generation whose action failed (once)."""
    with closing(_connect()) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT user_id, source, refunded FROM usage WHERE request_key = ?", (request_key,)).fetchone()
        if row is None or row["refunded"]:
            db.execute("COMMIT")
            return
        db.execute("UPDATE usage SET refunded = 1 WHERE request_key = ?", (request_key,))
        if row["source"] == "credit":
            db.execute("UPDATE wallets SET credits = credits + 1, updated_at = ? WHERE user_id = ?", (time.time(), row["user_id"]))
        db.execute("COMMIT")


def add_credits(user_id: str, credits: int, valid_days: int) -> None:
    """Credits of a paid pack: added to what is left; the validity becomes the later of the two expiry dates."""
    now = time.time()
    until = now + valid_days * 86400
    with closing(_connect()) as db:
        db.execute("BEGIN IMMEDIATE")
        current, expires = _wallet(db, user_id)
        db.execute(
            "INSERT INTO wallets(user_id, credits, expires_at, updated_at) VALUES (?,?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET credits = ?, expires_at = ?, updated_at = ?",
            (user_id, current + credits, max(until, expires), now, current + credits, max(until, expires), now),
        )
        db.execute("COMMIT")


def usage_history(user_id: str, days: int = 30) -> list[dict[str, Any]]:
    with closing(_connect()) as db:
        rows = db.execute("SELECT feature, day, source, refunded, created_at FROM usage WHERE user_id = ? ORDER BY id DESC LIMIT 200", (user_id,)).fetchall()
    return [dict(r) for r in rows]


# ----------------------------------------------------------------------------------------
# payments
# ----------------------------------------------------------------------------------------
def new_payment(user_id: str, pack_id: str, amount: int, currency: str, link_id: str, link_url: str) -> str:
    payment_id = uuid.uuid4().hex[:16]
    now = time.time()
    with closing(_connect()) as db:
        db.execute("INSERT INTO payments(id, user_id, pack_id, amount, currency, provider_link_id, link_url, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (payment_id, user_id, pack_id, amount, currency, link_id, link_url, "created", now, now))  # fmt: skip
    return payment_id


def payments_of(user_id: str) -> list[dict[str, Any]]:
    with closing(_connect()) as db:
        return [dict(r) for r in db.execute("SELECT * FROM payments WHERE user_id = ? ORDER BY created_at DESC", (user_id,)).fetchall()]


def mark_paid(link_id: str, provider_payment_id: str) -> bool:
    """Record a payment Razorpay confirmed and add its credits exactly once. Returns True when credits were added now."""
    with closing(_connect()) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM payments WHERE provider_link_id = ?", (link_id,)).fetchone()
        if row is None or row["credited"]:
            db.execute("COMMIT")
            return False
        db.execute("UPDATE payments SET status = 'paid', credited = 1, provider_payment_id = ?, updated_at = ? WHERE provider_link_id = ?",
                   (provider_payment_id or None, time.time(), link_id))  # fmt: skip
        db.execute("COMMIT")
    item = pack(row["pack_id"]) or next((p for p in load_plans()["packs"] if p["id"] == row["pack_id"]), None)
    if item is None:
        return False
    add_credits(row["user_id"], int(item["credits"]), int(item.get("valid_days", 365)))
    audit("razorpay", "payment.credited", {"payment": row["id"], "pack": row["pack_id"], "amount": row["amount"]})
    return True


def mark_status(link_id: str, status: str) -> None:
    with closing(_connect()) as db:
        db.execute("UPDATE payments SET status = ?, updated_at = ? WHERE provider_link_id = ? AND credited = 0", (status, time.time(), link_id))


# ----------------------------------------------------------------------------------------
# admin numbers
# ----------------------------------------------------------------------------------------
def admin_summary(since: float = 0.0) -> dict[str, Any]:
    with closing(_connect()) as db:
        users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0] if db.execute("SELECT name FROM sqlite_master WHERE name='users'").fetchone() else 0
        paid = db.execute("SELECT COUNT(*), COALESCE(SUM(amount),0) FROM payments WHERE status = 'paid' AND created_at >= ?", (since,)).fetchone()
        open_ = db.execute("SELECT COUNT(*) FROM payments WHERE status NOT IN ('paid') AND created_at >= ?", (since,)).fetchone()[0]
        buyers = db.execute("SELECT COUNT(DISTINCT user_id) FROM payments WHERE status = 'paid'").fetchone()[0]
        active = db.execute("SELECT COUNT(DISTINCT user_id) FROM usage WHERE created_at >= ?", (time.time() - 30 * 86400,)).fetchone()[0]
        by_feature = {r[0]: r[1] for r in db.execute("SELECT feature, COUNT(*) FROM usage WHERE refunded = 0 AND created_at >= ? GROUP BY feature", (since,)).fetchall()}
        by_pack = {r[0]: (r[1], r[2]) for r in db.execute("SELECT pack_id, COUNT(*), SUM(amount) FROM payments WHERE status='paid' AND created_at >= ? GROUP BY pack_id", (since,)).fetchall()}
        rows = [dict(r) for r in db.execute("SELECT id, user_id, pack_id, amount, currency, status, provider_payment_id, created_at FROM payments WHERE created_at >= ? ORDER BY created_at DESC", (since,)).fetchall()]
    return {"users": users, "active_30d": active, "paying_users": buyers, "payments": paid[0], "gross": paid[1], "unpaid_links": open_,
            "by_feature": by_feature, "by_pack": by_pack, "rows": rows}  # fmt: skip


__all__ = ["AI_JOB_KINDS", "Allowance", "LimitReached", "add_credits", "allowance", "charge", "check", "load_plans", "mark_paid", "pack", "refund"]
