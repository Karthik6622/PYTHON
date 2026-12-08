"""AI features: ATS analysis, job matching, optimizer, Naukri generator, builder versions, writing help, document export.

Every endpoint verifies: authentication -> account status -> feature entitlement -> credits -> resource ownership.
"""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.schemas import StructuredResume
from app.ai.services import NAUKRI_SECTIONS, NaukriGenerationService, ResumeWritingService
from app.api.common import owned
from app.auth.deps import CurrentUser, current_user
from app.core.config import get_settings
from app.core.errors import ApiError, ai_rate_limit
from app.db import GeneratedDocument, Job, JobDescription, JobMatch, NaukriProfile, Resume, ResumeAnalysis, ResumeVersion, get_db
from app.documents import generate
from app.services import credits, jobs
from app.storage.store import get_storage, safe_key

router = APIRouter(prefix="/api")


def _gate_ai(user: CurrentUser) -> None:
    ai_rate_limit(user.id, get_settings().ai_rate_limit_per_minute)


def _charge_and_enqueue(db: Session, user: CurrentUser, kind: str, payload: dict, operation: str) -> dict:
    job_id = str(uuid.uuid4())
    charged = credits.spend(db, user.id, operation, job_id)
    try:
        job = jobs.enqueue(db, user.id, kind, payload, charged, job_id)
    except Exception:
        credits.restore(db, user.id, operation, job_id)
        raise
    return jobs.public(job)


def _save_jd(db: Session, user_id: str, text: str, title: str) -> JobDescription:
    jd = JobDescription(user_id=user_id, title=title.strip()[:160], text=text.strip()[:20000])
    db.add(jd)
    db.commit()
    return jd


class AtsIn(BaseModel):
    resume_id: str
    job_description: str = Field(default="", max_length=20000)
    job_title: str = Field(default="", max_length=160)


