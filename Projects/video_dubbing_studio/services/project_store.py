"""Saves and restores project state so a refresh or a failed later step never loses completed work."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from config import Settings
from models.job_models import Project

LOGGER = logging.getLogger("dubbing.store")


class ProjectStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        settings.ensure_dirs()

    def create(self, name: str = "") -> Project:
        project = Project(name=name)
        project.root = self.settings.uploads_dir / project.id
        project.root.mkdir(parents=True, exist_ok=True)
        project.tts_dir.mkdir(parents=True, exist_ok=True)
        project.voice.language = self.settings.default_language
        project.sync.max_speedup = self.settings.max_speedup
        project.sync.strict_max_speedup = self.settings.strict_max_speedup
        project.sync.min_gap = self.settings.min_gap_seconds
        project.output.crf = self.settings.video_crf
        project.output.preset = self.settings.video_preset
        project.output.audio_bitrate = self.settings.audio_bitrate
        project.output.audio_rate = self.settings.audio_sample_rate
        return project

    def _file(self, project: Project) -> Path:
        return project.root / "project.json"

    def save(self, project: Project) -> None:
        target = self._file(project)
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(project.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        temp.replace(target)  # atomic: a crash never leaves a half-written project file

    def load(self, project_id: str) -> Project | None:
        root = self.settings.uploads_dir / project_id
        try:
            data = json.loads((root / "project.json").read_text(encoding="utf-8"))
            project = Project.from_dict(data, root)
            project.tts_dir.mkdir(parents=True, exist_ok=True)
            return project
        except (OSError, ValueError, KeyError):
            LOGGER.warning("Could not load project %s", project_id)
            return None

    def list_projects(self) -> list[tuple[str, str, float]]:
        """(id, name, last-modified) newest first."""
        found = []
        for folder in self.settings.uploads_dir.glob("*/project.json"):
            try:
                name = json.loads(folder.read_text(encoding="utf-8")).get("name", "") or folder.parent.name
                found.append((folder.parent.name, name, folder.stat().st_mtime))
            except (OSError, ValueError):
                continue
        return sorted(found, key=lambda item: item[2], reverse=True)
