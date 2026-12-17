"""INaudio upload file: a W3C Audiobook in the Lightweight Packaging Format (.lpf, application/lpf+zip).

INaudio rejects a plain ZIP of MP3 files ("incompatible file type"). It wants one LPF package: a ZIP with ``publication.json`` (the audiobook
manifest) at the root and the audio files it lists in reading order. When ``optimize`` is on, INaudio's audio rules are applied: CBR >= 192 kbps
at 44.1 kHz; 0.5-1 s of silence before and 1-5 s after the narration; RMS -23 to -18 dB; peaks below -3 dB; noise floor under -60 dB; each
file at most 120 minutes.
"""
from __future__ import annotations

import io
import json
import math
import uuid
import wave
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import IO

import numpy as np

from services.audio_book import AudioError, existing_audio

INAUDIO_KBPS = 192
INAUDIO_RATE = 44100
LEAD_SECONDS = 0.75
TAIL_SECONDS = 2.0
TARGET_RMS_DB = -20.5
RMS_RANGE = (-23.0, -18.0)
PEAK_LIMIT_DB = -3.0
PEAK_TARGET_DB = -3.5
ROOM_TONE_DB = -75.0  # a faint hiss, far under the -60 dB ceiling, so the silence is not flagged as digital zero
MAX_SECONDS = 120 * 60


@dataclass(frozen=True)
class FileCheck:
    name: str
    seconds: float
    rms_db: float
    peak_db: float
    lead_seconds: float = LEAD_SECONDS
    tail_seconds: float = TAIL_SECONDS

    @property
    def ok(self) -> bool:
        return (
            RMS_RANGE[0] <= self.rms_db <= RMS_RANGE[1] and self.peak_db < PEAK_LIMIT_DB and self.seconds <= MAX_SECONDS
            and 0.5 <= self.lead_seconds <= 1.0 and 1.0 <= self.tail_seconds <= 5.0
        )


def _db(value: float) -> float:
    return 20 * math.log10(value) if value > 0 else -120.0


def _load(path: Path) -> tuple[np.ndarray, int]:
    """Mono float samples in -1..1 and their sample rate."""
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as handle:
            rate, width, channels = handle.getframerate(), handle.getsampwidth(), handle.getnchannels()
            raw = handle.readframes(handle.getnframes())
        if width != 2:
            raise AudioError(f"{path.name} is not 16-bit audio.")
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if channels > 1:
            data = data.reshape(-1, channels).mean(axis=1)
        return data, rate
    import miniaudio

    decoded = miniaudio.decode(path.read_bytes(), output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=INAUDIO_RATE)
    return np.asarray(decoded.samples, dtype=np.float32) / 32768.0, INAUDIO_RATE


SILENCE_DB = -50.0  # below this a sample counts as silence when trimming the narration's own lead-in and tail


def _trim(samples: np.ndarray, rate: int) -> np.ndarray:
    """Cut the silence the recording already has at both ends (keeping 50 ms), so the room tone added later is the only silence there."""
    loud = np.flatnonzero(np.abs(samples) > 10 ** (SILENCE_DB / 20))
    if not loud.size:
        return samples
    keep = int(0.05 * rate)
    return samples[max(int(loud[0]) - keep, 0): int(loud[-1]) + keep + 1]


def _level(samples: np.ndarray, padding: int = 0) -> np.ndarray:
    """Bring the whole file (pauses and the silence that will be added included, as INaudio measures it) to the target RMS, with no peak reaching -3 dB."""
    rms = float(np.sqrt(np.sum(samples.astype(np.float64) ** 2) / (samples.size + padding))) if samples.size else 0.0
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if rms <= 0 or peak <= 0:
        return samples
    gain = min(10 ** (TARGET_RMS_DB / 20) / rms, 10 ** (PEAK_TARGET_DB / 20) / peak)
    return samples * gain


def _room_tone(seconds: float, rate: int, rng: np.random.Generator) -> np.ndarray:
    return (rng.standard_normal(int(seconds * rate)) * 10 ** (ROOM_TONE_DB / 20)).astype(np.float32)


