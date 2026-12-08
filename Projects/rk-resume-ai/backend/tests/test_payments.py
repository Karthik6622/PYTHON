"""Razorpay checkout verification, credits, entitlements, refunds and duplicate-event protection."""

from __future__ import annotations

import json

from app.db import CreditTransaction, CreditWallet, Order, Payment, UserEntitlement, session_factory
from tests.conftest import sign_checkout, sign_webhook


def _balance(uid: str) -> int:
    with session_factory()() as db:
        return db.get(CreditWallet, uid).balance


def _buy(env, person, plan="professional", status="captured"):
    o = person.post("/api/payments/order", json={"plan_id": plan})
    assert o.status_code == 200, o.text
    oid = o.json()["order_id"]
    amount = o.json()["amount"]
    pid = "pay_" + oid[-10:]
    env.rz.payments[pid] = {"id": pid, "order_id": oid, "amount": amount, "currency": "INR", "status": status, "method": "upi"}
    return oid, pid, amount


def test_plans_are_public_and_priced_by_server(env):
    r = env.client.get("/api/plans").json()
    assert [p["price_inr"] for p in r["plans"]] == [0, 49, 149, 299] and [p["credits"] for p in r["plans"]] == [0, 5, 20, 50]
    assert "not a recurring subscription" in r["policy"]["type"]


def test_order_price_comes_from_server_not_client(env, alice):
    r = alice.post("/api/payments/order", json={"plan_id": "starter", "amount": 1, "price_inr": 1})
    assert r.status_code == 200 and r.json()["amount"] == 4900
    assert alice.post("/api/payments/order", json={"plan_id": "free"}).status_code == 400
    assert alice.post("/api/payments/order", json={"plan_id": "nope"}).status_code == 400


def test_successful_payment_grants_credits_and_entitlement(env, alice):
    oid, pid, _ = _buy(env, alice)
    r = alice.post("/api/payments/confirm", json={"razorpay_order_id": oid, "razorpay_payment_id": pid, "razorpay_signature": sign_checkout(oid, pid)})
    assert r.status_code == 200 and r.json() == {"status": "paid", "granted": True}
    me = alice.get("/api/me").json()
    assert me["credits"] == 20 and me["plan"] == "professional" and me["features"]["optimize"] is True
    # confirming again never grants twice
    r2 = alice.post("/api/payments/confirm", json={"razorpay_order_id": oid, "razorpay_payment_id": pid, "razorpay_signature": sign_checkout(oid, pid)})
    assert r2.json()["granted"] is False and alice.get("/api/me").json()["credits"] == 20
    h = alice.get("/api/billing").json()
    assert h["payments"][0]["status"] == "paid" and h["payments"][0]["amount_inr"] == 149


def test_forged_signature_cannot_unlock(env, alice):
    oid, pid, _ = _buy(env, alice)
    r = alice.post("/api/payments/confirm", json={"razorpay_order_id": oid, "razorpay_payment_id": pid, "razorpay_signature": "deadbeef"})
    assert r.status_code == 400
    me = alice.get("/api/me").json()
    assert me["credits"] == 0 and me["plan"] == "free"


def test_signature_valid_but_payment_not_captured_does_not_grant(env, alice):
    oid, pid, _ = _buy(env, alice, status="failed")
    r = alice.post("/api/payments/confirm", json={"razorpay_order_id": oid, "razorpay_payment_id": pid, "razorpay_signature": sign_checkout(oid, pid)})
    assert r.status_code == 402 and alice.get("/api/me").json()["credits"] == 0
    oid2, pid2, _ = _buy(env, alice, status="authorized")
    assert alice.post("/api/payments/confirm", json={"razorpay_order_id": oid2, "razorpay_payment_id": pid2, "razorpay_signature": sign_checkout(oid2, pid2)}).json()["status"] == "pending"
    assert alice.get("/api/me").json()["credits"] == 0


def test_amount_mismatch_is_rejected(env, alice):
    oid, pid, amount = _buy(env, alice)
    env.rz.payments[pid]["amount"] = 100  # attacker pays ₹1 against a ₹149 order
    r = alice.post("/api/payments/confirm", json={"razorpay_order_id": oid, "razorpay_payment_id": pid, "razorpay_signature": sign_checkout(oid, pid)})
    assert r.status_code == 400 and alice.get("/api/me").json()["credits"] == 0


def test_cannot_confirm_someone_elses_order(env, alice, bob):
    oid, pid, _ = _buy(env, alice)
    r = bob.post("/api/payments/confirm", json={"razorpay_order_id": oid, "razorpay_payment_id": pid, "razorpay_signature": sign_checkout(oid, pid)})
    assert r.status_code == 404 and bob.get("/api/me").json()["credits"] == 0


