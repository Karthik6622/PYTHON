"""Database engine and the ORM models. Column types work on PostgreSQL (Supabase) and on SQLite (tests)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


def uid() -> str:
    return str(uuid.uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Stamped:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


def _owner() -> Mapped[str]:
    return mapped_column(String(36), index=True)


class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # = Supabase auth user id
    email: Mapped[str] = mapped_column(String(320), default="")
    full_name: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | suspended | deleted
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Resume(Stamped, Base):
    __tablename__ = "resumes"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    original_filename: Mapped[str] = mapped_column(String(200))
    storage_path: Mapped[str] = mapped_column(String(400))
    file_type: Mapped[str] = mapped_column(String(10))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    parsed_content: Mapped[dict] = mapped_column(JSON, default=dict)  # {"text":..., "sections":{...}, "pages":n, "parse_notes":[...]}
    structured: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # AI-extracted structured resume (cached)
    source: Mapped[str] = mapped_column(String(20), default="upload")  # upload | builder


class ResumeVersion(Stamped, Base):
    __tablename__ = "resume_versions"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(160), default="Untitled resume")
    template: Mapped[str] = mapped_column(String(40), default="classic_ats")
    content: Mapped[dict] = mapped_column(JSON, default=dict)  # structured resume
    kind: Mapped[str] = mapped_column(String(20), default="draft")  # draft | optimized | builder
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    history: Mapped[list] = mapped_column(JSON, default=list)  # previous contents (Premium plan: version history)


class ResumeAnalysis(Stamped, Base):
    __tablename__ = "resume_analyses"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[str] = mapped_column(String(36), ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(12), default="basic")  # basic | detailed
    score: Mapped[int] = mapped_column(Integer)
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    recommendations: Mapped[dict] = mapped_column(JSON, default=dict)
    job_description_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class JobDescription(Stamped, Base):
    __tablename__ = "job_descriptions"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(160), default="")
    text: Mapped[str] = mapped_column(Text)
    requirements: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # AI-extracted, cached


class JobMatch(Stamped, Base):
    __tablename__ = "job_matches"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[str] = mapped_column(String(36), ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    job_description_id: Mapped[str] = mapped_column(String(36), ForeignKey("job_descriptions.id", ondelete="CASCADE"), index=True)
    score: Mapped[int] = mapped_column(Integer)
    result: Mapped[dict] = mapped_column(JSON, default=dict)


class NaukriProfile(Stamped, Base):
    __tablename__ = "naukri_profiles"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[str] = mapped_column(String(36), ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    options: Mapped[dict] = mapped_column(JSON, default=dict)
    sections: Mapped[dict] = mapped_column(JSON, default=dict)


class GeneratedDocument(Stamped, Base):
    __tablename__ = "generated_documents"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # resume_pdf | resume_docx | ats_report | naukri_txt
    filename: Mapped[str] = mapped_column(String(200))
    storage_path: Mapped[str] = mapped_column(String(400))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    source_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class AIGeneration(Stamped, Base):
    __tablename__ = "ai_generations"
    user_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    operation: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(120), default="")
    prompt_version: Mapped[str] = mapped_column(String(20), default="")
    status: Mapped[str] = mapped_column(String(12), default="ok")  # ok | failed
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(String(300), default="")


class PricingPlan(Base):
    __tablename__ = "pricing_plans"
    id: Mapped[str] = mapped_column(String(30), primary_key=True)  # free | starter | professional | premium
    name: Mapped[str] = mapped_column(String(60))
    price_inr: Mapped[int] = mapped_column(Integer, default=0)  # whole rupees
    credits: Mapped[int] = mapped_column(Integer, default=0)
    tier: Mapped[int] = mapped_column(Integer, default=0)
    features: Mapped[list] = mapped_column(JSON, default=list)
    expiry_days: Mapped[int] = mapped_column(Integer, default=365)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Order(Stamped, Base):
    __tablename__ = "orders"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[str] = mapped_column(String(30), ForeignKey("pricing_plans.id"))
    razorpay_order_id: Mapped[str] = mapped_column(String(80), unique=True)
    amount_paise: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    credits: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(24), default="created")


class Payment(Stamped, Base):
    __tablename__ = "payments"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[str] = mapped_column(String(36), ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    razorpay_payment_id: Mapped[str] = mapped_column(String(80), unique=True)
    amount_paise: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    method: Mapped[str] = mapped_column(String(30), default="")
    status: Mapped[str] = mapped_column(String(24), default="pending")  # created|pending|paid|failed|refunded|partially_refunded
    refunded_paise: Mapped[int] = mapped_column(Integer, default=0)


class CreditWallet(Base):
    __tablename__ = "credit_wallets"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    balance: Mapped[int] = mapped_column(Integer, default=0)
    free_ats_remaining: Mapped[int] = mapped_column(Integer, default=2)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class CreditTransaction(Stamped, Base):
    __tablename__ = "credit_transactions"
    __table_args__ = (UniqueConstraint("user_id", "operation_type", "reference_id", name="uq_credit_ref"), Index("ix_credit_user_created", "user_id", "created_at"))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    operation_type: Mapped[str] = mapped_column(String(30))  # purchase | spend | restore | refund | free_ats
    credit_change: Mapped[int] = mapped_column(Integer)
    reference_id: Mapped[str] = mapped_column(String(80))
    balance_after: Mapped[int] = mapped_column(Integer, default=0)


class Subscription(Stamped, Base):
    """One-time credit packages. Kept as a table so recurring billing can be added later."""

    __tablename__ = "subscriptions"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[str] = mapped_column(String(30), ForeignKey("pricing_plans.id"))
    status: Mapped[str] = mapped_column(String(20), default="active")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    order_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class UserEntitlement(Base):
    __tablename__ = "user_entitlements"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    tier: Mapped[int] = mapped_column(Integer, default=0)
    plan_id: Mapped[str] = mapped_column(String(30), default="free")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class AuditLog(Stamped, Base):
    __tablename__ = "audit_logs"
    actor_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str] = mapped_column(String(120), default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class AdminRole(Base):
    __tablename__ = "admin_roles"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(20), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    event_id: Mapped[str] = mapped_column(String(120), primary_key=True)  # idempotency key
    event_type: Mapped[str] = mapped_column(String(60))
    processed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Job(Stamped, Base):
    """Durable background job. Survives restarts: a worker resumes 'queued' and stale 'running' rows."""

    __tablename__ = "jobs"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="queued", index=True)  # queued|running|done|failed
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str] = mapped_column(String(300), default="")
    charged: Mapped[int] = mapped_column(Integer, default=0)  # credits taken for this job (restored on failure)
    attempts: Mapped[int] = mapped_column(Integer, default=0)


_engine = None
_Session: sessionmaker[Session] | None = None


def init_engine(url: str | None = None):
    """Create the engine (once). Tests call this with a SQLite URL."""
    global _engine, _Session
    url = url or get_settings().database_url
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url.endswith("sqlite://"):
            kwargs["poolclass"] = StaticPool
    _engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        @event.listens_for(_engine, "connect")
        def _fk(dbapi, _):  # noqa: ANN001
            dbapi.execute("PRAGMA foreign_keys=ON")
    _Session = sessionmaker(_engine, expire_on_commit=False)
    return _engine


def create_all() -> None:
    """Development and tests only. Production schema comes from supabase/migrations."""
    Base.metadata.create_all(get_engine())


def get_engine():
    if _engine is None:
        init_engine()
    return _engine


def session_factory() -> sessionmaker[Session]:
    if _Session is None:
        init_engine()
    return _Session  # type: ignore[return-value]


def get_db() -> Iterator[Session]:
    db = session_factory()()
    try:
        yield db
    finally:
        db.close()
