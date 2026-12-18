"""Requirement documents: the customer's specification is the primary source of test design; the website says where and how it is tested.

Upload -> the full text is read (PDF, Word, text, Markdown, CSV, JSON, Excel; images and scanned pages are transcribed by the vision model) ->
the text is cut into overlapping chunks and every chunk is read by a model in parallel, which lists EVERY requirement it states (nothing
summarised away) -> the lists are merged into one numbered requirement catalogue (REQ-001 ...). Scenario and test case design receive the
catalogue as the primary source; discovery supplies the views and controls.

Files live in the project folder (``<projects_dir>/<id>/requirements``), so they belong to the project and its owner and are deleted with it.
"""

from __future__ import annotations

import base64
import difflib
import io
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path, PurePath
from typing import Any

from pydantic import Field

from ats.ai.base import Agent
from ats.ai.client import ModelClient
from ats.config import get_settings
from ats.logging_setup import get_logger
from ats.models import _Model

LOGGER = get_logger("requirements")
TEXT_TYPES = ("txt", "md", "csv", "json", "feature", "html", "htm", "xml", "yaml", "yml")
IMAGE_TYPES = ("png", "jpg", "jpeg", "webp")
ACCEPTED_TYPES = ["pdf", "docx", "xlsx", *TEXT_TYPES, *IMAGE_TYPES]
MAX_FILE_MB = 25
MAX_FILES = 10
MAX_PDF_PAGES = 400
CHUNK_CHARS = 7000
CHUNK_OVERLAP = 600
MIN_PAGE_TEXT = 40  # a PDF page with less text than this is probably scanned: it is read by the vision model
_LOCK = threading.Lock()


class DocumentError(RuntimeError):
    """A document could not be read; the message is safe to show."""


# ----------------------------------------------------------------------------------------
# reading files
# ----------------------------------------------------------------------------------------
def clean_name(name: str) -> str:
    base = PurePath(str(name).replace("\\", "/")).name
    base = re.sub(r"[^\w.\- ()]+", "_", base).strip(" .")
    return (base or "document")[:100]


def extension(name: str) -> str:
    return PurePath(name).suffix.lower().lstrip(".")


