"""FFmpeg / ffprobe helpers. Commands are always argument lists (never shell strings)."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from models.errors import InsufficientDiskSpace, JobCancelled, MediaError
from models.schemas import VideoInfo

LOGGER = logging.getLogger("dubbing.video")


@lru_cache(maxsize=1)
def find_ffmpeg(configured: str = "") -> str:
    """FFMPEG_PATH, then PATH, then the binary bundled with imageio-ffmpeg."""
    configured = configured or os.environ.get("FFMPEG_PATH", "").strip()
    for candidate in (configured, shutil.which("ffmpeg") or ""):
        if candidate and Path(candidate).exists():
            return str(candidate)
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise MediaError("FFmpeg was not found. Install FFmpeg and add it to PATH, set FFMPEG_PATH, or run: pip install imageio-ffmpeg") from exc


def find_ffprobe() -> str | None:
    exe = shutil.which("ffprobe")
    if exe:
        return exe
    sibling = Path(find_ffmpeg()).with_name("ffprobe.exe" if Path(find_ffmpeg()).suffix == ".exe" else "ffprobe")
    return str(sibling) if sibling.exists() else None


def run_ffmpeg(args: list[str], timeout: float = 3600, cancel=None, check: bool = True) -> subprocess.CompletedProcess:
    """Run FFmpeg with captured output. Raises MediaError with the tail of stderr on failure."""
    command = [find_ffmpeg(), "-hide_banner", "-nostdin", "-y", *map(str, args)]
    if cancel is not None and cancel.cancelled:
        raise JobCancelled("Cancelled by the user. Completed work was kept.")
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise MediaError("FFmpeg took too long and was stopped.") from exc
    except OSError as exc:
        raise MediaError(f"FFmpeg could not be started: {exc}") from exc
    if check and result.returncode != 0:
        tail = " ".join(result.stderr.strip().splitlines()[-4:])[:500]
        LOGGER.warning("FFmpeg failed (%s): %s", result.returncode, tail)
        raise MediaError(f"FFmpeg failed: {tail or 'unknown error'}")
    return result


def check_disk_space(folder: Path, needed_bytes: int) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder).free
    if free < needed_bytes:
        raise InsufficientDiskSpace(
            f"Not enough free disk space: {needed_bytes / 1e9:.1f} GB needed, {free / 1e9:.1f} GB available in {folder}."
        )


_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_VIDEO_RE = re.compile(r"Video:\s*([\w\-]+)[^,]*(?:,\s*([a-z0-9_]+)(?:\([^)]*\))?)?.*?,\s*(\d{2,5})x(\d{2,5})")
_FPS_RE = re.compile(r"([\d.]+)\s*fps")
_AUDIO_RE = re.compile(r"Audio:\s*([\w\-]+).*?,\s*(\d+)\s*Hz,\s*([^,]+)")
_CHANNELS = {"mono": 1, "stereo": 2, "5.1": 6, "7.1": 8}


def _probe_ffprobe(path: Path, ffprobe: str) -> dict | None:
    try:
        result = subprocess.run(
            [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        return json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def probe_media(path: str | Path) -> dict:
    """Return {'duration', 'video': {...}|None, 'audio': {...}|None}. Works with or without ffprobe."""
    path = Path(path)
    if not path.exists():
        raise MediaError("The media file does not exist.")
    ffprobe = find_ffprobe()
    data = _probe_ffprobe(path, ffprobe) if ffprobe else None
    if data:
        video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1), None)
        audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
        duration = float(data.get("format", {}).get("duration") or (video or {}).get("duration") or (audio or {}).get("duration") or 0)
        fps = 0.0
        if video:
            num, _, den = str(video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1").partition("/")
            fps = float(num) / float(den or 1) if float(den or 1) else 0.0
        return {
            "duration": duration,
            "video": {"codec": video["codec_name"], "width": int(video["width"]), "height": int(video["height"]), "fps": fps, "pix_fmt": video.get("pix_fmt", "")} if video else None,
            "audio": {"codec": audio["codec_name"], "rate": int(audio.get("sample_rate") or 0), "channels": int(audio.get("channels") or 0)} if audio else None,
        }
    result = run_ffmpeg(["-i", str(path)], check=False, timeout=60)
    text = result.stderr
    duration_match = _DURATION_RE.search(text)
    if not duration_match and "Invalid data" in text:
        raise MediaError("This file is corrupted or is not a valid video.")
    video = audio = None
    for line in text.splitlines():
        if "Video:" in line and video is None and "attached pic" not in line:
            match = _VIDEO_RE.search(line)
            if match:
                fps_match = _FPS_RE.search(line)
                video = {"codec": match.group(1), "width": int(match.group(3)), "height": int(match.group(4)),
                         "fps": float(fps_match.group(1)) if fps_match else 0.0, "pix_fmt": match.group(2) or ""}
        elif "Audio:" in line and audio is None:
            match = _AUDIO_RE.search(line)
            if match:
                layout = match.group(3).strip().split(" ")[0]
                audio = {"codec": match.group(1), "rate": int(match.group(2)), "channels": _CHANNELS.get(layout, int(layout) if layout.isdigit() else 2)}
    duration = 0.0
    if duration_match:
        h, m, s = duration_match.groups()
        duration = int(h) * 3600 + int(m) * 60 + float(s)
    return {"duration": duration, "video": video, "audio": audio}


def inspect_video(path: str | Path) -> VideoInfo:
    path = Path(path)
    meta = probe_media(path)
    if not meta["video"]:
        raise MediaError("No video stream was found. Unsupported codec or the file is not a video.")
    if meta["duration"] <= 0:
        raise MediaError("The video duration could not be determined. The file may be corrupted.")
    video, audio = meta["video"], meta["audio"]
    return VideoInfo(
        path=str(path), filename=path.name, size_bytes=path.stat().st_size, duration=meta["duration"],
        width=video["width"], height=video["height"], fps=video["fps"], video_codec=video["codec"], pixel_format=video["pix_fmt"],
        has_audio=audio is not None, audio_codec=(audio or {}).get("codec", ""), audio_rate=(audio or {}).get("rate", 0),
        audio_channels=(audio or {}).get("channels", 0),
    )


def detect_scene_changes(video: Path, threshold: float = 0.35, cancel=None) -> list[float]:
    """Timestamps (seconds) where the picture changes a lot. Decodes at low resolution to stay fast."""
    result = run_ffmpeg(
        ["-i", str(video), "-an", "-vf", f"scale=320:-2,select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
        check=False, timeout=7200, cancel=cancel,
    )
    return sorted({round(float(m), 2) for m in re.findall(r"pts_time:([\d.]+)", result.stderr)})


def extract_frame(video: Path, timestamp: float, target: Path, width: int = 768) -> Path:
    run_ffmpeg(["-ss", f"{max(timestamp, 0):.3f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale='min({width},iw)':-2", "-q:v", "4", str(target)], timeout=120)
    if not target.exists() or target.stat().st_size == 0:
        raise MediaError(f"Could not extract a frame at {timestamp:.1f}s.")
    return target
