"""Voice generation with NVIDIA Magpie multilingual TTS.

Request format, voice ids, sample rate, retry/back-off and the "halve a passage that is too large" behaviour are ported from the
working AI Book Studio audiobook engine (``POST .../v1/audio/synthesize``, multipart form fields, Bearer key). Each transcript
segment is synthesised on its own, measured, and cached on disk by (language, voice, text) so an unchanged sentence is never
generated twice.
"""

from __future__ import annotations

import hashlib
import logging
import random
import re
import threading
import time
import unicodedata
import wave
from concurrent.futures import FIRST_COMPLETED, CancelledError, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Callable

import requests

from config import Settings
from models.errors import JobCancelled, TTSError, TransientTTSError
from models.schemas import Segment, SegmentReport, VoiceSettings
from services.voice_manager import resolve_voice, voice_id
from utils.audio_utils import pcm_to_wav_bytes, silence, speech_bytes_to_wav, wav_duration

LOGGER = logging.getLogger("dubbing.tts")

BACKOFF = (2, 4, 8, 15, 30, 45, 60)
RETRYABLE = (408, 409, 425, 429, 500, 502, 503, 504)
CHUNK_GAP_SECONDS = 0.12


class FatalTTSError(TTSError):
    """Retrying cannot help (bad key, unsupported voice). The whole job stops."""


class _TooLarge(TTSError):
    pass


