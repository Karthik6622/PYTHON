"""Plain data structures shared by every service. All of them round-trip through JSON."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any


def _build(cls, data: dict[str, Any]):
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in (data or {}).items() if k in names})


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class Segment:
    id: int
    start: float
    end: float
    speaker: str = "speaker_1"
    text: str = ""
    words: list[Word] = field(default_factory=list)

    def to_dict(self, with_words: bool = True) -> dict[str, Any]:
        data = {"id": self.id, "start": round(self.start, 3), "end": round(self.end, 3), "speaker": self.speaker, "text": self.text}
        if with_words and self.words:
            data["words"] = [{"start": round(w.start, 3), "end": round(w.end, 3), "text": w.text} for w in self.words]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Segment":
        words = [Word(float(w["start"]), float(w["end"]), str(w["text"])) for w in data.get("words", [])]
        return cls(int(data["id"]), float(data["start"]), float(data["end"]), str(data.get("speaker", "speaker_1")), str(data.get("text", "")), words)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


@dataclass
class VideoInfo:
    path: str
    filename: str
    size_bytes: int
    duration: float
    width: int
    height: int
    fps: float
    video_codec: str
    pixel_format: str
    has_audio: bool
    audio_codec: str = ""
    audio_rate: int = 0
    audio_channels: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VideoInfo":
        return _build(cls, data)


@dataclass
class Scene:
    start: float
    end: float
    description: str


@dataclass
class SpeakerInfo:
    speaker_id: str
    description: str


@dataclass
class VideoAnalysis:
    video_summary: str = ""
    scenes: list[Scene] = field(default_factory=list)
    speakers: list[SpeakerInfo] = field(default_factory=list)
    visible_text: list[str] = field(default_factory=list)
    frames_analyzed: int = 0
    model: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VideoAnalysis":
        data = data or {}
        return cls(
            video_summary=data.get("video_summary", ""),
            scenes=[_build(Scene, s) for s in data.get("scenes", [])],
            speakers=[_build(SpeakerInfo, s) for s in data.get("speakers", [])],
            visible_text=list(data.get("visible_text", [])),
            frames_analyzed=int(data.get("frames_analyzed", 0)),
            model=data.get("model", ""),
        )


@dataclass
class VoiceSettings:
    language: str = "en-US"
    default_voice: str = "Aria"
    speaker_voices: dict[str, str] = field(default_factory=dict)  # speaker id -> voice name
    speed: float = 1.0  # applied by audio time-stretching, not by the TTS API

    def voice_for(self, speaker: str) -> str:
        return self.speaker_voices.get(speaker) or self.default_voice

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VoiceSettings":
        return _build(cls, data)


@dataclass
class SyncSettings:
    mode: str = "natural"  # natural: never exceed the speed limit, shift later lines; strict: keep start times, speed up further
    max_speedup: float = 1.25
    strict_max_speedup: float = 1.6
    min_gap: float = 0.08

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SyncSettings":
        return _build(cls, data)


@dataclass
class MixSettings:
    mode: str = "duck"  # replace_separated | duck | mix | mute
    voice_volume: float = 1.0
    original_volume: float = 1.0
    background_volume: float = 1.0
    duck_db: float = -18.0
    fade_ms: int = 150
    normalize: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MixSettings":
        return _build(cls, data)


@dataclass
class OutputSettings:
    crf: int = 18
    preset: str = "medium"
    audio_bitrate: str = "192k"
    audio_rate: int = 48000
    extend_video: bool = False  # freeze the last frame if the voiceover ends after the video

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OutputSettings":
        return _build(cls, data)


@dataclass
class SegmentReport:
    segment_id: int
    text: str
    voice_id: str
    target_start: float
    target_end: float
    generated_audio_duration: float = 0.0
    placed_start: float = 0.0
    placed_end: float = 0.0
    speed_factor: float = 1.0
    status: str = "pending"  # pending | generated | completed | failed
    sync_status: str = ""  # on_time | sped_up | extended | delayed | overlapped
    warnings: list[str] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SegmentReport":
        return _build(cls, data)
