"""INaudio package: bit rate, room tone, loudness and peaks (no network)."""

from __future__ import annotations

import io
import json
import wave
import zipfile

import numpy as np
import pytest

from services.audio_book import mp3_format
from services.inaudio_export import INAUDIO_KBPS, INAUDIO_RATE, build_inaudio_package

pytest.importorskip("lameenc")


def _section(folder, key, title, amplitude, seconds=3, rate=24000):
    t = np.arange(int(seconds * rate)) / rate
    pcm = (np.sin(2 * np.pi * 220 * t) * amplitude * 32767).astype("<i2").tobytes()
    with wave.open(str(folder / f"{key}.wav"), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm)
    return {"title": title, "seconds": float(seconds), "rate": rate}


def test_package_meets_inaudio_rules(tmp_path):
    manifest = {"01": _section(tmp_path, "01", "Chapter 1: Start", 0.02), "02": _section(tmp_path, "02", "Chapter 2: End", 0.95)}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    data, checks = build_inaudio_package(tmp_path, "My Book", "A. Writer")
    assert [c.ok for c in checks] == [True, True]  # a quiet and a near-clipping section both land inside the limits
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        assert names[:2] == ["01 - Chapter 1 Start.mp3", "02 - Chapter 2 End.mp3"] and "INaudio_check_report.txt" in names
        first = tmp_path / "check.mp3"
        first.write_bytes(archive.read(names[0]))
    assert mp3_format(first) == (INAUDIO_RATE, INAUDIO_KBPS)
    assert 5.4 < checks[0].seconds < 5.9  # 3 s of speech + 0.75 s lead + 2 s tail
