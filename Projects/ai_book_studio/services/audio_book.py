"""Audiobook: turns the written book into spoken audio with text-to-speech.

The default engine is OpenAI ``tts-1`` on Pollinations; Kokoro on fal.ai (English, Spanish, French) is the alternative.
The book is cut into sentence-aligned pieces that are narrated in parallel (several requests at a time) and
joined into one WAV file per section (title, front matter, every chapter, conclusion).

This module never imports Streamlit. The interface polls ``AudioJob`` for live status.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import random
import re
import threading
import time
import wave
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import requests

from config import NVIDIA_TTS_SAMPLE_RATE, POLLINATIONS_TTS_URL, TTS_SAMPLE_RATE, TTSSettings
from models.book_models import BookProject
from services.keep_awake import keep_awake
from services.speech_text import prepare
from utils.retry_utils import AIBookError, call_with_retries, redact
from utils.text_utils import chapter_label, label

LOGGER = logging.getLogger("ai_book_studio.audio")

# Book languages that can be narrated, with their short codes, fal endpoints and Kokoro voices.
LANGUAGE_CODES = {"English": "en", "Spanish": "es", "French": "fr"}
ENDPOINTS = {
    "en": "fal-ai/kokoro/american-english",
    "es": "fal-ai/kokoro/spanish",
    "fr": "fal-ai/kokoro/french",
}
VOICES = {
    "en": [
        "af_heart", "af_alloy", "af_aoede", "af_bella", "af_jessica", "af_kore", "af_nicole", "af_nova", "af_river", "af_sarah",
        "af_sky", "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam", "am_michael", "am_onyx", "am_puck", "am_santa",
    ],
    "es": ["ef_dora", "em_alex", "em_santa"],
    "fr": ["ff_siwis"],
}
POLLINATIONS_VOICES = ["alloy", "echo", "fable", "onyx", "nova", "shimmer"]  # OpenAI tts-1 voices
# NVIDIA Magpie multilingual TTS: book language -> API language tag, and the voices offered for it (voice id = Magpie-Multilingual.<LANG>.<Name>).
NVIDIA_LANGUAGES = {"English": "en-US", "Spanish": "es-US", "French": "fr-FR", "German": "de-DE", "Hindi": "hi-IN", "Japanese": "ja-JP"}
_NVIDIA_VOICES = ["Aria", "Mia", "Jason", "Leo", "Sofia", "Ray", "Diego", "Pascal", "Isabela", "Louise"]
NVIDIA_VOICES = {
    "en-US": _NVIDIA_VOICES, "es-US": _NVIDIA_VOICES, "fr-FR": _NVIDIA_VOICES, "de-DE": _NVIDIA_VOICES,
    "hi-IN": ["Aria", "Jason", "Leo", "Sofia", "Diego", "Pascal", "Isabela", "Louise"],
    "ja-JP": ["Louise", "Isabela", "Jason", "Ray", "Pascal", "HouZhen", "Siwei", "Long"],
}
NVIDIA_MAX_CHARS = 450  # the NVIDIA endpoint rejects replies over ~4 MB, so each request stays well under a minute of speech
# Expressive English narrator voices (voice id = Magpie-Multilingual.EN-US.<Name>.<Emotion>); used to match a voice to a book's genre.
NARRATOR_VOICES_EN = [
    "Aria", "Aria.Calm", "Aria.Neutral", "Aria.Sad", "Mia", "Mia.Calm", "Mia.Neutral", "Jason", "Jason.Calm", "Jason.Neutral", "Jason.Happy",
    "Leo", "Leo.Calm", "Leo.Neutral", "Leo.Sad", "Sofia", "Sofia.Calm", "Sofia.Neutral", "Sofia.Fearful", "Ray", "Ray.Calm", "Ray.Neutral",
    "Ray.Fearful", "Diego", "Pascal", "Isabela", "Louise",
]
MAX_CHARS = 800  # characters per speech request (about a minute of speech)
PAUSE_SECONDS = 0.25
_WRITTEN_BY = {"English": "Written by", "Spanish": "Escrito por", "French": "Écrit par"}


class AudioError(AIBookError):
    default_message = "Audio generation failed."


class TransientAudioError(AudioError):
    """Temporary problem that is worth retrying."""

    default_message = "The speech service is busy or temporarily unavailable."


class AudioStopped(AIBookError):
    default_message = "Audio generation was stopped. Finished sections are saved; press Continue to carry on."


def language_code_for(language: str, provider: str = "fal") -> str | None:
    """Short language code for a book language, or ``None`` when audio is not available for it.

    Pollinations ``tts-1`` detects the language itself, so every book language can be narrated with it.
    """
    if provider == "nvidia":
        return NVIDIA_LANGUAGES.get(language)
    code = LANGUAGE_CODES.get(language)
    if code is None and provider == "pollinations":
        return re.sub(r"[^a-z]", "", language.lower())[:12] or "xx"
    return code


# --------------------------------------------------------------------------------------
# Text preparation
# --------------------------------------------------------------------------------------
def strip_markdown(text: str) -> str:
    """Remove Markdown marks that should not be read aloud."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"^\s*([-*_]\s*){3,}$", "", text, flags=re.M)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.M)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.M)
    text = re.sub(r"^\s*\d+[.)]\s+", "", text, flags=re.M)
    text = re.sub(r"(\*\*|__|\*|_|`)", "", text)
    return text.strip()


_SENTENCE_END = re.compile(r"(?<=[.!?…。！？])\s+")
_END_MARKS = ".!?…。！？:;,"


def _break_long(sentence: str, limit: int) -> list[str]:
    if len(sentence) <= limit:
        return [sentence]
    pieces, current = [], ""
    for word in sentence.split():
        if current and len(current) + 1 + len(word) > limit:
            pieces.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        pieces.append(current)
    return pieces


