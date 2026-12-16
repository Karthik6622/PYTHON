"""INaudio-ready upload package: every section as a 192 kbps / 44.1 kHz constant-bit-rate MP3 with room tone and levelled loudness.

INaudio asks for: CBR >= 192 kbps at 44.1 kHz; 0.5-1 s of silence before and 1-5 s after the narration; RMS between -23 dB and -18 dB;
peaks below -3 dB; noise floor no higher than -60 dB; every file at most 120 minutes. The package is a ZIP of the MP3 files plus a
check report that lists what was measured and what still has to be confirmed by hand (credits, cover art).
"""
from __future__ import annotations

import io
import math
import wave
import zipfile
from dataclasses import dataclass
from pathlib import Path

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

    @property
    def ok(self) -> bool:
        return RMS_RANGE[0] <= self.rms_db <= RMS_RANGE[1] and self.peak_db < PEAK_LIMIT_DB and self.seconds <= MAX_SECONDS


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


def _level(samples: np.ndarray) -> np.ndarray:
    """Bring the narration to the target loudness without letting any peak reach -3 dB."""
    active = samples[np.abs(samples) > 10 ** (-50 / 20)]  # measure the speech, not the pauses between words
    rms = float(np.sqrt(np.mean(active**2))) if active.size else 0.0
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
    encoder.set_quality(2)
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    return bytes(encoder.encode(pcm)) + bytes(encoder.flush())


def _safe(text: str) -> str:
    return "".join(ch for ch in text if ch not in '\\/:*?"<>|\r\n').strip()[:80] or "section"


def build_inaudio_package(folder: Path, title: str, author: str) -> tuple[bytes, list[FileCheck]]:
    """ZIP bytes (MP3 files and a check report) for the narrated sections in ``folder``, plus the measurements for each file."""
    files = existing_audio(folder)
    if not files:
        raise AudioError("There is no narrated audio to export yet.")
    rng = np.random.default_rng(1)
    checks: list[FileCheck] = []
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for index, item in enumerate(files, 1):
            samples, rate = _load(item.path)
            leveled = _level(samples)
            full = np.concatenate([_room_tone(LEAD_SECONDS, rate, rng), leveled, _room_tone(TAIL_SECONDS, rate, rng)])
            active = leveled[np.abs(leveled) > 10 ** (-50 / 20)]
            rms_db = _db(float(np.sqrt(np.mean(active**2)))) if active.size else -120.0
            name = f"{index:02d} - {_safe(item.title)}.mp3"
            checks.append(FileCheck(name, len(full) / rate, rms_db, _db(float(np.max(np.abs(full))))))
            archive.writestr(name, _encode(full, rate))
        archive.writestr("INaudio_check_report.txt", _report(title, author, checks))
    return buffer.getvalue(), checks


def _report(title: str, author: str, checks: list[FileCheck]) -> str:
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
