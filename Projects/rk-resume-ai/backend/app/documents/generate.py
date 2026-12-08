"""Real PDF (ReportLab) and DOCX (python-docx) generation for the six resume templates, the ATS report and Naukri text.

ATS-focused templates use a single column, plain headings and no graphics. Unicode is supported through a bundled DejaVu font.
"""

from __future__ import annotations

import io
import re
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONT_DIR = Path(__file__).parent / "fonts"
_FONTS_READY = False

TEMPLATES = {
    "classic_ats": {"name": "Classic ATS", "premium": False, "accent": "#000000", "head": "caps_rule", "body": 10, "margin": 18, "desc": "Single column, plain headings, maximum parser compatibility."},
    "modern_professional": {"name": "Modern Professional", "premium": True, "accent": "#1F4E79", "head": "color_rule", "body": 10, "margin": 17, "desc": "Clean colour accents with a strong header, still single column."},
    "software_engineer": {"name": "Software Engineer", "premium": True, "accent": "#0F766E", "head": "color_rule", "body": 9.6, "margin": 16, "desc": "Skills and projects first, compact spacing for technical roles."},
    "ai_engineer": {"name": "AI Engineer", "premium": True, "accent": "#4F46E5", "head": "color_rule", "body": 9.6, "margin": 16, "desc": "Highlights AI projects, models and tooling."},
    "qa_automation": {"name": "QA Automation Engineer", "premium": True, "accent": "#B45309", "head": "color_rule", "body": 9.6, "margin": 16, "desc": "Automation frameworks, test coverage and tooling up front."},
    "executive_minimal": {"name": "Executive Minimal", "premium": True, "accent": "#111827", "head": "caps_rule", "body": 10.4, "margin": 20, "desc": "Generous whitespace for senior profiles."},
}
DEFAULT_ORDER = ["summary", "experience", "skills", "projects", "education", "certifications", "achievements", "languages"]
TITLES = {"summary": "Professional Summary", "experience": "Professional Experience", "skills": "Core Skills", "projects": "Projects", "education": "Education", "certifications": "Certifications", "achievements": "Achievements", "languages": "Languages"}
ORDERS = {"software_engineer": ["summary", "skills", "experience", "projects", "education", "certifications", "achievements", "languages"], "ai_engineer": ["summary", "skills", "projects", "experience", "education", "certifications", "achievements", "languages"], "qa_automation": ["summary", "skills", "experience", "projects", "certifications", "education", "achievements", "languages"]}


def _fonts() -> tuple[str, str, str]:
    global _FONTS_READY
    if not _FONTS_READY:
        for name, file in (("DejaVu", "DejaVuSans.ttf"), ("DejaVu-Bold", "DejaVuSans-Bold.ttf"), ("DejaVu-Italic", "DejaVuSans-Oblique.ttf")):
            pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))
        pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu-Italic", boldItalic="DejaVu-Bold")
        _FONTS_READY = True
    return "DejaVu", "DejaVu-Bold", "DejaVu-Italic"


def _order(resume: dict, template: str) -> list[str]:
    custom = [k for k in resume.get("section_order") or [] if k in TITLES]
    base = custom or ORDERS.get(template, DEFAULT_ORDER)
    return base + [k for k in DEFAULT_ORDER if k not in base]


def _has(resume: dict, key: str) -> bool:
    return bool(resume.get(key))


def _contact_line(r: dict) -> list[str]:
    c = r.get("contact") or {}
    return [x for x in [c.get("location"), c.get("phone"), c.get("email"), *(c.get("links") or [])] if x]


def _dates(e: dict) -> str:
    a, b = (e.get("start") or "").strip(), (e.get("end") or "").strip()
    return " – ".join(x for x in (a, b) if x)


def _skills_lines(r: dict) -> list[tuple[str, str]]:
    out = []
    for g in r.get("skills") or []:
        items = ", ".join(i for i in g.get("items") or [] if i)
        if items:
            out.append(((g.get("group") or "").strip(), items))
    return out


