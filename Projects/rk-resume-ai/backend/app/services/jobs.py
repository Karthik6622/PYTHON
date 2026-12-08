"""Durable background jobs.

A job row is written first (status queued) and a worker thread processes it, so state is in the database and not in memory:
after a restart, 'queued' and stale 'running' rows are picked up again. The frontend polls GET /api/jobs/{id}.
For high volume, run this worker as a separate Render background worker (see docs/deployment.md); the code is the same.
"""

from __future__ import annotations

import logging
import threading
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db import AIGeneration, Job, JobDescription, JobMatch, NaukriProfile, Resume, ResumeAnalysis, ResumeVersion, now, session_factory
from app.services import ats, credits

LOG = logging.getLogger("rk.jobs")
HANDLERS: dict = {}
_wake = threading.Event()
_started = False
INLINE = False  # tests set this to run jobs synchronously


def handler(kind: str):  # noqa: ANN201
    def deco(fn):  # noqa: ANN001, ANN202
        HANDLERS[kind] = fn
        return fn
    return deco


def enqueue(db: Session, user_id: str, kind: str, payload: dict, charged: int = 0, job_id: str | None = None) -> Job:
    job = Job(user_id=user_id, kind=kind, payload=payload, charged=charged, **({"id": job_id} if job_id else {}))
    db.add(job)
    db.commit()
    if INLINE:
        run_job(job.id)
        db.refresh(job)
    else:
        _wake.set()
    return job


def public(job: Job) -> dict:
    return {"id": job.id, "kind": job.kind, "status": job.status, "result": job.result if job.status == "done" else None, "error": job.error if job.status == "failed" else ""}


def run_job(job_id: str) -> None:
    sf = session_factory()
    with sf() as db:
        claimed = db.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running", attempts=Job.attempts + 1))
        db.commit()
        if claimed.rowcount != 1:
            return
        job = db.get(Job, job_id)
        try:
            result = HANDLERS[job.kind](db, job)
            job.status, job.result = "done", result
        except ApiError as exc:
            _fail(db, job, exc.message)
        except Exception as exc:  # noqa: BLE001
            LOG.error("job %s failed: %s", job.kind, type(exc).__name__)
            _fail(db, job, "This took longer than expected or hit an error. Your credit was returned; please try again.")
        db.commit()


def _fail(db: Session, job: Job, message: str) -> None:
    db.rollback()
    job = db.get(Job, job.id)
    refunded = bool(job.charged or (job.payload or {}).get("free_ats"))
    suffix = " Your credit was returned." if refunded and "credit was returned" not in message else ""
    job.status, job.error = "failed", (message + suffix)[:300]
    if job.charged:
        credits.restore(db, job.user_id, job.kind, job.id)
    if (job.payload or {}).get("free_ats"):
        credits.restore_free_ats(db, job.user_id, job.id)


def worker_loop() -> None:
    sf = session_factory()
    while True:
        _wake.wait(timeout=3)
        _wake.clear()
        try:
            with sf() as db:
                stale = now() - timedelta(minutes=10)
                db.execute(update(Job).where(Job.status == "running", Job.updated_at < stale, Job.attempts < 3).values(status="queued"))
                db.execute(update(Job).where(Job.status == "running", Job.updated_at < stale, Job.attempts >= 3).values(status="failed", error="This job did not finish. Your credit was returned."))
                db.commit()
                ids = list(db.scalars(select(Job.id).where(Job.status == "queued").order_by(Job.created_at).limit(10)))
            for i in ids:
                run_job(i)
        except Exception as exc:  # noqa: BLE001
            LOG.error("worker loop error: %s", type(exc).__name__)


def start_worker() -> None:
    global _started
    if _started or INLINE:
        return
    _started = True
    threading.Thread(target=worker_loop, name="rk-job-worker", daemon=True).start()


# ----------------------------------------------------------------------------------------------- handlers
def _resume(db: Session, user_id: str, rid: str) -> Resume:
    r = db.get(Resume, rid)
    if r is None or r.user_id != user_id:
        raise ApiError(404, "not_found", "We could not find that resume.")
    return r


def _jd(db: Session, user_id: str, jid: str | None) -> JobDescription | None:
    if not jid:
        return None
    j = db.get(JobDescription, jid)
    if j is None or j.user_id != user_id:
        raise ApiError(404, "not_found", "We could not find that job description.")
    return j


