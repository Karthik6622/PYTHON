"""Pydantic schemas for AI outputs and structured resumes. Tolerant of small model slips, strict about shape."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _s(v: Any) -> str:
    return "" if v is None else str(v).strip()


def _list(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [x.strip(" -â€¢\t") for x in v.split("\n") if x.strip(" -â€¢\t")]
    return [_s(x) for x in v if _s(x)]


class _M(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class Contact(_M):
    email: str = ""
    phone: str = ""
    location: str = ""
    links: list[str] = []

    v_l = field_validator("links", mode="before")(lambda cls, v: _list(v))


class Experience(_M):
    company: str = ""
    title: str = ""
    location: str = ""
    start: str = ""
    end: str = ""
    bullets: list[str] = []

    v_b = field_validator("bullets", mode="before")(lambda cls, v: _list(v))


class Education(_M):
    institution: str = ""
    degree: str = ""
    start: str = ""
    end: str = ""
    details: str = ""


class SkillGroup(_M):
    group: str = ""
    items: list[str] = []

    v_i = field_validator("items", mode="before")(lambda cls, v: _list(v))


class Project(_M):
    name: str = ""
    description: str = ""
    tech: list[str] = []
    bullets: list[str] = []
    link: str = ""

    v_t = field_validator("tech", "bullets", mode="before")(lambda cls, v: _list(v))


class StructuredResume(_M):
    name: str = ""
    headline: str = ""
    contact: Contact = Contact()
    summary: str = ""
    experience: list[Experience] = []
    education: list[Education] = []
    skills: list[SkillGroup] = []
    projects: list[Project] = []
    certifications: list[str] = []
    achievements: list[str] = []
    languages: list[str] = []
    section_order: list[str] = []

    v_l = field_validator("certifications", "achievements", "languages", "section_order", mode="before")(lambda cls, v: _list(v))


class Recommendation(_M):
    area: str = ""
    severity: str = "medium"  # high | medium | low
    issue: str = ""  # what is wrong
    why: str = ""  # why it matters
    how: str = ""  # how to improve
    suggested_wording: str = ""  # only from facts in the resume, or a clearly marked template


class AnalysisAdvice(_M):
    strengths: list[str] = []
    issues: list[str] = []
    recommendations: list[Recommendation] = []
    keyword_suggestions: list[str] = []

    v_l = field_validator("strengths", "issues", "keyword_suggestions", mode="before")(lambda cls, v: _list(v))


class JDRequirements(_M):
    title: str = ""
    required_skills: list[str] = []
    preferred_skills: list[str] = []
    tools: list[str] = []
    domain: list[str] = []
    responsibilities: list[str] = []
    education: list[str] = []
    min_experience_years: float | None = None

    v_l = field_validator("required_skills", "preferred_skills", "tools", "domain", "responsibilities", "education", mode="before")(lambda cls, v: _list(v))


class MatchSuggestion(_M):
    what: str = ""
    how: str = ""


class MatchInsight(_M):
    experience_alignment: str = ""
    relevant_projects: list[str] = []
    gaps: list[str] = []
    suggestions: list[MatchSuggestion] = []

    v_l = field_validator("relevant_projects", "gaps", mode="before")(lambda cls, v: _list(v))


class OptimizedExperience(_M):
    index: int = 0
    bullets: list[str] = []

    v_b = field_validator("bullets", mode="before")(lambda cls, v: _list(v))


class OptimizedProject(_M):
    index: int = 0
    description: str = ""
    bullets: list[str] = []

    v_b = field_validator("bullets", mode="before")(lambda cls, v: _list(v))


class OptimizationOut(_M):
    headline: str = ""
    summary: str = ""
    experience: list[OptimizedExperience] = []
    projects: list[OptimizedProject] = []
    skills_order: list[str] = []
    questions: list[str] = []  # facts the user must confirm before they can be added

    v_l = field_validator("skills_order", "questions", mode="before")(lambda cls, v: _list(v))


class NaukriOut(_M):
    resume_headline: str = ""
    profile_summary: str = ""
    key_skills: list[str] = []
    employment_description: list[dict] = []  # [{"company":..., "description":...}]
    it_skills: list[dict] = []  # [{"skill":..., "version":..., "last_used":..., "experience":...}]
    project_descriptions: list[dict] = []  # [{"name":..., "description":..., "role_description":..., "skills_used":[...]}]
    education: list[str] = []
    certifications: list[str] = []
    accomplishments: list[str] = []
    preferred_job_roles: list[str] = []
    preferred_industry: list[str] = []

    v_l = field_validator("key_skills", "education", "certifications", "accomplishments", "preferred_job_roles", "preferred_industry", mode="before")(lambda cls, v: _list(v))


class TextSuggestion(_M):
    suggestion: str = ""
    notes: list[str] = []

    v_l = field_validator("notes", mode="before")(lambda cls, v: _list(v))
