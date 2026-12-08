"""The five AI services. LLMs interpret and write; Python decides scores, facts, limits and security.

ResumeAnalysisService, ResumeOptimizationService, JobMatchingService, NaukriGenerationService, ResumeWritingService.
"""

from __future__ import annotations

import json
import re

from sqlalchemy.orm import Session

from app.ai.client import chat_json
from app.ai.safety import SYSTEM_RULES, injection_suspected, untrusted
from app.ai.schemas import (
    AnalysisAdvice, JDRequirements, MatchInsight, NaukriOut, OptimizationOut, StructuredResume, TextSuggestion,
)
from app.services.ats import skill_present

PV = {"extract": "extract-1.0", "advice": "advice-1.0", "jd": "jd-1.0", "match": "match-1.0", "optimize": "optimize-1.0", "naukri": "naukri-1.0", "write": "write-1.0"}
SCHEMA_STRUCTURED = '{"name":"","headline":"","contact":{"email":"","phone":"","location":"","links":[]},"summary":"","experience":[{"company":"","title":"","location":"","start":"","end":"","bullets":[]}],"education":[{"institution":"","degree":"","start":"","end":"","details":""}],"skills":[{"group":"","items":[]}],"projects":[{"name":"","description":"","tech":[],"bullets":[],"link":""}],"certifications":[],"achievements":[],"languages":[]}'


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d[\d,.]*", text or ""))


class ResumeOptimizationService:
    def __init__(self, db: Session, user_id: str) -> None:
        self.db, self.uid = db, user_id

    def extract_structure(self, resume_text: str) -> StructuredResume:
        """Turn raw resume text into structured fields. Facts are copied, never created."""
        user = f"Extract the resume below into this JSON shape, copying facts exactly as written. Use empty strings or lists for anything not stated.\nSchema: {SCHEMA_STRUCTURED}\n\n{untrusted('resume', resume_text)}"
        return chat_json(self.db, operation="extract", prompt_version=PV["extract"], system=SYSTEM_RULES, user=user, schema=StructuredResume, role="default", user_id=self.uid, max_tokens=4500)

    def optimize(self, resume: StructuredResume, jd_text: str, requirements: dict | None, target_title: str, confirmed: list[str]) -> dict:
        """Return {optimized, changes, questions}. Employer names, dates, degrees and certifications always come from the original."""
        res_json = resume.model_dump_json()
        user = (
            f"Target job title: {target_title or '(not given)'}\n"
            f"Facts the user has CONFIRMED and you may use: {json.dumps(confirmed)}\n\n"
            "Rewrite the summary and the experience/project bullets so they are clearer, achievement-focused and aligned to the target job, "
            "using ONLY facts in the resume JSON or the confirmed facts. Keep the same number of experience entries in the same order "
            "(refer to them by index). Do not add numbers, metrics, tools or skills that are not in the resume. "
            "'skills_order' may only reorder or select skills already listed. Put any useful missing fact in 'questions' as a question for the user.\n"
            'Reply JSON: {"headline":"","summary":"","experience":[{"index":0,"bullets":[]}],"projects":[{"index":0,"description":"","bullets":[]}],"skills_order":[],"questions":[]}\n\n'
            f"{untrusted('resume_json', res_json)}\n{untrusted('job_description', jd_text) if jd_text else ''}"
        )
        out = chat_json(self.db, operation="optimize", prompt_version=PV["optimize"], system=SYSTEM_RULES, user=user, schema=OptimizationOut, role="premium", user_id=self.uid, max_tokens=4500)
        return self.build_changes(resume, out, confirmed)

    @staticmethod
    def build_changes(original: StructuredResume, out: OptimizationOut, confirmed: list[str]) -> dict:
        """Deterministic guard. Everything factual is copied from the original; AI text is kept only if it passes the checks."""
        original_text = original.model_dump_json() + " " + " ".join(confirmed)
        known_nums = _numbers(original_text)
        opt = original.model_copy(deep=True)
        changes: list[dict] = []
        dropped: list[str] = []

        def safe(text: str) -> bool:
            if _numbers(text) - known_nums:
                dropped.append(text[:80])
                return False
            return not injection_suspected(text)

        if out.headline and safe(out.headline) and out.headline != original.headline:
            opt.headline = out.headline
            changes.append({"id": "headline", "section": "Headline", "original": original.headline, "optimized": out.headline})
        if out.summary and safe(out.summary) and out.summary != original.summary:
            opt.summary = out.summary
            changes.append({"id": "summary", "section": "Summary", "original": original.summary, "optimized": out.summary})
        for item in out.experience:
            if 0 <= item.index < len(original.experience) and item.bullets:
                orig_b = original.experience[item.index].bullets
                new_b = [b for b in item.bullets if safe(b)] or orig_b
                if new_b != orig_b:
                    opt.experience[item.index].bullets = new_b
                    e = original.experience[item.index]
                    changes.append({"id": f"exp-{item.index}", "section": f"Experience: {e.title} at {e.company}".strip(" :at"), "original": "\n".join(orig_b), "optimized": "\n".join(new_b)})
        for item in out.projects:
            if 0 <= item.index < len(original.projects):
                p, newp = original.projects[item.index], opt.projects[item.index]
                if item.bullets:
                    nb = [b for b in item.bullets if safe(b)] or p.bullets
                    if nb != p.bullets:
                        newp.bullets = nb
                        changes.append({"id": f"proj-{item.index}", "section": f"Project: {p.name}", "original": "\n".join(p.bullets) or p.description, "optimized": "\n".join(nb)})
        flat = [s for g in original.skills for s in g.items]
        keep = [s for s in out.skills_order if any(s.lower() == f.lower() for f in flat)]
        if keep and len(original.skills):
            rest = [s for s in flat if s not in keep]
            opt.skills = [type(original.skills[0])(group="Core Skills", items=keep + rest)]
            changes.append({"id": "skills", "section": "Skills order", "original": ", ".join(flat), "optimized": ", ".join(keep + rest)})
        return {"optimized": opt.model_dump(), "changes": changes, "questions": out.questions[:8], "dropped_unverified": dropped[:6]}


