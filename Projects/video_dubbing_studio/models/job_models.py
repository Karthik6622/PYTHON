"""Project state and background-job machinery (progress that reflects real work, cancellation)."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from models.errors import DubbingError, JobCancelled
from models.schemas import (
    MixSettings, OutputSettings, Segment, SegmentReport, SyncSettings, VideoAnalysis, VideoInfo, VoiceSettings,
)

LOGGER = logging.getLogger("dubbing.jobs")

# The eleven workflow stages shown to the user.
STAGES = (
    "Uploading video",
    "Extracting video information",
    "Extracting audio",
    "Analyzing video with Nemotron",
    "Generating transcript",
    "Preparing transcript",
    "Generating AI voiceover",
    "Synchronizing audio",
    "Mixing audio",
    "Rendering final video",
    "Validating output",
)


class CancelToken:
    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def check(self) -> None:
        if self._event.is_set():
            raise JobCancelled("Cancelled by the user. Completed work was kept.")


@dataclass
class StageState:
    name: str
    status: str = "pending"  # pending | running | done | failed | skipped
    fraction: float = 0.0
    message: str = ""


class JobProgress:
    """Thread-safe progress. Fractions only move when a real unit of work finishes."""

    def __init__(self, stages: tuple[str, ...] = STAGES) -> None:
        self._lock = threading.Lock()
        self.stages = {name: StageState(name) for name in stages}

    def update(self, stage: str, fraction: float | None = None, message: str = "", status: str | None = None) -> None:
        with self._lock:
            state = self.stages.setdefault(stage, StageState(stage))
            if status:
                state.status = status
            elif state.status == "pending":
                state.status = "running"
            if fraction is not None:
                state.fraction = min(max(fraction, 0.0), 1.0)
            if message:
                state.message = message

    def done(self, stage: str, message: str = "") -> None:
        self.update(stage, 1.0, message, "done")

    def fail(self, stage: str, message: str) -> None:
        self.update(stage, None, message, "failed")

    def snapshot(self) -> list[StageState]:
        with self._lock:
            return [StageState(s.name, s.status, s.fraction, s.message) for s in self.stages.values()]


class BackgroundJob:
    """Runs ``target(progress, cancel)`` in a thread so the UI stays responsive and can cancel."""

    def __init__(self, title: str, target: Callable[[JobProgress, CancelToken], Any], stages: tuple[str, ...]) -> None:
        self.title = title
        self.progress = JobProgress(stages)
        self.cancel = CancelToken()
        self.error = ""
        self.cancelled = False
        self.finished = False
        self.result: Any = None
        self.reported = False  # the UI sets this once it has shown the outcome
        self.started_at = time.time()
        self._target = target
        self._thread = threading.Thread(target=self._run, name=f"job-{title}", daemon=True)

    def start(self) -> "BackgroundJob":
        self._thread.start()
        return self

    def _run(self) -> None:
        try:
            self.result = self._target(self.progress, self.cancel)
        except JobCancelled as exc:
            self.cancelled = True
            self.error = str(exc)
        except DubbingError as exc:
            self.error = str(exc)
            LOGGER.warning("Job %s failed: %s", self.title, exc)
        except Exception as exc:  # unexpected: log the details, show a generic message
            LOGGER.exception("Job %s crashed", self.title)
            self.error = f"Unexpected error ({type(exc).__name__}). See the application log for details."
        finally:
            self.finished = True

    @property
    def running(self) -> bool:
        return not self.finished


@dataclass
class Project:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    name: str = ""
    root: Path = Path(".")
    video: VideoInfo | None = None
    audio_path: str = ""  # 48 kHz stereo wav extracted from the original video ("" when there is no audio track)
    stt_audio_path: str = ""  # 16 kHz mono wav for speech to text
    analysis: VideoAnalysis | None = None
    segments: list[Segment] = field(default_factory=list)
    transcript_saved: bool = False
    transcript_provider: str = ""
    review_notes: list[str] = field(default_factory=list)
    voice: VoiceSettings = field(default_factory=VoiceSettings)
    sync: SyncSettings = field(default_factory=SyncSettings)
    mix: MixSettings = field(default_factory=MixSettings)
    output: OutputSettings = field(default_factory=OutputSettings)
    reports: list[SegmentReport] = field(default_factory=list)
    sync_warnings: list[str] = field(default_factory=list)
    final_video: str = ""
    voiceover_wav: str = ""
    validation: dict[str, Any] = field(default_factory=dict)

    @property
    def work_dir(self) -> Path:
        return self.root / "work"

    @property
    def tts_dir(self) -> Path:
        return self.root.parent.parent / "generated_audio" / self.id

    @property
    def output_dir(self) -> Path:
        return self.root.parent.parent / "outputs" / self.id

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "name": self.name,
            "video": self.video.to_dict() if self.video else None,
            "audio_path": self.audio_path, "stt_audio_path": self.stt_audio_path,
            "analysis": self.analysis.to_dict() if self.analysis else None,
            "segments": [s.to_dict() for s in self.segments],
            "transcript_saved": self.transcript_saved, "transcript_provider": self.transcript_provider,
            "review_notes": self.review_notes,
            "voice": self.voice.to_dict(), "sync": self.sync.to_dict(), "mix": self.mix.to_dict(), "output": self.output.to_dict(),
            "reports": [r.to_dict() for r in self.reports], "sync_warnings": self.sync_warnings,
            "final_video": self.final_video, "voiceover_wav": self.voiceover_wav, "validation": self.validation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], root: Path) -> "Project":
        return cls(
            id=data["id"], name=data.get("name", ""), root=root,
            video=VideoInfo.from_dict(data["video"]) if data.get("video") else None,
            audio_path=data.get("audio_path", ""), stt_audio_path=data.get("stt_audio_path", ""),
            analysis=VideoAnalysis.from_dict(data["analysis"]) if data.get("analysis") else None,
            segments=[Segment.from_dict(s) for s in data.get("segments", [])],
            transcript_saved=data.get("transcript_saved", False), transcript_provider=data.get("transcript_provider", ""),
            review_notes=data.get("review_notes", []),
            voice=VoiceSettings.from_dict(data.get("voice", {})), sync=SyncSettings.from_dict(data.get("sync", {})),
            mix=MixSettings.from_dict(data.get("mix", {})), output=OutputSettings.from_dict(data.get("output", {})),
            reports=[SegmentReport.from_dict(r) for r in data.get("reports", [])],
            sync_warnings=data.get("sync_warnings", []),
            final_video=data.get("final_video", ""), voiceover_wav=data.get("voiceover_wav", ""),
            validation=data.get("validation", {}),
        )