def split_for_speech(text: str, limit: int = MAX_CHARS) -> list[str]:
    """Cut text into pieces of at most ``limit`` characters, at paragraph and sentence boundaries. The text is hardened for the voice first."""
    chunks: list[str] = []
    for paragraph in re.split(r"\n\s*\n", prepare(text)):
        lines = []
        for line in paragraph.splitlines():
            line = " ".join(line.split())
            if line:
                lines.append(line if line[-1] in _END_MARKS else line + ".")
        flat = " ".join(lines)
        if not flat:
            continue
        current = ""
        for sentence in _SENTENCE_END.split(flat):
            for piece in _break_long(sentence, limit):
                if current and len(current) + 1 + len(piece) > limit:
                    chunks.append(current)
                    current = piece
                else:
                    current = f"{current} {piece}".strip()
        if current:
            chunks.append(current)
    return chunks


@dataclass(frozen=True)
class AudioSection:
    """One narrated part of the book. ``key`` is the file name without extension."""

    key: str
    title: str
    text: str


def build_sections(project: BookProject, include_front: bool = True, include_back: bool = True) -> list[AudioSection]:
    """The parts of the book that are read aloud, in reading order."""
    plan = project.plan
    if plan is None:
        return []
    language = plan.language
    sections: list[AudioSection] = []

    def add(slug: str, title: str, text: str) -> None:
        text = text.strip()
        if text:
            sections.append(AudioSection(f"{len(sections):02d}_{slug}", title, text))

    by = _WRITTEN_BY.get(language, _WRITTEN_BY["English"])
    intro = ". ".join(part.strip().rstrip(".") for part in (plan.title, plan.subtitle, f"{by} {plan.author}" if plan.author else "") if part and part.strip())
    add("title", "Title", intro + "." if intro else "")
    if include_front:
        for key in ("dedication", "preface", "introduction"):
            body = strip_markdown(project.front_matter.get(key, ""))
            if body:
                add(key, label(key, language), f"{label(key, language)}.\n\n{body}")
    for chapter in plan.chapters:
        number = chapter.chapter_number
        body = strip_markdown(project.chapters.get(number, ""))
        if body:
            heading = f"{chapter_label(number, language)}. {chapter.title}."
            add(f"chapter_{number:02d}", f"{chapter_label(number, language)}: {chapter.title}", f"{heading}\n\n{body}")
    if include_back:
        body = strip_markdown(project.front_matter.get("conclusion", ""))
        if body:
            add("conclusion", label("conclusion", language), f"{label('conclusion', language)}.\n\n{body}")
    return sections


# --------------------------------------------------------------------------------------
# Speech engines
# --------------------------------------------------------------------------------------
class TTSEngine(Protocol):
    """Turns a short text into raw 16-bit mono PCM audio. ``sample_rate`` (optional) is the rate of that audio."""

    def synthesize(self, text: str, language_code: str) -> bytes: ...


class FalTTS:
    """Kokoro text-to-speech on fal.ai (``fal-ai/kokoro/*``) through the ``fal-client`` package.

    Each request returns a WAV file URL; the WAV is downloaded and its PCM data handed to the builder.
    The API key is passed to the client and never logged.
    """

    _MAX_DOWNLOAD_BYTES = 60 * 1024 * 1024

    def __init__(self, settings: TTSSettings, voice: str = "", client=None, session: requests.Session | None = None) -> None:
        if not settings.api_key:
            raise AudioError("The fal API key is missing. Add FAL_KEY to .streamlit/secrets.toml or your environment.")
        self.settings = settings
        self.voice = voice or settings.voice
        self.sample_rate = TTS_SAMPLE_RATE
        self._client = client
        self._session = session or requests.Session()
        self._lock = threading.Lock()
        self._rate_set = False

    def _get_client(self):
        with self._lock:
            if self._client is None:
                try:
                    import fal_client
                except ImportError as exc:
                    raise AudioError("The fal client is not installed. Run: pip install fal-client") from exc
                self._client = fal_client.SyncClient(key=self.settings.api_key, default_timeout=180.0)
            return self._client

    def synthesize(self, text: str, language_code: str) -> bytes:
        endpoint = ENDPOINTS.get(language_code)
        if endpoint is None:
            raise AudioError("This language is not available for audio.")
        voices = VOICES[language_code]
        voice = self.voice if self.voice in voices else voices[0]
        return call_with_retries(lambda: self._once(endpoint, text, voice), retryable=(TransientAudioError,))

    def _once(self, endpoint: str, text: str, voice: str) -> bytes:
        client = self._get_client()
        try:
            result = client.subscribe(endpoint, arguments={"prompt": text, "voice": voice})
        except Exception as exc:  # noqa: BLE001 - translated below
            raise self._translate(exc) from exc
        url = ((result or {}).get("audio") or {}).get("url") if isinstance(result, dict) else None
        if not isinstance(url, str) or not url:
            raise TransientAudioError("The speech service returned no audio.")
        return self._pcm(self._download(url))

    def _download(self, url: str) -> bytes:
        if not url.startswith("https://"):
            raise AudioError("The speech service returned a non-HTTPS audio URL, which was refused.")
        try:
            with self._session.get(url, timeout=60, stream=True) as response:
                response.raise_for_status()
                chunks, total = [], 0
                for chunk in response.iter_content(65536):
                    total += len(chunk)
                    if total > self._MAX_DOWNLOAD_BYTES:
                        raise AudioError("The generated audio is too large.")
                    chunks.append(chunk)
        except requests.RequestException as exc:
            raise TransientAudioError("The generated audio could not be downloaded.") from exc
        return b"".join(chunks)

    def _pcm(self, wav_bytes: bytes) -> bytes:
        try:
            with wave.open(io.BytesIO(wav_bytes)) as wav:
                channels, width, rate = wav.getnchannels(), wav.getsampwidth(), wav.getframerate()
                frames = wav.readframes(wav.getnframes())
        except (wave.Error, EOFError) as exc:
            raise AudioError("The speech service returned audio that is not a PCM WAV file.") from exc
        if channels != 1 or width != 2:
            raise AudioError("The speech service returned audio in an unexpected format (expected mono 16-bit WAV).")
        with self._lock:
            if not self._rate_set:
                self.sample_rate, self._rate_set = rate, True
            elif rate != self.sample_rate:
                raise AudioError("The speech service changed the audio sample rate in the middle of a book.")
        return frames

    def _translate(self, exc: Exception) -> AIBookError:
        status = getattr(exc, "status_code", None)
        detail = redact(exc)
        for part in {self.settings.api_key, *self.settings.api_key.split(":")}:
            if len(part) >= 6:
                detail = detail.replace(part, "***")
        detail = detail[:200]
        LOGGER.warning("Speech request failed (%s %s): %s", type(exc).__name__, status, detail)
        if status == 401:
            return AudioError(f"fal authentication failed. Check FAL_KEY. (fal says: {detail})")
        if status == 403:
            return AudioError(
                "fal denied access. Check that FAL_KEY is valid, allows the fal-ai/kokoro models and that your fal account has credit. "
                f"(fal says: {detail})"
            )
        if status in (429, 500, 502, 503, 504):
            return TransientAudioError()
        if status in (400, 422):
            return AudioError(f"The speech service rejected the text ({detail}).")
        if isinstance(exc, (TimeoutError, ConnectionError)) or any(word in type(exc).__name__ for word in ("Timeout", "Transport", "Connect", "Network")):
            return TransientAudioError()
        return AudioError(f"The speech service failed ({type(exc).__name__}).")


