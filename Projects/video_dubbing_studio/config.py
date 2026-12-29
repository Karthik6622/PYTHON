"""Central configuration. Everything comes from environment variables (optionally via a local .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Same working defaults as the existing Personal Partner (Nemotron) and AI Book Studio (Magpie TTS) apps.
DEFAULT_NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_NEMOTRON_MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
DEFAULT_TTS_URL = "https://877104f7-e885-42b9-8de8-f6e4c6303969.invocation.api.nvcf.nvidia.com/v1/audio/synthesize"
TTS_SAMPLE_RATE = 22050  # the NVIDIA TTS endpoint rejects 24 kHz
GROQ_BASE_URL = "https://api.groq.com/openai/v1"

SUPPORTED_EXTENSIONS = (".mp4", ".mov", ".mkv", ".avi", ".webm")
PLACEHOLDER_PREFIXES = ("your-", "your_", "nvapi-your", "your ")


def _load_env_file() -> None:
    path = BASE_DIR / ".env"
    if not path.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(path, override=False)
        return
    except ImportError:
        pass
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, _, value = line.partition("=")
            os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


_load_env_file()


def _use_system_certificates() -> None:
    """Trust the Windows/macOS certificate store (needed behind corporate TLS inspection), like the other apps in this repo."""
    try:
        import truststore

        truststore.inject_into_ssl()
    except Exception:
        pass


_use_system_certificates()


def env(name: str, default: str = "") -> str:
    value = os.environ.get(name, "").strip()
    if not value or value.lower().startswith(PLACEHOLDER_PREFIXES):
        return default
    return value


def _num(name: str, default: float, low: float, high: float) -> float:
    try:
        value = float(env(name, str(default)))
    except ValueError:
        return default
    return min(max(value, low), high)


@dataclass(frozen=True)
class Settings:
    # NVIDIA Nemotron (video understanding)
    nvidia_api_key: str
    nvidia_base_url: str
    nemotron_model: str
    nemotron_timeout: float
    frames_per_chunk: int
    chunk_seconds: float
    frame_width: int
    # NVIDIA Magpie (voice generation)
    tts_url: str
    tts_sample_rate: int
    tts_workers: int
    tts_max_chars: int
    default_language: str
    # Speech to text
    stt_provider: str  # auto | groq | local
    groq_api_key: str
    groq_stt_model: str
    local_whisper_model: str
    # Limits
    max_upload_mb: int
    max_video_minutes: int
    # Synchronisation
    max_speedup: float
    strict_max_speedup: float
    min_gap_seconds: float
    # Output
    video_crf: int
    video_preset: str
    audio_bitrate: str
    audio_sample_rate: int
    target_loudness: float
    ffmpeg_path: str
    # Storage
    storage_dir: Path

    @property
    def uploads_dir(self) -> Path:
        return self.storage_dir / "uploads"

    @property
    def audio_dir(self) -> Path:
        return self.storage_dir / "generated_audio"

    @property
    def previews_dir(self) -> Path:
        return self.storage_dir / "previews"

    @property
    def outputs_dir(self) -> Path:
        return self.storage_dir / "outputs"

    def ensure_dirs(self) -> None:
        for folder in (self.uploads_dir, self.audio_dir, self.previews_dir, self.outputs_dir):
            folder.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    storage = Path(env("STORAGE_DIR", str(BASE_DIR / "storage")))
    return Settings(
        nvidia_api_key=env("NVIDIA_API_KEY") or env("LLM_API_KEY"),
        nvidia_base_url=env("NVIDIA_BASE_URL") or env("NVIDIA_API_URL") or DEFAULT_NVIDIA_BASE_URL,
        nemotron_model=env("NVIDIA_MODEL", DEFAULT_NEMOTRON_MODEL),
        nemotron_timeout=_num("NEMOTRON_TIMEOUT_SECONDS", 120, 10, 600),
        frames_per_chunk=int(_num("FRAMES_PER_CHUNK", 8, 1, 16)),
        chunk_seconds=_num("ANALYSIS_CHUNK_SECONDS", 60, 10, 300),
        frame_width=int(_num("FRAME_WIDTH", 768, 256, 1920)),
        tts_url=env("NVIDIA_TTS_URL", DEFAULT_TTS_URL),
        tts_sample_rate=44100 if env("NVIDIA_TTS_SAMPLE_RATE", "22050") == "44100" else TTS_SAMPLE_RATE,
        tts_workers=int(_num("NVIDIA_TTS_WORKERS", 3, 1, 8)),
        tts_max_chars=int(_num("TTS_MAX_CHARS", 450, 100, 800)),
        default_language=env("TTS_LANGUAGE", "en-US"),
        stt_provider=env("STT_PROVIDER", "auto").lower(),
        groq_api_key=env("GROQ_API_KEY"),
        groq_stt_model=env("GROQ_STT_MODEL", "whisper-large-v3"),
        local_whisper_model=env("LOCAL_WHISPER_MODEL", "small"),
        max_upload_mb=int(_num("MAX_UPLOAD_MB", 1024, 1, 20000)),
        max_video_minutes=int(_num("MAX_VIDEO_MINUTES", 60, 1, 600)),
        max_speedup=_num("MAX_SPEEDUP", 1.25, 1.0, 2.0),
        strict_max_speedup=_num("STRICT_MAX_SPEEDUP", 1.6, 1.0, 2.5),
        min_gap_seconds=_num("MIN_GAP_SECONDS", 0.08, 0.0, 1.0),
        video_crf=int(_num("VIDEO_CRF", 18, 0, 51)),
        video_preset=env("VIDEO_PRESET", "medium"),
        audio_bitrate=env("AUDIO_BITRATE", "192k"),
        audio_sample_rate=int(_num("AUDIO_SAMPLE_RATE", 48000, 8000, 96000)),
        target_loudness=_num("TARGET_LOUDNESS_LUFS", -16, -30, -9),
        ffmpeg_path=env("FFMPEG_PATH"),
        storage_dir=storage,
    )
