"""Upload validation: extension, real media signature, size limit, safe file names."""

from __future__ import annotations

import re
from pathlib import Path
from typing import BinaryIO

from config import SUPPORTED_EXTENSIONS
from models.errors import ValidationError

_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_name(name: str) -> str:
    """A file name that cannot escape its folder or inject shell/path characters."""
    stem = Path(name).stem or "video"
    suffix = Path(name).suffix.lower()
    cleaned = _SAFE_RE.sub("_", stem).strip("._") or "video"
    return f"{cleaned[:80]}{suffix}"


def validate_extension(name: str) -> str:
    suffix = Path(name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValidationError(f"'{suffix or 'no extension'}' is not supported. Upload one of: {', '.join(e.upper().lstrip('.') for e in SUPPORTED_EXTENSIONS)}.")
    return suffix


def detect_container(header: bytes) -> str | None:
    """Identify the real container from the first bytes, whatever the extension says."""
    if len(header) >= 12 and header[4:8] == b"ftyp":
        return "mp4/mov"
    if header[:4] == b"\x1a\x45\xdf\xa3":
        return "matroska/webm"
    if header[:4] == b"RIFF" and header[8:12] == b"AVI ":
        return "avi"
    return None


def validate_signature(path: Path) -> str:
    with open(path, "rb") as handle:
        header = handle.read(64)
    container = detect_container(header)
    if container is None:
        raise ValidationError("This file is not a real video (its content does not match MP4, MOV, MKV, AVI or WebM).")
    return container


def validate_size(size_bytes: int, max_mb: int) -> None:
    if size_bytes <= 0:
        raise ValidationError("The uploaded file is empty.")
    if size_bytes > max_mb * 1024 * 1024:
        raise ValidationError(f"The file is {size_bytes / 1048576:.0f} MB. The limit is {max_mb} MB (change MAX_UPLOAD_MB to raise it).")


def save_upload(stream: BinaryIO, filename: str, target_dir: Path, max_mb: int) -> Path:
    """Copy an upload to disk in 4 MB pieces (never the whole file in memory) and validate it."""
    suffix = validate_extension(filename)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"source{suffix}"
    limit = max_mb * 1024 * 1024
    written = 0
    with open(target, "wb") as out:
        while True:
            block = stream.read(4 * 1024 * 1024)
            if not block:
                break
            written += len(block)
            if written > limit:
                out.close()
                target.unlink(missing_ok=True)
                validate_size(written, max_mb)
            out.write(block)
    try:
        validate_size(written, max_mb)
        validate_signature(target)
    except ValidationError:
        target.unlink(missing_ok=True)
        raise
    return target


def copy_into(path: Path, target_dir: Path, max_mb: int) -> Path:
    with open(path, "rb") as handle:
        return save_upload(handle, path.name, target_dir, max_mb)

