"""Speech to text with word/segment timestamps.

Nemotron is *not* used for recognition (it understands video, it is not a dedicated ASR engine). Recognition is done by a
dedicated Whisper engine: Groq ``whisper-large-v3`` (the same service Personal Partner already uses) when GROQ_API_KEY is set,
otherwise a local ``faster-whisper`` model. Nemotron only reviews the result afterwards (see NemotronVideoService.review_transcript).
"""

from __future__ import annotations

import logging
import random
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import httpx
import numpy as np

from config import GROQ_BASE_URL, Settings
from models.errors import EmptyTranscriptError, JobCancelled, TranscriptionError
from models.schemas import Word
from utils.audio_utils import read_wav, read_wav_block

LOGGER = logging.getLogger("dubbing.stt")

CHUNK_SECONDS = 480.0  # 16 kHz mono 16-bit = 15 MB per chunk, below the 25 MB upload limit
MAX_NO_SPEECH = 0.6
MIN_LOGPROB = -1.0


@dataclass
class RawSegment:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


@dataclass
class TranscriptionResult:
    segments: list[RawSegment]
    provider: str
    language: str = ""


def available_provider(settings: Settings) -> str:
    """The engine that would be used, or '' when none is configured."""
    choice = settings.stt_provider
    if choice in ("auto", "groq") and settings.groq_api_key:
        return "groq"
    if choice in ("auto", "local"):
        try:
            import faster_whisper  # noqa: F401

            return "local"
        except ImportError:
            return ""
    return ""


def find_cut_points(path: Path, chunk_seconds: float = CHUNK_SECONDS) -> list[float]:
    """Chunk boundaries placed at the quietest moment near each target, so words are not cut in half."""
    with wave.open(str(path), "rb") as reader:
        rate, total = reader.getframerate(), reader.getnframes()
        duration = total / rate
        cuts = [0.0]
        target = chunk_seconds
        while target < duration - max(2.0, chunk_seconds * 0.05):
            window_start = max(cuts[-1] + chunk_seconds * 0.5, target - 10)
            reader.setpos(int(window_start * rate))
            block = read_wav_block(reader, int((target - window_start) * rate))[:, 0]
            frame = int(rate * 0.1)
            usable = len(block) // frame * frame
            if usable == 0:
                cuts.append(target)
            else:
                energy = np.sqrt((block[:usable].reshape(-1, frame) ** 2).mean(axis=1))
                cuts.append(window_start + (int(np.argmin(energy)) + 0.5) * 0.1)
            target = cuts[-1] + chunk_seconds
        cuts.append(duration)
    return cuts


def _write_chunk(path: Path, start: float, end: float, target: Path) -> Path:
    with wave.open(str(path), "rb") as reader:
        reader.setpos(int(start * reader.getframerate()))
        frames = reader.readframes(int((end - start) * reader.getframerate()))
        with wave.open(str(target), "wb") as writer:
            writer.setparams(reader.getparams())
            writer.writeframes(frames)
    return target