class PollinationsTTS:
    """OpenAI ``tts-1`` text-to-speech on Pollinations (``POST /v1/audio/speech``, OpenAI compatible).

    The reply is a WAV file (24 kHz, mono, 16-bit) whose PCM data is handed to the builder.
    The API key is sent as a Bearer token and never logged or shown.
    """

    _MAX_BYTES = 60 * 1024 * 1024
    _pcm = FalTTS._pcm  # same WAV check and sample-rate consistency as the fal engine

    def __init__(self, settings: TTSSettings, voice: str = "", session: requests.Session | None = None) -> None:
        if not settings.pollinations_key:
            raise AudioError("The Pollinations API key is missing. Add POLLINATIONS_API_KEY to .streamlit/secrets.toml or your environment.")
        self.settings = settings
        self.voice = voice or settings.voice
        self.sample_rate = TTS_SAMPLE_RATE
        self._session = session or requests.Session()
        self._lock = threading.Lock()
        self._rate_set = False

    def synthesize(self, text: str, language_code: str) -> bytes:
        voice = self.voice if self.voice in POLLINATIONS_VOICES else POLLINATIONS_VOICES[0]
        return call_with_retries(lambda: self._once(text, voice), retryable=(TransientAudioError,))

    def _once(self, text: str, voice: str) -> bytes:
        payload = {"model": self.settings.pollinations_model, "input": text, "voice": voice, "response_format": "wav"}
        headers = {"Authorization": f"Bearer {self.settings.pollinations_key}", "Content-Type": "application/json"}
        try:
            response = self._session.post(POLLINATIONS_TTS_URL, json=payload, headers=headers, timeout=(10, 180))
        except requests.RequestException as exc:
            LOGGER.warning("Pollinations request failed: %s", type(exc).__name__)
            raise TransientAudioError() from exc
        if response.status_code != 200:
            raise self._translate(response)
        data = response.content
        if len(data) > self._MAX_BYTES:
            raise AudioError("The generated audio is too large.")
        if not data:
            raise TransientAudioError("The speech service returned no audio.")
        return self._pcm(data)

    def _detail(self, response) -> str:
        try:
            body = response.json()
            error = body.get("error", body) if isinstance(body, dict) else body
            text = error.get("message", "") if isinstance(error, dict) else str(error)
        except ValueError:
            text = response.text or ""
        text = redact(text)
        key = self.settings.pollinations_key
        if len(key) >= 6:
            text = text.replace(key, "***")
        return " ".join(text.split())[:200]

    def _translate(self, response) -> AIBookError:
        status = response.status_code
        detail = self._detail(response)
        LOGGER.warning("Pollinations speech request failed (%s): %s", status, detail)
        suffix = f" (Pollinations says: {detail})" if detail else ""
        if status == 401:
            return AudioError(f"Pollinations rejected the API key. Check POLLINATIONS_API_KEY.{suffix}")
        if status == 402:
            return AudioError(f"Pollinations has no Pollen left for this key or account. Top up at enter.pollinations.ai.{suffix}")
        if status == 403:
            return AudioError(
                "Pollinations denied access. The key must be allowed to use the audio model "
                f"({self.settings.pollinations_model}); check its permissions at enter.pollinations.ai.{suffix}"
            )
        if status in (429, 500, 502, 503, 504):
            return TransientAudioError()
        if status in (400, 422):
            return AudioError(f"The speech service rejected the text.{suffix}")
        return AudioError(f"The speech service failed (HTTP {status}).{suffix}")


class _TooLarge(AudioError):
    """The reply for this passage would exceed the endpoint size limit; the passage is split and retried."""


