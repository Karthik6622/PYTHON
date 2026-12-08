"""Razorpay integration. The backend decides prices, verifies every signature, reconciles with Razorpay's API,
and grants credits only after confirmed payment. A frontend 'success' message never unlocks anything.
"""

from __future__ import annotations

import hashlib
import hmac
import logging

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.db import Order, Payment, PricingPlan, WebhookEvent
from app.services import credits

LOG = logging.getLogger("rk.pay")
API = "https://api.razorpay.com/v1"
_transport: httpx.BaseTransport | None = None  # tests install a MockTransport


def set_transport(t: httpx.BaseTransport | None) -> None:
    global _transport
    _transport = t


def configured() -> bool:
    s = get_settings()
    return bool(s.razorpay_key_id and s.razorpay_key_secret)


def _client() -> httpx.Client:
    s = get_settings()
    return httpx.Client(transport=_transport, auth=(s.razorpay_key_id, s.razorpay_key_secret), timeout=20)


def _call(method: str, path: str, **kw):  # noqa: ANN003, ANN202
    if not configured():
        raise ApiError(503, "payments_not_configured", "Payments are not configured on the server yet.")
    try:
        with _client() as c:
            r = c.request(method, API + path, **kw)
    except httpx.HTTPError as exc:
        raise ApiError(503, "payments_unavailable", "The payment service is temporarily unavailable. Please try again.") from exc
    if r.status_code >= 400:
        LOG.warning("razorpay %s %s -> %s", method, path, r.status_code)
        raise ApiError(502, "payments_error", "The payment service rejected the request. Please try again.")
    return r.json()


def hmac_hex(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify_checkout_signature(order_id: str, payment_id: str, signature: str) -> bool:
    secret = get_settings().razorpay_key_secret
    if not secret or not signature:
        return False
    return hmac.compare_digest(hmac_hex(secret, f"{order_id}|{payment_id}".encode()), signature)


def verify_webhook_signature(body: bytes, signature: str) -> bool:
    secret = get_settings().razorpay_webhook_secret
    if not secret or not signature:
        return False
    return hmac.compare_digest(hmac_hex(secret, body), signature)


def create_order(db: Session, user_id: str, plan_id: str) -> dict:
    """The price comes from the pricing_plans table, never from the request."""
    plan = db.get(PricingPlan, plan_id)
    if plan is None or not plan.active or plan.price_inr <= 0:
        raise ApiError(400, "invalid_plan", "That package is not available for purchase.")
    amount = plan.price_inr * 100
    data = _call("POST", "/orders", json={"amount": amount, "currency": "INR", "receipt": f"rk_{user_id[:8]}_{plan.id}", "notes": {"user_id": user_id, "plan_id": plan.id}})
    order = Order(user_id=user_id, plan_id=plan.id, razorpay_order_id=data["id"], amount_paise=amount, currency="INR", credits=plan.credits, status="created")
    db.add(order)
    db.commit()
    return {"order_id": data["id"], "amount": amount, "currency": "INR", "key_id": get_settings().razorpay_key_id, "plan": {"id": plan.id, "name": plan.name}}


def _record_payment(db: Session, order: Order, rp: dict) -> Payment:
    pay = db.scalar(select(Payment).where(Payment.razorpay_payment_id == rp["id"]))
    status = {"captured": "paid", "authorized": "pending", "failed": "failed", "refunded": "refunded", "created": "created"}.get(rp.get("status", ""), "pending")
    if pay is None:
        pay = Payment(user_id=order.user_id, order_id=order.id, razorpay_payment_id=rp["id"], amount_paise=int(rp.get("amount", 0)), currency=rp.get("currency", "INR"), method=str(rp.get("method", ""))[:30], status=status)
        db.add(pay)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            pay = db.scalar(select(Payment).where(Payment.razorpay_payment_id == rp["id"]))
    elif pay.status not in ("refunded", "partially_refunded"):
        pay.status = status
    return pay


def confirm(db: Session, user_id: str, razorpay_order_id: str, payment_id: str, signature: str) -> dict:
    """Called by the browser after Checkout. Verifies the signature AND asks Razorpay for the real payment before granting."""
    order = db.scalar(select(Order).where(Order.razorpay_order_id == razorpay_order_id))
    if order is None or order.user_id != user_id:  # unknown or someone else's order: same answer, no hint
        raise ApiError(404, "order_not_found", "We could not find that order.")
    if not verify_checkout_signature(razorpay_order_id, payment_id, signature):
        raise ApiError(400, "bad_signature", "Payment verification failed. If money was deducted, it will be reconciled automatically.")
    rp = _call("GET", f"/payments/{payment_id}")
    if rp.get("order_id") != order.razorpay_order_id or int(rp.get("amount", -1)) != order.amount_paise or rp.get("currency") != order.currency:
        raise ApiError(400, "payment_mismatch", "The payment does not match this order.")
    pay = _record_payment(db, order, rp)
    if rp.get("status") == "captured":
        granted = credits.grant_purchase(db, order, payment_id)
        return {"status": "paid", "granted": granted}
    if rp.get("status") == "failed":
        order.status = "failed"
        db.commit()
        raise ApiError(402, "payment_failed", "The payment did not go through. You have not been charged.")
    order.status = "pending"
    db.commit()
    return {"status": "pending", "granted": False}


def handle_webhook(db: Session, body: bytes, signature: str, event_id: str, payload: dict) -> dict:
    """Signature-checked, idempotent webhook processing."""
    if not verify_webhook_signature(body, signature):
        raise ApiError(400, "bad_signature", "Invalid webhook signature.")
    event_id = event_id or hashlib.sha256(body).hexdigest()
    try:
        db.add(WebhookEvent(event_id=event_id, event_type=str(payload.get("event", ""))[:60]))
        db.commit()
    except IntegrityError:
        db.rollback()
        return {"ok": True, "duplicate": True}
    event = payload.get("event", "")
    ent = (payload.get("payload") or {})
    pay_obj = (ent.get("payment") or {}).get("entity") or {}
    if event in ("payment.captured", "order.paid", "payment.authorized", "payment.failed") and pay_obj.get("order_id"):
        order = db.scalar(select(Order).where(Order.razorpay_order_id == pay_obj["order_id"]))
        if order and int(pay_obj.get("amount", -1)) == order.amount_paise:
            _record_payment(db, order, pay_obj)
            if event in ("payment.captured", "order.paid") and pay_obj.get("status") == "captured":
                credits.grant_purchase(db, order, pay_obj["id"])
            elif event == "payment.failed":
                order.status = "failed"
            db.commit()
    elif event in ("refund.processed", "refund.created", "payment.refunded"):
        ref = (ent.get("refund") or {}).get("entity") or {}
        pid = ref.get("payment_id") or pay_obj.get("id")
        pay = db.scalar(select(Payment).where(Payment.razorpay_payment_id == pid)) if pid else None
        if pay is not None:
            credits.apply_refund(db, pay, int(ref.get("amount", pay_obj.get("amount_refunded", pay.amount_paise))))
    ev = db.get(WebhookEvent, event_id)
    if ev:
        ev.processed = True
        db.commit()
    return {"ok": True}
