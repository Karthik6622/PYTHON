"""Sample-accurate WAV helpers (numpy + stdlib wave) and FFmpeg-based time-stretching."""

from __future__ import annotations

import io
import struct
import wave
from pathlib import Path

import numpy as np

from models.errors import MediaError
from utils.video_utils import run_ffmpeg


def db_to_gain(db: float) -> float:
    return float(10 ** (db / 20.0))


def peak_dbfs(data: np.ndarray) -> float:
    peak = float(np.max(np.abs(data))) if data.size else 0.0
    return -120.0 if peak <= 1e-6 else 20 * float(np.log10(peak))


def wav_info(path: str | Path) -> tuple[int, int, int]:
    """(sample_rate, channels, frames)."""
    try:
        with wave.open(str(path), "rb") as reader:
            return reader.getframerate(), reader.getnchannels(), reader.getnframes()
    except (wave.Error, EOFError, OSError) as exc:
        raise MediaError(f"Not a readable WAV file: {Path(path).name}") from exc


def wav_duration(path: str | Path) -> float:
    rate, _, frames = wav_info(path)
    return frames / rate


def _decode(raw: bytes, width: int, channels: int) -> np.ndarray:
    if width == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        data = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif width == 3:
        padded = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        ints = (padded[:, 0].astype(np.int32) | (padded[:, 1].astype(np.int32) << 8) | (padded[:, 2].astype(np.int32) << 16))
        ints = np.where(ints >= 1 << 23, ints - (1 << 24), ints)
        data = ints.astype(np.float32) / 8388608.0
    else:
        raise MediaError("Unsupported WAV sample width.")
    return data.reshape(-1, channels)


def read_wav(source: str | Path | bytes) -> tuple[np.ndarray, int]:
    """Float32 array shaped (frames, channels) in [-1, 1] and the sample rate."""
    handle = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else str(source)
    try:
        with wave.open(handle, "rb") as reader:
            channels, width, rate = reader.getnchannels(), reader.getsampwidth(), reader.getframerate()
            raw = reader.readframes(reader.getnframes())
    except (wave.Error, EOFError, OSError) as exc:
        raise MediaError("The audio file could not be read.") from exc
    return _decode(raw, width, channels), rate


def read_wav_block(reader: wave.Wave_read, frames: int) -> np.ndarray:
    return _decode(reader.readframes(frames), reader.getsampwidth(), reader.getnchannels())


def to_int16(data: np.ndarray) -> np.ndarray:
    return (np.clip(data, -1.0, 1.0) * 32767.0).round().astype("<i2")


def write_wav(path: str | Path, data: np.ndarray, rate: int) -> Path:
    data = data.reshape(len(data), -1) if data.ndim == 1 else data
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(data.shape[1])
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(to_int16(data).tobytes())
    return path


def pcm_to_wav_bytes(pcm: bytes, rate: int) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(pcm)
    return out.getvalue()


def speech_bytes_to_wav(data: bytes, rate: int) -> bytes:
    """The TTS service answers with a WAV file; tolerate bare 16-bit PCM too."""
    if data[:4] == b"RIFF":
        return data
    return pcm_to_wav_bytes(data[: len(data) - len(data) % 2], rate)


def silence(seconds: float, rate: int) -> bytes:
    return struct.pack("<h", 0) * int(rate * seconds)


def apply_fades(data: np.ndarray, rate: int, fade_ms: float = 8.0) -> np.ndarray:
    n = min(int(rate * fade_ms / 1000), len(data) // 2)
    if n < 2:
        return data
    out = data.copy()
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float32).reshape(-1, 1)
    out[:n] *= ramp
    out[-n:] *= ramp[::-1]
    return out


def soft_limit(data: np.ndarray, knee: float = 0.9, ceiling: float = 0.98) -> np.ndarray:
    """Transparent below the knee, smoothly compresses peaks above it so the output never clips."""
    magnitude = np.abs(data)
    over = magnitude > knee
    if not over.any():
        return data
    out = data.copy()
    span = ceiling - knee
    out[over] = np.sign(data[over]) * (knee + span * np.tanh((magnitude[over] - knee) / span))
    return out


def process_clip(source: Path, target: Path, rate: int, tempo: float = 1.0, fade_ms: float = 8.0) -> int:
    """Resample to ``rate`` mono, time-stretch by ``tempo`` (pitch preserved), fade the edges. Returns the frame count.

    The clip is always kept whole: nothing is trimmed.
    """
    if tempo <= 0:
        raise MediaError("Invalid speed factor.")
    filters = []
    remaining = tempo
    while remaining > 2.0:  # atempo accepts 0.5..2.0 per stage
        filters.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        filters.append("atempo=0.5")
        remaining /= 0.5
    if abs(remaining - 1.0) > 1e-4:
        filters.append(f"atempo={remaining:.5f}")
    args = ["-i", str(source), "-vn", "-ac", "1"]
    if filters:
        args += ["-af", ",".join(filters)]
    args += ["-ar", str(rate), "-c:a", "pcm_s16le", str(target)]
    run_ffmpeg(args, timeout=300)
    data, out_rate = read_wav(target)
    if out_rate != rate or len(data) == 0:
        raise MediaError("Audio processing produced an empty or wrong-rate clip.")
    write_wav(target, apply_fades(data, rate, fade_ms), rate)
    return len(data)