class NvidiaTTS:
    """NVIDIA Magpie multilingual text-to-speech (``POST /v1/audio/synthesize``, multipart form).

    The reply is a WAV file (mono, 16-bit, at the requested rate) whose PCM data is handed to the builder.
    The API key is sent as a Bearer token and never logged or shown.
    """

    _MAX_BYTES = 60 * 1024 * 1024
    _pcm = FalTTS._pcm  # same WAV check and sample-rate consistency as the other engines
    max_chars = NVIDIA_MAX_CHARS

    def __init__(self, settings: TTSSettings, voice: str = "", session: requests.Session | None = None) -> None:
        if not settings.nvidia_key:
            raise AudioError("The NVIDIA API key is missing. Add NVIDIA_API_KEY to .streamlit/secrets.toml or your environment.")
        self.settings = settings
        self.voice = voice or settings.voice
        self.sample_rate = settings.nvidia_rate or NVIDIA_TTS_SAMPLE_RATE
        if session is None:
            session = requests.Session()
            adapter = requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=32)  # the default pool of 10 drops connections under parallel load
            session.mount("https://", adapter)
        self._session = session
        self._lock = threading.Lock()
        self._rate_set = False
        # Adaptive parallelism: start with as many requests at once as allowed, back off when the service pushes back (429/5xx),
        # and speed up again after a run of successes. The service is the bottleneck, so this keeps it busy without being refused.
        self._cap = max(1, int(getattr(settings, "nvidia_workers", 8)))
        self._limit = self._cap
        self._active = 0
        self._streak = 0
        self._gate = threading.Condition()

    def _enter(self) -> None:
        with self._gate:
            while self._active >= self._limit:
                self._gate.wait(timeout=1.0)
            self._active += 1

    def _leave(self, ok: bool | None) -> None:
        with self._gate:
            self._active -= 1
            if ok is False:
                self._limit = max(2 if self._cap >= 2 else 1, int(self._limit * 0.7))
                self._streak = 0
            elif ok:
                self._streak += 1
                if self._streak >= 12 and self._limit < self._cap:
                    self._limit += 1
                    self._streak = 0
            self._gate.notify_all()

    def synthesize(self, text: str, language_code: str) -> bytes:
        voices = NVIDIA_VOICES.get(language_code)
        if voices is None:
            raise AudioError("This language is not available for audio.")
        if language_code == "en-US" and self.voice in NARRATOR_VOICES_EN:
            voices = NARRATOR_VOICES_EN  # expressive variants such as Aria.Calm or Ray.Fearful
        name = self.voice if self.voice in voices else voices[0]
        voice = f"Magpie-Multilingual.{language_code.upper()}.{name}"
        return self._robust(text, language_code, voice, 0)

    # Waits (seconds) between attempts for one piece of text. A long chapter sends hundreds of requests, and the hosted service now and then
    # answers "busy" or times out; waiting and trying again almost always works, so one hiccup never stops a whole audiobook.
    _BACKOFF = (2, 4, 8, 15, 30, 45, 60)

    def _wait_if_cooling(self) -> None:
        with self._lock:
            wait = getattr(self, "_pause_until", 0.0) - time.monotonic()
        if wait > 0:
            time.sleep(wait)

    def _cool_down(self, seconds: float) -> None:
        with self._lock:  # every worker pauses, so a busy service is not hammered with more requests
            self._pause_until = max(getattr(self, "_pause_until", 0.0), time.monotonic() + seconds)

    def _robust(self, text: str, language_code: str, voice: str, depth: int) -> bytes:
        """Speak one piece: retry with growing waits; after a few failures cut the piece in halves, speak each and join them."""
        last: TransientAudioError | None = None
        for attempt in range(len(self._BACKOFF) + 1):
            self._wait_if_cooling()
            try:
                return self._split_if_large(text, language_code, voice)
            except TransientAudioError as exc:
                last = exc
                if attempt >= 2 and depth < 3 and len(text) >= 120:
                    half = len(text) // 2
                    cut = text.rfind(" ", 0, half + 30)
                    cut = cut if cut > 20 else half
                    parts = [part.strip() for part in (text[:cut], text[cut:]) if part.strip()]
                    try:
                        return b"".join(self._robust(part, language_code, voice, depth + 1) for part in parts)
                    except TransientAudioError as inner:
                        last = inner
                if attempt >= len(self._BACKOFF):
                    break
                delay = self._BACKOFF[attempt] * (0.75 + random.random() * 0.5)
                LOGGER.info("NVIDIA speech is busy; waiting %.0f s before trying again (attempt %d)", delay, attempt + 1)
                self._cool_down(delay)
        raise last or TransientAudioError()

    def _split_if_large(self, text: str, language_code: str, voice: str) -> bytes:
        try:
            return self._once(text, language_code, voice)
        except _TooLarge:
            if len(text) < 80:
                raise AudioError("The speech service could not return this passage; it is too long for one request.") from None
            half = len(text) // 2
            cut = text.rfind(" ", 0, half + 20)
            cut = cut if cut > 0 else half
            return b"".join(self._split_if_large(part, language_code, voice) for part in (text[:cut].strip(), text[cut:].strip()) if part)

    def _silence(self, seconds: float = 0.3) -> bytes:
        return b"\x00\x00" * int(self.sample_rate * seconds)

    def _once(self, text: str, language_code: str, voice: str) -> bytes:
        if not any(ch.isalnum() for ch in text):
            return self._silence()  # the service refuses text without a single letter or digit ("...", "***"), so it is just a short pause
        # multipart form fields, exactly like the documented curl -F calls
        fields = {
            "text": (None, text),
            "language": (None, language_code),
            "voice": (None, voice),
            "encoding": (None, "LINEAR_PCM"),
            "sample_rate_hz": (None, str(self.sample_rate)),
        }
        headers = {"Authorization": f"Bearer {self.settings.nvidia_key}"}
        self._enter()
        try:
            response = self._session.post(self.settings.nvidia_url, files=fields, headers=headers, timeout=(10, 180))
        except requests.RequestException as exc:
            self._leave(False)
            LOGGER.warning("NVIDIA speech request failed: %s", type(exc).__name__)
            raise TransientAudioError(f"The speech service did not answer in time ({type(exc).__name__}).") from exc
        self._leave(True if response.status_code == 200 else False if response.status_code in (408, 409, 425, 429, 500, 502, 503, 504) else None)
        if response.status_code != 200:
            error = self._translate(response)
            if "only punctuation" in str(error).lower() or "invalid text" in str(error).lower():
                return self._silence()  # e.g. a passage of symbols only: nothing to say, so a pause instead of a stopped book
            raise error
        data = response.content
        if len(data) > self._MAX_BYTES:
            raise AudioError("The generated audio is too large.")
        if not data:
            raise TransientAudioError("The speech service returned no audio.")
        try:
            return self._pcm(data)
        except AudioError as exc:
            if "sample rate" in str(exc):
                raise
            raise TransientAudioError("The speech service sent back damaged audio.") from exc

    def _detail(self, response) -> str:
        try:
            body = response.json()
            error = body.get("error", body.get("detail", body)) if isinstance(body, dict) else body
            text = error.get("message", "") if isinstance(error, dict) else str(error)
        except ValueError:
            text = response.text or ""
        text = redact(text)
        key = self.settings.nvidia_key
        if len(key) >= 6:
            text = text.replace(key, "***")
        return " ".join(text.split())[:200]

    def _translate(self, response) -> AIBookError:
        status = response.status_code
        detail = self._detail(response)
        LOGGER.warning("NVIDIA speech request failed (%s): %s", status, detail)
        suffix = f" (NVIDIA says: {detail})" if detail else ""
        if status == 400 and "larger than max" in detail:
            return _TooLarge()
        if status in (401, 403):
            return AudioError(f"NVIDIA rejected the API key for text-to-speech. Check NVIDIA_API_KEY.{suffix}")
        if status in (408, 409, 425, 429, 500, 502, 503, 504):
            return TransientAudioError(f"The speech service is busy or temporarily unavailable (HTTP {status}).")
        if status in (400, 422):
            return AudioError(f"The speech service rejected the text.{suffix}")
        return AudioError(f"The speech service failed (HTTP {status}).{suffix}")