def _plain(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(encoding)
        except UnicodeError:
            continue
    return data.decode("latin-1")


def _image_to_jpeg(data: bytes, side: int = 1800) -> bytes:
    from PIL import Image

    with Image.open(io.BytesIO(data)) as image:
        image.load()
        flat = image.convert("RGB")
        flat.thumbnail((side, side))
        out = io.BytesIO()
        flat.save(out, format="JPEG", quality=88)
    return out.getvalue()


def transcribe_image(data: bytes, client: ModelClient | None = None) -> str:
    """Every word of an image of a document (a scan, a screenshot of a spec, a wireframe), read by the vision model."""
    try:
        jpeg = _image_to_jpeg(data)
    except Exception as exc:  # noqa: BLE001
        raise DocumentError("An image in the document could not be opened.") from exc
    client = client or ModelClient()
    prompt = ("Transcribe this page of a software requirements document completely and exactly: every heading, sentence, list item, "
              "table row (as 'cell | cell'), label and note, in reading order. For a wireframe or screenshot also list each screen element "
              "and its text. Reply with the transcription only.")  # fmt: skip
    url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
    messages = [{"role": "user", "content": [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": url}}]}]
    text, _ = client.complete(messages, thinking=False, temperature=0.0, role="vision")
    return text.strip()


def _pdf_text(data: bytes, use_vision: bool) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise DocumentError("PDF support is missing (pip install pypdf).") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentError("That PDF is password protected. Remove the password and upload it again.")
        pages = list(reader.pages[:MAX_PDF_PAGES])
    except DocumentError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DocumentError("That PDF could not be opened. It may be damaged.") from exc
    texts: list[str] = []
    scanned: list[tuple[int, bytes]] = []
    for number, page in enumerate(pages, 1):
        text = (page.extract_text() or "").strip()
        texts.append(text)
        if len(text) < MIN_PAGE_TEXT and use_vision:
            images = list(getattr(page, "images", []) or [])
            if images:
                scanned.append((number - 1, images[0].data))
    if scanned:  # scanned pages: read their picture, several pages at once
        with ThreadPoolExecutor(max_workers=4) as pool:
            for (index, _), text in zip(scanned, pool.map(lambda item: _safe_transcribe(item[1]), scanned)):
                if text:
                    texts[index] = text
    return "\n\n".join(f"[Page {i + 1}]\n{t}" for i, t in enumerate(texts) if t)


def _safe_transcribe(data: bytes) -> str:
    try:
        return transcribe_image(data)
    except Exception as exc:  # noqa: BLE001 - one unreadable picture must not lose the rest of the document
        LOGGER.warning("A scanned page could not be read: %s", type(exc).__name__)
        return ""


def _docx_text(data: bytes) -> str:
    try:
        from docx import Document
    except ImportError as exc:
        raise DocumentError("Word support is missing (pip install python-docx).") from exc
    try:
        document = Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise DocumentError("That Word file could not be opened. Save it as .docx and try again.") from exc
    lines: list[str] = []
    body = document.element.body
    paragraphs = {id(p._element): p for p in document.paragraphs}
    tables = {id(t._element): t for t in document.tables}
    for child in body.iterchildren():  # paragraphs and tables in document order, so a table stays next to the text that explains it
        if id(child) in paragraphs:
            p = paragraphs[id(child)]
            text = p.text.strip()
            if text:
                style = (p.style.name or "").lower() if p.style is not None else ""
                lines.append(("## " if style.startswith("heading") else "- " if "list" in style else "") + text)
        elif id(child) in tables:
            for row in tables[id(child)].rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                if any(cells):
                    lines.append(" | ".join(dict.fromkeys(cells)))
    return "\n".join(lines)


def _xlsx_text(data: bytes) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise DocumentError("Excel support is missing (pip install openpyxl).") from exc
    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise DocumentError("That Excel file could not be opened.") from exc
    lines: list[str] = []
    for sheet in book.worksheets:
        lines.append(f"## Sheet: {sheet.title}")
        for row in sheet.iter_rows(values_only=True):
            cells = ["" if v is None else str(v).strip() for v in row]
            if any(cells):
                lines.append(" | ".join(cells).rstrip(" |"))
    return "\n".join(lines)


def extract_text(name: str, data: bytes, use_vision: bool = True) -> str:
    """The complete text of a document (nothing is cut off)."""
    kind = extension(name)
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise DocumentError(f"{name} is larger than {MAX_FILE_MB} MB.")
    if kind == "pdf":
        text = _pdf_text(data, use_vision)
    elif kind == "docx":
        text = _docx_text(data)
    elif kind == "xlsx":
        text = _xlsx_text(data)
    elif kind in IMAGE_TYPES:
        if not use_vision:
            raise DocumentError("Reading images needs the AI model; set the model key first.")
        text = transcribe_image(data)
    elif kind in TEXT_TYPES:
        text = _plain(data)
        if kind in ("html", "htm"):
            text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
            text = re.sub(r"<[^>]+>", " ", text)
    else:
        raise DocumentError(f"{name}: .{kind} files are not supported. Use PDF, Word, Excel, text, Markdown or an image.")
    text = re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", text.replace("\x00", ""))).strip()
    if not text:
        raise DocumentError(f"{name}: no readable text was found in it.")
    return text


def chunks(text: str, size: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Overlapping pieces that end at a paragraph or line break, so no requirement is cut in two without its other half in the next piece."""
    if len(text) <= size:
        return [text]
    out, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = max(text.rfind("\n\n", start + size // 2, end), text.rfind("\n", start + size // 2, end))
            end = cut if cut > start else end
        out.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [c for c in out if c]


# ----------------------------------------------------------------------------------------
# understanding: every requirement the document states
# ----------------------------------------------------------------------------------------
class Requirement(_Model):
    req_id: str = ""
    title: str
    description: str = ""
    type: str = "functional"  # functional | validation | ui | security | performance | business_rule | data | integration | non_functional
    priority: str = "Medium"
    acceptance_criteria: list[str] = Field(default_factory=list)
    screen: str = ""  # the screen / page / feature it belongs to, as the document names it
    source: str = ""  # document name and section


class RequirementList(_Model):
    requirements: list[Requirement] = Field(default_factory=list)


class RequirementsAgent(Agent):
    name = "requirements"
    thinking = False
    temperature = 0.1

    def extract(self, document: str, part: str, number: int, total: int, project_id: str = "") -> list[Requirement]:
        payload = {"document": document, "part": f"{number} of {total}", "text": part}
        return self.invoke("requirements.extract", payload, RequirementList, project_id=project_id).requirements


def _key(text: str) -> str:
    return re.sub(r"[\W_]+", " ", (text or "").lower()).strip()


def merge_requirements(found: list[Requirement]) -> list[Requirement]:
    """One catalogue: the same requirement read twice (the chunk overlap, or a repeated statement) is kept once with all its criteria."""
    merged: list[Requirement] = []
    for item in found:
        if not item.title.strip():
            continue
        twin = next((m for m in merged if _key(m.title) == _key(item.title) or (
            _key(m.screen) == _key(item.screen) and difflib.SequenceMatcher(None, _key(m.title + " " + m.description), _key(item.title + " " + item.description)).ratio() > 0.86
        )), None)  # fmt: skip
        if twin is None:
            merged.append(item.model_copy(deep=True))
            continue
        known = {_key(c) for c in twin.acceptance_criteria}
        twin.acceptance_criteria += [c for c in item.acceptance_criteria if _key(c) not in known]
        if len(item.description) > len(twin.description):
            twin.description = item.description
    for number, item in enumerate(merged, 1):
        item.req_id = f"REQ-{number:03d}"
    return merged


# ----------------------------------------------------------------------------------------
# per-project store
# ----------------------------------------------------------------------------------------
class RequirementStore:
    def __init__(self, base: Path | None = None) -> None:
        self.base = base

    def folder(self, project_id: str) -> Path:
        root = self.base or get_settings().projects_dir
        path = Path(root) / re.sub(r"[^a-zA-Z0-9_-]", "", project_id) / "requirements"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _index_path(self, project_id: str) -> Path:
        return self.folder(project_id) / "index.json"

    def index(self, project_id: str) -> dict[str, Any]:
        try:
            return json.loads(self._index_path(project_id).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"documents": [], "requirements": [], "updated_at": ""}

    def _save_index(self, project_id: str, data: dict[str, Any]) -> None:
        data["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        tmp = self._index_path(project_id).with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self._index_path(project_id))

    def documents(self, project_id: str) -> list[dict[str, Any]]:
        return self.index(project_id).get("documents", [])

    def requirements(self, project_id: str) -> list[Requirement]:
        return [Requirement.model_validate(r) for r in self.index(project_id).get("requirements", [])]

    def text_of(self, project_id: str, name: str) -> str:
        path = self.folder(project_id) / (clean_name(name) + ".txt")
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    def add(self, project_id: str, name: str, text: str) -> None:
        name = clean_name(name)
        with _LOCK:
            (self.folder(project_id) / (name + ".txt")).write_text(text, encoding="utf-8")
            data = self.index(project_id)
            docs = [d for d in data.get("documents", []) if d.get("name") != name]
            docs.append({"name": name, "chars": len(text), "words": len(text.split()), "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            data["documents"] = docs
            self._save_index(project_id, data)

    def remove(self, project_id: str, name: str) -> None:
        name = clean_name(name)
        with _LOCK:
            (self.folder(project_id) / (name + ".txt")).unlink(missing_ok=True)
            data = self.index(project_id)
            data["documents"] = [d for d in data.get("documents", []) if d.get("name") != name]
            remaining = data["documents"]
            data["requirements"] = [r for r in data.get("requirements", []) if remaining and not str(r.get("source", "")).startswith(name)]
            self._save_index(project_id, data)

    def set_requirements(self, project_id: str, items: list[Requirement]) -> None:
        with _LOCK:
            data = self.index(project_id)
            data["requirements"] = [r.model_dump() for r in items]
            self._save_index(project_id, data)


class RequirementService:
    """Read uploaded documents and keep the project's requirement catalogue."""

    def __init__(self, repo: Any = None, store: RequirementStore | None = None, agent: RequirementsAgent | None = None) -> None:
        self.repo = repo
        self.store = store or RequirementStore()
        self._agent = agent

    @property
    def agent(self) -> RequirementsAgent:
        if self._agent is None:
            self._agent = RequirementsAgent(repository=self.repo)
        return self._agent

    def add_documents(self, project_id: str, files: list[tuple[str, bytes]], progress: Any = None) -> dict[str, Any]:
        """Read each file, store its text and rebuild the requirement catalogue. Returns {"added": [...], "errors": [...], "requirements": n}."""
        say = progress or (lambda message, *a, **k: None)
        configured = get_settings().model.configured
        added, errors = [], []
        if len(self.store.documents(project_id)) + len(files) > MAX_FILES:
            raise DocumentError(f"A project can hold at most {MAX_FILES} requirement documents.")
        for number, (name, data) in enumerate(files, 1):
            say(f"Reading {name} ({number} of {len(files)})", 0.05 + 0.25 * (number - 1) / max(len(files), 1))
            try:
                text = extract_text(name, data, use_vision=configured)
            except DocumentError as exc:
                errors.append(str(exc))
                continue
            self.store.add(project_id, name, text)
            added.append({"name": clean_name(name), "words": len(text.split())})
        count = self.rebuild(project_id, progress) if added else len(self.store.requirements(project_id))
        return {"added": added, "errors": errors, "requirements": count}

    def remove_document(self, project_id: str, name: str, progress: Any = None) -> int:
        self.store.remove(project_id, name)
        return self.rebuild(project_id, progress)

    def rebuild(self, project_id: str, progress: Any = None) -> int:
        """Read every stored document again, chunk by chunk in parallel, and replace the catalogue. Returns the number of requirements."""
        say = progress or (lambda message, *a, **k: None)
        docs = self.store.documents(project_id)
        if not docs:
            self.store.set_requirements(project_id, [])
            return 0
        if not get_settings().model.configured:
            self.store.set_requirements(project_id, [])
            return 0
        jobs = []
        for doc in docs:
            parts = chunks(self.store.text_of(project_id, doc["name"]))
            jobs += [(doc["name"], part, number, len(parts)) for number, part in enumerate(parts, 1)]
        say(f"Reading every requirement in {len(docs)} document(s): {len(jobs)} part(s), several at a time", 0.35)
        done = [0]

        def read(job: tuple[str, str, int, int]) -> list[Requirement]:
            name, part, number, total = job
            try:
                items = self.agent.extract(name, part, number, total, project_id)
            except Exception as exc:  # noqa: BLE001 - retried once on its own; a lost part is reported, never silently dropped
                LOGGER.warning("Requirements in %s part %s: %s", name, number, type(exc).__name__)
                try:
                    items = self.agent.extract(name, part, number, total, project_id)
                except Exception:  # noqa: BLE001
                    items = [Requirement(title=f"Unread part {number} of {name}", type="non_functional", priority="High",
                                         description="This part of the document could not be read by the AI. Review it manually.", source=f"{name} part {number}")]  # fmt: skip
            for item in items:
                item.source = item.source or f"{name} part {number}"
                if not item.source.startswith(name):
                    item.source = f"{name}: {item.source}"
            done[0] += 1
            say(f"Read part {done[0]} of {len(jobs)}", 0.35 + 0.6 * done[0] / len(jobs))
            return items

        with ThreadPoolExecutor(max_workers=min(6, len(jobs))) as pool:
            found = [item for items in pool.map(read, jobs) for item in items]
        catalogue = merge_requirements(found)
        self.store.set_requirements(project_id, catalogue)
        say(f"{len(catalogue)} requirements found", 1.0)
        return len(catalogue)

    def context(self, project_id: str, max_chars: int = 60000) -> str:
        """The requirement catalogue as the primary design input for the models ('' when the project has no documents)."""
        items = self.store.requirements(project_id)
        if not items:
            return ""
        lines = ["REQUIREMENTS DOCUMENT (primary source: every requirement below must be covered; cite its id, e.g. REQ-004, in the description):"]
        for r in items:
            line = f"{r.req_id} [{r.type}, {r.priority}]" + (f" ({r.screen})" if r.screen else "") + f" {r.title}: {r.description}"
            if r.acceptance_criteria:
                line += " | Acceptance: " + "; ".join(r.acceptance_criteria)
            lines.append(line)
        text = "\n".join(lines)
        return text if len(text) <= max_chars else text[:max_chars] + "\n[more requirements are in the project's document]"


__all__ = ["ACCEPTED_TYPES", "DocumentError", "Requirement", "RequirementService", "RequirementStore", "chunks", "extract_text", "merge_requirements"]