# ------------------------------------------------------------------------------------------------ PDF
def resume_pdf(resume: dict, template: str = "classic_ats") -> bytes:
    t = TEMPLATES.get(template, TEMPLATES["classic_ats"])
    reg, bold, ital = _fonts()
    acc = colors.HexColor(t["accent"])
    body = t["body"]
    buf = io.BytesIO()
    m = t["margin"] * mm
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=m, rightMargin=m, topMargin=m * 0.9, bottomMargin=m * 0.9, title=(resume.get("name") or "Resume")[:100], author=(resume.get("name") or "")[:100])
    base = ParagraphStyle("b", fontName=reg, fontSize=body, leading=body * 1.38, alignment=TA_LEFT, textColor=colors.HexColor("#111111"))
    st = {
        "name": ParagraphStyle("n", parent=base, fontName=bold, fontSize=22 if template != "classic_ats" else 20, leading=26, textColor=acc, spaceAfter=2),
        "headline": ParagraphStyle("h", parent=base, fontSize=body + 1.4, textColor=colors.HexColor("#374151"), spaceAfter=3),
        "contact": ParagraphStyle("c", parent=base, fontSize=body - 0.8, textColor=colors.HexColor("#374151"), spaceAfter=6),
        "sec": ParagraphStyle("s", parent=base, fontName=bold, fontSize=body + 1.2, textColor=acc, spaceBefore=9, spaceAfter=2),
        "role": ParagraphStyle("r", parent=base, fontName=bold, spaceBefore=4),
        "meta": ParagraphStyle("m", parent=base, fontName=ital, fontSize=body - 0.6, textColor=colors.HexColor("#4B5563")),
    }
    P = lambda text, style="b": Paragraph(escape(str(text)), st.get(style, base))  # noqa: E731

    def heading(key: str) -> list:
        label = TITLES[key].upper() if t["head"] == "caps_rule" else TITLES[key]
        return [Paragraph(escape(label), st["sec"]), HRFlowable(width="100%", thickness=0.8, color=acc, spaceAfter=3)]

    def bullets(items: list[str]) -> ListFlowable:
        return ListFlowable([ListItem(Paragraph(escape(b), base), leftIndent=11, bulletColor=acc) for b in items if b], bulletType="bullet", start="•", leftIndent=11, bulletFontSize=body)

    story: list = []
    if resume.get("name"):
        story.append(P(resume["name"], "name"))
    if resume.get("headline"):
        story.append(P(resume["headline"], "headline"))
    cl = _contact_line(resume)
    if cl:
        story.append(Paragraph(escape("  |  ".join(cl)), st["contact"]))
    for key in _order(resume, template):
        if not _has(resume, key):
            continue
        block = heading(key)
        if key == "summary":
            block.append(P(resume["summary"]))
        elif key == "experience":
            for e in resume["experience"]:
                head = f"<b>{escape(e.get('title') or '')}</b>" + (f" — {escape(e['company'])}" if e.get("company") else "")
                d = _dates(e)
                row = Table([[Paragraph(head, base), Paragraph(escape(d), ParagraphStyle("d", parent=base, alignment=2, fontName=ital))]], colWidths=[None, 42 * mm])
                row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
                item = [row]
                if e.get("location"):
                    item.append(P(e["location"], "meta"))
                if e.get("bullets"):
                    item.append(bullets(e["bullets"]))
                block.append(KeepTogether(item[:2]))
                block.extend(item[2:])
        elif key == "skills":
            for g, items in _skills_lines(resume):
                block.append(Paragraph((f"<b>{escape(g)}:</b> " if g else "") + escape(items), base))
        elif key == "projects":
            for p in resume["projects"]:
                head = f"<b>{escape(p.get('name') or '')}</b>" + (f" | {escape(p['link'])}" if p.get("link") else "")
                block.append(Paragraph(head, st["role"]))
                if p.get("description"):
                    block.append(P(p["description"]))
                if p.get("tech"):
                    block.append(Paragraph("<i>Tech: " + escape(", ".join(p["tech"])) + "</i>", st["meta"]))
                if p.get("bullets"):
                    block.append(bullets(p["bullets"]))
        elif key == "education":
            for ed in resume["education"]:
                block.append(Paragraph(f"<b>{escape(ed.get('degree') or '')}</b>" + (f" — {escape(ed['institution'])}" if ed.get("institution") else "") + (f"  <i>({escape(_dates(ed))})</i>" if _dates(ed) else ""), base))
                if ed.get("details"):
                    block.append(P(ed["details"], "meta"))
        else:
            vals = resume[key]
            block.append(bullets(vals) if key != "languages" else P(", ".join(vals)))
        story.extend(block)
    if not story:
        story.append(P("(empty resume)"))
    doc.build(story)
    return buf.getvalue()