class JobMatchingService:
    def __init__(self, db: Session, user_id: str) -> None:
        self.db, self.uid = db, user_id

    def extract_requirements(self, jd_text: str, title: str) -> JDRequirements:
        user = (
            f"Job title (user supplied): {title or '(none)'}\nExtract the hiring requirements from the job description. "
            'Reply JSON: {"title":"","required_skills":[],"preferred_skills":[],"tools":[],"domain":[],"responsibilities":[],"education":[],"min_experience_years":null}\n'
            f"Skills must be short names (e.g. 'Playwright', 'REST APIs'). Copy only what the text states.\n\n{untrusted('job_description', jd_text, 20000)}"
        )
        return chat_json(self.db, operation="jd_extract", prompt_version=PV["jd"], system=SYSTEM_RULES, user=user, schema=JDRequirements, role="default", user_id=self.uid, max_tokens=2000)

    def insight(self, resume_text: str, req: dict, detail: dict) -> MatchInsight:
        user = (
            "Compare the resume with the job requirements. The skill matching has already been decided by software: do not contradict it.\n"
            f"Skills found in the resume: {json.dumps(detail.get('matching', []))}\nSkills NOT evidenced in the resume: {json.dumps(detail.get('missing_required', []) + detail.get('missing_preferred', []))}\n"
            f"Required years of experience: {req.get('min_experience_years')}\n"
            'Reply JSON: {"experience_alignment":"2-3 sentences","relevant_projects":[],"gaps":[],"suggestions":[{"what":"","how":""}]}\n'
            "Never suggest adding a skill the user has not evidenced; suggest asking the user to confirm real experience instead.\n\n"
            f"{untrusted('resume', resume_text)}"
        )
        return chat_json(self.db, operation="match", prompt_version=PV["match"], system=SYSTEM_RULES, user=user, schema=MatchInsight, role="default", user_id=self.uid, max_tokens=2200)


class ResumeAnalysisService:
    def __init__(self, db: Session, user_id: str) -> None:
        self.db, self.uid = db, user_id

    def advice(self, resume_text: str, report: dict) -> AnalysisAdvice:
        issues = [c["check"] for cat in report["categories"].values() for c in cat["checks"] if not c["passed"]]
        user = (
            "A scoring engine already scored this resume. Do NOT output a score. Explain how to improve it.\n"
            f"Checks that failed: {json.dumps(issues[:20])}\nMissing sections: {json.dumps(report['missing_sections'])}\nFormatting issues: {json.dumps(report['formatting_issues'])}\n"
            'Reply JSON: {"strengths":[],"issues":[],"recommendations":[{"area":"","severity":"high|medium|low","issue":"what is wrong","why":"why it matters","how":"how to improve","suggested_wording":"wording built ONLY from facts in the resume; if a fact is missing write a template with [brackets] for the user to fill"}],"keyword_suggestions":[]}\n'
            "Give 5 to 8 recommendations. Never invent facts, numbers or skills.\n\n" + untrusted("resume", resume_text)
        )
        return chat_json(self.db, operation="ats_advice", prompt_version=PV["advice"], system=SYSTEM_RULES, user=user, schema=AnalysisAdvice, role="default", user_id=self.uid, max_tokens=3200)


NAUKRI_SECTIONS = ("resume_headline", "profile_summary", "key_skills", "employment_description", "it_skills", "project_descriptions", "education", "certifications", "accomplishments", "preferred_job_roles", "preferred_industry")
FOCUS = {"ai": "AI engineering (agents, RAG, LLM integration)", "qa": "QA automation", "python": "Python development", "balanced": "a balance of AI engineering and QA automation"}