def make_engine(settings: TTSSettings, voice: str = "") -> TTSEngine:
    """The speech engine chosen by the settings (NVIDIA first, then Pollinations, with fal as the last alternative)."""
    if settings.active_provider == "nvidia":
        return NvidiaTTS(settings, voice=voice)
    if settings.active_provider == "pollinations":
        return PollinationsTTS(settings, voice=voice)
    return FalTTS(settings, voice=voice)


# --------------------------------------------------------------------------------------
# Narration
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class AudioFile:
    key: str
    title: str
    path: Path
    seconds: float


@dataclass(frozen=True)
class AudioSummary:
    files: list[AudioFile]

    @property
    def seconds(self) -> float:
        return sum(item.seconds for item in self.files)


def audio_dir(project_dir: Path) -> Path:
    return project_dir / "audio"


def _manifest_path(folder: Path) -> Path:
    return folder / "manifest.json"


def _read_manifest(folder: Path) -> dict:
    try:
        data = json.loads(_manifest_path(folder).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _current_path(folder: Path) -> Path:
    return folder / "current.json"


def set_current_keys(folder: Path, keys: list[str]) -> None:
    """Remember which sections belong to the book as it is planned NOW. Audio of older plans (sections that were removed, renumbered or
    re-read from the file) stays on disk but is never listed, joined, packaged or downloaded."""
    folder.mkdir(parents=True, exist_ok=True)
    path = _current_path(folder)
    try:
        if json.loads(path.read_text(encoding="utf-8")).get("keys") == keys:
            return
    except (OSError, ValueError, AttributeError):
        pass
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps({"keys": keys}), encoding="utf-8")
    temp.replace(path)


def _current_keys(folder: Path) -> list[str] | None:
    try:
        keys = json.loads(_current_path(folder).read_text(encoding="utf-8")).get("keys")
    except (OSError, ValueError, AttributeError):
        return None
    return [str(k) for k in keys] if isinstance(keys, list) else None


def existing_audio(folder: Path) -> list[AudioFile]:
    """Narrated sections of the current plan that are saved on disk, in reading order."""
    manifest = _read_manifest(folder)
    current = _current_keys(folder)
    found = []
    for key, entry in sorted(manifest.items(), key=lambda item: item[0]):
        if not isinstance(entry, dict) or (current is not None and key not in current):
            continue
        for path in (folder / f"{key}.wav", folder / f"{key}.mp3"):  # the MP3 alone is what comes back from the cloud copy
            if path.exists() and path.stat().st_size > 0:
                found.append(AudioFile(key, str(entry.get("title", key)), path, float(entry.get("seconds", 0.0))))
                break
    return found


FULL_AUDIO_NAME = "full_audiobook.wav"


def merge_audio(folder: Path, pause_seconds: float = 1.0) -> AudioFile | None:
    """Join all narrated sections, in reading order, into one WAV file (rebuilt only when a section changed)."""
    files = existing_audio(folder)
    if not files or any(item.path.suffix.lower() != ".wav" for item in files):
        return None  # sections restored from the cloud copy exist as MP3 only; the full MP3 is still available
    target = folder / FULL_AUDIO_NAME
    newest = max(item.path.stat().st_mtime for item in files)
    if target.exists() and target.stat().st_size > 0 and target.stat().st_mtime >= newest:
        try:
            with wave.open(str(target), "rb") as done:
                return AudioFile("full_audiobook", "Full audiobook", target, done.getnframes() / done.getframerate())
        except (wave.Error, EOFError):
            pass  # damaged: build it again
    temp = target.with_name(target.stem + ".tmp.wav")
    frames = 0
    rate = 0
    try:
        with wave.open(str(temp), "wb") as out:
            for index, item in enumerate(files):
                with wave.open(str(item.path), "rb") as part:
                    if index == 0:
                        rate = part.getframerate()
                        out.setnchannels(part.getnchannels())
                        out.setsampwidth(part.getsampwidth())
                        out.setframerate(rate)
                    elif part.getframerate() != rate:
                        raise AudioError("The sections use different sample rates, so they cannot be joined. Create the audiobook again.")
                    if index:
                        gap = b"\x00" * (int(rate * pause_seconds) * out.getsampwidth() * out.getnchannels())
                        out.writeframes(gap)
                        frames += len(gap) // (out.getsampwidth() * out.getnchannels())
                    while True:
                        chunk = part.readframes(65536)
                        if not chunk:
                            break
                        out.writeframes(chunk)
                        frames += len(chunk) // (part.getsampwidth() * part.getnchannels())
        temp.replace(target)
    except (OSError, wave.Error, EOFError) as exc:
        temp.unlink(missing_ok=True)
        raise AudioError(f"Could not join the audio sections: {type(exc).__name__}.") from exc
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return AudioFile("full_audiobook", "Full audiobook", target, frames / rate)