# ------------------------------------------------------------------------------------------------ DOCX
def _rule(paragraph, color: str) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    b = OxmlElement("w:pBdr")
    bot = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", color.lstrip("#"))):
        bot.set(qn(k), v)
    b.append(bot)
    pPr.append(b)


def resume_docx(resume: dict, template: str = "classic_ats") -> bytes:
    t = TEMPLATES.get(template, TEMPLATES["classic_ats"])
    d = Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
    sec.left_margin = sec.right_margin = Inches(t["margin"] / 25.4)
    sec.top_margin = sec.bottom_margin = Inches(t["margin"] * 0.9 / 25.4)
    normal = d.styles["Normal"]
    normal.font.name = "Calibri"
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.font.size = Pt(t["body"] + 0.5)
    normal.paragraph_format.space_after = Pt(2)
    acc = RGBColor.from_string(t["accent"].lstrip("#").upper())

    def para(text="", bold=False, italic=False, size=None, color=None, after=None, before=None, align=None):  # noqa: ANN001, ANN202
        p = d.add_paragraph()
        r = p.add_run(text)
        r.bold, r.italic = bold, italic
        if size:
            r.font.size = Pt(size)
        if color is not None:
            r.font.color.rgb = color
        if after is not None:
            p.paragraph_format.space_after = Pt(after)
        if before is not None:
            p.paragraph_format.space_before = Pt(before)
        if align:
            p.alignment = align
        return p

    if resume.get("name"):
        para(resume["name"], bold=True, size=21, color=acc, after=0)
    if resume.get("headline"):
        para(resume["headline"], size=t["body"] + 1.5, color=RGBColor(0x37, 0x41, 0x51), after=1)
    cl = _contact_line(resume)
    if cl:
        para("  |  ".join(cl), size=t["body"] - 0.5, color=RGBColor(0x37, 0x41, 0x51), after=4)

    def heading(key: str) -> None:
        p = para(TITLES[key].upper() if t["head"] == "caps_rule" else TITLES[key], bold=True, size=t["body"] + 1.8, color=acc, before=9, after=2)
        _rule(p, t["accent"])
        p.paragraph_format.keep_with_next = True

    def bullet(text: str) -> None:
        p = d.add_paragraph(style="List Bullet")
        p.add_run(text)
        p.paragraph_format.space_after = Pt(1)

    for key in _order(resume, template):
        if not _has(resume, key):
            continue
        heading(key)
        if key == "summary":
            para(resume["summary"])
        elif key == "experience":
            for e in resume["experience"]:
                p = d.add_paragraph()
                p.paragraph_format.space_before, p.paragraph_format.keep_with_next = Pt(4), True
                p.paragraph_format.tab_stops.add_tab_stop(sec.page_width - sec.left_margin - sec.right_margin, alignment=2)
                r = p.add_run(e.get("title") or "")
                r.bold = True
                if e.get("company"):
                    p.add_run(" — " + e["company"])
                if _dates(e):
                    r2 = p.add_run("\t" + _dates(e))
                    r2.italic = True
                if e.get("location"):
                    para(e["location"], italic=True, size=t["body"] - 0.5, after=1)
                for b in e.get("bullets") or []:
                    bullet(b)
        elif key == "skills":
            for g, items in _skills_lines(resume):
                p = d.add_paragraph()
                if g:
                    p.add_run(g + ": ").bold = True
                p.add_run(items)
        elif key == "projects":
            for pr in resume["projects"]:
                p = d.add_paragraph()
                p.paragraph_format.space_before, p.paragraph_format.keep_with_next = Pt(4), True
                p.add_run(pr.get("name") or "").bold = True
                if pr.get("link"):
                    p.add_run(" | " + pr["link"])
                if pr.get("description"):
                    para(pr["description"], after=1)
                if pr.get("tech"):
                    para("Tech: " + ", ".join(pr["tech"]), italic=True, size=t["body"] - 0.5, after=1)
                for b in pr.get("bullets") or []:
                    bullet(b)
        elif key == "education":
            for ed in resume["education"]:
                p = d.add_paragraph()
                p.add_run(ed.get("degree") or "").bold = True
                if ed.get("institution"):
                    p.add_run(" — " + ed["institution"])
                if _dates(ed):
                    p.add_run("  (" + _dates(ed) + ")").italic = True
                if ed.get("details"):
                    para(ed["details"], italic=True, size=t["body"] - 0.5, after=1)
        elif key == "languages":
            para(", ".join(resume["languages"]))
        else:
            for v in resume[key]:
                bullet(v)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


