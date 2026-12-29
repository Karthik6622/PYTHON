"""Final rendering with FFmpeg, plus verification that the result is a valid, decodable MP4 with matching durations."""

from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path

import numpy as np

from models.errors import MediaError, RenderError
from models.schemas import OutputSettings, VideoInfo
from utils.video_utils import check_disk_space, find_ffmpeg, probe_media, run_ffmpeg

LOGGER = logging.getLogger("dubbing.render")
COPYABLE_PIXEL_FORMATS = {"yuv420p", "yuvj420p", ""}


def can_copy_video(video: VideoInfo) -> bool:
    return video.video_codec == "h264" and video.pixel_format in COPYABLE_PIXEL_FORMATS


def render_video(
    video: VideoInfo, audio_wav: Path, output: Path, settings: OutputSettings, normalize: bool = True,
    target_loudness: float = -16.0, extra_seconds: float = 0.0, cancel=None,
) -> Path:
    """Mux the mixed audio with the original picture.

    The video stream is copied untouched whenever it is already H.264 (no quality loss, fast). It is re-encoded with libx264
    only for other codecs or when the last frame has to be held to fit a longer voiceover.
    """
    output.parent.mkdir(parents=True, exist_ok=True)
    check_disk_space(output.parent, int(video.size_bytes * 1.3) + 200_000_000)
    extend = extra_seconds > 0.01
    duration = video.duration + (extra_seconds if extend else 0.0)
    temp = output.with_name(output.stem + ".part.mp4")
    temp.unlink(missing_ok=True)

    args = ["-i", video.path, "-i", str(audio_wav), "-map", "0:v:0", "-map", "1:a:0"]
    if can_copy_video(video) and not extend:
        args += ["-c:v", "copy"]  # no -avoid_negative_ts: it shifts the audio by the AAC priming delay (~21 ms)
    else:
        if extend:
            args += ["-vf", f"tpad=stop_mode=clone:stop_duration={extra_seconds:.3f}"]
        args += ["-c:v", "libx264", "-preset", settings.preset, "-crf", str(settings.crf), "-pix_fmt", "yuv420p"]
    audio_filter = [f"loudnorm=I={target_loudness}:TP=-1.5:LRA=11"] if normalize else []
    audio_filter.append("alimiter=limit=0.95:latency=1")  # last line of defence against clipping; latency=1 removes its look-ahead delay
    args += ["-af", ",".join(audio_filter), "-c:a", "aac", "-b:a", settings.audio_bitrate, "-ar", str(settings.audio_rate), "-ac", "2",
             "-t", f"{duration:.3f}", "-movflags", "+faststart", str(temp)]
    try:
        run_ffmpeg(args, timeout=4 * 3600, cancel=cancel)
        info = validate_output(temp, duration, require_audio=True)
        temp.replace(output)
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    LOGGER.info("Rendered %s (%.1f s, %s)", output.name, info["duration"], "stream copy" if can_copy_video(video) and not extend else "re-encoded")
    return output


def validate_output(path: Path, expected_duration: float, require_audio: bool = True, tolerance: float = 0.3) -> dict:
    """Prove the file exists, has video and audio streams, the right length, and decodes without errors."""
    if not path.exists() or path.stat().st_size < 1024:
        raise RenderError("The rendered file is missing or empty.")
    try:
        meta = probe_media(path)
    except MediaError as exc:
        raise RenderError(f"The rendered file cannot be read: {exc}") from exc
    errors: list[str] = []
    if not meta["video"]:
        errors.append("no video stream")
    if require_audio and not meta["audio"]:
        errors.append("no audio stream")
    if abs(meta["duration"] - expected_duration) > tolerance:
        errors.append(f"duration {meta['duration']:.2f}s differs from the expected {expected_duration:.2f}s")
    decode = run_ffmpeg(["-v", "error", "-i", str(path), "-f", "null", "-"], check=False, timeout=4 * 3600)
    decode_errors = [line for line in decode.stderr.splitlines() if line.strip()]
    if decode.returncode != 0 or decode_errors:
        errors.append("decoding errors: " + "; ".join(decode_errors[:2]))
    if errors:
        raise RenderError("The rendered video failed validation: " + ", ".join(errors) + ".")
    peak = measure_peak_db(path)
    return {
        "valid": True, "duration": meta["duration"], "expected_duration": expected_duration, "size_bytes": path.stat().st_size,
        "width": meta["video"]["width"], "height": meta["video"]["height"], "fps": meta["video"]["fps"], "video_codec": meta["video"]["codec"],
        "audio_codec": (meta["audio"] or {}).get("codec", ""), "audio_rate": (meta["audio"] or {}).get("rate", 0), "peak_db": peak,
    }


def measure_peak_db(path: Path) -> float | None:
    result = run_ffmpeg(["-i", str(path), "-vn", "-af", "volumedetect", "-f", "null", "-"], check=False, timeout=3600)
    match = re.search(r"max_volume:\s*(-?[\d.]+) dB", result.stderr)
    return float(match.group(1)) if match else None


def decode_mono(path: Path, rate: int = 16000) -> np.ndarray:
    """Decode any media file's audio to mono float32 (used for measuring where speech starts)."""
    result = subprocess.run([find_ffmpeg(), "-hide_banner", "-nostdin", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"], capture_output=True, timeout=3600)
    if result.returncode != 0 or not result.stdout:
        raise MediaError("Could not decode the audio for measurement.")
    return np.frombuffer(result.stdout, dtype="<i2").astype(np.float32) / 32768.0


def measure_speech_onsets(audio: np.ndarray, expected_starts: list[float], rate: int = 16000, search: float = 0.4, not_before: list[float] | None = None) -> list[float | None]:
    """For each expected start, seconds between it and the first audible sound near it (None when nothing is found).

    ``not_before`` (the end of the previous clip) keeps the search from picking up the tail of the sentence before.
    """
    frame = int(rate * 0.005)
    usable = len(audio) // frame * frame
    rms = np.sqrt((audio[:usable].reshape(-1, frame) ** 2).mean(axis=1)) if usable else np.zeros(1)
    results: list[float | None] = []
    for index, expected in enumerate(expected_starts):
        floor = not_before[index] + 0.005 if not_before and not_before[index] is not None else 0.0
        first = max(0, int(np.ceil(max(expected - search, floor) / 0.005)))
        last = min(len(rms), int((expected + search + 1.0) / 0.005))
        region = rms[first:last]
        if region.size == 0 or region.max() < 1e-3:
            results.append(None)
            continue
        threshold = 0.2 * float(region.max())
        hits = np.nonzero(region > threshold)[0]
        results.append(round((first + int(hits[0])) * 0.005 - expected, 3) if hits.size else None)
    return results
