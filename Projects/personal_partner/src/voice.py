"""Voice chat: speech to text (NVIDIA Nemotron omni, Groq Whisper fallback) and text to speech (NVIDIA Magpie).

Flow: microphone audio -> transcript -> the normal Nemotron chat pipeline -> reply text -> spoken audio.
"""

from __future__ import annotations

import base64
import hashlib
import io
import random
import re
import threading
import time
import unicodedata
import wave
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from .model_client import ModelConfigurationError, _configured, get_model_settings

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_STT_MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
DEFAULT_WHISPER_MODEL = "whisper-large-v3"
NVIDIA_TTS_URL = "https://877104f7-e885-42b9-8de8-f6e4c6303969.invocation.api.nvcf.nvidia.com/v1/audio/synthesize"
TTS_SAMPLE_RATE = 22050  # the NVIDIA endpoint rejects 24 kHz
TTS_CHUNK_CHARS = 450  # keeps every reply well under the endpoint's ~4 MB response limit
TTS_MAX_CHARS = 760
MAX_AUDIO_BYTES = 12 * 1024 * 1024

_TRANSCRIBE_PROMPT = (
    "Transcribe the speech in this audio word for word, in the language that is spoken. "
    "Reply with only the transcript and nothing else. If there is no speech, reply with exactly: [no speech]"
)
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class VoiceError(RuntimeError):
    """A voice step failed; the message is safe to show to the user."""


def _groq_key() -> str:
    key = _configured("GROQ_API_KEY")
    if not key or key.casefold().startswith(("your-", "your_")):
        raise VoiceError("Add GROQ_API_KEY to your .env file or .streamlit/secrets.toml to enable Whisper and spoken replies.")
    return key


def groq_configured() -> bool:
    try:
        _groq_key()
    except VoiceError:
        return False
    return True


# ---------------------------------------------------------------- speech to text

def _clean_transcript(text: str) -> str:
    text = _THINK_RE.sub("", text or "").strip().strip('"').strip()
    return "" if text.casefold() in {"[no speech]", "no speech"} else text


def _nvidia_transcribe(wav: bytes) -> str:
    """Ask the NVIDIA omni model to transcribe the audio. Tries the two audio content shapes it may accept."""
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise VoiceError("The OpenAI SDK is missing. Install the project requirements.") from exc
    try:
        settings = get_model_settings()
    except ModelConfigurationError as exc:
        raise VoiceError(str(exc)) from exc
    client = OpenAI(api_key=settings.api_key, base_url=settings.base_url, max_retries=0, timeout=90)
    model = _configured("VOICE_STT_MODEL", DEFAULT_STT_MODEL)
    encoded = base64.b64encode(wav).decode("ascii")
    audio_parts = (
        {"type": "audio_url", "audio_url": {"url": f"data:audio/wav;base64,{encoded}"}},
        {"type": "input_audio", "input_audio": {"data": encoded, "format": "wav"}},
    )
    last_error: Exception | None = None
    for part in audio_parts:
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": [{"type": "text", "text": _TRANSCRIBE_PROMPT}, part]}],
                temperature=0.0,
                max_tokens=1024,
                stream=False,
                extra_body={"chat_template_kwargs": {"enable_thinking": False}},
            )
            content = response.choices[0].message.content if response.choices else None
            if isinstance(content, str):
                return _clean_transcript(content)
        except Exception as exc:  # try the next audio shape, then Whisper
            last_error = exc
    raise VoiceError(f"The NVIDIA speech model could not transcribe the audio: {last_error}")


def _whisper_transcribe(wav: bytes) -> str:
    key = _groq_key()
    model = _configured("GROQ_STT_MODEL", DEFAULT_WHISPER_MODEL)
    try:
        response = httpx.post(
            f"{GROQ_BASE_URL}/audio/transcriptions",
            headers={"Authorization": f"Bearer {key}"},
            files={"file": ("voice.wav", wav, "audio/wav")},
            data={"model": model, "temperature": "0", "response_format": "json"},
            timeout=60,
        )
        response.raise_for_status()
        return _clean_transcript(str(response.json().get("text", "")))
    except httpx.HTTPError as exc:
        raise VoiceError("Whisper could not transcribe the audio. Please try again.") from exc