def _encode(samples: np.ndarray, rate: int) -> bytes:
    import lameenc

    encoder = lameenc.Encoder()
    encoder.set_bit_rate(INAUDIO_KBPS)
    encoder.set_in_sample_rate(rate)
    encoder.set_out_sample_rate(INAUDIO_RATE)
    encoder.set_channels(1)
    encoder.set_quality(7)  # fast; at a fixed 192 kbps the audible difference from the slow setting is negligible for speech
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    return bytes(encoder.encode(pcm)) + bytes(encoder.flush())


def _safe(text: str) -> str:
    return "".join(ch for ch in text if ch not in '\\/:*?"<>|\r\n').strip()[:80] or "section"


def _iso_duration(seconds: float) -> str:
    whole = int(round(seconds))
    return f"PT{whole // 3600}H{whole % 3600 // 60}M{whole % 60}S"


def build_lpf(
    sections: list[tuple[str, Path]], title: str, author: str, language: str = "en", narrator: str = "", optimize: bool = True,
    cover: tuple[str, bytes] | None = None,
) -> tuple[bytes, list[FileCheck]]:
    """The LPF file as bytes (see ``write_lpf``)."""
    buffer = io.BytesIO()
    checks = write_lpf(buffer, sections, title, author, language, narrator, optimize, cover)
    return buffer.getvalue(), checks


def write_lpf(
    out: IO[bytes], sections: list[tuple[str, Path]], title: str, author: str, language: str = "en", narrator: str = "", optimize: bool = True,
    cover: tuple[str, bytes] | None = None, progress: Callable[[float, str], None] | None = None,
) -> list[FileCheck]:
    """Write a W3C Audiobook in the Lightweight Packaging Format (``.lpf``, ``application/lpf+zip``), the package INaudio accepts, to ``out``.

    The ZIP has ``publication.json`` (the audiobook manifest, with the title, author and every chapter in reading order) at its root, and the
    MP3 files under ``audio/``, stored without compression as the specification asks. With ``optimize`` each chapter is levelled, given room
    tone and re-encoded at INaudio's 192 kbps / 44.1 kHz; without it the MP3 files go in untouched. ``progress(fraction, message)`` reports each chapter.
    """
    if not sections:
        raise AudioError("There is no audio to put in the LPF file.")
    rng = np.random.default_rng(1)
    checks: list[FileCheck] = []
    order: list[dict] = []
    with zipfile.ZipFile(out, "w") as archive:
        for index, (name, path) in enumerate(sections, 1):
            if progress:
                progress((index - 1) / len(sections), f"Chapter {index} of {len(sections)}: {name}")
            samples, rate = _load(path)
            if optimize:
                full = np.concatenate([_room_tone(LEAD_SECONDS, rate, rng), _level(_trim(samples, rate), int((LEAD_SECONDS + TAIL_SECONDS) * rate)), _room_tone(TAIL_SECONDS, rate, rng)])
                data = _encode(full, rate)
            else:
                full = samples
                data = path.read_bytes() if path.suffix.lower() == ".mp3" else _encode(samples, rate)
            rms_db = _db(float(np.sqrt(np.mean(full.astype(np.float64) ** 2)))) if full.size else -120.0
            loud = np.flatnonzero(np.abs(full) > 10 ** (-60 / 20))  # the -60 dB noise floor INaudio allows in the silent parts
            lead, tail = (float(loud[0]) / rate, float(len(full) - 1 - loud[-1]) / rate) if loud.size else (0.0, 0.0)
            seconds = len(full) / rate
            checks.append(FileCheck(f"{index:02d} - {_safe(name)}.mp3", seconds, rms_db, _db(float(np.max(np.abs(full))) if full.size else 0.0), lead, tail))
            href = f"audio/{index:03d}.mp3"
            archive.writestr(zipfile.ZipInfo(href, (2020, 1, 1, 0, 0, 0)), data, compress_type=zipfile.ZIP_STORED)
            order.append({"type": "LinkedResource", "url": href, "encodingFormat": "audio/mpeg", "name": name, "duration": _iso_duration(seconds)})
        manifest: dict = {
            "@context": ["https://schema.org", "https://www.w3.org/ns/pub-context"],
            "conformsTo": "https://www.w3.org/TR/audiobooks/",
            "type": "Audiobook",
            "id": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, title + '|' + author)}",
            "name": title or "Untitled",
            "inLanguage": (language or "en").replace("_", "-").split("-")[0].lower(),
            "duration": _iso_duration(sum(c.seconds for c in checks)),
            "dateModified": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "datePublished": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "readingOrder": order,
        }
        if author:
            manifest["author"] = [{"type": "Person", "name": author}]
        if narrator:
            manifest["readBy"] = [{"type": "Person", "name": narrator}]
        if cover:
            cover_name, cover_bytes = cover
            extension = cover_name.rsplit(".", 1)[-1].lower().replace("jpeg", "jpg")
            href = f"cover.{extension}"
            archive.writestr(zipfile.ZipInfo(href, (2020, 1, 1, 0, 0, 0)), cover_bytes, compress_type=zipfile.ZIP_STORED)
            manifest["resources"] = [{"type": "LinkedResource", "url": href, "encodingFormat": {"jpg": "image/jpeg", "png": "image/png"}.get(extension, "image/jpeg"), "rel": "cover"}]
        archive.writestr(zipfile.ZipInfo("publication.json", (2020, 1, 1, 0, 0, 0)), json.dumps(manifest, indent=2, ensure_ascii=False), compress_type=zipfile.ZIP_DEFLATED)
    if progress:
        progress(1.0, "Done")
    return checks


