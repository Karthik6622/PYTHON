"""Shared API helpers: ownership checks and serialisers."""

from __future__ import annotations

from typing import TypeVar

from sqlalchemy.orm import Session

from app.core.errors import ApiError

M = TypeVar("M")


def owned(db: Session, model: type[M], obj_id: str, user_id: str, what: str = "item") -> M:
    """Load a row only if it belongs to the caller. A missing row and someone else's row give the same 404."""
    obj = db.get(model, obj_id) if obj_id and len(obj_id) <= 40 else None
    if obj is None or getattr(obj, "user_id", None) != user_id:
        raise ApiError(404, "not_found", f"We could not find that {what}.")
    return obj


def resume_out(r) -> dict:  # noqa: ANN001
    p = r.parsed_content or {}
    return {"id": r.id, "filename": r.original_filename, "file_type": r.file_type, "size_bytes": r.size_bytes, "created_at": r.created_at.isoformat(), "pages": p.get("pages", 0), "sections": sorted(k for k in (p.get("sections") or {}) if k != "header"), "words": len((p.get("text") or "").split()), "source": r.source, "parse_notes": p.get("parse_notes", [])}