@router.post("/jobs/ats")
def start_ats(body: AtsIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    _gate_ai(user)
    owned(db, Resume, body.resume_id, user.id, "resume")
    tier = credits.tier_of(db, user.id)
    jd = body.job_description.strip()
    if jd:
        credits.require_feature(db, user.id, "ats_detailed")
    payload: dict = {"resume_id": body.resume_id}
    if tier == 0:
        job_id = str(uuid.uuid4())
        credits.use_free_ats(db, user.id, job_id)  # raises 402 when the 2 free analyses are used
        payload.update(mode="basic", free_ats=True)
        try:
            return jobs.public(jobs.enqueue(db, user.id, "ats", payload, 0, job_id))
        except Exception:
            credits.restore_free_ats(db, user.id, job_id)
            raise
    payload["mode"] = "detailed"
    if jd:
        payload["jd_id"] = _save_jd(db, user.id, jd, body.job_title).id
    return _charge_and_enqueue(db, user, "ats", payload, "ats_detailed")


class MatchIn(BaseModel):
    resume_id: str
    job_description: str = Field(min_length=40, max_length=20000)
    job_title: str = Field(default="", max_length=160)


@router.post("/jobs/match")
def start_match(body: MatchIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    credits.require_feature(db, user.id, "job_match")
    _gate_ai(user)
    owned(db, Resume, body.resume_id, user.id, "resume")
    jd = _save_jd(db, user.id, body.job_description, body.job_title)
    return _charge_and_enqueue(db, user, "match", {"resume_id": body.resume_id, "jd_id": jd.id}, "job_match")


class OptimizeIn(BaseModel):
    resume_id: str
    job_description: str = Field(default="", max_length=20000)
    job_title: str = Field(default="", max_length=160)
    template: str = "classic_ats"
    confirmed_facts: list[str] = Field(default_factory=list, max_length=20)


@router.post("/jobs/optimize")
def start_optimize(body: OptimizeIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    credits.require_feature(db, user.id, "optimize")
    _gate_ai(user)
    owned(db, Resume, body.resume_id, user.id, "resume")
    if body.template not in generate.TEMPLATES:
        raise ApiError(400, "invalid_template", "That template does not exist.")
    payload = {"resume_id": body.resume_id, "template": body.template, "target_title": body.job_title.strip(), "confirmed": [c.strip()[:300] for c in body.confirmed_facts if c.strip()]}
    if body.job_description.strip():
        payload["jd_id"] = _save_jd(db, user.id, body.job_description, body.job_title).id
    return _charge_and_enqueue(db, user, "optimize", payload, "optimize")


class NaukriOptions(BaseModel):
    role: str = Field(default="", max_length=120)
    experience: str = Field(default="", max_length=40)
    technologies: str = Field(default="", max_length=300)
    industry: str = Field(default="", max_length=120)
    location: str = Field(default="", max_length=120)
    focus: Literal["ai", "qa", "python", "balanced"] = "balanced"
    headline_limit: int = Field(default=120, ge=30, le=250)
    summary_limit: int = Field(default=1000, ge=100, le=4000)
    role_desc_limit: int = Field(default=250, ge=60, le=250)
    key_skills: int = Field(default=30, ge=5, le=50)

    def to_options(self) -> dict:
        d = self.model_dump()
        d["limits"] = {"headline": d.pop("headline_limit"), "summary": d.pop("summary_limit"), "role_desc": d.pop("role_desc_limit"), "key_skills": d.pop("key_skills")}
        return d


class NaukriIn(BaseModel):
    resume_id: str
    options: NaukriOptions = NaukriOptions()


@router.post("/jobs/naukri")
def start_naukri(body: NaukriIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    credits.require_feature(db, user.id, "naukri")
    _gate_ai(user)
    owned(db, Resume, body.resume_id, user.id, "resume")
    return _charge_and_enqueue(db, user, "naukri", {"resume_id": body.resume_id, "options": body.options.to_options()}, "naukri")


@router.get("/jobs/{job_id}")
def job_status(job_id: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return jobs.public(owned(db, Job, job_id, user.id, "job"))


# ------------------------------------------------------------------------------------------------ analyses & matches
def _analysis_out(a: ResumeAnalysis) -> dict:
    return {"id": a.id, "resume_id": a.resume_id, "mode": a.mode, "score": a.score, "report": a.score_breakdown, "advice": a.recommendations, "created_at": a.created_at.isoformat()}


@router.get("/analyses")
def list_analyses(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    return [{"id": a.id, "resume_id": a.resume_id, "score": a.score, "mode": a.mode, "created_at": a.created_at.isoformat()} for a in db.scalars(select(ResumeAnalysis).where(ResumeAnalysis.user_id == user.id).order_by(ResumeAnalysis.created_at.desc()).limit(50))]


@router.get("/analyses/{aid}")
def get_analysis(aid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _analysis_out(owned(db, ResumeAnalysis, aid, user.id, "analysis"))


@router.post("/analyses/{aid}/report")
def analysis_report(aid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    credits.require_feature(db, user.id, "download_pdf")
    a = owned(db, ResumeAnalysis, aid, user.id, "analysis")
    r = db.get(Resume, a.resume_id)
    data = generate.ats_report_pdf(a.score_breakdown, a.recommendations, r.original_filename if r else "resume")
    return _store_document(db, user.id, "ats_report", f"ATS-report-{a.score}.pdf", data, "application/pdf", "analysis-reports", a.id)


@router.get("/matches")
def list_matches(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    return [{"id": m.id, "resume_id": m.resume_id, "score": m.score, "created_at": m.created_at.isoformat()} for m in db.scalars(select(JobMatch).where(JobMatch.user_id == user.id).order_by(JobMatch.created_at.desc()).limit(50))]


@router.get("/matches/{mid}")
def get_match(mid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    m = owned(db, JobMatch, mid, user.id, "match")
    jd = db.get(JobDescription, m.job_description_id)
    return {"id": m.id, "score": m.score, "result": m.result, "job_title": jd.title if jd else "", "created_at": m.created_at.isoformat()}


# ------------------------------------------------------------------------------------------------ Naukri
@router.get("/naukri")
def list_naukri(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    return [{"id": n.id, "resume_id": n.resume_id, "created_at": n.created_at.isoformat()} for n in db.scalars(select(NaukriProfile).where(NaukriProfile.user_id == user.id).order_by(NaukriProfile.created_at.desc()).limit(30))]


@router.get("/naukri/{nid}")
def get_naukri(nid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    n = owned(db, NaukriProfile, nid, user.id, "profile")
    return {"id": n.id, "options": n.options, "sections": n.sections, "created_at": n.created_at.isoformat()}


class SectionIn(BaseModel):
    section: str


@router.post("/naukri/{nid}/regenerate")
def regenerate_section(nid: str, body: SectionIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    credits.require_feature(db, user.id, "naukri")
    _gate_ai(user)
    n = owned(db, NaukriProfile, nid, user.id, "profile")
    if body.section not in NAUKRI_SECTIONS:
        raise ApiError(400, "invalid_section", "Unknown section.")
    resume = owned(db, Resume, n.resume_id, user.id, "resume")
    out = NaukriGenerationService(db, user.id).generate(resume.parsed_content["text"], n.options, only=body.section).model_dump()
    new = dict(n.sections)
    new[body.section] = out[body.section]
    n.sections = new
    db.commit()
    return {"section": body.section, "value": new[body.section]}


class SectionsIn(BaseModel):
    sections: dict


@router.put("/naukri/{nid}")
def save_naukri(nid: str, body: SectionsIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    n = owned(db, NaukriProfile, nid, user.id, "profile")
    lim = n.options.get("limits", {})
    s = {k: v for k, v in body.sections.items() if k in NAUKRI_SECTIONS}
    if len(str(s.get("resume_headline", ""))) > lim.get("headline", 250) or len(str(s.get("profile_summary", ""))) > lim.get("summary", 4000):
        raise ApiError(422, "over_limit", "A section is longer than its character limit.")
    n.sections = {**n.sections, **s}
    db.commit()
    return {"saved": True}


@router.post("/naukri/{nid}/download")
def naukri_download(nid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    credits.require_feature(db, user.id, "naukri")
    n = owned(db, NaukriProfile, nid, user.id, "profile")
    data = generate.naukri_text(n.sections).encode("utf-8")
    return _store_document(db, user.id, "naukri_txt", "naukri-profile.txt", data, "text/plain; charset=utf-8", "generated-resumes", n.id)


# ------------------------------------------------------------------------------------------------ resume versions (builder + optimizer)
def _public_content(content: dict) -> dict:
    return {k: v for k, v in content.items() if not k.startswith("_")}


def _version_out(v: ResumeVersion, full: bool = False) -> dict:
    out = {"id": v.id, "title": v.title, "template": v.template, "kind": v.kind, "resume_id": v.resume_id, "version_no": v.version_no, "updated_at": v.updated_at.isoformat(), "created_at": v.created_at.isoformat()}
    if full:
        out["content"] = _public_content(v.content or {})
        out["review"] = (v.content or {}).get("_review")
    return out


@router.get("/versions")
def list_versions(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    return [_version_out(v) for v in db.scalars(select(ResumeVersion).where(ResumeVersion.user_id == user.id).order_by(ResumeVersion.updated_at.desc()).limit(100))]


@router.get("/versions/{vid}")
def get_version(vid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _version_out(owned(db, ResumeVersion, vid, user.id, "resume draft"), True)


class VersionIn(BaseModel):
    title: str = Field(default="Untitled resume", max_length=160)
    template: str = "classic_ats"
    content: dict = Field(default_factory=dict)


def _clean_content(content: dict) -> dict:
    return StructuredResume.model_validate({k: v for k, v in content.items() if not k.startswith("_")}).model_dump()


@router.post("/versions")
def create_version(body: VersionIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if body.template not in generate.TEMPLATES:
        raise ApiError(400, "invalid_template", "That template does not exist.")
    if len(db.scalars(select(ResumeVersion.id).where(ResumeVersion.user_id == user.id)).all()) >= 100:
        raise ApiError(409, "limit_reached", "You have reached the limit of saved resumes. Delete one first.")
    v = ResumeVersion(user_id=user.id, title=body.title.strip() or "Untitled resume", template=body.template, content=_clean_content(body.content), kind="builder")
    db.add(v)
    db.commit()
    return _version_out(v, True)


@router.put("/versions/{vid}")
def save_version(vid: str, body: VersionIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    v = owned(db, ResumeVersion, vid, user.id, "resume draft")
    if body.template not in generate.TEMPLATES:
        raise ApiError(400, "invalid_template", "That template does not exist.")
    new = _clean_content(body.content)
    if credits.tier_of(db, user.id) >= 3 and _public_content(v.content) != new:  # Premium: keep version history
        v.history = ([{"at": v.updated_at.isoformat(), "version_no": v.version_no, "content": _public_content(v.content)}] + list(v.history or []))[:20]
        v.version_no += 1
    keep = {k: x for k, x in (v.content or {}).items() if k.startswith("_")}
    v.content, v.title, v.template = {**new, **keep}, body.title.strip() or v.title, body.template
    db.commit()
    return _version_out(v, True)


@router.get("/versions/{vid}/history")
def version_history(vid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    credits.require_feature(db, user.id, "version_history")
    return list(owned(db, ResumeVersion, vid, user.id, "resume draft").history or [])


@router.delete("/versions/{vid}")
def delete_version(vid: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    db.delete(owned(db, ResumeVersion, vid, user.id, "resume draft"))
    db.commit()
    return {"deleted": True}


class ApplyIn(BaseModel):
    accepted: list[str]
    edits: dict[str, str] = Field(default_factory=dict)
    title: str = ""


def apply_changes(original: dict, changes: list[dict], accepted: list[str], edits: dict[str, str]) -> dict:
    """Build the final resume from the ORIGINAL plus only the changes the user accepted (optionally edited)."""
    res = StructuredResume.model_validate(original).model_dump()
    for c in changes:
        if c["id"] not in accepted:
            continue
        text = edits.get(c["id"], c["optimized"]).strip()
        cid = c["id"]
        if cid == "headline":
            res["headline"] = text
        elif cid == "summary":
            res["summary"] = text
        elif cid.startswith("exp-"):
            res["experience"][int(cid[4:])]["bullets"] = [l.strip(" -•") for l in text.split("\n") if l.strip(" -•")]
        elif cid.startswith("proj-"):
            res["projects"][int(cid[5:])]["bullets"] = [l.strip(" -•") for l in text.split("\n") if l.strip(" -•")]
        elif cid == "skills":
            existing = {s.lower() for g in res["skills"] for s in g["items"]}
            items = [s.strip() for s in text.split(",") if s.strip() and s.strip().lower() in existing]  # never introduce a new skill
            res["skills"] = [{"group": "Core Skills", "items": items}] + ([] if not items else [])
    return res


@router.post("/versions/{vid}/apply")
def apply_version(vid: str, body: ApplyIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    credits.require_feature(db, user.id, "optimize")
    v = owned(db, ResumeVersion, vid, user.id, "optimized resume")
    review = (v.content or {}).get("_review")
    if not review:
        raise ApiError(400, "nothing_to_review", "This resume has no pending changes.")
    final = apply_changes(review["original"], review["changes"], body.accepted, body.edits)
    f = ResumeVersion(user_id=user.id, resume_id=v.resume_id, title=body.title.strip() or v.title.replace("optimized", "final"), template=v.template, content=final, kind="final")
    db.add(f)
    db.commit()
    return _version_out(f, True)


# ------------------------------------------------------------------------------------------------ writing help
class WriteIn(BaseModel):
    text: str = Field(min_length=3, max_length=6000)
    kind: Literal["grammar", "improve", "summary"] = "improve"
    context: str = Field(default="", max_length=8000)


@router.post("/writing")
def writing(body: WriteIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    credits.require_feature(db, user.id, "builder_ai")
    _gate_ai(user)
    return ResumeWritingService(db, user.id).improve(body.text, body.kind, body.context).model_dump()


# ------------------------------------------------------------------------------------------------ documents
@router.get("/templates")
def templates(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    tier = credits.tier_of(db, user.id)
    return [{"id": k, "name": t["name"], "premium": t["premium"], "description": t["desc"], "accent": t["accent"], "locked": t["premium"] and tier < credits.FEATURES["premium_templates"]} for k, t in generate.TEMPLATES.items()]


def _store_document(db: Session, user_id: str, kind: str, filename: str, data: bytes, ctype: str, bucket: str, source_id: str | None) -> dict:
    did = str(uuid.uuid4())
    key = safe_key(user_id, did, filename.replace("/", "_"))
    get_storage().put(bucket, key, data, ctype)
    row = GeneratedDocument(id=did, user_id=user_id, kind=kind, filename=filename, storage_path=f"{bucket}:{key}", content_type=ctype, size_bytes=len(data), source_id=source_id)
    db.add(row)
    db.commit()
    return {"id": did, "filename": filename, "url": get_storage().signed_url(bucket, key, get_settings().signed_url_seconds)}


class ExportIn(BaseModel):
    version_id: str
    format: Literal["pdf", "docx"]
    template: str | None = None


@router.post("/documents")
def export_resume(body: ExportIn, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    credits.require_feature(db, user.id, "download_pdf" if body.format == "pdf" else "download_docx")
    v = owned(db, ResumeVersion, body.version_id, user.id, "resume")
    template = body.template or v.template
    if template not in generate.TEMPLATES:
        raise ApiError(400, "invalid_template", "That template does not exist.")
    if generate.TEMPLATES[template]["premium"]:
        credits.require_feature(db, user.id, "premium_templates")
    tier = credits.tier_of(db, user.id)
    if tier == 1:  # Starter: limited downloads
        used = db.scalar(select(func.count()).select_from(GeneratedDocument).where(GeneratedDocument.user_id == user.id, GeneratedDocument.kind == "resume_pdf")) or 0
        if used >= 5:
            raise ApiError(402, "upgrade_required", "The Starter plan includes 5 resume downloads. Upgrade for more.", {"required_plan": "professional"})
    content = _public_content(v.content or {})
    if not (content.get("name") or content.get("experience") or content.get("summary") or content.get("education")):
        raise ApiError(400, "empty_resume", "This resume has no content yet.")
    base = (content.get("name") or v.title or "resume").strip().replace(" ", "_")[:60]
    data = generate.resume_pdf(content, template) if body.format == "pdf" else generate.resume_docx(content, template)
    ctype = "application/pdf" if body.format == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return _store_document(db, user.id, "resume_" + body.format, f"{base}.{body.format}", data, ctype, "generated-resumes", v.id)


def _split_path(path: str) -> tuple[str, str]:
    bucket, _, key = path.partition(":")
    return bucket, key


@router.get("/documents")
def list_documents(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    return [{"id": d.id, "filename": d.filename, "kind": d.kind, "size_bytes": d.size_bytes, "created_at": d.created_at.isoformat()} for d in db.scalars(select(GeneratedDocument).where(GeneratedDocument.user_id == user.id).order_by(GeneratedDocument.created_at.desc()).limit(100))]


@router.get("/documents/{did}/download")
def download_document(did: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    d = owned(db, GeneratedDocument, did, user.id, "document")
    bucket, key = _split_path(d.storage_path)
    return {"url": get_storage().signed_url(bucket, key, get_settings().signed_url_seconds), "filename": d.filename}


@router.delete("/documents/{did}")
def delete_document(did: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    d = owned(db, GeneratedDocument, did, user.id, "document")
    bucket, key = _split_path(d.storage_path)
    get_storage().delete(bucket, key)
    db.delete(d)
    db.commit()
    return {"deleted": True}
