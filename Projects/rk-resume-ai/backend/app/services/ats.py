"""Deterministic ATS scoring. The score is computed here, never by an LLM.

RUBRIC (documented, configurable weights):
  With a job description:   Parsing 20 | Structure 20 | Completeness 20 | Keyword relevance 25 | Clarity 15  = 100
  Without a job description: Parsing 20 | Structure 20 | Completeness 20 | Content strength 25 | Clarity 15 = 100
    ("Content strength" is a general-quality measure, NOT a job keyword score. No job keywords are invented.)

The result is an ESTIMATE. It is not an official score from Naukri, Workday, Greenhouse or any ATS vendor.
"""

from __future__ import annotations

import re

WEIGHTS = {"parsing": 20, "structure": 20, "completeness": 20, "keywords": 25, "clarity": 15}
DISCLAIMER = (
    "This is an estimated compatibility score from RK Resume AI's own rubric. It is not an official score from "
    "Naukri, Workday, Greenhouse or any other ATS vendor, and real systems may parse your resume differently."
)
ACTION_VERBS = set(
    "built developed designed implemented led managed created delivered automated engineered optimized improved reduced increased "
    "launched migrated integrated tested validated analyzed owned drove established standardized maintained deployed executed "
    "configured wrote conducted coordinated streamlined enabled selected tuned architected resolved documented trained mentored".split()
)
_NUM = re.compile(r"\b\d[\d,.]*\s?(%|\+|x|k|m|hrs?|hours|days|users|tests|files|workflows|modules|projects|types)?", re.I)
_BULLET = re.compile(r"^\s*[•\-–*▪●◦]\s+", re.M)
_WEAK = re.compile(r"\b(responsible for|worked on|helped with|duties included|various|etc\.?)\b", re.I)
_DATE = re.compile(r"((jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?(19|20)\d{2}", re.I)
_FIRST_PERSON = re.compile(r"\b(I am|I have|I was|my)\b")