def voices_for(language_code: str, provider: str = "fal") -> list[str]:
    """Voices offered for a language code (empty when the language is not supported)."""
    if provider == "nvidia":
        return list(NVIDIA_VOICES.get(language_code, []))
    if provider == "pollinations":
        return list(POLLINATIONS_VOICES) if language_code else []
    return list(VOICES.get(language_code, []))


class AudiobookBuilder:
    """Narrates a finished book section by section. Finished sections are saved and skipped on the next run."""

    def __init__(
        self,
        project: BookProject,
        folder: Path,
        engine: TTSEngine,
        language_code: str,
        sections: list[AudioSection],
        voice: str = "",
        workers: int = 3,
    ) -> None:
        self.project = project
        self.folder = folder
        self.engine = engine
        self.language_code = language_code
        self.sections = sections
        self.voice = voice
        self.workers = max(1, workers)

    def build(self, progress: Callable[[float, str], None], should_stop: Callable[[], bool]) -> AudioSummary:
        """Narrate every section. One pool works through the pieces of ALL sections in reading order, so it is never idle at the end of a chapter."""
        self.folder.mkdir(parents=True, exist_ok=True)
        set_current_keys(self.folder, [section.key for section in self.sections])
        limit = int(getattr(self.engine, "max_chars", MAX_CHARS))
        plan = [(section, split_for_speech(section.text, limit)) for section in self.sections]
        total = max(sum(len(chunks) for _, chunks in plan), 1)
        manifest = _read_manifest(self.folder)
        entries = []
        for section, chunks in plan:
            digest = hashlib.sha256(json.dumps([self.voice, self.language_code, chunks], ensure_ascii=False).encode("utf-8")).hexdigest()
            path = self.folder / f"{section.key}.wav"
            entry = manifest.get(section.key)
            have = next((c for c in (path, path.with_suffix(".mp3")) if c.exists() and c.stat().st_size > 0), None)  # WAV, or MP3 restored from the cloud
            cached = isinstance(entry, dict) and entry.get("sha") == digest and have is not None
            entries.append((section, chunks, digest, have if cached else path, entry if cached else None))
        tasks = iter([(section.key, number, chunk) for section, chunks, _, _, cached in entries if cached is None for number, chunk in enumerate(chunks)])
        window = max(self.workers * 3, 4)  # pieces in flight or waiting, so memory stays small however long the book is
        pending: deque = deque()
        done = 0
        files: list[AudioFile] = []
        with ThreadPoolExecutor(max_workers=self.workers, thread_name_prefix="tts") as pool:

            def fill() -> None:
                while len(pending) < window:
                    nxt = next(tasks, None)
                    if nxt is None:
                        return
                    pending.append(pool.submit(self._speak, *nxt))

            try:
                fill()
                for section, chunks, digest, path, cached in entries:
                    if should_stop():
                        raise AudioStopped()
                    if cached is not None:
                        done += len(chunks)
                        progress(min(done / total, 0.99), f"{section.title}: already narrated")
                        files.append(AudioFile(section.key, section.title, path, float(cached.get("seconds", 0.0))))
                        continue
                    progress(min(done / total, 0.99), f"Narrating {section.title}")
                    parts: list[bytes] = []
                    for count in range(1, len(chunks) + 1):
                        parts.append(pending.popleft().result())
                        fill()
                        done += 1
                        progress(min(done / total, 0.99), f"Narrating {section.title} ({count} of {len(chunks)} parts)")
                        if should_stop():
                            raise AudioStopped()
                    seconds = self._write_wav(path, parts, int(getattr(self.engine, "sample_rate", TTS_SAMPLE_RATE)))
                    path.with_suffix(".mp3").unlink(missing_ok=True)  # an older MP3 of this section would be out of date
                    manifest[section.key] = {"title": section.title, "sha": digest, "seconds": seconds, "rate": int(getattr(self.engine, "sample_rate", TTS_SAMPLE_RATE))}
                    _manifest_path(self.folder).write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
                    files.append(AudioFile(section.key, section.title, path, seconds))
                    self._drop_parts(section.key)
                    try:
                        wav_to_mp3(path)  # ready for a quick download; failing here never stops the book
                    except Exception as exc:  # noqa: BLE001
                        LOGGER.warning("MP3 for %s could not be made: %s", section.key, type(exc).__name__)
            except BaseException:
                for waiting in pending:
                    waiting.cancel()
                raise
        progress(1.0, "Your audiobook is ready.")
        return AudioSummary(files)
    def _part_path(self, key: str, index: int, chunk: str) -> Path:
        digest = hashlib.sha256(json.dumps([self.voice, self.language_code, chunk], ensure_ascii=False).encode("utf-8")).hexdigest()[:10]
        return self.folder / "parts" / f"{key}_{index:04d}_{digest}.pcm"

    def _drop_parts(self, key: str) -> None:
        for leftover in (self.folder / "parts").glob(f"{key}_*.pcm"):
            leftover.unlink(missing_ok=True)

    def _speak(self, key: str, index: int, chunk: str) -> bytes:
        """One piece of text as audio. Every finished piece is saved, so a stopped or failed run carries on in the middle of a chapter."""
        if not key:
            return self.engine.synthesize(chunk, self.language_code)
        saved = self._part_path(key, index, chunk)
        try:
            if saved.stat().st_size > 0:
                return saved.read_bytes()
        except OSError:
            pass
        pcm = self.engine.synthesize(chunk, self.language_code)
        try:
            saved.parent.mkdir(parents=True, exist_ok=True)
            temp = saved.with_suffix(".tmp")
            temp.write_bytes(pcm)
            temp.replace(saved)
        except OSError:
            pass  # saving is only a speed-up
        return pcm

    @staticmethod
    def _write_wav(path: Path, parts: list[bytes], rate: int) -> float:
        silence = b"\x00\x00" * int(rate * PAUSE_SECONDS)
        temp = path.with_name(path.stem + ".tmp.wav")
        frames = 0
        with wave.open(str(temp), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            for index, part in enumerate(parts):
                if index:
                    out.writeframes(silence)
                    frames += len(silence) // 2
                out.writeframes(part)
                frames += len(part) // 2
        temp.replace(path)
        return frames / rate


class AudioJob:
    """One background audiobook run for one project (the audio counterpart of ``GenerationJob``)."""

    def __init__(self, builder: AudiobookBuilder) -> None:
        self.builder = builder
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.fraction = 0.0
        self.message = "Starting..."
        self.log: deque[str] = deque(maxlen=40)
        self.started_at = 0.0
        self.finished_at = 0.0
        self.error: str | None = None
        self.stopped = False
        self.summary: AudioSummary | None = None
        self.handled = False

    @property
    def project(self) -> BookProject:
        return self.builder.project

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    @property
    def stopping(self) -> bool:
        return self.running and self._stop.is_set()

    @property
    def elapsed_seconds(self) -> int:
        end = self.finished_at or time.time()
        return int(max(end - self.started_at, 0)) if self.started_at else 0

    def start(self) -> None:
        self.started_at = time.time()
        self._thread = threading.Thread(target=self._run, name="audiobook", daemon=True)
        self._thread.start()

    def request_stop(self) -> None:
        self._stop.set()
        self._on_progress(self.fraction, "Stopping after the current part...")

    def log_lines(self) -> list[str]:
        with self._lock:
            return list(self.log)

    def _on_progress(self, fraction: float, message: str) -> None:
        with self._lock:
            self.fraction = fraction
            if message != self.message and " parts)" not in message:  # part-by-part updates would flood the log
                self.log.append(f"{time.strftime('%H:%M:%S')}  {message}")
            self.message = message

    # A busy speech service (HTTP 429/5xx) is temporary. Rather than stopping the book, wait and carry on from the saved pieces,
    # exactly what pressing Continue does, for as long as it keeps recovering.
    AUTO_RESUMES = 40
    RESUME_WAIT = 45.0

    def _build_with_resume(self) -> AudioSummary:
        failures = 0
        while True:
            before = self.fraction
            try:
                return self.builder.build(self._on_progress, self._stop.is_set)
            except TransientAudioError as exc:
                if self.fraction > before:
                    failures = 0  # progress was made since the last stop, so this is a fresh hiccup
                failures += 1
                if failures > self.AUTO_RESUMES:
                    raise
                wait = min(self.RESUME_WAIT * min(failures, 4), 180.0)
                LOGGER.info("Speech service busy (%s); resuming automatically in %.0f s (try %d)", redact(exc), wait, failures)
                self._on_progress(self.fraction, f"The speech service is busy. Waiting {int(wait)} s, then carrying on by itself...")
                deadline = time.monotonic() + wait
                while time.monotonic() < deadline:
                    if self._stop.wait(timeout=1.0):
                        raise AudioStopped() from exc

    def _run(self) -> None:
        try:
            with keep_awake():  # a sleeping laptop would pause the narration
                self.summary = self._build_with_resume()
        except AudioStopped:
            self.stopped = True
            self._on_progress(self.fraction, "Stopped. Finished sections are saved.")
        except AIBookError as exc:
            self.error = exc.user_message
            LOGGER.warning("Audiobook stopped: %s: %s", type(exc).__name__, redact(exc))
        except Exception as exc:  # noqa: BLE001
            self.error = f"Audio generation stopped unexpectedly ({type(exc).__name__}). Finished sections are saved."
            LOGGER.error("Audiobook crashed: %s: %s", type(exc).__name__, redact(exc), exc_info=True)
        finally:
            self.finished_at = time.time()


# --------------------------------------------------------------------------------------
# MP3 (about ten times smaller than WAV: quick to play and download, and the format audiobook stores expect)
# --------------------------------------------------------------------------------------
MP3_KBPS = 192  # INaudio requires at least 192 kbps, identical across the project (Spotify and others need only 128)
MP3_RATE = 44100  # ... and at least 44.1 kHz, whatever rate the speech service answers with (the encoder resamples)


def mp3_available() -> bool:
    try:
        import lameenc  # noqa: F401
    except ImportError:
        return False
    return True


def encode_mp3(pcm: bytes, rate: int, target: Path, kbps: int = MP3_KBPS) -> Path | None:
    """Write 16-bit mono PCM as an MP3 file. ``None`` when the encoder (``lameenc``) is not installed."""
    try:
        import lameenc
    except ImportError:
        return None
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(kbps)
    encoder.set_in_sample_rate(rate)
    encoder.set_out_sample_rate(MP3_RATE)
    encoder.set_channels(1)
    encoder.set_quality(5)
    temp = target.with_name(target.stem + ".tmp.mp3")
    temp.write_bytes(bytes(encoder.encode(pcm)) + bytes(encoder.flush()))
    temp.replace(target)
    return target


def _encode_wavs(paths: list[Path], target: Path, pause_seconds: float = 0.0, kbps: int = MP3_KBPS) -> Path | None:
    try:
        import lameenc
    except ImportError:
        return None
    if not paths:
        return None
    with wave.open(str(paths[0]), "rb") as first:
        rate = first.getframerate()
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(kbps)
    encoder.set_in_sample_rate(rate)
    encoder.set_out_sample_rate(MP3_RATE)
    encoder.set_channels(1)
    encoder.set_quality(5)
    temp = target.with_name(target.stem + ".tmp.mp3")
    silence = b"\x00\x00" * int(rate * pause_seconds)
    with temp.open("wb") as out:
        for index, path in enumerate(paths):
            with wave.open(str(path), "rb") as part:
                if part.getnchannels() != 1 or part.getsampwidth() != 2 or part.getframerate() != rate:
                    raise AudioError("The audio sections do not share one format, so they cannot be joined.")
                if index and silence:
                    out.write(bytes(encoder.encode(silence)))
                while True:
                    frames = part.readframes(65536)
                    if not frames:
                        break
                    out.write(bytes(encoder.encode(frames)))
        out.write(bytes(encoder.flush()))
    temp.replace(target)
    return target


MP3_BITRATES = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)  # MPEG-1 layer 3
MP3_RATES = (44100, 48000, 32000, 0)
MP3_BITRATES_V2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)  # MPEG-2 / 2.5 layer 3


