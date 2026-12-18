"""Razorpay payment links: create one for a credit pack, and confirm it on the server with the secret key.

Streamlit cannot receive Razorpay webhooks, so the studio never trusts the browser: after paying, the user returns and the server asks
Razorpay (with the key id and secret, server side) for the link's status. Only a link Razorpay reports as ``paid`` adds credits, once.

Live keys (``rzp_live_...``) take real money. They are refused unless ``PAYMENTS_LIVE_APPROVED=true`` is set by the owner; test keys
(``rzp_test_...``) always work and take no money.
"""

from __future__ import annotations

from typing import Any

import httpx

from ats import billing
from ats.config import _secret

API = "https://api.razorpay.com/v1"


class PaymentError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.user_message = message


def keys() -> tuple[str, str]:
    return (_secret("RAZORPAY_KEY_ID") or "").strip(), (_secret("RAZORPAY_KEY_SECRET") or "").strip()


def status() -> tuple[bool, str]:
    """(payments can be taken, why not)."""
    key_id, secret = keys()
    if not key_id or not secret:
        return False, "Payments are not set up yet (RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET)."
    if key_id.startswith("rzp_live") and (_secret("PAYMENTS_LIVE_APPROVED") or "").lower() != "true":
        return False, "Payments are being set up and open soon."
    return True, ""


def is_test_mode() -> bool:
    return keys()[0].startswith("rzp_test")


def _call(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    key_id, secret = keys()
    try:
        response = httpx.request(method, API + path, auth=(key_id, secret), timeout=30, **kwargs)
    except httpx.HTTPError as exc:
        raise PaymentError("The payment service could not be reached. Try again in a minute.") from exc
    if response.status_code == 401:
        raise PaymentError("The payment keys were rejected. The site owner needs to check them.")
    if response.status_code >= 400:
        detail = ""
        try:
            detail = response.json().get("error", {}).get("description", "")
        except ValueError:
            pass
        raise PaymentError(f"The payment service refused the request. {detail}".strip())
    return response.json()


def create_link(user: dict[str, str], pack_id: str, return_url: str = "") -> dict[str, Any]:
    """A Razorpay payment link for one pack. The amount comes from the server's plan file, never from the browser."""
    ok, why = status()
    if not ok:
        raise PaymentError(why)
    item = billing.pack(pack_id)
    if item is None:
        raise PaymentError("That pack is not available.")
    currency = billing.load_plans().get("currency", "INR")
    body: dict[str, Any] = {
        "amount": int(item["price"]) * 100, "currency": currency, "accept_partial": False,
        "description": f"AI Testing Studio - {item['name']} pack ({item['credits']} AI generations)",
        "customer": {"name": user.get("name") or "", "email": user.get("email") or ""}, "notify": {"email": bool(user.get("email")), "sms": False},
        "reminder_enable": False, "notes": {"user_id": user["id"], "pack_id": pack_id},
    }  # fmt: skip
    if return_url:
        body["callback_url"], body["callback_method"] = return_url, "get"
    link = _call("POST", "/payment_links", json=body)
    billing.new_payment(user["id"], pack_id, int(item["price"]), currency, link["id"], link.get("short_url", ""))
    billing.audit(user["id"], "checkout.started", {"pack": pack_id})
    return link


def refresh(user_id: str) -> int:
    """Ask Razorpay for every unpaid link of this user; credit the ones that were paid. Returns how many were credited now."""
    credited = 0
    for row in billing.payments_of(user_id):
        if row["credited"] or row["status"] in ("cancelled", "expired"):
            continue
        link = _call("GET", f"/payment_links/{row['provider_link_id']}")
        notes = link.get("notes") or {}
        if notes.get("user_id") != user_id or int(link.get("amount", 0)) != int(row["amount"]) * 100:
            continue  # a link that does not belong to this user and pack is never credited
        state = link.get("status", "")
        if state == "paid" and int(link.get("amount_paid", 0)) >= int(link.get("amount", 0)):
            payment_id = next((p.get("payment_id", "") for p in link.get("payments") or [] if p.get("status") == "captured"), "")
            credited += 1 if billing.mark_paid(row["provider_link_id"], payment_id) else 0
        elif state in ("cancelled", "expired"):
            billing.mark_status(row["provider_link_id"], state)
    return credited


__all__ = ["PaymentError", "create_link", "is_test_mode", "refresh", "status"]
