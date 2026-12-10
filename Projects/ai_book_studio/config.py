"""Application configuration: paths, UI option lists, model settings and secret lookup.

API keys are read from Streamlit secrets first and environment variables second.
Keys are never stored in source code and are never logged.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

APP_NAME = "AI Book Studio"
APP_ICON = "📚"
APP_TAGLINE = "Turn your idea into a professionally structured and illustrated book."

ROOT_DIR = Path(__file__).resolve().parent
PROJECTS_DIR = ROOT_DIR / "projects"
DATA_DIR = ROOT_DIR / "data"  # accounts and login sessions (never committed)
USERS_DB = DATA_DIR / "users.db"
ASSETS_DIR = ROOT_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
PLACEHOLDERS_DIR = ASSETS_DIR / "placeholders"

# --------------------------------------------------------------------------------------
# NVIDIA NIM (text generation)
# --------------------------------------------------------------------------------------
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
NVIDIA_TIMEOUT_SECONDS = 120.0

MIN_OUTPUT_TOKENS = 512
MAX_OUTPUT_TOKENS = 16384
DEFAULT_REASONING_BUDGET = 4096


@dataclass(frozen=True)
class SamplingPreset:
    """Sampling settings for one kind of model request."""

    name: str
    temperature: float
    top_p: float
    max_tokens: int  # 0 means "calculate from the target length"


PRESETS: dict[str, SamplingPreset] = {
    "planning": SamplingPreset("planning", 0.4, 0.9, 6000),
    "bible": SamplingPreset("bible", 0.3, 0.9, 6000),
    "chapter": SamplingPreset("chapter", 0.75, 0.95, 0),
    "revision": SamplingPreset("revision", 0.5, 0.9, 0),
    "front_matter": SamplingPreset("front_matter", 0.7, 0.95, 2500),
    "review": SamplingPreset("review", 0.2, 0.8, 2500),
    "summary": SamplingPreset("summary", 0.2, 0.8, 2500),
    "image_prompt": SamplingPreset("image_prompt", 0.5, 0.9, 1200),
    "language_fix": SamplingPreset("language_fix", 0.3, 0.85, 0),
}

NATIVE_SCRIPT_LANGUAGES = ("Tamil", "Hindi", "Japanese")

# Output-token limits for JSON replies (editor report, continuity summary). Non-English text needs far more tokens.
JSON_TOKENS = {"English": 2500, "Spanish": 3200, "French": 3200, "German": 3500, "Japanese": 6000, "Hindi": 8000, "Tamil": 10000}


def preset_for(name: str, language: str) -> SamplingPreset:
    """Sampling preset for ``name``; scripts the model handles less well get lower randomness to avoid garbled text."""
    base = PRESETS[name]
    if language in NATIVE_SCRIPT_LANGUAGES and name in {"chapter", "revision", "front_matter"}:
        return SamplingPreset(base.name, min(base.temperature, 0.45), 0.85, base.max_tokens)
    return base


def json_tokens(language: str) -> int:
    """Token limit for JSON replies in the given book language."""
    return JSON_TOKENS.get(language, 3500)

# --------------------------------------------------------------------------------------
# Quality and retry rules
# --------------------------------------------------------------------------------------
PASS_SCORE = 80
MAX_REVISIONS = 2
MAX_API_RETRIES = 3
RETRY_DELAYS = (2.0, 5.0, 10.0)
# Requests that must return JSON get more attempts (each one with a larger token limit).
JSON_RETRIES = 5
JSON_RETRY_DELAYS = (1.0, 2.0, 4.0, 6.0, 8.0)

# --------------------------------------------------------------------------------------
# UI option lists
# --------------------------------------------------------------------------------------
BOOK_TYPES = [
    "Fiction",
    "Fantasy",
    "Science Fiction",
    "Children's Book",
    "Educational",
    "Technology",
    "Business",
    "Self Help",
    "Biography",
    "History",
    "Mystery",
    "Adventure",
    "Romance",
    "Custom",
]
AUDIENCES = [
    "Children",
    "Teenagers",
    "Young Adults",
    "Adults",
    "Professionals",
    "Beginners",
    "Advanced Readers",
    "General Audience",
]
WRITING_STYLES = [
    "Storytelling",
    "Professional",
    "Educational",
    "Conversational",
    "Academic",
    "Simple and Friendly",
    "Creative",
    "Inspirational",
    "Technical",
    "Humorous",
]
LANGUAGES = ["English", "Tamil", "Hindi", "Spanish", "French", "German", "Japanese"]
ILLUSTRATION_FREQUENCIES = [
    "Cover only",
    "One image every chapter",
    "One image every two chapters",
    "Image-heavy book",
    "No images",
]
IMAGE_STYLES = [
    "Cinematic digital art",
    "Children's storybook illustration",
    "Photorealistic",
    "Watercolor painting",
    "Fantasy concept art",
    "Minimal flat illustration",
    "Comic-book style",
    "Educational infographic",
    "Professional editorial illustration",
]
CONTENT_OPTIONS: dict[str, str] = {
    "Include title page": "title_page",
    "Include copyright page": "copyright_page",
    "Include dedication": "dedication",
    "Include preface": "preface",
    "Include introduction": "introduction",
    "Include table of contents": "table_of_contents",
    "Include conclusion": "conclusion",
    "Include glossary": "glossary",
    "Include author page": "author_page",
}
DEFAULT_CONTENT_KEYS = [
    "title_page",
    "copyright_page",
    "introduction",
    "table_of_contents",
    "conclusion",
    "author_page",
]
FICTION_TYPES = {"Fiction", "Fantasy", "Science Fiction", "Mystery", "Adventure", "Romance"}

MIN_PAGES = 10
MAX_PAGES = 400
DEFAULT_PAGES = 50
MAX_IDEA_CHARS = 30_000

# --------------------------------------------------------------------------------------
# Coloring books (a separate product from the eBook: pictures only, no chapters and no text on the pages)
# --------------------------------------------------------------------------------------
FORMAT_EBOOK = "ebook"
FORMAT_COLORING = "coloring_book"
BOOK_FORMATS: dict[str, str] = {FORMAT_EBOOK: "📖 eBook", FORMAT_COLORING: "🎨 Coloring book"}

LAYOUT_PAGE_ONLY = "page_only"
LAYOUT_PAGE_WITH_ICON = "page_with_icon"
COLORING_LAYOUTS: dict[str, str] = {
    LAYOUT_PAGE_ONLY: "Page only (black & white)",
    LAYOUT_PAGE_WITH_ICON: "Page + color preview",
}
COMPLEXITY_EASY, COMPLEXITY_MEDIUM, COMPLEXITY_HARD = "easy", "medium", "hard"
COLORING_COMPLEXITIES: dict[str, str] = {COMPLEXITY_EASY: "Easy", COMPLEXITY_MEDIUM: "Medium", COMPLEXITY_HARD: "Hard"}
COMPLEXITY_HELP = "Easy: a few big simple shapes. Medium: balanced detail. Hard: very detailed, intricate pages."
DEFAULT_COMPLEXITY = COMPLEXITY_MEDIUM
# Optional front pages (all off by default). They are added before the coloring pages in every export.
COLORING_EXTRA_PAGES: dict[str, str] = {
    "title_page": "Title Page",
    "copyright_page": "Copyright Page",
    "belongs_page": "This Book Belongs To",
    "welcome_page": "Welcome Page",
    "tips_page": "Coloring Tips",
}
COLORING_AUDIENCES = ["Children", "Teenagers", "Adults"]
COLORING_MIN_PAGES = 4
COLORING_MAX_PAGES = 100
DEFAULT_COLORING_PAGES = 20
MIN_COLORING_IDEA_CHARS = 5
COLORING_PAGE_SIZE = (1275, 1650)  # 8.5 x 11 inch at 150 dpi

# --------------------------------------------------------------------------------------
# Secrets
# --------------------------------------------------------------------------------------
_PLACEHOLDER_PREFIXES = ("your-", "your_", "$", "<", "changeme", "replace")


def _clean_secret(value: Any) -> str:
    """Return a usable secret or an empty string for blanks and example placeholders."""
    text = str(value or "").strip().strip("\"'").strip()
    if not text or text.lower().startswith(_PLACEHOLDER_PREFIXES):
        return ""
    return text


def get_secret(name: str, default: str = "") -> str:
    """Read a secret from ``st.secrets`` first, then from the environment."""
    try:
        import streamlit as st

        value = _clean_secret(st.secrets[name])
        if value:
            return value
    except Exception:  # noqa: BLE001 - missing secrets file or key is normal
        pass
    return _clean_secret(os.environ.get(name, "")) or default


def get_setting(name: str, default: str = "") -> str:
    """Read a non-secret setting from ``st.secrets`` or the environment."""
    try:
        import streamlit as st

        value = str(st.secrets[name]).strip()
        if value:
            return value
    except Exception:  # noqa: BLE001
        pass
    return os.environ.get(name, "").strip() or default


@dataclass(frozen=True)
class NvidiaSettings:
    """Connection settings for the NVIDIA NIM text-generation endpoint."""

    api_key: str
    base_url: str = NVIDIA_BASE_URL
    model: str = NVIDIA_MODEL
    timeout: float = NVIDIA_TIMEOUT_SECONDS
    enable_thinking: bool = False
    reasoning_budget: int = DEFAULT_REASONING_BUDGET

    @property
    def configured(self) -> bool:
        return bool(self.api_key)


def get_nvidia_settings() -> NvidiaSettings:
    """Build NVIDIA settings from secrets and environment variables."""
    thinking = get_setting("NVIDIA_ENABLE_THINKING", "false").lower() in {"1", "true", "yes", "on"}
    try:
        budget = int(get_setting("NVIDIA_REASONING_BUDGET", str(DEFAULT_REASONING_BUDGET)))
    except ValueError:
        budget = DEFAULT_REASONING_BUDGET
    return NvidiaSettings(
        api_key=get_secret("NVIDIA_API_KEY"),
        base_url=get_setting("NVIDIA_BASE_URL", NVIDIA_BASE_URL),
        model=get_setting("NVIDIA_MODEL", NVIDIA_MODEL),
        enable_thinking=thinking,
        reasoning_budget=max(512, min(budget, MAX_OUTPUT_TOKENS)),
    )


# --------------------------------------------------------------------------------------
# Image provider
# --------------------------------------------------------------------------------------
AI_HORDE_URL = "https://aihorde.net/api/v2"
# One or more models, comma separated. The default is FLUX.1 schnell: a 4-step model, so each image is quick once a worker
# takes it. Any other listed model must accept the requested steps; step-limited models (for example DreamShaper XL,
# a 3-6 step Lightning model) make AI Horde demand upfront kudos. Mixing FLUX with SDXL models uses SDXL settings.
AI_HORDE_MODEL = "Flux.1-Schnell fp8 (Compact)"
DEFAULT_IMAGE_API_URL = "https://api.openai.com/v1/images/generations"
DEFAULT_IMAGE_MODEL = "gpt-image-1"
DEFAULT_IMAGE_SIZES = {
    "portrait": "1024x1536",
    "landscape": "1536x1024",
    "square": "1024x1024",
}


@dataclass(frozen=True)
class ImageSettings:
    """Settings for the configurable, API-based image provider."""

    api_key: str
    api_url: str = DEFAULT_IMAGE_API_URL
    model: str = DEFAULT_IMAGE_MODEL
    provider: str = "auto"  # auto | cloudflare | ai_horde | api | placeholder
    cloudflare_account_id: str = ""
    cloudflare_token: str = ""
    cloudflare_steps: int = 6  # FLUX schnell on Cloudflare accepts 1-8 steps
    response_format: str = ""
    timeout: float = 180.0
    sizes: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_IMAGE_SIZES))
    extra_body: dict[str, Any] = field(default_factory=dict)
    ai_horde_key: str = ""
    ai_horde_model: str = AI_HORDE_MODEL
    ai_horde_timeout: float = 600.0  # seconds to wait in the AI Horde queue for one image
    ai_horde_concurrency: int = 3
    ai_horde_steps: int = 16  # sampling steps for SDXL-type models; fewer steps = faster
    ai_horde_fast_only: bool = False  # fast workers only: AI Horde demands upfront kudos for such requests
    retries: int = 2  # extra attempts per illustration when the first one fails or comes back blurry
    min_sharpness: float = 25.0  # edge-contrast score below which a picture counts as blurry (0 turns the check off)

    @property
    def ai_horde_models(self) -> list[str]:
        names = [name.strip() for name in self.ai_horde_model.split(",") if name.strip()]
        return names or [part.strip() for part in AI_HORDE_MODEL.split(",")]

    @property
    def use_cloudflare(self) -> bool:
        """True when Cloudflare Workers AI (FLUX schnell) should draw the images."""
        return self.provider in {"auto", "cloudflare"} and bool(self.cloudflare_account_id and self.cloudflare_token)

    @property
    def use_ai_horde(self) -> bool:
        """True when AI Horde should draw the images."""
        return self.provider in {"auto", "ai_horde"} and bool(self.ai_horde_key)

    @property
    def use_api(self) -> bool:
        """True when the OpenAI-compatible image API should be called."""
        return self.provider in {"auto", "api"} and bool(self.api_key)

    @property
    def configured(self) -> bool:
        return self.use_cloudflare or self.use_ai_horde or self.use_api

    @property
    def provider_label(self) -> str:
        if self.use_cloudflare:
            return "Cloudflare FLUX (AI Horde backup)" if self.use_ai_horde else "Cloudflare FLUX"
        if self.use_ai_horde:
            return f"AI Horde ({self.ai_horde_models[0]})"
        if self.use_api:
            return "Image API"
        return "Placeholder images"


def get_image_settings() -> ImageSettings:
    """Build image-provider settings from secrets and environment variables."""
    extra: dict[str, Any] = {}
    raw_extra = get_setting("IMAGE_API_EXTRA_JSON")
    if raw_extra:
        try:
            parsed = json.loads(raw_extra)
            if isinstance(parsed, dict):
                extra = parsed
        except ValueError:
            extra = {}
    sizes = dict(DEFAULT_IMAGE_SIZES)
    for orientation in sizes:
        override = get_setting(f"IMAGE_API_SIZE_{orientation.upper()}")
        if override:
            sizes[orientation] = override
    def _number(name: str, default: float, low: float, high: float) -> float:
        try:
            return max(low, min(float(get_setting(name, str(default))), high))
        except ValueError:
            return default

    return ImageSettings(
        api_key=get_secret("IMAGE_API_KEY"),
        api_url=get_setting("IMAGE_API_URL", DEFAULT_IMAGE_API_URL),
        model=get_setting("IMAGE_API_MODEL", DEFAULT_IMAGE_MODEL),
        provider=get_setting("IMAGE_PROVIDER", "auto").lower(),
        cloudflare_account_id=get_secret("CLOUDFLARE_ACCOUNT_ID"),
        cloudflare_token=get_secret("CLOUDFLARE_API_TOKEN"),
        cloudflare_steps=int(_number("CLOUDFLARE_STEPS", 6, 1, 8)),
        response_format=get_setting("IMAGE_API_RESPONSE_FORMAT"),
        sizes=sizes,
        extra_body=extra,
        ai_horde_key=get_secret("AI_HORDE_API_KEY"),
        ai_horde_model=get_setting("AI_HORDE_MODEL", AI_HORDE_MODEL),
        ai_horde_timeout=_number("AI_HORDE_TIMEOUT", 600.0, 60.0, 3600.0),
        ai_horde_concurrency=int(_number("AI_HORDE_CONCURRENCY", 3, 1, 10)),
        ai_horde_steps=int(_number("AI_HORDE_STEPS", 16, 4, 50)),
        ai_horde_fast_only=get_setting("AI_HORDE_FAST_ONLY", "false").strip().lower() in {"1", "true", "yes", "on"},
        retries=int(_number("IMAGE_RETRIES", 2, 0, 5)),
        min_sharpness=_number("IMAGE_MIN_SHARPNESS", 25.0, 0.0, 200.0),
    )


# --------------------------------------------------------------------------------------
# Parallel chapter writing
# --------------------------------------------------------------------------------------
DEFAULT_CHAPTER_WORKERS = 4
MAX_CHAPTER_WORKERS = 8


def get_chapter_workers() -> int:
    """How many chapters are written at the same time (CHAPTER_WORKERS, 1 = one after another)."""
    try:
        value = int(get_setting("CHAPTER_WORKERS", str(DEFAULT_CHAPTER_WORKERS)))
    except ValueError:
        value = DEFAULT_CHAPTER_WORKERS
    return max(1, min(value, MAX_CHAPTER_WORKERS))


# --------------------------------------------------------------------------------------
# Audiobook (text-to-speech: Pollinations ``openai/tts-1`` by default, Kokoro on fal.ai as an alternative)
# --------------------------------------------------------------------------------------
TTS_SAMPLE_RATE = 24000  # both engines speak at 24 kHz; the real rate is read from each reply
POLLINATIONS_TTS_URL = "https://gen.pollinations.ai/v1/audio/speech"
DEFAULT_POLLINATIONS_TTS_MODEL = "openai/tts-1"
# NVIDIA Magpie multilingual text-to-speech (the main audiobook voice). It rejects 24 kHz, so 22.05 kHz is used.
NVIDIA_TTS_URL = "https://877104f7-e885-42b9-8de8-f6e4c6303969.invocation.api.nvcf.nvidia.com/v1/audio/synthesize"
NVIDIA_TTS_SAMPLE_RATE = 22050


@dataclass(frozen=True)
class TTSSettings:
    """Settings for the text-to-speech engines.

    ``api_key`` is the fal.ai key (Kokoro). ``pollinations_key`` is the Pollinations key (OpenAI ``tts-1``).
    ``provider`` is ``auto`` (Pollinations when its key is set, otherwise fal), ``pollinations`` or ``fal``.
    """

    api_key: str = ""
    voice: str = ""  # empty = the first voice of the active engine
    workers: int = 3
    pollinations_key: str = ""
    pollinations_model: str = DEFAULT_POLLINATIONS_TTS_MODEL
    provider: str = "auto"
    nvidia_key: str = ""
    nvidia_url: str = NVIDIA_TTS_URL
    nvidia_rate: int = NVIDIA_TTS_SAMPLE_RATE
    nvidia_workers: int = 8  # parallel requests to the NVIDIA voice (it lowers itself when the service says "busy")

    @property
    def active_provider(self) -> str:
        """``nvidia``, ``pollinations``, ``fal`` or an empty string when no usable key is set."""
        wanted = self.provider if self.provider in ("nvidia", "pollinations", "fal") else "auto"
        if wanted in ("auto", "nvidia") and self.nvidia_key:
            return "nvidia"
        if wanted in ("auto", "pollinations") and self.pollinations_key:
            return "pollinations"
        if wanted in ("auto", "fal") and self.api_key:
            return "fal"
        return ""

    @property
    def effective_workers(self) -> int:
        """Requests sent at the same time by the active engine."""
        return self.nvidia_workers if self.active_provider == "nvidia" else self.workers

    @property
    def configured(self) -> bool:
        return bool(self.active_provider)

    @property
    def provider_label(self) -> str:
        return {"nvidia": "NVIDIA Magpie TTS", "pollinations": "Pollinations (tts-1)", "fal": "fal.ai Kokoro"}.get(self.active_provider, "not set")


def _int_setting(name: str, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(int(get_setting(name, str(default))), high))
    except ValueError:
        return default


def get_tts_settings() -> TTSSettings:
    try:
        workers = int(get_setting("TTS_WORKERS") or get_setting("FAL_TTS_WORKERS", "3"))
    except ValueError:
        workers = 3
    provider = get_setting("TTS_PROVIDER", "auto").strip().lower()
    voice = get_setting("TTS_VOICE") or get_setting("POLLINATIONS_TTS_VOICE") or get_setting("FAL_TTS_VOICE")
    return TTSSettings(
        api_key=get_secret("FAL_KEY"),
        voice=voice,
        workers=max(1, min(workers, 6)),
        pollinations_key=get_secret("POLLINATIONS_API_KEY"),
        pollinations_model=get_setting("POLLINATIONS_TTS_MODEL", DEFAULT_POLLINATIONS_TTS_MODEL) or DEFAULT_POLLINATIONS_TTS_MODEL,
        provider=provider,
        nvidia_key=get_secret("NVIDIA_API_KEY"),
        nvidia_url=get_setting("NVIDIA_TTS_URL", NVIDIA_TTS_URL) or NVIDIA_TTS_URL,
        nvidia_workers=_int_setting("NVIDIA_TTS_WORKERS", 8, 1, 12),
        nvidia_rate=44100 if get_setting("NVIDIA_TTS_SAMPLE_RATE", "22050").strip() == "44100" else NVIDIA_TTS_SAMPLE_RATE,
    )
