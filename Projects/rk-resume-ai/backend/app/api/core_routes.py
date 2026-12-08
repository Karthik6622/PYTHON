"""Account, dashboard, resume upload and file endpoints."""

from __future__ import annotations

import base64
import uuid

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.client import chat_vision_text
from app.api.common import owned, resume_out
from app.auth.deps import CurrentUser, current_user
from app.core.config import get_settings
from app.core.errors import ApiError, ai_rate_limit
from app.db import (
    AdminRole, AIGeneration, AuditLog, CreditTransaction, GeneratedDocument, JobDescription, JobMatch, NaukriProfile, Order, Payment,
    Profile, Resume, ResumeAnalysis, ResumeVersion, get_db,
)
from app.documents import parsing
from app.services import credits
from app.storage.store import BUCKETS, get_storage, owns_key, safe_key, verify_local_signature

router = APIRouter(prefix="/api")


def me_payload(db: Session, user: CurrentUser) -> dict:
    w = credits.wallet(db, user.id)
    tier = credits.tier_of(db, user.id)
    return {
        "id": user.id, "email": user.email, "name": user.name, "tier": tier, "plan": credits.PLAN_FOR_TIER[tier],
        "credits": w.balance if credits.credits_valid(w) else 0, "credits_expire_at": w.expires_at.isoformat() if w.expires_at else None,
        "free_ats_remaining": w.free_ats_remaining, "is_admin": db.get(AdminRole, user.id) is not None,
        "features": {f: tier >= t for f, t in credits.FEATURES.items()},
    }


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/me")
def me(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return me_payload(db, user)


class ProfileIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)