def mp3_format(path: Path) -> tuple[int, int] | None:
    """(sample rate Hz, bit rate kbps) of the first MP3 frame, or ``None`` when it cannot be read."""
    try:
        with path.open("rb") as handle:
            head = handle.read(1 << 16)
    except OSError:
        return None
    start = 0
    if head[:3] == b"ID3" and len(head) >= 10:
        start = 10 + ((head[6] & 0x7F) << 21 | (head[7] & 0x7F) << 14 | (head[8] & 0x7F) << 7 | (head[9] & 0x7F))
        try:
            with path.open("rb") as handle:
                handle.seek(start)
                head, start = handle.read(1 << 16), 0
        except OSError:
            return None
    for i in range(len(head) - 4):
        if head[i] != 0xFF or (head[i + 1] & 0xE0) != 0xE0 or (head[i + 1] >> 1) & 3 != 1:  # frame sync, layer 3
            continue
        version = (head[i + 1] >> 3) & 3  # 3 = MPEG-1, 2 = MPEG-2, 0 = MPEG-2.5
        if version == 1:
            continue
        index, rate_index = head[i + 2] >> 4, (head[i + 2] >> 2) & 3
        if index in (0, 15) or rate_index == 3:
            continue
        if version == 3:
            return MP3_RATES[rate_index], MP3_BITRATES[index]
        halves = (22050, 24000, 16000)[rate_index] // (1 if version == 2 else 2)
        return halves, MP3_BITRATES_V2[index]
    return None


