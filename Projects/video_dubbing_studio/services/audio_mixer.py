"""Audio mixing: AI voiceover + original audio, streamed in blocks (constant memory) with ducking, fades and a peak limiter."""

from __future__ import annotations

import importlib.util
import logging
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from models.errors import MediaError
from models.schemas import MixSettings
from services.audio_sync_service import VoiceTrack
from utils.audio_utils import db_to_gain, peak_dbfs, read_wav_block, soft_limit, to_int16

LOGGER = logging.getLogger("dubbing.mixer")
BLOCK_SECONDS = 30
MODES = {
    "duck": "Keep original audio, lower it while the AI voice speaks",
    "replace_separated": "Replace original dialogue, keep music and effects (needs source separation)",
    "mix": "Mix AI voiceover with the original audio",
    "mute": "Mute the original audio completely",
}


def separation_available() -> bool:
    return importlib.util.find_spec("demucs") is not None


def separate_background(original_wav: Path, out_dir: Path, cancel=None) -> Path:
    """Split the original audio into vocals and everything else with Demucs; returns the 'no_vocals' stem."""
    if not separation_available():
        raise MediaError(
            "Source separation is not installed, so original speech cannot be removed while keeping the music. "
            "Install it with: pip install demucs  (or choose 'lower original audio while the AI voice speaks')."
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    cached = next(out_dir.rglob("no_vocals.wav"), None)
    if cached:
        return cached
    try:
        result = subprocess.run([sys.executable, "-m", "demucs", "--two-stems=vocals", "-o", str(out_dir), str(original_wav)], capture_output=True, text=True, timeout=3 * 3600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MediaError("Source separation could not run or took too long.") from exc
    stem = next(out_dir.rglob("no_vocals.wav"), None)
    if result.returncode != 0 or stem is None:
        raise MediaError("Source separation failed: " + " ".join(result.stderr.strip().splitlines()[-2:])[:300])
    return stem


def merge_windows(windows: list[tuple[float, float]], join_gap: float = 0.3) -> list[tuple[float, float]]:
    merged: list[tuple[float, float]] = []
    for start, end in sorted(windows):
        if merged and start - merged[-1][1] <= join_gap:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def duck_envelope(offset: int, length: int, windows: list[tuple[int, int]], duck_gain: float, ramp: int) -> np.ndarray:
    """Per-sample gain: 1.0 outside speech, ``duck_gain`` inside, with smooth ramps (no clicks or pumping)."""
    env = np.ones(length, dtype=np.float32)
    x = np.arange(offset, offset + length, dtype=np.float32)
    for start, end in windows:
        if end + ramp < offset:
            continue
        if start - ramp > offset + length:
            break
        up = np.clip((x - (start - ramp)) / max(ramp, 1), 0.0, 1.0)
        down = np.clip(((end + ramp) - x) / max(ramp, 1), 0.0, 1.0)
        env = np.minimum(env, 1.0 - (1.0 - duck_gain) * np.minimum(up, down))
    return env


@dataclass
class MixReport:
    peak_dbfs: float
    limited: bool
    mode: str


class AudioMixer:
    def __init__(self, rate: int = 48000) -> None:
        self.rate = rate

    def mix(
        self, voice: VoiceTrack, total_samples: int, settings: MixSettings, output: Path, original_wav: Path | None = None,
        background_wav: Path | None = None, duck_windows: list[tuple[float, float]] | None = None,
        progress: Callable[[float, str], None] | None = None, cancel=None,
    ) -> MixReport:
        progress = progress or (lambda fraction, message: None)
        rate = self.rate
        mode = settings.mode
        source = background_wav if mode == "replace_separated" else original_wav
        if mode == "replace_separated" and background_wav is None:
            raise MediaError("Source separation is required for this mix mode but no background track was produced.")
        if mode == "mute":
            source = None
        source_gain = settings.background_volume if mode == "replace_separated" else settings.original_volume
        windows = [(int(s * rate), int(e * rate)) for s, e in merge_windows(duck_windows or [])]
        ramp = int(rate * settings.fade_ms / 1000)
        duck_gain = db_to_gain(settings.duck_db)
        block = BLOCK_SECONDS * rate
        peak = 0.0
        limited = False
        output.parent.mkdir(parents=True, exist_ok=True)

        reader = wave.open(str(source), "rb") if source else None
        try:
            if reader is not None and reader.getframerate() != rate:
                raise MediaError("The original audio has an unexpected sample rate.")
            with wave.open(str(output), "wb") as writer:
                writer.setnchannels(2)
                writer.setsampwidth(2)
                writer.setframerate(rate)
                for offset in range(0, total_samples, block):
                    if cancel:
                        cancel.check()
                    length = min(block, total_samples - offset)
                    mixed = np.zeros((length, 2), dtype=np.float32)
                    if reader is not None:
                        original = read_wav_block(reader, length)
                        if original.shape[1] == 1:
                            original = np.repeat(original, 2, axis=1)
                        mixed[: len(original)] = original[:, :2] * source_gain
                        if mode == "duck" and windows:
                            mixed *= duck_envelope(offset, length, windows, duck_gain, ramp).reshape(-1, 1)
                    speech = voice.block(offset, length) * settings.voice_volume
                    mixed += speech.reshape(-1, 1)
                    block_peak = float(np.max(np.abs(mixed))) if length else 0.0
                    limited = limited or block_peak > 0.9
                    mixed = soft_limit(mixed)
                    peak = max(peak, float(np.max(np.abs(mixed))) if length else 0.0)
                    writer.writeframes(to_int16(mixed).tobytes())
                    progress(min(offset + length, total_samples) / total_samples, f"Mixed {min(offset + length, total_samples) / rate:.0f}s")
        finally:
            if reader is not None:
                reader.close()
        return MixReport(peak_dbfs=20 * float(np.log10(peak)) if peak > 0 else -120.0, limited=limited, mode=mode)

    def write_voiceover(self, voice: VoiceTrack, total_samples: int, volume: float, output: Path, cancel=None) -> Path:
        """Voice-only mono WAV for the Download Center, covering the whole video length."""
        output.parent.mkdir(parents=True, exist_ok=True)
        block = BLOCK_SECONDS * self.rate
        with wave.open(str(output), "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(self.rate)
            for offset in range(0, total_samples, block):
                if cancel:
                    cancel.check()
                length = min(block, total_samples - offset)
                writer.writeframes(to_int16(soft_limit(voice.block(offset, length) * volume)).tobytes())
        return output


__all__ = ["AudioMixer", "MixReport", "MODES", "separation_available", "separate_background", "merge_windows", "duck_envelope", "peak_dbfs"]
