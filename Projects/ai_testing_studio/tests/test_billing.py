"""Usage limits and payments: atomic counting, no double charge, refunds, credits after the free allowance, and server-side payment checks."""

from __future__ import annotations

import threading

import pytest

from ats import billing, payments


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(billing, "_db_path", lambda: tmp_path / "users.db")
    monkeypatch.setattr(billing, "plans_path", lambda: tmp_path / "plans.json")


def test_free_users_get_the_daily_allowance_and_then_are_stopped():
    for i in range(5):
        assert billing.charge("u1", "scenarios", f"k{i}") == "free"
    with pytest.raises(billing.LimitReached):
        billing.charge("u1", "scenarios", "k5")
    assert billing.allowance("u1").free_left == 0 and billing.allowance("u2").free_left == 5  # one user's usage is never another's


def test_a_retried_request_is_counted_once_and_a_failure_is_given_back():
    billing.charge("u1", "scenarios", "same")
    billing.charge("u1", "scenarios", "same")
    assert billing.allowance("u1").free_used == 1
    billing.refund("same")
    billing.refund("same")
    assert billing.allowance("u1").free_used == 0


def test_concurrent_requests_cannot_both_take_the_last_generation():
    for i in range(4):
        billing.charge("u1", "x", f"k{i}")
    results: list[str] = []

    def take(n: int) -> None:
        try:
            results.append(billing.charge("u1", "x", f"race{n}"))
        except billing.LimitReached:
            results.append("stopped")

    threads = [threading.Thread(target=take, args=(n,)) for n in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count("free") == 1 and results.count("stopped") == 7


def test_credits_are_used_after_the_free_allowance_and_refunded_as_credits():
    billing.add_credits("u1", 2, 365)
    for i in range(5):
        billing.charge("u1", "x", f"f{i}")
    assert billing.charge("u1", "x", "c1") == "credit" and billing.allowance("u1").credits == 1
    billing.refund("c1")
    assert billing.allowance("u1").credits == 2


def test_only_a_link_razorpay_reports_as_paid_adds_credits_once(monkeypatch):
    monkeypatch.setattr(payments, "keys", lambda: ("rzp_test_x", "secret"))
    billing.new_payment("u1", "starter", 49, "INR", "plink_1", "https://rzp.io/x")
    answers = {"status": "created", "amount": 4900, "amount_paid": 0, "notes": {"user_id": "u1"}}
    monkeypatch.setattr(payments, "_call", lambda method, path, **kw: answers)
    assert payments.refresh("u1") == 0 and billing.allowance("u1").credits == 0  # not paid yet: nothing, whatever the browser says
    answers.update(status="paid", amount_paid=4900, payments=[{"payment_id": "pay_1", "status": "captured"}])
    assert payments.refresh("u1") == 1 and billing.allowance("u1").credits == 5
    assert payments.refresh("u1") == 0 and billing.allowance("u1").credits == 5  # checked again: credited exactly once


def test_a_paid_link_of_another_user_is_never_credited(monkeypatch):
    monkeypatch.setattr(payments, "keys", lambda: ("rzp_test_x", "secret"))
    billing.new_payment("u1", "starter", 49, "INR", "plink_2", "")
    monkeypatch.setattr(payments, "_call", lambda method, path, **kw: {"status": "paid", "amount": 4900, "amount_paid": 4900, "notes": {"user_id": "someone_else"}})
    assert payments.refresh("u1") == 0 and billing.allowance("u1").credits == 0


def test_live_keys_need_the_owners_approval(monkeypatch):
    monkeypatch.setattr(payments, "keys", lambda: ("rzp_live_x", "secret"))
    monkeypatch.setattr(payments, "_secret", lambda name: None)
    assert payments.status()[0] is False
    with pytest.raises(payments.PaymentError):
        payments.create_link({"id": "u1", "email": "a@b.c", "name": "A"}, "starter")