def _event(event: str, pid: str, oid: str, amount: int, status: str = "captured") -> bytes:
    return json.dumps({"event": event, "payload": {"payment": {"entity": {"id": pid, "order_id": oid, "amount": amount, "currency": "INR", "status": status, "method": "card"}}}}).encode()


def test_webhook_requires_valid_signature(env, alice):
    oid, pid, amount = _buy(env, alice)
    body = _event("payment.captured", pid, oid, amount)
    assert env.client.post("/api/payments/webhook", content=body, headers={"X-Razorpay-Signature": "bad"}).status_code == 400
    assert env.client.post("/api/payments/webhook", content=body).status_code == 400
    assert alice.get("/api/me").json()["credits"] == 0


def test_duplicate_webhooks_and_confirm_race_grant_once(env, alice):
    oid, pid, amount = _buy(env, alice, "starter")
    body = _event("payment.captured", pid, oid, amount)
    hdr = {"X-Razorpay-Signature": sign_webhook(body), "X-Razorpay-Event-Id": "evt_1"}
    assert env.client.post("/api/payments/webhook", content=body, headers=hdr).json() == {"ok": True}
    assert env.client.post("/api/payments/webhook", content=body, headers=hdr).json()["duplicate"] is True  # same event id
    hdr2 = {"X-Razorpay-Signature": sign_webhook(body), "X-Razorpay-Event-Id": "evt_2"}  # different event id, same payment
    env.client.post("/api/payments/webhook", content=body, headers=hdr2)
    alice.post("/api/payments/confirm", json={"razorpay_order_id": oid, "razorpay_payment_id": pid, "razorpay_signature": sign_checkout(oid, pid)})
    assert _balance(alice.id) == 5
    with session_factory()() as db:
        assert db.query(CreditTransaction).filter_by(user_id=alice.id, operation_type="purchase").count() == 1


def test_webhook_with_wrong_amount_does_not_grant(env, alice):
    oid, pid, amount = _buy(env, alice)
    body = _event("payment.captured", pid, oid, 100)
    env.client.post("/api/payments/webhook", content=body, headers={"X-Razorpay-Signature": sign_webhook(body), "X-Razorpay-Event-Id": "e9"})
    assert _balance(alice.id) == 0


def test_failed_payment_webhook(env, alice):
    oid, pid, amount = _buy(env, alice, status="failed")
    body = _event("payment.failed", pid, oid, amount, "failed")
    env.client.post("/api/payments/webhook", content=body, headers={"X-Razorpay-Signature": sign_webhook(body), "X-Razorpay-Event-Id": "f1"})
    with session_factory()() as db:
        assert db.query(Payment).filter_by(razorpay_payment_id=pid).one().status == "failed"
        assert db.query(Order).filter_by(razorpay_order_id=oid).one().status == "failed"
    assert alice.get("/api/me").json()["credits"] == 0


def test_refund_removes_credits_and_entitlement(env, alice):
    oid, pid, amount = _buy(env, alice)
    alice.post("/api/payments/confirm", json={"razorpay_order_id": oid, "razorpay_payment_id": pid, "razorpay_signature": sign_checkout(oid, pid)})
    assert alice.get("/api/me").json()["plan"] == "professional"
    body = json.dumps({"event": "refund.processed", "payload": {"refund": {"entity": {"id": "rfnd_1", "payment_id": pid, "amount": amount}}}}).encode()
    hdr = {"X-Razorpay-Signature": sign_webhook(body), "X-Razorpay-Event-Id": "r1"}
    env.client.post("/api/payments/webhook", content=body, headers=hdr)
    env.client.post("/api/payments/webhook", content=body, headers={**hdr, "X-Razorpay-Event-Id": "r2"})  # replayed refund
    me = alice.get("/api/me").json()
    assert me["credits"] == 0 and me["plan"] == "free"
    assert alice.get("/api/billing").json()["payments"][0]["status"] == "refunded"


def test_partial_refund_keeps_plan(env, alice):
    oid, pid, amount = _buy(env, alice)
    alice.post("/api/payments/confirm", json={"razorpay_order_id": oid, "razorpay_payment_id": pid, "razorpay_signature": sign_checkout(oid, pid)})
    body = json.dumps({"event": "refund.processed", "payload": {"refund": {"entity": {"id": "rfnd_2", "payment_id": pid, "amount": 1000}}}}).encode()
    env.client.post("/api/payments/webhook", content=body, headers={"X-Razorpay-Signature": sign_webhook(body), "X-Razorpay-Event-Id": "p1"})
    assert alice.get("/api/billing").json()["payments"][0]["status"] == "partially_refunded" and alice.get("/api/me").json()["credits"] == 20


