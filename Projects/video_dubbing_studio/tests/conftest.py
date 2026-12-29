"""Shared fixtures: a real test video (three scenes + background music) and tone-based stand-ins for TTS speech."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import load_settings  # noqa: E402
from utils.audio_utils import write_wav  # noqa: E402
from utils.video_utils import run_ffmpeg  # noqa: E402


@pytest.fixture(scope="session")
def test_video(tmp_path_factory) -> Path:
    """12 s, 640x360, 25 fps, H.264 + AAC. Three different scenes and a quiet music bed (220 Hz + 330 Hz)."""
    path = tmp_path_factory.mktemp("media") / "test_video.mp4"
    run_ffmpeg([
        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=4",
        "-f", "lavfi", "-i", "smptebars=size=640x360:rate=25:duration=4",
        "-f", "lavfi", "-i", "mandelbrot=size=640x360:rate=25",
        "-f", "lavfi", "-i", "aevalsrc='0.08*sin(2*PI*220*t)+0.08*sin(2*PI*330*t)':s=48000:d=12",
        "-filter_complex", "[2:v]trim=duration=4,setpts=PTS-STARTPTS,format=yuv420p[c];[0:v]format=yuv420p[a];[1:v]format=yuv420p[b];[a][b][c]concat=n=3:v=1[v]",
        "-map", "[v]", "-map", "3:a", "-t", "12", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(path),
    ], timeout=300)
    return path


@pytest.fixture(scope="session")
def silent_video(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("media") / "silent.mp4"
    run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=3", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)], timeout=120)
    return path


def make_tone(path: Path, seconds: float, freq: float = 440.0, rate: int = 22050, amp: float = 0.5) -> Path:
    """A speech stand-in with a known length (only used where the *length* matters, never to fake an AI response)."""
    t = np.arange(int(seconds * rate)) / rate
    return write_wav(path, (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32), rate)


@pytest.fixture
def settings(monkeypatch, tmp_path):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-123456")
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    return load_settings()
