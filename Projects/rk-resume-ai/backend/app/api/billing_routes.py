"""Pricing, checkout, payment confirmation, webhook, history, and the admin API."""

from __future__ import annotations

import json
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import CurrentUser, current_user, require_admin
from app.core.config import get_settings
from app.core.errors import ApiError
from app.db import AdminRole, AIGeneration, AuditLog, CreditTransaction, Job, Order, Payment, PricingPlan, Profile, Resume, now, get_db
from app.payments import razorpay
from app.services import credits

router = APIRouter(prefix="/api")

POLICY = {
    "type": "One-time credit packages (not a recurring subscription)",
    "expiry": "Credits are valid for 365 days from your latest purchase.",
    "refund": "If a payment is refunded, the credits from that purchase are removed. Credits for AI operations that fail are returned automatically.",
    "credit": "1 credit = 1 premium AI operation (detailed ATS analysis, job match, optimization or Naukri profile). Editing and regenerating a Naukri section is free.",
}


def plan_out(p: PricingPlan) -> dict:
    return {"id": p.id, "name": p.name, "price_inr": p.price_inr, "credits": p.credits, "tier": p.tier, "features": p.features, "expiry_days": p.expiry_days, "active": p.active}


@router.get("/plans")
def plans(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(PricingPlan).where(PricingPlan.active.is_(True)).order_by(PricingPlan.sort_order)).all()
    return {"plans": [plan_out(p) for p in rows], "policy": POLICY, "payments_enabled": razorpay.configured()}


class OrderIn(BaseModel):
    plan_id: str  # price is NEVER accepted from the client