def build_inaudio_package(folder: Path, title: str, author: str, language: str = "en") -> tuple[bytes, list[FileCheck]]:
    """The LPF file for the narrated sections saved in ``folder``."""
    files = existing_audio(folder)
    if not files:
        raise AudioError("There is no narrated audio to export yet.")
    return build_lpf([(item.title, item.path) for item in files], title, author, language)


def lpf_report(title: str, author: str, checks: list[FileCheck]) -> str:
    lines = [
        f"INaudio upload check - {title or 'Untitled'}" + (f", written by {author}" if author else ""),
        "",
        f"Every file: MP3, constant bit rate {INAUDIO_KBPS} kbps, {INAUDIO_RATE} Hz, mono, {LEAD_SECONDS}s room tone at the start, {TAIL_SECONDS}s at the end.",
        f"Targets: RMS {RMS_RANGE[0]:.0f} to {RMS_RANGE[1]:.0f} dB, peak below {PEAK_LIMIT_DB:.0f} dB, noise floor under -60 dB, each file at most 120 minutes.",
        "",
        "Measured (file, length, RMS of speech, peak, result):",
    ]
    for c in checks:
        mins, secs = divmod(int(c.seconds), 60)
        lines.append(f"  {c.name}  {mins}:{secs:02d}  RMS {c.rms_db:.1f} dB  peak {c.peak_db:.1f} dB  {'OK' if c.ok else 'CHECK'}")
    lines += [
        "",
        "Still to confirm by hand before uploading:",
        "  - The first file is the opening credits: only the title and author/narrator names, exactly as in your metadata and on the cover.",
        "  - The last file ends with a spoken ending credit such as \"the end\" or \"This has been [Title], written by [Author]\".",
        "  - Each chapter starts by saying its number or name. Preface/author's note files go under Front Matter.",
        "  - A separate audiobook sample shorter than 5 minutes, with no music, credits or explicit content.",
        "  - Cover art: square JPG/PNG/TIF, at least 2400 x 2400 px, with the same title and author names.",
        "  - INaudio removes audiobooks narrated by digital (AI) voices unless they come from a trusted partner and are submitted through its proper channel.",
        "",
    ]
    return "\n".join(lines)