def speakable_text(text: str) -> str:
    """Strip markdown, emoji and symbols so the voice does not read them aloud."""
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_`#>~|]+", "", text)
    text = "".join(" " if unicodedata.category(c) in {"So", "Sk", "Cs", "Co", "Cn"} else c for c in text)
    return re.sub(r"\s+", " ", text).strip()


def split_for_speech(text: str, limit: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for sentence in re.split(r"(?<=[.!?…])\s+", text):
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
    return [c for c in chunks if c]


class MagpieTTSService:
    def __init__(self, settings: Settings, session: requests.Session | None = None, sleep: Callable[[float], None] = time.sleep) -> None:
        if not settings.nvidia_api_key:
            raise FatalTTSError("Add NVIDIA_API_KEY to your .env file to enable AI voice generation.")
        self.settings = settings
        self.rate = settings.tts_sample_rate
        if session is None:
            session = requests.Session()
            session.mount("https://", requests.adapters.HTTPAdapter(pool_connections=4, pool_maxsize=16))
        self._session = session
        self._sleep = sleep
        self._slots = threading.BoundedSemaphore(settings.tts_workers)
        self._lock = threading.Lock()
        self._pause_until = 0.0

    # -- public ---------------------------------------------------------------
    def synthesize(self, text: str, language: str, voice_name: str) -> bytes:
        """WAV bytes (mono, 16-bit, ``self.rate`` Hz) for one transcript segment."""
        try:
            name = resolve_voice(language, voice_name)
        except ValueError as exc:
            raise FatalTTSError(str(exc)) from exc
        spoken = speakable_text(text)
        pieces = split_for_speech(spoken, self.settings.tts_max_chars) or [spoken]
        pcm = b""
        for index, piece in enumerate(pieces):
            if index:
                pcm += silence(CHUNK_GAP_SECONDS, self.rate)
            pcm += self._robust(piece, language, voice_id(language, name), 0)
        if not pcm:
            raise TTSError("The voice service returned no audio.")
        return pcm_to_wav_bytes(pcm, self.rate)

    # -- internals --------------------------------------------------------------
    def _wait_if_cooling(self) -> None:
        with self._lock:
            wait_for = self._pause_until - time.monotonic()
        if wait_for > 0:
            self._sleep(min(wait_for, 60))

    def _cool_down(self, seconds: float) -> None:
        with self._lock:
            self._pause_until = max(self._pause_until, time.monotonic() + seconds)

    def _robust(self, text: str, language: str, voice: str, depth: int) -> bytes:
        last: TransientTTSError | None = None
        for attempt in range(len(BACKOFF) + 1):
            self._wait_if_cooling()
            try:
                return self._split_if_large(text, language, voice)
            except TransientTTSError as exc:
                last = exc
                if attempt >= 2 and depth < 3 and len(text) >= 120:
                    half = len(text) // 2
                    cut = text.rfind(" ", 0, half + 30)
                    cut = cut if cut > 20 else half
                    parts = [p.strip() for p in (text[:cut], text[cut:]) if p.strip()]
                    try:
                        return b"".join(self._robust(p, language, voice, depth + 1) for p in parts)
                    except TransientTTSError as inner:
                        last = inner
                if attempt >= len(BACKOFF):
                    break
                delay = BACKOFF[attempt] * (0.75 + random.random() * 0.5)
                LOGGER.info("NVIDIA speech is busy; waiting %.0f s (attempt %d)", delay, attempt + 1)
                self._cool_down(delay)
        raise last or TransientTTSError("The voice service is busy. Try again in a moment.")

    def _split_if_large(self, text: str, language: str, voice: str) -> bytes:
        try:
            return self._once(text, language, voice)
        except _TooLarge:
            if len(text) < 80:
                raise TTSError("The voice service could not return this passage; it is too long for one request.") from None
            half = len(text) // 2
            cut = text.rfind(" ", 0, half + 20)
            cut = cut if cut > 0 else half
            return b"".join(self._split_if_large(p.strip(), language, voice) for p in (text[:cut], text[cut:]) if p.strip())

    def _once(self, text: str, language: str, voice: str) -> bytes:
        if not any(ch.isalnum() for ch in text):
            return silence(0.3, self.rate)  # the service refuses text without a letter or digit
        fields = {  # multipart form fields, like the documented curl -F calls
            "text": (None, text), "language": (None, language), "voice": (None, voice),
            "encoding": (None, "LINEAR_PCM"), "sample_rate_hz": (None, str(self.rate)),
        }
        headers = {"Authorization": f"Bearer {self.settings.nvidia_api_key}"}
        with self._slots:
            try:
                response = self._session.post(self.settings.tts_url, files=fields, headers=headers, timeout=(10, 180))
            except requests.RequestException as exc:
                LOGGER.warning("TTS request failed: %s", type(exc).__name__)
                raise TransientTTSError(f"The voice service did not answer in time ({type(exc).__name__}).") from exc
        if response.status_code != 200:
            raise self._translate(response)
        if not response.content:
            raise TransientTTSError("The voice service returned no audio.")
        return self._pcm(response.content)

    def _pcm(self, data: bytes) -> bytes:
        wav = speech_bytes_to_wav(data, self.rate)
        try:
            import io

            with wave.open(io.BytesIO(wav), "rb") as reader:
                if reader.getsampwidth() != 2 or reader.getnchannels() != 1:
                    raise TTSError("The voice service returned an unexpected audio format.")
                if reader.getframerate() != self.rate:
                    raise TTSError(f"The voice service answered at {reader.getframerate()} Hz instead of {self.rate} Hz.")
                return reader.readframes(reader.getnframes())
        except (wave.Error, EOFError) as exc:
            raise TransientTTSError("The voice service sent back damaged audio.") from exc

    def _translate(self, response) -> TTSError:
        status = response.status_code
        try:
            body = response.json()
            error = body.get("error", body.get("detail", body)) if isinstance(body, dict) else body
            detail = error.get("message", "") if isinstance(error, dict) else str(error)
        except ValueError:
            detail = response.text or ""
        detail = " ".join(str(detail).replace(self.settings.nvidia_api_key, "***").split())[:200]
        LOGGER.warning("TTS request failed (%s): %s", status, detail)
        if status == 400 and "larger than max" in detail:
            return _TooLarge()
        if status in (401, 403):
            return FatalTTSError("NVIDIA rejected the API key for text-to-speech. Check NVIDIA_API_KEY.")
        if status in RETRYABLE:
            return TransientTTSError(f"The voice service is busy or temporarily unavailable (HTTP {status}).")
        if status in (400, 422):
            return TTSError(f"The voice service rejected the text. {detail}".strip())
        return TTSError(f"The voice service failed (HTTP {status}). {detail}".strip())


def cache_key(language: str, voice: str, text: str, rate: int) -> str:
    return hashlib.sha256(f"{language}|{voice}|{speakable_text(text)}|{rate}".encode("utf-8")).hexdigest()[:24]


def segment_clip_path(cache_dir: Path, language: str, voice_name: str, text: str, rate: int) -> Path:
    return cache_dir / f"seg_{cache_key(language, voice_name, text, rate)}.wav"


def _valid_wav(path: Path) -> bool:
    try:
        return path.exists() and wav_duration(path) > 0
    except Exception:
        return False


class SegmentSynthesizer:
    """Generates one audio file per transcript segment, with caching, per-segment status and a safe stop."""

    def __init__(self, tts: MagpieTTSService, cache_dir: Path) -> None:
        self.tts = tts
        self.cache_dir = cache_dir
        cache_dir.mkdir(parents=True, exist_ok=True)

    def sample(self, text: str, language: str, voice_name: str) -> Path:
        path = self.cache_dir / f"sample_{cache_key(language, voice_name, text, self.tts.rate)}.wav"
        if not _valid_wav(path):
            path.write_bytes(self.tts.synthesize(text, language, voice_name))
        return path

    def generate(self, segments: list[Segment], voice: VoiceSettings, progress: Callable[[float, str], None] | None = None, cancel=None) -> tuple[list[SegmentReport], dict[int, Path]]:
        progress = progress or (lambda fraction, message: None)
        language = voice.language
        reports = {}
        clips: dict[int, Path] = {}
        jobs: list[tuple[Segment, str, Path]] = []
        for seg in segments:
            name = resolve_voice(language, voice.voice_for(seg.speaker))
            path = segment_clip_path(self.cache_dir, language, name, seg.text, self.tts.rate)
            report = SegmentReport(seg.id, seg.text, voice_id(language, name), seg.start, seg.end)
            reports[seg.id] = report
            if _valid_wav(path):
                report.status, report.generated_audio_duration = "completed", wav_duration(path)
                clips[seg.id] = path
            else:
                jobs.append((seg, name, path))
        done = len(segments) - len(jobs)
        if done:
            progress(done / len(segments), f"{done} of {len(segments)} segments reused from cache")

        def work(seg: Segment, name: str, path: Path) -> tuple[int, Path]:
            if cancel:
                cancel.check()
            data = self.tts.synthesize(seg.text, language, name)
            temp = path.with_suffix(".part")
            temp.write_bytes(data)
            temp.replace(path)  # a half-written file never looks like a finished clip
            return seg.id, path

        fatal: Exception | None = None
        with ThreadPoolExecutor(max_workers=self.tts.settings.tts_workers) as pool:
            pending = {pool.submit(work, *job): job[0] for job in jobs}
            while pending:
                finished, _ = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
                if cancel and cancel.cancelled:
                    for future in pending:
                        future.cancel()
                for future in finished:
                    seg = pending.pop(future)
                    report = reports[seg.id]
                    try:
                        seg_id, path = future.result()
                        clips[seg_id] = path
                        report.status, report.generated_audio_duration = "completed", wav_duration(path)
                    except (JobCancelled, CancelledError):
                        report.status = "pending"
                    except FatalTTSError as exc:
                        fatal = fatal or exc
                        report.status, report.error = "failed", str(exc)
                        for other in pending:
                            other.cancel()
                    except TTSError as exc:
                        report.status, report.error = "failed", str(exc)
                    except Exception as exc:
                        LOGGER.exception("Unexpected TTS failure for segment %s", seg.id)
                        report.status, report.error = "failed", f"Unexpected error ({type(exc).__name__})."
                    done += 1
                    progress(done / len(segments), f"Generated {done} of {len(segments)} segments")
        if cancel:
            cancel.check()
        if fatal:
            raise fatal
        return [reports[s.id] for s in segments], clips