@router.post("/payments/order")
def create_order(body: OrderIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return razorpay.create_order(db, user.id, body.plan_id)


class ConfirmIn(BaseModel):
    razorpay_order_id: str = Field(max_length=80)
    razorpay_payment_id: str = Field(max_length=80)
    razorpay_signature: str = Field(max_length=200)


@router.post("/payments/confirm")
def confirm(body: ConfirmIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return razorpay.confirm(db, user.id, body.razorpay_order_id, body.razorpay_payment_id, body.razorpay_signature)


@router.post("/payments/webhook")
async def webhook(request: Request, x_razorpay_signature: str | None = Header(default=None), x_razorpay_event_id: str | None = Header(default=None), db: Session = Depends(get_db)) -> dict:
    body = await request.body()
    try:
        payload = json.loads(body or b"{}")
    except ValueError as exc:
        raise ApiError(400, "bad_request", "Invalid payload.") from exc
    return razorpay.handle_webhook(db, body, x_razorpay_signature or "", x_razorpay_event_id or "", payload)


@router.get("/billing")
def billing(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    pays = db.scalars(select(Payment).where(Payment.user_id == user.id).order_by(Payment.created_at.desc()).limit(50)).all()
    orders = {o.id: o for o in db.scalars(select(Order).where(Order.user_id == user.id))}
    tx = db.scalars(select(CreditTransaction).where(CreditTransaction.user_id == user.id).order_by(CreditTransaction.created_at.desc()).limit(60)).all()
    return {
        "payments": [{"id": p.id, "payment_id": p.razorpay_payment_id, "amount_inr": p.amount_paise / 100, "currency": p.currency, "status": p.status, "method": p.method, "plan": orders[p.order_id].plan_id if p.order_id in orders else "", "created_at": p.created_at.isoformat()} for p in pays],
        "credit_history": [{"type": t.operation_type, "change": t.credit_change, "balance_after": t.balance_after, "created_at": t.created_at.isoformat()} for t in tx],
        "policy": POLICY,
    }


# ------------------------------------------------------------------------------------------------ admin
def _audit(db: Session, admin: CurrentUser, action: str, target: str = "", detail: dict | None = None) -> None:
    db.add(AuditLog(actor_id=admin.id, action=action, target=target[:120], detail=detail or {}))
    db.commit()


@router.get("/admin/overview")
def admin_overview(admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    day = now() - timedelta(days=30)
    paid = db.scalar(select(func.coalesce(func.sum(Payment.amount_paise - Payment.refunded_paise), 0)).where(Payment.status.in_(["paid", "partially_refunded"]))) or 0
    ai = db.execute(select(func.count(), func.coalesce(func.sum(AIGeneration.cost_usd), 0), func.coalesce(func.sum(AIGeneration.prompt_tokens + AIGeneration.completion_tokens), 0)).where(AIGeneration.created_at >= day)).one()
    by_model = db.execute(select(AIGeneration.model, func.count(), func.coalesce(func.sum(AIGeneration.cost_usd), 0)).group_by(AIGeneration.model)).all()
    by_plan = db.execute(select(Order.plan_id, func.count()).where(Order.status == "paid").group_by(Order.plan_id)).all()
    _audit(db, admin, "admin.view_overview")
    return {
        "users": db.scalar(select(func.count()).select_from(Profile)) or 0,
        "active_users_30d": db.scalar(select(func.count(func.distinct(AIGeneration.user_id))).where(AIGeneration.created_at >= day)) or 0,
        "payments_total": db.scalar(select(func.count()).select_from(Payment).where(Payment.status.in_(["paid", "partially_refunded", "refunded"]))) or 0,
        "payment_failures": db.scalar(select(func.count()).select_from(Payment).where(Payment.status == "failed")) or 0,
        "revenue_inr": paid / 100,
        "ai": {"requests_30d": ai[0], "cost_usd_30d": float(ai[1]), "tokens_30d": int(ai[2]), "failed_30d": db.scalar(select(func.count()).select_from(AIGeneration).where(AIGeneration.status == "failed", AIGeneration.created_at >= day)) or 0},
        "by_model": [{"model": m or "(none)", "requests": c, "cost_usd": float(s)} for m, c, s in by_model],
        "plan_sales": [{"plan": p, "orders": c} for p, c in by_plan],
        "jobs": {"queued": db.scalar(select(func.count()).select_from(Job).where(Job.status == "queued")) or 0, "failed": db.scalar(select(func.count()).select_from(Job).where(Job.status == "failed")) or 0},
    }


@router.get("/admin/health")
def admin_health(admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    s = get_settings()
    db.execute(select(1))
    return {"database": "ok", "ai_configured": bool(s.ai_api_key), "payments_configured": razorpay.configured(), "storage_backend": s.storage_backend, "auth_configured": bool(s.supabase_url), "environment": s.app_env}


@router.get("/admin/plans")
def admin_plans(admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    return [plan_out(p) for p in db.scalars(select(PricingPlan).order_by(PricingPlan.sort_order))]


class PlanIn(BaseModel):
    name: str | None = Field(default=None, max_length=60)
    price_inr: int | None = Field(default=None, ge=0, le=100000)
    credits: int | None = Field(default=None, ge=0, le=100000)
    active: bool | None = None
    features: list[str] | None = None


@router.patch("/admin/plans/{plan_id}")
def admin_update_plan(plan_id: str, body: PlanIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    p = db.get(PricingPlan, plan_id)
    if p is None:
        raise ApiError(404, "not_found", "That plan does not exist.")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(p, k, v)
    _audit(db, admin, "admin.update_plan", plan_id, changes)
    return plan_out(p)


@router.get("/admin/audit")
def admin_audit(admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    return [{"id": a.id, "actor": a.actor_id, "action": a.action, "target": a.target, "detail": a.detail, "created_at": a.created_at.isoformat()} for a in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(150))]


@router.get("/admin/failures")
def admin_failures(admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    ai = db.scalars(select(AIGeneration).where(AIGeneration.status == "failed").order_by(AIGeneration.created_at.desc()).limit(40)).all()
    pay = db.scalars(select(Payment).where(Payment.status == "failed").order_by(Payment.created_at.desc()).limit(40)).all()
    return {"ai": [{"operation": a.operation, "model": a.model, "error": a.error, "at": a.created_at.isoformat()} for a in ai], "payments": [{"payment_id": p.razorpay_payment_id, "amount_inr": p.amount_paise / 100, "at": p.created_at.isoformat()} for p in pay]}