class TranscriptionService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def transcribe(self, audio_path: Path, duration: float, progress: Callable[[float, str], None] | None = None, cancel=None) -> TranscriptionResult:
        progress = progress or (lambda fraction, message: None)
        provider = available_provider(self.settings)
        if not provider:
            raise TranscriptionError(
                "No speech-to-text engine is configured. Add GROQ_API_KEY to .env (Whisper large-v3), "
                "or install the local engine with: pip install faster-whisper"
            )
        result = self._groq(audio_path, duration, progress, cancel) if provider == "groq" else self._local(audio_path, duration, progress, cancel)
        result.segments = [s for s in result.segments if s.text.strip()]
        if not result.segments:
            raise EmptyTranscriptError("No speech was found in this video. If it has dialogue, check that the audio track is not silent.")
        return result

    # -- Groq Whisper ------------------------------------------------------------
    def _groq(self, audio_path: Path, duration: float, progress, cancel) -> TranscriptionResult:
        cuts = find_cut_points(audio_path)
        segments: list[RawSegment] = []
        language = ""
        tmp_dir = audio_path.parent
        for index in range(len(cuts) - 1):
            if cancel:
                cancel.check()
            start, end = cuts[index], cuts[index + 1]
            chunk = _write_chunk(audio_path, start, end, tmp_dir / f"stt_chunk_{index}.wav")
            try:
                data = self._groq_request(chunk)
            finally:
                chunk.unlink(missing_ok=True)
            language = language or str(data.get("language", ""))
            segments.extend(self._parse_groq(data, offset=start))
            progress((index + 1) / (len(cuts) - 1), f"Transcribed {min(end, duration):.0f}s of {duration:.0f}s")
        return TranscriptionResult(segments, "Groq Whisper large-v3", language)

    def _groq_request(self, wav_path: Path) -> dict:
        headers = {"Authorization": f"Bearer {self.settings.groq_api_key}"}
        form = [("model", self.settings.groq_stt_model), ("response_format", "verbose_json"), ("temperature", "0"),
                ("timestamp_granularities[]", "word"), ("timestamp_granularities[]", "segment")]
        last = "unknown error"
        for attempt in range(5):
            try:
                with open(wav_path, "rb") as handle:
                    response = httpx.post(f"{GROQ_BASE_URL}/audio/transcriptions", headers=headers, data=form, files={"file": (wav_path.name, handle, "audio/wav")}, timeout=300)
            except httpx.HTTPError as exc:
                last = type(exc).__name__
            else:
                if response.status_code == 200:
                    return response.json()
                if response.status_code in (401, 403):
                    raise TranscriptionError("Groq rejected the API key. Check GROQ_API_KEY in your .env file.")
                last = f"HTTP {response.status_code}"
                if response.status_code not in (408, 429, 500, 502, 503, 504):
                    raise TranscriptionError(f"Groq could not transcribe the audio ({last}).")
            time.sleep((2 ** attempt) * (0.8 + random.random() * 0.4))
        raise TranscriptionError(f"The speech-to-text service did not answer ({last}). Try again in a moment.")

    @staticmethod
    def _parse_groq(data: dict, offset: float) -> list[RawSegment]:
        words = [Word(float(w["start"]) + offset, float(w["end"]) + offset, str(w["word"]).strip()) for w in data.get("words", []) or [] if str(w.get("word", "")).strip()]
        out: list[RawSegment] = []
        for seg in data.get("segments", []) or []:
            if float(seg.get("no_speech_prob", 0)) > MAX_NO_SPEECH and float(seg.get("avg_logprob", 0)) < MIN_LOGPROB:
                continue  # silence or noise that Whisper hallucinated into text
            start, end = float(seg["start"]) + offset, float(seg["end"]) + offset
            inside = [w for w in words if start - 0.05 <= (w.start + w.end) / 2 <= end + 0.05]
            out.append(RawSegment(start, end, str(seg.get("text", "")).strip(), inside))
        if not out and data.get("text"):
            out.append(RawSegment(words[0].start if words else offset, words[-1].end if words else offset, str(data["text"]).strip(), words))
        return out

    # -- local faster-whisper ----------------------------------------------------
    def _local(self, audio_path: Path, duration: float, progress, cancel) -> TranscriptionResult:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise TranscriptionError("Install the local engine with: pip install faster-whisper") from exc
        try:
            model = WhisperModel(self.settings.local_whisper_model, device="auto", compute_type="int8")
            audio = read_wav(audio_path)[0][:, 0]  # already 16 kHz mono; passing samples avoids PyAV version clashes
            iterator, info = model.transcribe(audio, word_timestamps=True, vad_filter=True, beam_size=5, condition_on_previous_text=False)
            segments: list[RawSegment] = []
            for seg in iterator:
                if cancel:
                    cancel.check()
                if seg.no_speech_prob > MAX_NO_SPEECH and seg.avg_logprob < MIN_LOGPROB:
                    continue
                words = [Word(float(w.start), float(w.end), w.word.strip()) for w in (seg.words or []) if w.word.strip()]
                segments.append(RawSegment(float(seg.start), float(seg.end), seg.text.strip(), words))
                progress(min(seg.end / max(duration, 0.1), 1.0), f"Transcribed {seg.end:.0f}s of {duration:.0f}s")
        except (TranscriptionError, JobCancelled):
            raise
        except Exception as exc:
            LOGGER.exception("Local transcription failed")
            raise TranscriptionError(f"The local speech engine failed ({type(exc).__name__}).") from exc
        return TranscriptionResult(segments, f"faster-whisper ({self.settings.local_whisper_model})", getattr(info, "language", ""))