def transcribe_audio(wav: bytes, fast: bool = False) -> str:
    """NVIDIA Nemotron omni first; Groq Whisper (whisper-large-v3) if that fails. Returns '' when no speech was heard.

    fast=True tries Groq Whisper first, which is quicker for short hands-free sentences, then falls back to NVIDIA.
    """
    if not wav:
        raise VoiceError("No audio was recorded.")
    if len(wav) > MAX_AUDIO_BYTES:
        raise VoiceError("That recording is too long. Please record a shorter message.")
    if fast and groq_configured():
        try:
            return _whisper_transcribe(wav)
        except VoiceError:
            return _nvidia_transcribe(wav)
    try:
        return _nvidia_transcribe(wav)
    except VoiceError as nvidia_error:
        if not groq_configured():
            raise nvidia_error
    return _whisper_transcribe(wav)


# ---------------------------------------------------------------- text to speech

def speakable_text(text: str) -> str:
    """Strip markdown, emoji and symbols so the voice does not read them out."""
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s*(-{3,}|\*{3,})\s*$", " ", text, flags=re.MULTILINE)
    text = re.sub(r"[*_`#>~|]+", "", text)
    text = "".join(" " if unicodedata.category(c) in {"So", "Sk", "Cs", "Co", "Cn"} else c for c in text)
    return re.sub(r"\s+", " ", text).strip()


def split_for_speech(text: str, limit: int = TTS_CHUNK_CHARS, max_chars: int = TTS_MAX_CHARS) -> list[str]:
    """Break text into sentence-sized chunks that fit the text-to-speech limit."""
    text = text[:max_chars].strip()
    chunks: list[str] = []
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            if current:
                chunks.append(current)
                current = ""
            chunks.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if not sentence:
            continue
        if current and len(current) + 1 + len(sentence) > limit:
            chunks.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return [chunk for chunk in chunks if chunk]


def merge_wav(parts: list[bytes]) -> bytes:
    """Join several WAV files with the same format into one."""
    if len(parts) == 1:
        return parts[0]
    out = io.BytesIO()
    writer: wave.Wave_write | None = None
    for part in parts:
        with wave.open(io.BytesIO(part), "rb") as reader:
            if writer is None:
                writer = wave.open(out, "wb")
                writer.setparams(reader.getparams())
            writer.writeframes(reader.readframes(reader.getnframes()))
    if writer is not None:
        writer.close()
    return out.getvalue()


def _nvidia_key() -> str:
    key = _configured("NVIDIA_API_KEY") or _configured("LLM_API_KEY")
    if not key or key.casefold().startswith(("your-", "your_", "nvapi-your")):
        raise VoiceError("Add NVIDIA_API_KEY to your .env file or .streamlit/secrets.toml to enable spoken replies.")
    return key


# NVIDIA Magpie English voices (voice id = Magpie-Multilingual.EN-US.<Name>); the first one is the fallback.
_LANGUAGE = "en-US"
_VOICES = ("Aria", "Mia", "Jason", "Leo", "Sofia", "Ray", "Diego", "Pascal", "Isabela", "Louise")
_NON_LATIN = re.compile(r"[\u0370-\u1fff\u2e80-\ud7af]")  # Greek, Cyrillic, Indic, Arabic, CJK... the voice speaks English only


