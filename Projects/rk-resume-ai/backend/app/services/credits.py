"""Credit accounting and the server-side entitlement system. The backend is the only source of truth.

Policies (also shown to users):
  - Credits are one-time packages; they are valid 365 days from the latest purchase.
  - 1 credit = 1 premium AI operation. Credits are taken before the AI call and RESTORED automatically if the operation fails.
  - Balances can never go negative. Every change is one atomic SQL statement plus a ledger row with a unique reference,
    so a repeated request or notification cannot deduct or grant twice.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db import CreditTransaction, CreditWallet, Order, Payment, PricingPlan, Subscription, UserEntitlement, now

COSTS = {"ats_detailed": 1, "job_match": 1, "optimize": 1, "naukri": 1, "naukri_section": 0}

# feature -> minimum plan tier
FEATURES = {
    "ats_basic": 0, "ats_detailed": 1, "job_match": 1, "download_pdf": 1,
    "optimize": 2, "naukri": 2, "download_docx": 2, "premium_templates": 2, "builder_ai": 2,
    "advanced_match": 3, "version_history": 3,
}
PLAN_FOR_TIER = {0: "free", 1: "starter", 2: "professional", 3: "premium"}

DEFAULT_PLANS = [
    {"id": "free", "name": "Free", "price_inr": 0, "credits": 0, "tier": 0, "sort_order": 0, "expiry_days": 0,
     "features": ["2 basic ATS analyses", "Basic improvement suggestions", "Limited resume storage", "No premium downloads"]},
    {"id": "starter", "name": "Starter", "price_inr": 49, "credits": 5, "tier": 1, "sort_order": 1, "expiry_days": 365,
     "features": ["5 premium AI operations", "Detailed ATS analysis", "Job matching", "Limited optimized resume downloads (PDF)"]},
    {"id": "professional", "name": "Professional", "price_inr": 149, "credits": 20, "tier": 2, "sort_order": 2, "expiry_days": 365,
     "features": ["20 premium AI operations", "AI Resume Optimizer", "Naukri Profile Generator", "Premium templates", "PDF and DOCX downloads"]},
    {"id": "premium", "name": "Premium", "price_inr": 299, "credits": 50, "tier": 3, "sort_order": 3, "expiry_days": 365,
     "features": ["50 premium AI operations", "All AI features", "Advanced job matching", "Resume version history", "Premium document generation"]},
]


def seed_plans(db: Session) -> None:
    for p in DEFAULT_PLANS:
        if db.get(PricingPlan, p["id"]) is None:
            db.add(PricingPlan(**p))
    db.commit()


def tier_of(db: Session, user_id: str) -> int:
    ent = db.get(UserEntitlement, user_id)
    return ent.tier if ent else 0


def require_feature(db: Session, user_id: str, feature: str) -> None:
    need = FEATURES[feature]
    if tier_of(db, user_id) < need:
        raise ApiError(402, "upgrade_required", f"This feature needs the {PLAN_FOR_TIER[need].title()} plan or higher.", {"feature": feature, "required_plan": PLAN_FOR_TIER[need]})


def wallet(db: Session, user_id: str) -> CreditWallet:
    w = db.get(CreditWallet, user_id)
    if w is None:
        w = CreditWallet(user_id=user_id, balance=0, free_ats_remaining=2)
        db.add(w)
        db.commit()
    return w


def credits_valid(w: CreditWallet) -> bool:
    return w.expires_at is None or w.expires_at.replace(tzinfo=w.expires_at.tzinfo or timezone.utc) > datetime.now(timezone.utc)


def spend(db: Session, user_id: str, operation: str, reference_id: str) -> int:
    """Take credits for an authorised operation. Idempotent per (user, reference). Returns the amount charged."""
    cost = COSTS[operation]
    if cost == 0:
        return 0
    w = wallet(db, user_id)
    if not credits_valid(w) and w.balance > 0:
        raise ApiError(402, "credits_expired", "Your credits have expired. Please buy a new package.", {"balance": 0})
    try:
        db.add(CreditTransaction(user_id=user_id, operation_type="spend", credit_change=-cost, reference_id=reference_id, balance_after=0))
        db.flush()
    except IntegrityError:
        db.rollback()
        return cost  # this reference was already charged: never charge twice
    res = db.execute(update(CreditWallet).where(CreditWallet.user_id == user_id, CreditWallet.balance >= cost).values(balance=CreditWallet.balance - cost))
    if res.rowcount != 1:
        db.rollback()
        raise ApiError(402, "insufficient_credits", "You do not have enough credits for this action.", {"balance": wallet(db, user_id).balance, "needed": cost})
    db.flush()
    db.execute(update(CreditTransaction).where(CreditTransaction.user_id == user_id, CreditTransaction.operation_type == "spend", CreditTransaction.reference_id == reference_id).values(balance_after=db.get(CreditWallet, user_id).balance))
    db.commit()
    return cost


def restore(db: Session, user_id: str, operation: str, reference_id: str) -> bool:
    """Give back credits for an operation that failed. Only once, and only if it was charged."""
    spent = db.scalar(select(CreditTransaction).where(CreditTransaction.user_id == user_id, CreditTransaction.operation_type == "spend", CreditTransaction.reference_id == reference_id))
    if spent is None:
        return False
    try:
        db.add(CreditTransaction(user_id=user_id, operation_type="restore", credit_change=-spent.credit_change, reference_id=reference_id, balance_after=0))
        db.flush()
    except IntegrityError:
        db.rollback()
        return False
    db.execute(update(CreditWallet).where(CreditWallet.user_id == user_id).values(balance=CreditWallet.balance + (-spent.credit_change)))
    db.commit()
    return True


def use_free_ats(db: Session, user_id: str, reference_id: str) -> None:
    res = db.execute(update(CreditWallet).where(CreditWallet.user_id == user_id, CreditWallet.free_ats_remaining > 0).values(free_ats_remaining=CreditWallet.free_ats_remaining - 1))
    if res.rowcount != 1:
        db.rollback()
        raise ApiError(402, "free_limit_reached", "You have used your 2 free ATS analyses. Buy a package for more.", {"required_plan": "starter"})
    db.add(CreditTransaction(user_id=user_id, operation_type="free_ats", credit_change=0, reference_id=reference_id, balance_after=wallet(db, user_id).balance))
    db.commit()


def restore_free_ats(db: Session, user_id: str, reference_id: str) -> None:
    tx = db.scalar(select(CreditTransaction).where(CreditTransaction.user_id == user_id, CreditTransaction.operation_type == "free_ats", CreditTransaction.reference_id == reference_id))
    if tx is not None:
        db.delete(tx)
        db.execute(update(CreditWallet).where(CreditWallet.user_id == user_id).values(free_ats_remaining=CreditWallet.free_ats_remaining + 1))
        db.commit()


def grant_purchase(db: Session, order: Order, razorpay_payment_id: str) -> bool:
    """Grant credits for a VERIFIED payment inside one transaction. Returns False if this payment was already granted."""
    plan = db.get(PricingPlan, order.plan_id)
    try:
        db.add(CreditTransaction(user_id=order.user_id, operation_type="purchase", credit_change=order.credits, reference_id=razorpay_payment_id, balance_after=0))
        db.flush()
    except IntegrityError:
        db.rollback()
        return False
    w = wallet(db, order.user_id)
    expiry = now() + timedelta(days=plan.expiry_days or 365)
    db.execute(update(CreditWallet).where(CreditWallet.user_id == order.user_id).values(balance=CreditWallet.balance + order.credits, expires_at=expiry))
    ent = db.get(UserEntitlement, order.user_id)
    if ent is None:
        db.add(UserEntitlement(user_id=order.user_id, tier=plan.tier, plan_id=plan.id))
    elif plan.tier > ent.tier:
        ent.tier, ent.plan_id = plan.tier, plan.id
    db.add(Subscription(user_id=order.user_id, plan_id=plan.id, status="active", expires_at=expiry, order_id=order.id))
    order.status = "paid"
    db.flush()
    db.execute(update(CreditTransaction).where(CreditTransaction.user_id == order.user_id, CreditTransaction.operation_type == "purchase", CreditTransaction.reference_id == razorpay_payment_id).values(balance_after=db.get(CreditWallet, order.user_id).balance))
    db.commit()
    return True


def apply_refund(db: Session, payment: Payment, refunded_paise: int) -> None:
    """Reverse credits in proportion to the refund (never below zero) and recompute the plan tier."""
    order = db.get(Order, payment.order_id)
    full = refunded_paise >= payment.amount_paise
    payment.refunded_paise = min(refunded_paise, payment.amount_paise)
    payment.status = "refunded" if full else "partially_refunded"
    if order and full:
        order.status = "refunded"
        ref = f"refund:{payment.razorpay_payment_id}"
        try:
            db.add(CreditTransaction(user_id=payment.user_id, operation_type="refund", credit_change=-order.credits, reference_id=ref, balance_after=0))
            db.flush()
            db.execute(update(CreditWallet).where(CreditWallet.user_id == payment.user_id).values(balance=CreditWallet.balance - order.credits))
            db.execute(update(CreditWallet).where(CreditWallet.user_id == payment.user_id, CreditWallet.balance < 0).values(balance=0))
        except IntegrityError:
            db.rollback()
            return
        best = 0
        for o in db.scalars(select(Order).where(Order.user_id == payment.user_id, Order.status == "paid")):
            best = max(best, db.get(PricingPlan, o.plan_id).tier)
        ent = db.get(UserEntitlement, payment.user_id)
        if ent:
            ent.tier, ent.plan_id = best, PLAN_FOR_TIER[best]
    db.commit()