def _grade(parts: list[tuple[bool, int, str]], total: int) -> tuple[int, list[dict]]:
    earned = 0
    checks = []
    for ok, pts, label in parts:
        if ok:
            earned += pts
        checks.append({"check": label, "passed": ok, "points": pts if ok else 0, "max": pts})
    scale = total / max(1, sum(p for _, p, _ in parts))
    return round(min(total, earned * scale)), checks


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z][A-Za-z+#.\-]{1,}", text)


def parsing_score(parsed: dict, file_type: str) -> tuple[int, list[dict]]:
    text = parsed["text"]
    lines = [l for l in text.split("\n") if l.strip()]
    avg = sum(len(l) for l in lines) / max(1, len(lines))
    weird = sum(1 for c in text if ord(c) > 0xFFF0 or c in "\ufffd\u25a1")
    pages = parsed.get("pages", 0)
    return _grade([
        (len(text) >= 400, 6, "Readable text can be extracted"),
        (weird < max(3, len(text) * 0.005), 4, "No garbled or unsupported characters"),
        (8 <= avg <= 140, 4, "Lines are a sensible length (no broken or merged text)"),
        (not parsed.get("needs_ocr"), 3, "Resume is real text, not a scanned image"),
        (pages == 0 or pages <= 3, 3, "Length is 1 to 3 pages"),
    ], WEIGHTS["parsing"])


def structure_score(parsed: dict) -> tuple[int, list[dict]]:
    s = parsed["sections"]
    has = lambda *k: any(x in s or x + "_2" in s for x in k)  # noqa: E731
    return _grade([
        (has("experience") or has("projects"), 6, "Has an Experience or Projects section"),
        (has("education"), 4, "Has an Education section"),
        (has("skills"), 5, "Has a Skills section"),
        (has("summary"), 3, "Has a Summary section"),
        (len([k for k in s if not k.startswith("header")]) >= 4, 2, "Uses clearly labelled section headings (4 or more)"),
    ], WEIGHTS["structure"])


def completeness_score(parsed: dict) -> tuple[int, list[dict]]:
    c, s, text = parsed.get("contact", {}), parsed["sections"], parsed["text"]
    return _grade([
        (bool(c.get("email")), 4, "Email address present"),
        (bool(c.get("phone")), 3, "Phone number present"),
        (bool(c.get("links")), 2, "Professional link (LinkedIn, GitHub or portfolio)"),
        (len(_DATE.findall(s.get("experience", "") + s.get("education", ""))) >= 2, 4, "Dates are given for roles or education"),
        (len(_words(s.get("summary", ""))) >= 20, 3, "Summary is substantial (20+ words)"),
        (bool(s.get("certifications") or s.get("achievements") or s.get("projects")), 2, "Has projects, certifications or achievements"),
        (len(_words(text)) >= 250, 2, "Enough content overall (250+ words)"),
    ], WEIGHTS["completeness"])


def clarity_score(parsed: dict) -> tuple[int, list[dict]]:
    text = parsed["text"]
    bullets = len(_BULLET.findall(text))
    sents = [s for s in re.split(r"(?<=[.!?])\s+|\n", text) if len(s.split()) > 4]
    long_ = sum(1 for s in sents if len(s.split()) > 38)
    return _grade([
        (bullets >= 5, 4, "Uses bullet points for achievements"),
        (long_ <= max(1, len(sents) * 0.08), 4, "Sentences are concise"),
        (len(_WEAK.findall(text)) <= 2, 3, "Avoids weak phrases ('responsible for', 'worked on', 'etc.')"),
        (not _FIRST_PERSON.search(text), 2, "Avoids first-person phrasing"),
        (len(re.findall(r"[A-Z]{12,}", text)) == 0, 2, "No long ALL-CAPS passages"),
    ], WEIGHTS["clarity"])


def content_strength(parsed: dict) -> tuple[int, list[dict]]:
    """General quality when no job description is given. Not a keyword score."""
    text = parsed["text"]
    bullets = [b.strip() for b in re.split(r"\n\s*[•\-–*▪●◦]\s+", "\n" + text)[1:]]
    first = [b.split()[0].lower().strip(".,;:") for b in bullets if b.split()]
    verb_ratio = sum(1 for w in first if w in ACTION_VERBS or w.endswith("ed")) / max(1, len(first))
    numbered = sum(1 for b in bullets if _NUM.search(b)) / max(1, len(bullets))
    skills = parsed["sections"].get("skills", "")
    return _grade([
        (verb_ratio >= 0.6, 8, "Bullets start with strong action verbs"),
        (numbered >= 0.25, 8, "Some achievements are quantified with real numbers"),
        (len(re.split(r"[,;|•\n]", skills)) >= 8, 5, "Skills section lists 8+ distinct skills"),
        (len(bullets) >= 8, 4, "Enough achievement bullets (8+)"),
    ], WEIGHTS["keywords"])


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9+#.]+", " ", s.lower()).strip()


ALIASES = {"js": "javascript", "ts": "typescript", "node": "node.js", "nodejs": "node.js", "k8s": "kubernetes", "postgres": "postgresql", "ml": "machine learning", "ai": "artificial intelligence"}


def skill_present(skill: str, resume_text: str) -> bool:
    n, hay = _norm(skill), " " + _norm(resume_text) + " "
    n = ALIASES.get(n, n)
    if not n:
        return False
    return f" {n} " in hay or any(f" {a} " in hay for a, full in ALIASES.items() if full == n)


def keyword_score(requirements: dict, resume_text: str) -> tuple[int, list[dict], dict]:
    """Required skills weigh 3x preferred/tools. Returns (score out of 25, checks, coverage detail)."""
    req = [s for s in requirements.get("required_skills", []) if s]
    pref = [s for s in [*requirements.get("preferred_skills", []), *requirements.get("tools", [])] if s and s not in req]
    found = {s: skill_present(s, resume_text) for s in [*req, *pref]}
    wt = len(req) * 3 + len(pref)
    got = sum(3 for s in req if found[s]) + sum(1 for s in pref if found[s])
    score = round(WEIGHTS["keywords"] * (got / wt)) if wt else 0
    detail = {
        "matching": [s for s in found if found[s]],
        "missing_required": [s for s in req if not found[s]],
        "missing_preferred": [s for s in pref if not found[s]],
        "required_coverage": round(100 * sum(found[s] for s in req) / len(req)) if req else None,
    }
    return score, [{"check": f"Required skills found: {sum(found[s] for s in req)}/{len(req)}", "passed": detail["required_coverage"] == 100, "points": score, "max": WEIGHTS["keywords"]}], detail


def formatting_issues(parsed: dict, file_type: str) -> list[str]:
    out, text = [], parsed["text"]
    if parsed.get("needs_ocr"):
        out.append("The file has little or no selectable text. ATS systems cannot read scanned images.")
    if "|" in text and text.count("|") > 14:
        out.append("Table or column layouts were detected. Many ATS parsers read tables out of order.")
    if len(_BULLET.findall(text)) == 0:
        out.append("No bullet points were detected. Bulleted achievements are easier for ATS and recruiters to scan.")
    if parsed.get("pages", 0) > 3:
        out.append("The resume is longer than 3 pages. Most recruiters prefer 1 to 2 pages.")
    out.extend(parsed.get("parse_notes", []))
    return out


def score_resume(parsed: dict, file_type: str, requirements: dict | None = None) -> dict:
    """Return the full deterministic report. ``requirements`` (extracted from a job description) enables keyword scoring."""
    cats: dict[str, dict] = {}
    for key, fn in (("parsing", lambda: parsing_score(parsed, file_type)), ("structure", lambda: structure_score(parsed)), ("completeness", lambda: completeness_score(parsed)), ("clarity", lambda: clarity_score(parsed))):
        sc, checks = fn()
        cats[key] = {"score": sc, "max": WEIGHTS[key], "checks": checks}
    detail: dict = {}
    if requirements and (requirements.get("required_skills") or requirements.get("preferred_skills")):
        sc, checks, detail = keyword_score(requirements, parsed["text"])
        cats["keywords"] = {"score": sc, "max": WEIGHTS["keywords"], "checks": checks, "label": "Keyword relevance (job-specific)"}
        mode = "job_specific"
    else:
        sc, checks = content_strength(parsed)
        cats["keywords"] = {"score": sc, "max": WEIGHTS["keywords"], "checks": checks, "label": "Content strength (general, not job-specific)"}
        mode = "general"
    total = sum(c["score"] for c in cats.values())
    missing = [k for k in ("summary", "experience", "education", "skills", "projects", "certifications") if k not in parsed["sections"] and k + "_2" not in parsed["sections"]]
    return {"score": int(total), "mode": mode, "categories": cats, "missing_sections": missing, "formatting_issues": formatting_issues(parsed, file_type), "keyword_detail": detail, "disclaimer": DISCLAIMER, "rubric_version": "1.0"}
