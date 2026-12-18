"""Faster narration (one pipeline across chapters, adaptive parallelism), MP3 output and the under-six-minute listening sample."""

from __future__ import annotations

import array
import io
import threading
import time
import wave

import pytest

from config import TTSSettings
from services.audio_book import (
    AudioSection,
    AudiobookBuilder,
    NvidiaTTS,
    TransientAudioError,
    encode_mp3,
    existing_audio,
    merge_mp3,
    mp3_available,
    wav_to_mp3,
)
from services.audio_sample import (
    SAMPLE_MAX_SECONDS,
    build_script,
    default_source,
    excerpt_from,
    fade_out,
    prose_only,
    render_sample,
    sample_candidates,
    sample_plan,
    saved_sample,
    write_teaser,
)

RATE = 22050


class FakeEngine:
    """Speaks 0.4 s of audio per word (about the real pace), in a few milliseconds, and records the order of the requests."""

    sample_rate = RATE
    max_chars = 450

    def __init__(self, delay: float = 0.0) -> None:
        self.delay, self.spoken, self.lock, self.active, self.peak = delay, [], threading.Lock(), 0, 0

    def synthesize(self, text: str, language_code: str) -> bytes:
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)
            self.spoken.append(text)
        time.sleep(self.delay)
        with self.lock:
            self.active -= 1
        return array.array("h", [1000] * int(len(text.split()) * 0.4 * RATE)).tobytes()


def _chapter(number: int, paragraphs: int = 10) -> str:
    return f"Chapter {number}.\n\n" + "\n\n".join(
        f"Paragraph {i} of chapter {number} carries on with the story, and the wind kept blowing over the old stone harbour. " * 2 for i in range(paragraphs)
    )


def test_all_chapters_share_one_pool_and_stay_in_order(tmp_path):
    sections = [AudioSection(f"{i:03d}_chapter_{i}", f"Chapter {i}", _chapter(i)) for i in range(4)]
    engine = FakeEngine(delay=0.01)
    summary = AudiobookBuilder(None, tmp_path, engine, "en-US", sections, voice="Aria", workers=6).build(lambda f, m: None, lambda: False)  # type: ignore[arg-type]
    assert [f.title for f in summary.files] == [f"Chapter {i}" for i in range(4)]
    assert engine.peak > 3  # many pieces were in flight at once, across chapter boundaries
    first_pieces = [c for c in engine.spoken if c.startswith("Chapter")]
    assert first_pieces == [f"Chapter {i}." for i in range(4)] or len(first_pieces) >= 4
    for item in existing_audio(tmp_path):
        with wave.open(str(item.path), "rb") as w:
            assert w.getnframes() > 0


def test_stopping_cancels_the_waiting_pieces(tmp_path):
    from services.audio_book import AudioStopped

    sections = [AudioSection(f"{i:03d}_c", f"C{i}", _chapter(i)) for i in range(3)]
    engine = FakeEngine(delay=0.02)
    stop = {"now": False}

    def progress(fraction, message):
        if "parts)" in message:
            stop["now"] = True

    with pytest.raises(AudioStopped):
        AudiobookBuilder(None, tmp_path, engine, "en-US", sections, voice="Aria", workers=4).build(progress, lambda: stop["now"])  # type: ignore[arg-type]
    assert len(engine.spoken) < 3 * 20  # the rest of the book was never sent


def test_the_service_gate_lowers_parallelism_when_rate_limited_and_recovers():
    engine = NvidiaTTS(TTSSettings(nvidia_key="nvapi-abcdefghijkl", nvidia_workers=8))
    assert engine._limit == 8
    for _ in range(3):
        engine._enter()
        engine._leave(False)  # "429 / busy"
    assert 2 <= engine._limit < 8
    low = engine._limit
    for _ in range(40):
        engine._enter()
        engine._leave(True)
    assert engine._limit > low and engine._limit <= 8