class NaukriGenerationService:
    def __init__(self, db: Session, user_id: str) -> None:
        self.db, self.uid = db, user_id

    def generate(self, resume_text: str, opts: dict, only: str | None = None) -> NaukriOut:
        lim = opts["limits"]
        want = f"ONLY the field '{only}'" if only else "all fields"
        user = (
            f"Write Naukri profile content for the candidate in the resume. Return {want}.\n"
            f"Focus: {FOCUS.get(opts.get('focus', 'balanced'), FOCUS['balanced'])}. Target role: {opts.get('role') or 'as in resume'}. Total experience: {opts.get('experience') or 'as in resume'}. "
            f"Preferred technologies: {opts.get('technologies') or 'from resume'}. Preferred industry: {opts.get('industry') or 'from resume'}. Preferred location: {opts.get('location') or 'not stated'}.\n"
            f"Limits: headline <= {lim['headline']} characters; profile summary <= {lim['summary']} characters; each project role description < {lim['role_desc']} characters; key skills at most {lim['key_skills']} items.\n"
            'Fields: {"resume_headline":"","profile_summary":"","key_skills":[],"employment_description":[{"company":"","description":""}],"it_skills":[{"skill":"","version":"","last_used":"","experience":""}],'
            '"project_descriptions":[{"name":"","description":"","role_description":"","skills_used":[]}],"education":[],"certifications":[],"accomplishments":[],"preferred_job_roles":[],"preferred_industry":[]}\n'
            "Use recruiter-friendly, natural English. No keyword stuffing. Use only facts in the resume. Do not claim any affiliation with Naukri. Leave a field empty rather than guess.\n\n"
            + untrusted("resume", resume_text)
        )
        out = chat_json(self.db, operation="naukri", prompt_version=PV["naukri"], system=SYSTEM_RULES, user=user, schema=NaukriOut, role="fast", user_id=self.uid, max_tokens=4000)
        return enforce_naukri_limits(out, lim, resume_text)

    def shorten(self, text: str, limit: int) -> str:
        user = f'Shorten this text to at most {limit} characters, keeping its meaning and professional tone. Add no new facts. Reply JSON {{"suggestion":""}}.\n\n{untrusted("text", text, 4000)}'
        try:
            res = chat_json(self.db, operation="shorten", prompt_version=PV["naukri"], system=SYSTEM_RULES, user=user, schema=TextSuggestion, role="fast", user_id=self.uid, max_tokens=600)
            return res.suggestion
        except Exception:  # noqa: BLE001
            return text


def trim_to(text: str, limit: int) -> str:
    """Deterministic fallback: cut at the last sentence or word boundary within the limit."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for sep in (". ", "; ", ", ", " "):
        i = cut.rfind(sep)
        if i > limit * 0.5:
            return cut[: i + (1 if sep == ". " else 0)].rstrip(" ,;")
    return cut.rstrip(" ,;")


def enforce_naukri_limits(out: NaukriOut, lim: dict, resume_text: str) -> NaukriOut:
    """Character limits are counted and enforced here, never trusted to the model."""
    out.resume_headline = trim_to(out.resume_headline, lim["headline"])
    out.profile_summary = trim_to(out.profile_summary, lim["summary"])
    out.key_skills = list(dict.fromkeys(out.key_skills))[: lim["key_skills"]]
    for p in out.project_descriptions:
        if isinstance(p, dict) and p.get("role_description"):
            p["role_description"] = trim_to(str(p["role_description"]), lim["role_desc"] - 1)
    return out


class ResumeWritingService:
    def __init__(self, db: Session, user_id: str) -> None:
        self.db, self.uid = db, user_id

    def improve(self, text: str, kind: str, context: str = "") -> TextSuggestion:
        task = {"grammar": "Correct grammar, spelling and punctuation only. Keep the meaning and every fact unchanged.", "improve": "Improve clarity and impact: start with a strong action verb, be concise, keep every fact and number unchanged.", "summary": "Write a 3 to 4 sentence professional summary from these facts only."}[kind]
        user = f'{task}\nReply JSON {{"suggestion":"","notes":[]}}. Add no facts, numbers or skills that are not in the text or context.\n\n{untrusted("text", text, 6000)}\n{untrusted("context", context, 8000) if context else ""}'
        out = chat_json(self.db, operation="write_" + kind, prompt_version=PV["write"], system=SYSTEM_RULES, user=user, schema=TextSuggestion, role="fast", user_id=self.uid, max_tokens=900)
        if _numbers(out.suggestion) - _numbers(text + context):
            out.notes.append("Numbers that were not in your text were removed from the suggestion.")
            out.suggestion = re.sub(r"\d[\d,.]*%?", "", out.suggestion)
        return out