def mp3_meets_spec(path: Path) -> bool:
    """True when the MP3 is at least 44.1 kHz and 128 kbps (the minimum Spotify and other audiobook stores accept)."""
    found = mp3_format(path)
    return bool(found and found[0] >= MP3_RATE and found[1] >= MP3_KBPS)


def wav_to_mp3(wav_path: Path) -> Path | None:
    """MP3 next to a WAV file (made once, then reused while the WAV is unchanged). An MP3 path is returned as it is."""
    if wav_path.suffix.lower() == ".mp3":
        return wav_path
    target = wav_path.with_suffix(".mp3")
    if target.exists() and target.stat().st_size > 0 and target.stat().st_mtime >= wav_path.stat().st_mtime and mp3_meets_spec(target):
        return target
    return _encode_wavs([wav_path], target)


def write_chapter_zip(out, files: list[AudioFile], progress: Callable[[float, str], None] | None = None) -> int:
    """Every section as its own numbered file ("01 - Title.mp3") in one uncompressed ZIP. MP3 where it can be made, else the WAV."""
    import zipfile

    used: set[str] = set()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as archive:
        for index, item in enumerate(files, 1):
            if progress:
                progress((index - 1) / max(len(files), 1), f"Preparing {index} of {len(files)}: {item.title}")
            source = (wav_to_mp3(item.path) if mp3_available() else None) or item.path
            safe = re.sub(r'[\\/:*?"<>|\r\n]+', "", item.title).strip()[:80] or "section"
            name = f"{index:02d} - {safe}{source.suffix.lower()}"
            while name in used:
                name = f"{index:02d} - {safe} ({len(used)}){source.suffix.lower()}"
            used.add(name)
            archive.write(source, name)
    if progress:
        progress(1.0, "Done")
    return len(files)


def merge_mp3(folder: Path, pause_seconds: float = 1.0) -> Path | None:
    """All narrated sections in reading order as one MP3. It joins the sections' own MP3 files (made once each), so it is quick even for a long book."""
    files = existing_audio(folder)
    if not files or not mp3_available():
        return None
    target = folder / "full_audiobook.mp3"
    newest = max(item.path.stat().st_mtime for item in files)
    if target.exists() and target.stat().st_size > 0 and target.stat().st_mtime >= newest and mp3_meets_spec(target):
        return target
    parts = [wav_to_mp3(item.path) for item in files]
    if any(part is None for part in parts):
        return None
    if not all(mp3_meets_spec(part) for part in parts):  # MP3-only sections from an older build: run tools/fix_mp3_for_spotify.py
        return None
    rate = int(_read_manifest(folder).get(files[0].key, {}).get("rate", 0)) or NVIDIA_TTS_SAMPLE_RATE
    if files[0].path.suffix.lower() == ".wav":
        with wave.open(str(files[0].path), "rb") as first:
            rate = first.getframerate()
    gap = encode_mp3(b"\x00\x00" * int(rate * pause_seconds), rate, folder / "pause.mp3") if pause_seconds > 0 else None
    pause = gap.read_bytes() if gap else b""
    temp = target.with_name(target.stem + ".tmp.mp3")
    with temp.open("wb") as out:
        for index, part in enumerate(parts):
            if index:
                out.write(pause)
            out.write(part.read_bytes())  # type: ignore[union-attr]
    temp.replace(target)
    return target
