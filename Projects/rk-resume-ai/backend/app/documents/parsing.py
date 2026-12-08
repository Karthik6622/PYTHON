"""Upload validation, safe text extraction (PDF, DOCX) and resume section detection.

Documents are read locally. A scanned PDF with no text layer is read by the vision model (same approach as the personal_partner app).
Everything extracted is untrusted text.
"""

from __future__ import annotations

import io
import os
import re
import zipfile
from pathlib import PurePath

from app.core.config import get_settings
from app.core.errors import ApiError

PDF_MAGIC = b"%PDF-"
MAX_TEXT_CHARS = 60_000

SECTION_ALIASES = {
    "summary": ("professional summary", "summary", "profile", "objective", "career objective", "about me", "career summary", "professional profile"),
    "experience": ("professional experience", "work experience", "experience", "employment history", "employment", "work history", "career history", "internships"),
    "education": ("education", "academic qualifications", "academics", "qualifications", "academic background"),
    "skills": ("core skills", "technical skills", "skills", "key skills", "technologies", "technical expertise", "tools", "tech stack"),
    "projects": ("live ai projects", "projects", "personal projects", "academic projects", "key projects", "project experience"),
    "certifications": ("certifications", "certificates", "licenses", "courses", "training"),
    "achievements": ("achievements", "accomplishments", "awards", "honors", "honours"),
    "languages": ("languages", "language skills"),
    "links": ("links", "social", "profiles"),
}
_ALIAS_TO_KEY = {a: k for k, v in SECTION_ALIASES.items() for a in v}
_HEADING = re.compile(r"^[\s•\-–#*|:]*([A-Za-z][A-Za-z &/]{2,40}?)[\s:|]*$")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?:\+?\d{1,3}[\s\-]?)?(?:\(?\d{3,5}\)?[\s\-]?)?\d{3,5}[\s\-]?\d{4,6}")
_URL = re.compile(r"(?:https?://|www\.|linkedin\.com/|github\.com/)[^\s,;)>]+", re.I)


def clean_filename(name: str) -> str:
    base = PurePath(str(name).replace("\\", "/")).name
    base = re.sub(r"[^\w.\- ()]", "_", base).strip(" .")
    return (base or "resume")[:120]


def detect_type(filename: str, content_type: str, data: bytes) -> str:
    """Return 'pdf' or 'docx' only when the extension, declared type AND the file signature all agree."""
    ext = os.path.splitext(filename)[1].lower().lstrip(".")
    if ext not in ("pdf", "docx"):
        raise ApiError(415, "unsupported_type", "Please upload a PDF or DOCX file.")
    if ext == "pdf":
        if content_type and content_type.split(";")[0] not in ("application/pdf", "application/octet-stream", "application/x-pdf"):
            raise ApiError(415, "unsupported_type", "That file does not look like a PDF.")
        if not data.startswith(PDF_MAGIC):
            raise ApiError(415, "unsupported_type", "That file is not a real PDF.")
        _scan_pdf(data)
        return "pdf"
    if content_type and content_type.split(";")[0] not in ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/octet-stream", "application/zip"):
        raise ApiError(415, "unsupported_type", "That file does not look like a Word document.")
    _scan_docx(data)
    return "docx"


def _scan_pdf(data: bytes) -> None:
    """Reject PDFs that carry active content. They are never needed for a resume."""
    head = data[: min(len(data), 4_000_000)]
    for marker in (b"/JavaScript", b"/JS ", b"/Launch", b"/EmbeddedFile", b"/OpenAction", b"/RichMedia"):
        if marker in head:
            raise ApiError(422, "unsafe_file", "This PDF contains active or embedded content, so it cannot be accepted. Export a plain PDF and try again.")


def _scan_docx(data: bytes) -> None:
    if not data.startswith(b"PK"):
        raise ApiError(415, "unsupported_type", "That file is not a real Word document.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            if "word/document.xml" not in names:
                raise ApiError(415, "unsupported_type", "That file is not a real Word document.")
            if sum(i.file_size for i in z.infolist()) > 80_000_000:  # zip-bomb guard
                raise ApiError(422, "unsafe_file", "That document is too large once unpacked.")
            if any(n.lower().endswith(("vbaproject.bin",)) or "/embeddings/" in n.lower() for n in names):
                raise ApiError(422, "unsafe_file", "This document contains macros or embedded objects, so it cannot be accepted.")
    except zipfile.BadZipFile as exc:
        raise ApiError(415, "unsupported_type", "That file is not a real Word document.") from exc


def validate_upload(filename: str, content_type: str, data: bytes) -> str:
    s = get_settings()
    if not data:
        raise ApiError(400, "empty_file", "That file is empty.")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise ApiError(413, "too_large", f"That file is larger than {s.max_upload_mb} MB.")
    return detect_type(filename, content_type, data)


def extract_pdf(data: bytes) -> tuple[str, int, list[str]]:
    import pymupdf

    notes: list[str] = []
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ApiError(422, "corrupt_file", "That PDF could not be opened. It may be damaged.") from exc
    with doc:
        if doc.needs_pass:
            raise ApiError(422, "password_pdf", "That PDF is password protected. Remove the password and upload it again.")
        pages = doc.page_count
        limit = get_settings().max_pdf_pages
        if pages > limit:
            notes.append(f"Only the first {limit} pages were read.")
        parts = [doc[i].get_text("text", sort=True) for i in range(min(pages, limit))]
    return "\n".join(parts), pages, notes


def extract_docx(data: bytes) -> tuple[str, int, list[str]]:
    from docx import Document

    try:
        d = Document(io.BytesIO(data))
    except Exception as exc:
        raise ApiError(422, "corrupt_file", "That Word file could not be opened. It may be damaged.") from exc
    lines = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            seen: list[str] = []
            for c in row.cells:
                if c.text.strip() and c.text.strip() not in seen:
                    seen.append(c.text.strip())
            lines.append(" | ".join(seen))
    return "\n".join(lines), 0, []


def normalize_text(text: str) -> str:
    text = text.replace("\x00", "").replace("\u00a0", " ").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:MAX_TEXT_CHARS]


def detect_sections(text: str) -> dict[str, str]:
    """Split text at recognised headings. Returns {section_key: body}. 'header' holds everything before the first heading."""
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in text.split("\n"):
        stripped = line.strip()
        m = _HEADING.match(stripped) if stripped and len(stripped) <= 42 else None
        key = _ALIAS_TO_KEY.get(re.sub(r"\s+", " ", m.group(1).strip().lower())) if m else None
        if key:
            current = key if key not in sections else key + "_2"
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def contact_info(text: str) -> dict:
    head = "\n".join(text.split("\n")[:14])
    email = _EMAIL.search(head) or _EMAIL.search(text)
    phone = next((m.group(0) for m in _PHONE.finditer(head) if len(re.sub(r"\D", "", m.group(0))) >= 10), "")
    links = _URL.findall(text)
    return {"email": email.group(0) if email else "", "phone": phone.strip(), "links": list(dict.fromkeys(links))[:6]}


def parse_document(file_type: str, data: bytes) -> dict:
    """Extract text and structure. Raises ApiError with a user-safe message when the file cannot be used."""
    raw, pages, notes = extract_pdf(data) if file_type == "pdf" else extract_docx(data)
    text = normalize_text(raw)
    return {"text": text, "pages": pages, "parse_notes": notes, "sections": detect_sections(text), "contact": contact_info(text), "needs_ocr": len(text) < 40}
