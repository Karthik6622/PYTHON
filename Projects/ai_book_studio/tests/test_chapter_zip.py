import io
import zipfile

from services.audio_book import AudioFile, write_chapter_zip


def _wav(path):
    import wave

    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 800)
    return path


def test_every_section_becomes_its_own_numbered_file(tmp_path):
    files = [AudioFile(key=f"00{i}_x", title=t, path=_wav(tmp_path / f"{i}.wav"), seconds=1.0) for i, t in enumerate(["Opening credits", "Chapter 1: Why?", "Chapter 1: Why?"], 1)]
    out = io.BytesIO()
    assert write_chapter_zip(out, files) == 3
    names = zipfile.ZipFile(out).namelist()
    assert len(set(names)) == 3
    assert names[0].startswith("01 - Opening credits.")
    assert names[1].startswith("02 - Chapter 1 Why")