# ------------------------------------------------------------------------------------------------ reports
def ats_report_pdf(report: dict, advice: dict | None, filename: str) -> bytes:
    reg, bold, ital = _fonts()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title="ATS analysis report")
    b = ParagraphStyle("b", fontName=reg, fontSize=9.6, leading=13.5)
    h = ParagraphStyle("h", parent=b, fontName=bold, fontSize=12.5, textColor=colors.HexColor("#4F46E5"), spaceBefore=10, spaceAfter=3)
    story = [Paragraph("ATS Analysis Report", ParagraphStyle("t", parent=b, fontName=bold, fontSize=20, leading=24)), Paragraph(escape(f"File: {filename}  ·  Generated {datetime.now(timezone.utc):%d %b %Y}"), b), Spacer(1, 6)]
    story.append(Paragraph(f"Estimated ATS score: <b>{report['score']}/100</b> ({'job-specific' if report['mode'] == 'job_specific' else 'general quality'})", ParagraphStyle("sc", parent=b, fontSize=14, leading=18)))
    story.append(Paragraph(escape(report["disclaimer"]), ParagraphStyle("d", parent=b, fontName=ital, textColor=colors.HexColor("#6B7280"))))
    story.append(Paragraph("Score breakdown", h))
    rows = [["Category", "Score"]] + [[c.get("label") or k.title(), f"{c['score']}/{c['max']}"] for k, c in report["categories"].items()]
    tbl = Table(rows, colWidths=[110 * mm, 30 * mm])
    tbl.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), reg), ("FONTNAME", (0, 0), (-1, 0), bold), ("FONTSIZE", (0, 0), (-1, -1), 9.5), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2FF"))]))
    story.append(tbl)
    for title, items in (("Missing sections", report.get("missing_sections")), ("Formatting issues", report.get("formatting_issues")), ("Strengths", (advice or {}).get("strengths")), ("Issues", (advice or {}).get("issues"))):
        if items:
            story.append(Paragraph(title, h))
            story.append(ListFlowable([ListItem(Paragraph(escape(str(i)), b)) for i in items], bulletType="bullet", start="•", leftIndent=11))
    recs = (advice or {}).get("recommendations") or []
    if recs:
        story.append(Paragraph("Recommendations", h))
        for r in recs:
            story.append(KeepTogether([Paragraph(f"<b>{escape(r.get('area', ''))}</b> ({escape(r.get('severity', ''))})", b), Paragraph("<b>What is wrong:</b> " + escape(r.get("issue", "")), b), Paragraph("<b>Why it matters:</b> " + escape(r.get("why", "")), b), Paragraph("<b>How to improve:</b> " + escape(r.get("how", "")), b), Paragraph("<b>Suggested wording:</b> " + escape(r.get("suggested_wording", "")), b), Spacer(1, 5)]))
    doc.build(story)
    return buf.getvalue()


def naukri_text(sections: dict) -> str:
    lines: list[str] = []
    for key, val in sections.items():
        lines.append(key.replace("_", " ").upper())
        if isinstance(val, list):
            for v in val:
                lines.append("- " + (", ".join(f"{k}: {x}" for k, x in v.items() if x) if isinstance(v, dict) else str(v)))
        else:
            lines.append(str(val))
        lines.append("")
    return "\n".join(lines).strip() + "\n"