def speech_language(text: str) -> str:
    """Spoken replies are English only. Raises VoiceError when a reply is mostly written in another script."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum(1 for c in letters if _NON_LATIN.match(c)) > len(letters) / 2:
        raise VoiceError("Spoken replies are English only. The reply is shown as text.")
    return _LANGUAGE

def voice_for(preferences: dict[str, Any] | None) -> str:
    """Pick an NVIDIA voice: a male voice for a boyfriend, a female voice otherwise (override with NVIDIA_TTS_VOICE)."""
    configured = _configured("NVIDIA_TTS_VOICE")
    if configured:
        return configured
    preferences = preferences or {}
    if preferences.get("mode") == "Romantic" and preferences.get("partner") == "Boyfriend":
        return "Jason"
    return "Aria"


# The hosted voice service answers 429 ("busy") when several requests arrive together or the shared quota is used up.
# So: at most two requests at once, one shared cool-down after a refusal, patient retries, and a small cache of finished replies.
_SLOTS = threading.BoundedSemaphore(2)
_COOL = {"until": 0.0}
_COOL_LOCK = threading.Lock()
_BACKOFF = (1.5, 3, 5, 8, 12, 16, 20)
_CACHE: "OrderedDict[str, bytes]" = OrderedDict()
_CACHE_LOCK = threading.Lock()
_CACHE_SIZE = 24


def _wait_if_cooling() -> None:
    with _COOL_LOCK:
        wait = _COOL["until"] - time.monotonic()
    if wait > 0:
        time.sleep(min(wait, 30))


def _cool(seconds: float) -> None:
    with _COOL_LOCK:
        _COOL["until"] = max(_COOL["until"], time.monotonic() + seconds)


def _speech_chunk(key: str, language: str, voice: str, chunk: str) -> bytes:
    # multipart form fields, exactly like the documented curl -F calls
    fields = {
        "text": (None, chunk),
        "language": (None, language),
        "voice": (None, f"Magpie-Multilingual.{language.upper()}.{voice}"),
        "encoding": (None, "LINEAR_PCM"),
        "sample_rate_hz": (None, str(TTS_SAMPLE_RATE)),
    }
    url = _configured("NVIDIA_TTS_URL", NVIDIA_TTS_URL) or NVIDIA_TTS_URL
    response = None
    for attempt in range(len(_BACKOFF) + 1):
        _wait_if_cooling()
        try:
            with _SLOTS:
                response = httpx.post(url, headers={"Authorization": f"Bearer {key}"}, files=fields, timeout=60)
        except httpx.HTTPError:
            response = None
        if response is not None and response.status_code < 400:
            return response.content
        if response is not None and response.status_code not in (408, 409, 425, 429, 500, 502, 503, 504):
            break
        if attempt >= len(_BACKOFF):
            break
        retry_after = 0.0
        if response is not None:
            try:
                retry_after = float(getattr(response, "headers", {}).get("retry-after", 0) or 0)
            except ValueError:
                retry_after = 0.0
        delay = max(_BACKOFF[attempt], min(retry_after, 30)) * (0.8 + random.random() * 0.4)
        _cool(delay)
    if response is None:
        raise VoiceError("The voice service did not answer. The reply is shown as text.")
    detail = ""
    try:
        body = response.json()
        error = body.get("error", body.get("detail", "")) if isinstance(body, dict) else ""
        detail = str(error.get("message", "") if isinstance(error, dict) else error).replace(key, "***")[:120]
    except Exception:
        pass
    if response.status_code in (401, 403):
        raise VoiceError("NVIDIA rejected the API key for spoken replies. Check NVIDIA_API_KEY.")
    if response.status_code in (408, 409, 425, 429, 500, 502, 503, 504):
        raise VoiceError("The voice is very busy right now. The reply is shown as text; tap “Speak again” in a moment.")
    raise VoiceError(f"Spoken replies are unavailable right now ({detail or response.status_code}).")


def synthesize_speech(text: str, voice: str = "Aria") -> bytes:
    """Turn reply text into WAV audio with the NVIDIA Magpie text-to-speech model. Raises VoiceError if it cannot.

    Chunks are requested two at a time and joined in order; finished replies are cached.
    """
    speakable = speakable_text(text)
    chunks = split_for_speech(speakable)
    if not chunks:
        raise VoiceError("There was nothing to read aloud.")
    key = _nvidia_key()
    language = speech_language(speakable)
    voice = voice if voice in _VOICES else _VOICES[0]
    cache_key = hashlib.sha1(f"{voice}|{speakable}".encode("utf-8")).hexdigest()
    with _CACHE_LOCK:
        if cache_key in _CACHE:
            _CACHE.move_to_end(cache_key)
            return _CACHE[cache_key]
    try:
        with ThreadPoolExecutor(max_workers=min(2, len(chunks))) as pool:
            parts = list(pool.map(lambda chunk: _speech_chunk(key, language, voice, chunk), chunks))
        audio = merge_wav(parts)
    except httpx.HTTPError as exc:
        raise VoiceError("Spoken replies are unavailable right now. Please try again.") from exc
    except wave.Error as exc:
        raise VoiceError("The voice service returned audio that could not be played.") from exc
    with _CACHE_LOCK:
        _CACHE[cache_key] = audio
        while len(_CACHE) > _CACHE_SIZE:
            _CACHE.popitem(last=False)
    return audio