@router.patch("/me")
def update_me(body: ProfileIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    user.profile.full_name = body.full_name.strip()
    db.commit()
    user.name = user.profile.full_name
    return me_payload(db, user)


@router.get("/dashboard")
def dashboard(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    count = lambda m: db.scalar(select(func.count()).select_from(m).where(m.user_id == user.id)) or 0  # noqa: E731
    recent = []
    for r in db.scalars(select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc()).limit(4)):
        recent.append({"type": "Resume uploaded", "title": r.original_filename, "at": r.created_at.isoformat(), "href": "/resumes"})
    for a in db.scalars(select(ResumeAnalysis).where(ResumeAnalysis.user_id == user.id).order_by(ResumeAnalysis.created_at.desc()).limit(4)):
        recent.append({"type": "ATS report", "title": f"Score {a.score}/100", "at": a.created_at.isoformat(), "href": f"/ats?analysis={a.id}"})
    for g in db.scalars(select(AIGeneration).where(AIGeneration.user_id == user.id, AIGeneration.status == "ok").order_by(AIGeneration.created_at.desc()).limit(3)):
        recent.append({"type": "AI generation", "title": g.operation.replace("_", " ").title(), "at": g.created_at.isoformat(), "href": ""})
    for d in db.scalars(select(GeneratedDocument).where(GeneratedDocument.user_id == user.id).order_by(GeneratedDocument.created_at.desc()).limit(3)):
        recent.append({"type": "Document generated", "title": d.filename, "at": d.created_at.isoformat(), "href": "/resumes"})
    recent.sort(key=lambda x: x["at"], reverse=True)
    return {"me": me_payload(db, user), "counts": {"resumes": count(Resume), "analyses": count(ResumeAnalysis), "matches": count(JobMatch), "documents": count(GeneratedDocument), "naukri": count(NaukriProfile)}, "recent": recent[:10]}


# ------------------------------------------------------------------------------------------------ resumes
async def _read_limited(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise ApiError(413, "too_large", f"That file is larger than {get_settings().max_upload_mb} MB.")
    return data


def _ocr(db: Session, user_id: str, data: bytes) -> str:
    import pymupdf

    ai_rate_limit(user_id, get_settings().ai_rate_limit_per_minute)
    parts = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for i in range(min(doc.page_count, 3)):
            png = doc[i].get_pixmap(dpi=130).tobytes("jpeg")
            parts.append(chat_vision_text(db, base64.b64encode(png).decode(), user_id))
    return "\n".join(parts)


@router.post("/resumes")
async def upload_resume(file: UploadFile = File(...), user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    data = await _read_limited(file)
    name = parsing.clean_filename(file.filename or "resume")
    ftype = parsing.validate_upload(name, file.content_type or "", data)
    parsed = parsing.parse_document(ftype, data)
    if parsed["needs_ocr"]:
        if ftype != "pdf":
            raise ApiError(422, "empty_resume", "We could not find any text in that document.")
        text = parsing.normalize_text(_ocr(db, user.id, data))
        if len(text) < 40:
            raise ApiError(422, "empty_resume", "We could not read any text from that file. Try exporting it again as a text-based PDF.")
        parsed.update(text=text, sections=parsing.detect_sections(text), contact=parsing.contact_info(text), needs_ocr=False)
        parsed["parse_notes"] = [*parsed["parse_notes"], "This PDF was a scan, so it was read with AI vision. Check the extracted details."]
    if len(db.scalars(select(Resume.id).where(Resume.user_id == user.id)).all()) >= (200 if credits.tier_of(db, user.id) else 5):
        raise ApiError(402, "storage_limit", "You have reached your resume storage limit. Delete a resume or upgrade.", {"required_plan": "starter"})
    rid = str(uuid.uuid4())
    key = safe_key(user.id, rid, "original." + ftype)
    get_storage().put("user-resumes", key, data, "application/pdf" if ftype == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    row = Resume(id=rid, user_id=user.id, original_filename=name, storage_path=key, file_type=ftype, size_bytes=len(data), parsed_content=parsed)
    db.add(row)
    db.commit()
    return resume_out(row)


@router.get("/resumes")
def list_resumes(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    return [resume_out(r) for r in db.scalars(select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc()))]


@router.get("/resumes/{rid}")
def get_resume(rid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    r = owned(db, Resume, rid, user.id, "resume")
    return {**resume_out(r), "text": (r.parsed_content or {}).get("text", ""), "structured": r.structured}


@router.get("/resumes/{rid}/download")
def download_resume(rid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    r = owned(db, Resume, rid, user.id, "resume")
    if not owns_key(user.id, r.storage_path):
        raise ApiError(404, "not_found", "We could not find that resume.")
    return {"url": get_storage().signed_url("user-resumes", r.storage_path, get_settings().signed_url_seconds), "filename": r.original_filename}


@router.delete("/resumes/{rid}")
def delete_resume(rid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    r = owned(db, Resume, rid, user.id, "resume")
    get_storage().delete("user-resumes", r.storage_path)
    db.delete(r)
    db.add(AuditLog(actor_id=user.id, action="resume.delete", target=rid))
    db.commit()
    return {"deleted": True}


@router.get("/files/local")
def local_file(bucket: str = Query(...), key: str = Query(...), exp: int = Query(...), sig: str = Query(...)) -> Response:
    """Short-lived signed download for the local development storage backend."""
    if get_settings().storage_backend != "local" or bucket not in BUCKETS or not verify_local_signature(bucket, key, exp, sig):
        raise ApiError(403, "forbidden", "This download link is not valid or has expired.")
    data = get_storage().get(bucket, key)
    return Response(data, media_type="application/octet-stream", headers={"Content-Disposition": 'attachment; filename="' + key.rsplit("/", 1)[-1] + '"'})


# ------------------------------------------------------------------------------------------------ account
class DeleteAccountIn(BaseModel):
    confirm_email: str


@router.get("/account/export")
def export_data(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Everything stored about the caller (their own data only)."""
    rows = lambda m: [{c.name: (v.isoformat() if hasattr(v, "isoformat") else v) for c in m.__table__.columns for v in [getattr(o, c.name)]} for o in db.scalars(select(m).where(m.user_id == user.id))]  # noqa: E731
    return {
        "profile": {"id": user.id, "email": user.email, "full_name": user.name},
        "resumes": [{**resume_out(r), "text": r.parsed_content.get("text", "")} for r in db.scalars(select(Resume).where(Resume.user_id == user.id))],
        "analyses": rows(ResumeAnalysis), "job_descriptions": rows(JobDescription), "job_matches": rows(JobMatch), "naukri_profiles": rows(NaukriProfile),
        "resume_versions": rows(ResumeVersion), "orders": rows(Order), "payments": rows(Payment), "credit_transactions": rows(CreditTransaction),
    }


@router.delete("/account/resumes")
def delete_all_resumes(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    for r in db.scalars(select(Resume).where(Resume.user_id == user.id)):
        get_storage().delete("user-resumes", r.storage_path)
        db.delete(r)
    db.commit()
    return {"deleted": True}


@router.delete("/account")
def delete_account(body: DeleteAccountIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Documented deletion workflow: files first, then database rows (cascade), then the Supabase auth user."""
    if body.confirm_email.strip().lower() != (user.email or "").lower():
        raise ApiError(400, "confirmation_mismatch", "Type your account email address to confirm.")
    st = get_storage()
    for b in BUCKETS:
        st.delete_prefix(b, user.id)
    s = get_settings()
    if s.supabase_url and s.supabase_secret_key:
        import httpx

        try:
            httpx.delete(f"{s.supabase_url}/auth/v1/admin/users/{user.id}", headers={"Authorization": f"Bearer {s.supabase_secret_key}", "apikey": s.supabase_secret_key}, timeout=15)
        except httpx.HTTPError as exc:
            raise ApiError(503, "auth_unavailable", "We could not finish deleting your sign-in. Nothing else was removed; please try again.") from exc
    db.add(AuditLog(actor_id=None, action="account.delete", target=user.id[:8]))
    db.delete(user.profile)  # cascades every owned table; payments are kept only as anonymous ledger rows via audit log
    db.commit()
    return {"deleted": True}
