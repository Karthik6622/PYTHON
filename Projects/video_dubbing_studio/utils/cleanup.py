"""Temporary-file and project cleanup."""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

LOGGER = logging.getLogger("dubbing.cleanup")


def remove_tree(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def clear_work_dir(work_dir: Path) -> None:
    """Intermediate files (processed clips, mixed audio) are rebuilt on demand, so they are safe to delete."""
    remove_tree(work_dir)


def purge_old_files(folder: Path, max_age_hours: float = 24.0) -> int:
    """Delete files older than ``max_age_hours`` (used for preview clips). Returns how many were removed."""
    if not folder.exists():
        return 0
    cutoff = time.time() - max_age_hours * 3600
    removed = 0
    for item in folder.iterdir():
        try:
            if item.is_file() and item.stat().st_mtime < cutoff:
                item.unlink()
                removed += 1
        except OSError:
            LOGGER.warning("Could not delete %s", item.name)
    return removed


def delete_project(uploads_dir: Path, audio_dir: Path, outputs_dir: Path, project_id: str) -> None:
    for folder in (uploads_dir / project_id, audio_dir / project_id, outputs_dir / project_id):
        remove_tree(folder)