def requirements_for(db: Session, user_id: str, jd: JobDescription) -> dict:
    from app.ai.services import JobMatchingService

    if not jd.requirements:
        jd.requirements = JobMatchingService(db, user_id).extract_requirements(jd.text, jd.title).model_dump()
        db.commit()
    return jd.requirements


@handler("ats")
def _ats(db: Session, job: Job) -> dict:
    from app.ai.services import ResumeAnalysisService

    p = job.payload
    resume = _resume(db, job.user_id, p["resume_id"])
    jd = _jd(db, job.user_id, p.get("jd_id"))
    req = requirements_for(db, job.user_id, jd) if jd else None
    report = ats.score_resume(resume.parsed_content, resume.file_type, req)
    advice = ResumeAnalysisService(db, job.user_id).advice(resume.parsed_content["text"], report)
    adv = advice.model_dump()
    if p.get("mode") == "basic":
        adv["recommendations"] = adv["recommendations"][:3]  # free plan: basic suggestions
    row = ResumeAnalysis(user_id=job.user_id, resume_id=resume.id, mode=p.get("mode", "basic"), score=report["score"], score_breakdown=report, recommendations=adv, job_description_id=jd.id if jd else None)
    db.add(row)
    db.commit()
    return {"analysis_id": row.id, "score": row.score}


@handler("match")
def _match(db: Session, job: Job) -> dict:
    from app.ai.services import JobMatchingService

    p = job.payload
    resume = _resume(db, job.user_id, p["resume_id"])
    jd = _jd(db, job.user_id, p["jd_id"])
    req = requirements_for(db, job.user_id, jd)
    _, _, detail = ats.keyword_score(req, resume.parsed_content["text"])
    wt_req, wt_pref = len(req.get("required_skills", [])), len(req.get("preferred_skills", [])) + len(req.get("tools", []))
    total = wt_req * 3 + wt_pref
    got = sum(3 for s in req.get("required_skills", []) if s in detail["matching"]) + sum(1 for s in [*req.get("preferred_skills", []), *req.get("tools", [])] if s in detail["matching"])
    score = round(100 * got / total) if total else 0
    insight = JobMatchingService(db, job.user_id).insight(resume.parsed_content["text"], req, detail)
    result = {
        "requirements": req, "existing_skills": detail["matching"], "unverified_skills": detail["missing_required"] + detail["missing_preferred"],
        "missing_required": detail["missing_required"], "required_coverage": detail["required_coverage"], "insight": insight.model_dump(),
        "note": "Existing skills are supported by your resume. Unverified skills appear in the job description but are not established by your resume and will never be added automatically.",
    }
    row = JobMatch(user_id=job.user_id, resume_id=resume.id, job_description_id=jd.id, score=score, result=result)
    db.add(row)
    db.commit()
    return {"match_id": row.id, "score": score}


@handler("optimize")
def _optimize(db: Session, job: Job) -> dict:
    from app.ai.schemas import StructuredResume
    from app.ai.services import ResumeOptimizationService

    p = job.payload
    resume = _resume(db, job.user_id, p["resume_id"])
    jd = _jd(db, job.user_id, p.get("jd_id"))
    svc = ResumeOptimizationService(db, job.user_id)
    if not resume.structured:
        resume.structured = svc.extract_structure(resume.parsed_content["text"]).model_dump()
        db.commit()
    original = StructuredResume.model_validate(resume.structured)
    req = requirements_for(db, job.user_id, jd) if jd else None
    out = svc.optimize(original, jd.text if jd else "", req, p.get("target_title", ""), p.get("confirmed", []))
    content = dict(out["optimized"])
    content["_review"] = {"original": resume.structured, "changes": out["changes"], "questions": out["questions"], "dropped_unverified": out["dropped_unverified"], "confirmed": p.get("confirmed", [])}
    v = ResumeVersion(user_id=job.user_id, resume_id=resume.id, title=f"{original.name or 'Resume'} - optimized", template=p.get("template", "classic_ats"), content=content, kind="optimized", version_no=1)
    db.add(v)
    db.commit()
    return {"version_id": v.id, "changes": len(out["changes"]), "questions": out["questions"]}


@handler("naukri")
def _naukri(db: Session, job: Job) -> dict:
    from app.ai.services import NaukriGenerationService

    p = job.payload
    resume = _resume(db, job.user_id, p["resume_id"])
    out = NaukriGenerationService(db, job.user_id).generate(resume.parsed_content["text"], p["options"])
    row = NaukriProfile(user_id=job.user_id, resume_id=resume.id, options=p["options"], sections=out.model_dump())
    db.add(row)
    db.commit()
    return {"naukri_id": row.id}
