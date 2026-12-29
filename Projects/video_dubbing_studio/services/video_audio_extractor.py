"""Audio extraction from the uploaded video."""

from __future__ import annotations

from pathlib import Path

from models.errors import MediaError
from models.schemas import VideoInfo
from utils.audio_utils import wav_info
from utils.video_utils import check_disk_space, run_ffmpeg


def extract_stt_audio(video: VideoInfo, target: Path, cancel=None) -> Path | None:
    """16 kHz mono WAV for speech recognition. Returns None when the video has no audio track."""
    if not video.has_audio:
        return None
    check_disk_space(target.parent, int(video.duration * 32000 * 1.2) + 50_000_000)
    run_ffmpeg(["-i", video.path, "-vn", "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(target)], timeout=3600, cancel=cancel)
    _check(target, 16000)
    return target


def extract_original_audio(video: VideoInfo, target: Path, rate: int = 48000, cancel=None) -> Path | None:
    """Stereo WAV at the output sample rate, used for mixing. Returns None when there is no audio track."""
    if not video.has_audio:
        return None
    check_disk_space(target.parent, int(video.duration * rate * 4 * 1.2) + 50_000_000)
    run_ffmpeg(["-i", video.path, "-vn", "-map", "0:a:0", "-ac", "2", "-ar", str(rate), "-c:a", "pcm_s16le", str(target)], timeout=3600, cancel=cancel)
    _check(target, rate)
    return target


def _check(path: Path, rate: int) -> None:
    if not path.exists() or path.stat().st_size < 1000:
        raise MediaError("Audio extraction produced no data. The audio track may be corrupted or use an unsupported codec.")
    got_rate, _, frames = wav_info(path)
    if got_rate != rate or frames == 0:
        raise MediaError("Audio extraction produced an invalid file.")