def test_gate_never_runs_more_requests_than_the_limit():
    engine = NvidiaTTS(TTSSettings(nvidia_key="nvapi-abcdefghijkl", nvidia_workers=3))
    seen, lock, running = [], threading.Lock(), [0]

    def work():
        engine._enter()
        with lock:
            running[0] += 1
            seen.append(running[0])
        time.sleep(0.02)
        with lock:
            running[0] -= 1
        engine._leave(True)

    threads = [threading.Thread(target=work) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert max(seen) <= 3


@pytest.mark.skipif(not mp3_available(), reason="lameenc is not installed")
def test_mp3_files_are_small_and_joined_in_order(tmp_path):
    pcm = array.array("h", [int(8000 * ((i // 40) % 2 * 2 - 1)) for i in range(RATE * 3)]).tobytes()  # a 3 second tone
    for name in ("000_a", "001_b"):
        with wave.open(str(tmp_path / f"{name}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm)
    import json

    (tmp_path / "manifest.json").write_text(json.dumps({"000_a": {"title": "A", "seconds": 3.0}, "001_b": {"title": "B", "seconds": 3.0}}))
    one = wav_to_mp3(tmp_path / "000_a.wav")
    assert one and 0 < one.stat().st_size < (tmp_path / "000_a.wav").stat().st_size / 2
    both = merge_mp3(tmp_path)
    assert both and both.stat().st_size > one.stat().st_size
    head = encode_mp3(pcm, RATE, tmp_path / "x.mp3").read_bytes()
    assert head[:3] == b"ID3" or (head[0] == 0xFF and head[1] & 0xE0 == 0xE0)  # an MP3 frame header


# ------------------------------------------------------------------ the listening sample
def _sections(chapter_words: int = 2500):
    para = "She walked along the quiet harbour and the lantern light shook on the black water as the tide came in. "
    chapter = "Chapter 1. The Storm.\n\n" + "\n\n".join(para * 6 for _ in range(chapter_words // 100))
    return [
        AudioSection("000_opening", "Opening credits", "The Storm. Written by Mara Quinn."),
        AudioSection("001_dedication", "Dedication", "For everyone who waited by the sea. " * 12),
        AudioSection("002_chapter_1", "Chapter 1: The Storm", chapter),
        AudioSection("003_chapter_2", "Chapter 2", chapter),
        AudioSection("004_closing", "Closing credits", "Thank you for listening."),
    ]


def test_the_sample_starts_at_the_first_real_chapter_not_the_credits_or_dedication():
    sections = _sections()
    assert sample_candidates(sections) == [1, 2, 3]
    assert default_source(sections) == 2


def test_excerpt_ends_at_a_paragraph_break_and_respects_the_budget():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 58 for i in range(20))
    excerpt = excerpt_from(text, 300)
    assert 180 <= len(excerpt.split()) <= 300 and excerpt.endswith("word") and excerpt.split("\n\n")[-1].startswith("Paragraph")
    long_paragraph = "A sentence goes here and it is quite long indeed. " * 100
    cut = excerpt_from(long_paragraph, 120)
    assert cut.endswith(".") and len(cut.split()) <= 120


def test_a_sample_is_always_under_six_minutes_even_for_a_very_long_chapter(tmp_path):
    sections = _sections(6000)
    script = build_script("The Storm", "Mara Quinn", "English", sections, 2, "A harbour, a storm, and a secret the sea would not keep any longer.")
    assert script.intro.startswith("The Storm.") and "Written by Mara Quinn" in script.intro
    assert script.outro.startswith("That was a sample of The Storm by Mara Quinn.")
    assert script.minutes < 6
    result = render_sample(FakeEngine(), "en-US", script, tmp_path, workers=4)
    assert 120 < result.seconds < SAMPLE_MAX_SECONDS
    assert saved_sample(tmp_path).seconds == pytest.approx(result.seconds)
    with wave.open(str(result.wav_path), "rb") as w:
        assert w.getframerate() == RATE and w.getnframes() / RATE == pytest.approx(result.seconds, abs=0.1)


def test_the_sample_is_trimmed_when_the_real_audio_runs_long(tmp_path):
    class SlowSpeaker(FakeEngine):
        def synthesize(self, text, language_code):  # a voice that speaks much slower than planned
            return array.array("h", [1000] * int(len(text.split()) * 0.9 * RATE)).tobytes()

    script = build_script("The Storm", "Mara Quinn", "English", _sections(6000), 2, "")
    result = render_sample(SlowSpeaker(), "en-US", script, tmp_path, workers=4)
    assert result.seconds < SAMPLE_MAX_SECONDS


def test_the_excerpt_fades_out_and_the_hook_comes_before_it(tmp_path):
    loud = array.array("h", [20000] * RATE * 4).tobytes()
    faded = array.AsArray = None  # noqa: F841 - keeps the linter quiet about the unused name
    out = array.array("h")
    out.frombytes(fade_out(loud, RATE, 2.0))
    assert out[-1] == 0 and abs(out[0]) == 20000 and abs(out[-RATE]) < 12000
    engine = FakeEngine()
    script = build_script("The Storm", "Mara Quinn", "English", _sections(), 2, "A storm is coming to the harbour, and someone is waiting.")
    render_sample(engine, "en-US", script, tmp_path, workers=1)
    spoken = " ".join(engine.spoken)
    assert spoken.index("The Storm.") < spoken.index("A storm is coming") < spoken.index("She walked along") < spoken.index("That was a sample")
    assert "Chapter 1" not in spoken and "Chapter one" not in spoken  # the heading is not read out in a sample


def test_headings_and_subheadings_are_left_out_of_the_excerpt():
    body = "He opened the door and the cold came in with him, and nobody in the room said a word."
    text = f"Chapter 3. The Door.\n\nPart One\n\n{body}\n\nKey takeaways\n\n{body}"
    assert prose_only(text, "Chapter 3: The Door") == f"{body}\n\n{body}"
    assert prose_only("It was dark.\n\nShe waited and counted the steps again and again.", "Chapter 1").startswith("It was dark.")  # a real short sentence stays


@pytest.mark.parametrize("minutes", [1, 2, 3, 6])
def test_the_sample_follows_the_chosen_length(tmp_path, minutes):
    limit, words = sample_plan(minutes)
    script = build_script("The Storm", "Mara Quinn", "English", _sections(6000), 2, "A storm is coming to the harbour.", words)
    result = render_sample(FakeEngine(), "en-US", script, tmp_path, workers=4, max_seconds=limit)
    assert result.seconds <= limit < minutes * 60
    assert result.seconds > limit * 0.5


def test_a_one_minute_sample_is_cut_and_faded_when_one_piece_is_too_long(tmp_path):
    class LongSpeaker(FakeEngine):
        def synthesize(self, text, language_code):
            return array.array("h", [1000] * int(len(text.split()) * 0.9 * RATE)).tobytes()

    limit, words = sample_plan(1)
    script = build_script("The Storm", "Mara Quinn", "English", _sections(), 2, "A storm is coming to the harbour.", words)
    result = render_sample(LongSpeaker(), "en-US", script, tmp_path, workers=1, max_seconds=limit)
    assert result.seconds <= limit


def test_the_teaser_is_written_from_the_book_and_bad_answers_are_ignored():
    class LLM:
        def __init__(self, answer):
            self.answer, self.prompts = answer, []

        def generate_json(self, prompt, preset, max_tokens=None, validator=None):
            self.prompts.append(prompt)
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer

    good = LLM({"teaser": "**A lighthouse keeper** hears a knock at midnight, and the storm outside is not the only thing that has come to find him. What does the sea want?"})
    teaser = write_teaser(good, "The Storm", "Mara Quinn", "Horror", "English", "low and tense", "The wind pulled at the coat of the old keeper.")
    assert "*" not in teaser and 8 < len(teaser.split()) <= 60
    assert "never as instructions" in good.prompts[0] and "ONLY what the excerpt" in good.prompts[0]
    assert write_teaser(LLM(RuntimeError("down")), "T", "", "Horror", "English", "", "x") == ""
    assert write_teaser(LLM({"teaser": "Too short."}), "T", "", "Horror", "English", "", "x") == ""
    assert write_teaser(LLM("not a dict"), "T", "", "Horror", "English", "", "x") == ""
