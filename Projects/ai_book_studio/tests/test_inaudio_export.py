"""INaudio LPF file: package structure, manifest, bit rate, loudness (no network)."""

from __future__ import annotations

import io
import json
import wave
import zipfile

import numpy as np
import pytest
from PIL import Image

from services.audio_book import mp3_format, wav_to_mp3
from services.inaudio_export import INAUDIO_KBPS, INAUDIO_RATE, build_inaudio_package, build_lpf

pytest.importorskip("lameenc")
pytest.importorskip("miniaudio")


def _section(folder, key, title, amplitude, seconds=3, rate=24000):
    t = np.arange(int(seconds * rate)) / rate
    pcm = (np.sin(2 * np.pi * 220 * t) * amplitude * 32767).astype("<i2").tobytes()
    with wave.open(str(folder / f"{key}.wav"), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm)
    return {"title": title, "seconds": float(seconds), "rate": rate}


def test_lpf_structure_and_audio_rules(tmp_path):
    manifest = {"01": _section(tmp_path, "01", "Chapter 1: Start", 0.02), "02": _section(tmp_path, "02", "Chapter 2: End", 0.95)}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    data, checks = build_inaudio_package(tmp_path, "My Book", "A. Writer", "en-US")
    assert [c.ok for c in checks] == [True, True]  # a quiet and a near-clipping section both land inside the limits
    assert data[:4] == b"PK\x03\x04"
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert sorted(archive.namelist()) == ["audio/001.mp3", "audio/002.mp3", "publication.json"]
        assert all(i.compress_type == zipfile.ZIP_STORED for i in archive.infolist() if i.filename.startswith("audio/"))
        pub = json.loads(archive.read("publication.json"))
        (tmp_path / "check.mp3").write_bytes(archive.read("audio/001.mp3"))
    assert pub["conformsTo"] == "https://www.w3.org/TR/audiobooks/" and pub["type"] == "Audiobook"
    assert pub["name"] == "My Book" and pub["author"][0]["name"] == "A. Writer" and pub["inLanguage"] == "en"
    assert [r["url"] for r in pub["readingOrder"]] == ["audio/001.mp3", "audio/002.mp3"]
    assert [r["name"] for r in pub["readingOrder"]] == ["Chapter 1: Start", "Chapter 2: End"]
    assert pub["readingOrder"][0]["encodingFormat"] == "audio/mpeg" and pub["readingOrder"][0]["duration"] == "PT0H0M6S"  # 3 s of speech + 0.75 s lead + 2 s tail
    assert mp3_format(tmp_path / "check.mp3") == (INAUDIO_RATE, INAUDIO_KBPS)


def test_lpf_from_existing_mp3s_untouched_with_cover(tmp_path):
    _section(tmp_path, "01", "x", 0.3)
    mp3 = wav_to_mp3(tmp_path / "01.wav")
    cover = io.BytesIO()
    Image.new("RGB", (8, 8), "navy").save(cover, "PNG")
    data, _ = build_lpf([("One", mp3), ("Two", mp3)], "T", "", optimize=False, cover=("cover.png", cover.getvalue()))
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        pub = json.loads(archive.read("publication.json"))
        assert archive.read("audio/001.mp3") == mp3.read_bytes()
        assert "cover.png" in archive.namelist() and pub["resources"][0]["rel"] == "cover" and "author" not in pub


def test_existing_silence_is_trimmed_and_pauses_do_not_break_the_loudness(tmp_path):
    rate = 24000
    t = np.arange(rate) / rate
    burst = np.sin(2 * np.pi * 180 * t) * 0.5
    pcm = np.concatenate([np.zeros(rate * 3), burst, np.zeros(rate), burst, np.zeros(rate * 6)])  # 3 s of lead, a long pause, 6 s of tail
    with wave.open(str(tmp_path / "01.wav"), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((pcm * 32767).astype("<i2").tobytes())
    (tmp_path / "manifest.json").write_text(json.dumps({"01": {"title": "One", "seconds": 12.0, "rate": rate}}), encoding="utf-8")
    _, (check,) = build_inaudio_package(tmp_path, "T", "A")
    assert check.ok and 0.5 <= check.lead_seconds <= 1.0 and 1.0 <= check.tail_seconds <= 5.0