# ------------------------------------------------------------------------------------------------ entitlements & credits
def test_premium_endpoints_reject_free_users(env, alice):
    rid = alice.upload().json()["id"]
    for path, body in (("/api/jobs/optimize", {"resume_id": rid}), ("/api/jobs/naukri", {"resume_id": rid}), ("/api/jobs/match", {"resume_id": rid, "job_description": "x" * 60}), ("/api/writing", {"text": "hello world"})):
        r = alice.post(path, json=body)
        assert r.status_code == 402 and r.json()["error"]["code"] == "upgrade_required", path
    v = alice.post("/api/versions", json={"title": "t", "content": {"name": "A", "summary": "hi"}}).json()
    assert alice.post("/api/documents", json={"version_id": v["id"], "format": "pdf"}).status_code == 402
    assert alice.post("/api/jobs/ats", json={"resume_id": rid, "job_description": "needs python " * 10}).status_code == 402


def test_user_b_free_cannot_use_user_a_purchase(env, alice, bob):
    alice.upgrade("professional", 20)
    rid = bob.upload().json()["id"]
    assert bob.post("/api/jobs/optimize", json={"resume_id": rid}).status_code == 402
    assert alice.get("/api/me").json()["credits"] == 20 and bob.get("/api/me").json()["credits"] == 0


def test_free_plan_has_two_basic_analyses(env, alice):
    rid = alice.upload().json()["id"]
    for _ in range(2):
        r = alice.post("/api/jobs/ats", json={"resume_id": rid})
        assert r.status_code == 200 and r.json()["status"] == "done"
    r = alice.post("/api/jobs/ats", json={"resume_id": rid})
    assert r.status_code == 402 and r.json()["error"]["code"] == "free_limit_reached"
    assert alice.get("/api/me").json()["free_ats_remaining"] == 0


def test_credit_deduction_and_never_negative(env, alice):
    alice.upgrade("starter", 2)
    rid = alice.upload().json()["id"]
    jd = "We need a QA automation engineer with Playwright, Python, Kubernetes and strong API testing experience."
    assert alice.post("/api/jobs/match", json={"resume_id": rid, "job_description": jd}).status_code == 200
    assert alice.post("/api/jobs/match", json={"resume_id": rid, "job_description": jd}).status_code == 200
    r = alice.post("/api/jobs/match", json={"resume_id": rid, "job_description": jd})
    assert r.status_code == 402 and r.json()["error"]["code"] == "insufficient_credits"
    assert _balance(alice.id) == 0


def test_credits_restored_when_ai_fails(env, alice):
    alice.upgrade("professional", 3)
    rid = alice.upload().json()["id"]
    env.ai.fail = True
    r = alice.post("/api/jobs/optimize", json={"resume_id": rid})
    assert r.status_code == 200 and r.json()["status"] == "failed" and "credit" in r.json()["error"].lower()
    assert _balance(alice.id) == 3
    with session_factory()() as db:
        types = [t.operation_type for t in db.query(CreditTransaction).filter_by(user_id=alice.id)]
    assert types.count("spend") == 1 and types.count("restore") == 1


def test_free_analysis_restored_on_ai_failure(env, alice):
    rid = alice.upload().json()["id"]
    env.ai.fail = True
    assert alice.post("/api/jobs/ats", json={"resume_id": rid}).json()["status"] == "failed"
    assert alice.get("/api/me").json()["free_ats_remaining"] == 2


def test_spend_is_idempotent_per_reference(env, alice):
    from app.services import credits

    alice.upgrade("starter", 5)
    with session_factory()() as db:
        credits.spend(db, alice.id, "job_match", "ref-1")
        credits.spend(db, alice.id, "job_match", "ref-1")
    assert _balance(alice.id) == 4


def test_expired_credits_are_refused(env, alice):
    from datetime import timedelta

    from app.db import now

    alice.upgrade("starter", 5)
    with session_factory()() as db:
        db.get(CreditWallet, alice.id).expires_at = now() - timedelta(days=1)
        db.commit()
    rid = alice.upload().json()["id"]
    r = alice.post("/api/jobs/match", json={"resume_id": rid, "job_description": "QA engineer with Playwright and Python experience needed for a large team."})
    assert r.status_code == 402 and r.json()["error"]["code"] == "credits_expired"


def test_payments_not_configured_message(env, alice):
    env.settings.razorpay_key_id = ""
    r = alice.post("/api/payments/order", json={"plan_id": "starter"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "payments_not_configured"
